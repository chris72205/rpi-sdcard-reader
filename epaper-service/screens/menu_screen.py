"""
Menu Screen Base Class

Provides reusable menu screen with navigation for ePaper display.
"""

import logging
from dataclasses import dataclass
from typing import List, Optional, Callable
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


@dataclass
class MenuItem:
    """Represents a menu item"""
    label: str
    action: Optional[Callable] = None
    value_getter: Optional[Callable[[], str]] = None  # Returns current value
    enabled: bool = True


class MenuScreen(BaseScreen):
    """Reusable menu screen with navigation"""

    def __init__(self, navigator, items: List[MenuItem], title: str = "MENU"):
        super().__init__(navigator)
        self.items = items
        self.title = title
        self.selected_index = 0

    def move_up(self):
        """Move selection up"""
        self.selected_index = max(0, self.selected_index - 1)
        logger.debug(f"Menu up: selected index {self.selected_index}")

        # Record state change event
        self.navigator.epoch_tracker.record_event("menu_move")
        self.navigator.mark_render_needed()  # Mark pending instead of immediate render

    def move_down(self):
        """Move selection down"""
        self.selected_index = min(len(self.items) - 1, self.selected_index + 1)
        logger.debug(f"Menu down: selected index {self.selected_index}")

        # Record state change event
        self.navigator.epoch_tracker.record_event("menu_move")
        self.navigator.mark_render_needed()  # Mark pending instead of immediate render

    def select_item(self):
        """Select current menu item"""
        if not self.items:
            logger.warning("No menu items to select")
            return

        item = self.items[self.selected_index]
        if item.enabled and item.action:
            logger.info(f"Menu item selected: {item.label}")
            try:
                item.action()
            except Exception as e:
                logger.error(f"Error executing menu action for '{item.label}': {e}", exc_info=True)
        else:
            logger.debug(f"Menu item '{item.label}' has no action or is disabled")

    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration for menu navigation"""
        return FooterConfig(
            button1=ButtonAction("↑", self.move_up),
            button2=ButtonAction("↓", self.move_down),
            button3=ButtonAction("Select", self.select_item),
            button4=ButtonAction("Back", lambda: self.navigator.pop_screen())
        )

    def render_content(self, draw, state, y_start, y_end):
        """Render menu items with selection indicators

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
            y_start: Y coordinate where content area starts
            y_end: Y coordinate where content area ends
        """
        y = y_start

        # Get fonts from renderer
        font_bold = self.navigator.renderer.font_bold
        font_small = self.navigator.renderer.font_small

        # Title
        draw.text((5, y), self.title, font=font_bold, fill=0)
        y += 20

        # Menu items
        for index, item in enumerate(self.items):
            # Selection indicator: (●) for selected, ( ) for unselected
            indicator = "(●)" if index == self.selected_index else "( )"

            # Show value if available
            if item.value_getter:
                try:
                    value = item.value_getter()
                    text = f"{indicator} {item.label}: {value}"
                except Exception as e:
                    logger.error(f"Error getting value for '{item.label}': {e}")
                    text = f"{indicator} {item.label}"
            else:
                text = f"{indicator} {item.label}"

            # Dim text if disabled
            fill_color = 0 if item.enabled else 128

            draw.text((10, y), text, font=font_small, fill=fill_color)
            y += 13

            # Stop if we've exceeded the content area
            if y > y_end - 13:
                break
