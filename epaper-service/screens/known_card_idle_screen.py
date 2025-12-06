"""
Known Card Idle Screen

Shows card info when auto-sync is disabled and waiting for user action.
"""

import logging
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


class KnownCardIdleScreen(BaseScreen):
    """Screen displayed when known card is idle (auto-sync disabled)"""

    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration"""
        return FooterConfig(
            button1=ButtonAction(
                label="Eject",
                handler=lambda: self._eject_card()
            ),
            button2=ButtonAction(
                label="Sync",
                handler=lambda: self._start_sync()
            ),
            button3=ButtonAction(
                label="Mark Unk",
                handler=lambda: self._mark_unknown()
            ),
            button4=ButtonAction(
                label="Settings",
                handler=lambda: self.navigator.push_screen('settings')
            )
        )

    def _eject_card(self):
        """Handle eject button press"""
        logger.info("Eject known card button pressed - sending command to Go service")
        self.navigator.server.send_command("eject_known_card")
        self.navigator.server.state['operation_detail'] = "Ejecting card..."
        self.navigator.mark_render_needed()

    def _start_sync(self):
        """Handle sync button press"""
        logger.info("Sync button pressed - sending manual sync command to Go service")
        self.navigator.server.send_command("manual_sync_known")
        self.navigator.server.state['operation_detail'] = "Starting sync..."
        self.navigator.mark_render_needed()

    def _mark_unknown(self):
        """Handle mark unknown button press (placeholder)"""
        logger.info("Mark Unknown button pressed (placeholder - not implemented)")
        # TODO: Send command to remove card from database
        # self.navigator.server.send_command("mark_card_unknown")

    def render_content(self, draw, state, y_start, y_end):
        """Render card info and prompt for action

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
            y_start: Y coordinate where content area starts
            y_end: Y coordinate where content area ends
        """
        y = y_start

        # Get fonts
        font_large = self.navigator.renderer.font_large
        font_medium = self.navigator.renderer.font_medium
        font_small = self.navigator.renderer.font_small

        # Get card info from state
        known_card = state.get('known_card')
        if not known_card:
            # Fallback if no card info
            draw.text((5, y), "No card detected", font=font_medium, fill=0)
            return

        # --- Card Label ---
        label = known_card.get('label', 'Unknown')
        draw.text((5, y), f"Card: {label}", font=font_large, fill=0)
        y += 20

        # --- UUID (abbreviated) ---
        uuid = known_card.get('uuid', '')
        uuid_short = uuid[:8] if len(uuid) >= 8 else uuid
        draw.text((5, y), f"UUID: {uuid_short}", font=font_small, fill=0)
        y += 16

        # --- Space Info ---
        total_gb = known_card.get('total_gb', 0)
        used_gb = known_card.get('used_gb', 0)
        free_gb = total_gb - used_gb if total_gb > 0 else 0

        if total_gb > 0:
            # Left side: Total
            draw.text((5, y), f"Total: {total_gb:.1f} GB", font=font_medium, fill=0)
            # Right side: Used | Free
            right_text = f"Used: {used_gb:.1f} | Free: {free_gb:.1f}"
            draw.text((135, y), right_text, font=font_small, fill=0)
            y += 18
        else:
            # Space info not available (calculation failed or card unmounted)
            draw.text((5, y), "Space: Unknown", font=font_medium, fill=0)
            y += 18

        # --- Action Prompt ---
        y += 10
        draw.text((5, y), "Ready to sync", font=font_medium, fill=0)
        y += 16
        draw.text((5, y), "Press SYNC to start transfer", font=font_small, fill=0)
