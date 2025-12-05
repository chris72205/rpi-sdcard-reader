"""
Checkbox Menu Screen

Reusable multi-select menu with checkbox indicators.
"""

import logging
from typing import List, Callable, Set
from .menu_screen import MenuScreen, MenuItem

logger = logging.getLogger(__name__)


class CheckboxMenuScreen(MenuScreen):
    """Reusable multi-select menu with checkboxes"""

    def __init__(self, navigator, title: str, options: List[str],
                 selected_items: Set[str], on_save: Callable[[Set[str]], None]):
        """
        Args:
            navigator: Screen navigator instance
            title: Screen title (e.g., "SYNCHRONIZATION")
            options: List of option labels
            selected_items: Set of currently selected options
            on_save: Callback function when user presses Back
        """
        self.on_save_callback = on_save
        self.options = options
        self.selected_items = set(selected_items)  # Copy to avoid external mutations

        # Build menu items with checkbox style
        items = self._build_menu_items()

        super().__init__(navigator, items, title)

    def _build_menu_items(self):
        """Build menu items with current checkbox states"""
        return [
            MenuItem(
                label=option,
                value_getter=lambda opt=option: "☑" if opt in self.selected_items else "☐",
                action=lambda opt=option: self._toggle_option(opt)
            )
            for option in self.options
        ]

    def _toggle_option(self, option: str):
        """Toggle checkbox selection"""
        if option in self.selected_items:
            self.selected_items.remove(option)
            logger.info(f"Unchecked: {option}")
        else:
            self.selected_items.add(option)
            logger.info(f"Checked: {option}")

        # Rebuild menu items to update checkbox indicators
        self.items = self._build_menu_items()

        # Mark render needed
        self.navigator.mark_render_needed()

    def get_footer_config(self):
        """Override to customize Back button behavior"""
        from .base_screen import FooterConfig, ButtonAction
        return FooterConfig(
            button1=ButtonAction("↑", self.move_up),
            button2=ButtonAction("↓", self.move_down),
            button3=ButtonAction("Select", self.select_item),
            button4=ButtonAction("Back", self._handle_back)
        )

    def _handle_back(self):
        """Handle Back button - save and return"""
        logger.info(f"Saving selections: {self.selected_items}")

        # Call save callback with current selections
        try:
            self.on_save_callback(self.selected_items)
        except Exception as e:
            logger.error(f"Error in save callback: {e}", exc_info=True)

        # Navigate back
        self.navigator.pop_screen()
