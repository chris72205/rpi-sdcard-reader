"""
Selection Menu Screen

Reusable single-selection menu with radio-button style indicators.
Can be used for any setting that requires choosing from a list of options.
"""

import logging
from typing import List, Callable
from .menu_screen import MenuScreen, MenuItem

logger = logging.getLogger(__name__)


class SelectionMenuScreen(MenuScreen):
    """Reusable single-selection menu with radio buttons"""

    def __init__(self, navigator, title: str, options: List[str],
                 current_value: str, on_select: Callable[[str], None]):
        """
        Args:
            navigator: Screen navigator instance
            title: Screen title (e.g., "DISPLAY TIME")
            options: List of option labels (e.g., ["UTC 24HR", "Central Time 12HR"])
            current_value: Currently selected option
            on_select: Callback function when user selects an option
        """
        self.on_select_callback = on_select
        self.options = options
        self.current_value = current_value

        # Build menu items with radio button style
        items = [
            MenuItem(
                label=option,
                value_getter=lambda opt=option: "●" if opt == current_value else "○",
                action=lambda opt=option: self._handle_select(opt)
            )
            for option in options
        ]

        super().__init__(navigator, items, title)

    def _handle_select(self, selected_option: str):
        """Handle selection of an option"""
        logger.info(f"Option selected: {selected_option}")

        # Call the user-provided callback
        try:
            self.on_select_callback(selected_option)
        except Exception as e:
            logger.error(f"Error in selection callback: {e}", exc_info=True)
