"""
Screen Navigator

Manages screen navigation stack and routing.
"""

import logging
import sys
from pathlib import Path
from typing import List, Dict, Type, Optional
from .base_screen import BaseScreen

# Add parent directory to path for render_epoch_tracker import
sys.path.insert(0, str(Path(__file__).parent.parent))
from render_epoch_tracker import RenderEpochTracker

logger = logging.getLogger(__name__)


class ScreenNavigator:
    """Manages screen navigation stack"""

    def __init__(self, renderer, server):
        self.renderer = renderer
        self.server = server
        self.screen_stack: List[BaseScreen] = []
        self.screen_registry: Dict[str, Type[BaseScreen]] = {}
        self.pending_render = False  # Track if render is needed
        self.pending_render_time = 0  # When render was marked as needed
        self.epoch_tracker = RenderEpochTracker()  # Track events for display sync

    def register_screen(self, name: str, screen_class: Type[BaseScreen]):
        """Register a screen type

        Args:
            name: Screen name for navigation (e.g., 'home', 'settings')
            screen_class: Screen class to instantiate
        """
        self.screen_registry[name] = screen_class
        logger.debug(f"Registered screen: {name}")

    def push_screen(self, screen_name: str, **params):
        """Navigate to new screen (push to stack)

        Args:
            screen_name: Name of screen to navigate to
            **params: Parameters to pass to screen constructor
        """
        if screen_name not in self.screen_registry:
            logger.error(f"Unknown screen: {screen_name}")
            raise ValueError(f"Unknown screen: {screen_name}")

        # Exit current screen
        if self.screen_stack:
            self.screen_stack[-1].on_exit()

        # Create and enter new screen
        screen_class = self.screen_registry[screen_name]
        screen = screen_class(self, **params)
        screen.on_enter()
        self.screen_stack.append(screen)

        # Record navigation event
        epoch = self.epoch_tracker.record_event("navigate_push")
        logger.info(f"Navigated to screen: {screen_name} (stack depth: {len(self.screen_stack)}), epoch: {epoch}")

        # Render immediately for navigation
        self.render_current()
        import time
        self.server.last_render_time = time.time()  # Update last render time to prevent immediate re-render

    def pop_screen(self):
        """Go back to previous screen"""
        if len(self.screen_stack) <= 1:
            logger.warning("Cannot pop home screen")
            return  # Can't pop home screen

        # Exit current
        current = self.screen_stack.pop()
        current.on_exit()

        # Record navigation event
        epoch = self.epoch_tracker.record_event("navigate_pop")
        logger.info(f"Popped screen, returning to previous (stack depth: {len(self.screen_stack)}), epoch: {epoch}")

        # Re-enter previous and render immediately
        if self.screen_stack:
            self.screen_stack[-1].on_enter()
            self.render_current()
            import time
            self.server.last_render_time = time.time()  # Update last render time to prevent immediate re-render

    def get_current_screen(self) -> Optional[BaseScreen]:
        """Get current screen"""
        return self.screen_stack[-1] if self.screen_stack else None

    def render_current(self):
        """Re-render current screen with epoch tracking"""
        screen = self.get_current_screen()
        if screen:
            # Mark render start and capture epoch
            render_epoch = self.epoch_tracker.start_render()
            logger.debug(f"Starting render at epoch {render_epoch}")

            try:
                self.renderer.render_screen(screen, self.server.state)
                self.pending_render = False  # Clear pending flag after render

                # Mark render complete
                self.epoch_tracker.complete_render()
                logger.debug(f"Completed render for epoch {render_epoch}")

            except Exception as e:
                logger.error(f"Render failed: {e}", exc_info=True)
                # Reset rendering flag on error so we can retry
                self.epoch_tracker._rendering = False
                raise
        else:
            logger.warning("No current screen to render")

    def mark_render_needed(self):
        """Mark that a render is needed (will be processed on next update cycle)"""
        if not self.pending_render:
            # Only set time on first mark (not on subsequent presses)
            import time
            self.pending_render_time = time.time()
        self.pending_render = True

    def has_pending_render(self):
        """Check if render is pending"""
        return self.pending_render

    def handle_button_press(self, button_name: str):
        """Route button press to current screen's footer config

        Args:
            button_name: Name of button pressed (e.g., 'button1')
        """
        # Record button press event for display sync tracking
        epoch = self.epoch_tracker.record_event("button_press")
        logger.debug(f"Button {button_name} pressed, epoch: {epoch}")

        screen = self.get_current_screen()
        if not screen:
            logger.warning(f"No current screen to handle button: {button_name}")
            return

        footer = screen.get_footer_config()

        # Map button name to footer action
        button_map = {
            'button1': footer.button1,
            'button2': footer.button2,
            'button3': footer.button3,
            'button4': footer.button4,
        }

        action = button_map.get(button_name)
        if action and action.enabled and action.handler:
            logger.debug(f"Executing handler for {button_name}: {action.label}")
            try:
                action.handler()

                # Send button event to Go service (only significant ones)
                # For now, send all button presses - filtering can be added later
                self.server.send_button_event(button_name, screen.__class__.__name__)
            except Exception as e:
                logger.error(f"Error in button handler for {button_name}: {e}", exc_info=True)
        else:
            logger.debug(f"No handler for {button_name} on current screen")
