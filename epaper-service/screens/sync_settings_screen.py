"""
Sync Settings Screen

Synchronization settings with multi-select checkboxes.
"""

import logging
from .checkbox_menu_screen import CheckboxMenuScreen

logger = logging.getLogger(__name__)


class SyncSettingsScreen(CheckboxMenuScreen):
    """Synchronization settings with checkboxes"""

    OPTIONS = [
        "Auto-sync known cards",
        "Auto-sync unknown cards",
        "Auto-configure unknown cards"
    ]

    # Mapping from display labels to state keys
    STATE_KEYS = {
        "Auto-sync known cards": "sync_auto_known_cards",
        "Auto-sync unknown cards": "sync_auto_unknown_cards",
        "Auto-configure unknown cards": "sync_auto_configure_unknown"
    }

    def __init__(self, navigator):
        # Load current selections from server state
        selected = set()
        for display_label, state_key in self.STATE_KEYS.items():
            if navigator.server.state.get(state_key, False):
                selected.add(display_label)

        super().__init__(
            navigator,
            title="SYNCHRONIZATION",
            options=self.OPTIONS,
            selected_items=selected,
            on_save=self._save_selections
        )

    def _save_selections(self, selected_items):
        """Save checkbox selections to state and send to Go service"""
        logger.info(f"Saving sync settings: {selected_items}")

        # Update local state
        for display_label, state_key in self.STATE_KEYS.items():
            is_selected = display_label in selected_items
            self.navigator.server.state[state_key] = is_selected

        # Send command to Go service with all three settings
        self.navigator.server.send_command('update_sync_settings', {
            'auto_sync_known': self.navigator.server.state['sync_auto_known_cards'],
            'auto_sync_unknown': self.navigator.server.state['sync_auto_unknown_cards'],
            'auto_configure_unknown': self.navigator.server.state['sync_auto_configure_unknown']
        })

        logger.info("Sync settings saved")
