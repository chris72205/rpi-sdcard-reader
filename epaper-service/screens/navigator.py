"""
Screen Navigator

Manages screen navigation stack and routing.
"""

import logging
from typing import List, Dict, Type, Optional
from .base_screen import BaseScreen

logger = logging.getLogger(__name__)


class ScreenNavigator:
    """Manages screen navigation stack"""

    def __init__(self, renderer, server):
        self.renderer = renderer
        self.server = server
        self.screen_stack: List[BaseScreen] = []
        self.screen_registry: Dict[str, Type[BaseScreen]] = {}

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

        logger.info(f"Navigated to screen: {screen_name} (stack depth: {len(self.screen_stack)})")

        # Render
        self.render_current()

    def pop_screen(self):
        """Go back to previous screen"""
        if len(self.screen_stack) <= 1:
            logger.warning("Cannot pop home screen")
            return  # Can't pop home screen

        # Exit current
        current = self.screen_stack.pop()
        current.on_exit()

        logger.info(f"Popped screen, returning to previous (stack depth: {len(self.screen_stack)})")

        # Re-enter previous
        if self.screen_stack:
            self.screen_stack[-1].on_enter()
            self.render_current()

    def get_current_screen(self) -> Optional[BaseScreen]:
        """Get current screen"""
        return self.screen_stack[-1] if self.screen_stack else None

    def render_current(self):
        """Re-render current screen"""
        screen = self.get_current_screen()
        if screen:
            self.renderer.render_screen(screen, self.server.state)
        else:
            logger.warning("No current screen to render")

    def handle_button_press(self, button_name: str):
        """Route button press to current screen's footer config

        Args:
            button_name: Name of button pressed (e.g., 'button1')
        """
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
