"""
Display Time Settings Screen

Allows user to select time display format (timezone and 12/24 hour).
"""

import logging
from .selection_menu_screen import SelectionMenuScreen

logger = logging.getLogger(__name__)


class DisplayTimeScreen(SelectionMenuScreen):
    """Display time format selection screen"""

    OPTIONS = [
        "UTC 24HR",
        "Central Time 24HR",
        "UTC 12HR",
        "Central Time 12HR"
    ]

    def __init__(self, navigator):
        # Get current format from server state
        current_format = navigator.server.state.get('display_time_format', 'UTC_24HR')

        # Convert from database format to display format
        # "UTC_24HR" -> "UTC 24HR"
        # "CENTRAL_24HR" -> "Central Time 24HR"
        # "CENTRAL_12HR" -> "Central Time 12HR"
        if current_format.startswith('CENTRAL'):
            # Insert "Time" between CENTRAL and the hour format
            current_display = current_format.replace('CENTRAL_', 'Central Time ', 1)
        else:
            # For UTC formats, just replace underscore with space
            current_display = current_format.replace('_', ' ')

        super().__init__(
            navigator,
            title="DISPLAY TIME",
            options=self.OPTIONS,
            current_value=current_display,
            on_select=self._save_selection
        )

    def _save_selection(self, display_value: str):
        """Save the selected time format"""
        # Convert from display format to database format
        # "UTC 24HR" -> "UTC_24HR"
        # "Central Time 24HR" -> "CENTRAL_24HR"
        # "Central Time 12HR" -> "CENTRAL_12HR"
        db_value = display_value.upper().replace(' TIME', '').replace(' ', '_')

        logger.info(f"Saving display time format: {display_value} -> {db_value}")

        # Send command to Go service
        self.navigator.server.send_command('set_display_time_format', {'format': db_value})

        # Update local state immediately for responsive UI
        self.navigator.server.state['display_time_format'] = db_value

        # Immediately update the time with new format
        self.navigator.server.update_system_info()
        logger.info(f"Updated time display with new format: {self.navigator.server.state.get('time')}")

        # Pop back to settings menu
        self.navigator.pop_screen()
