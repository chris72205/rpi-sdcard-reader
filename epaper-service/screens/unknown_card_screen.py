"""
Unknown Card Screen

Shows info for unknown SD cards and options to handle them.
"""

import logging
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


class UnknownCardScreen(BaseScreen):
    """Screen displayed when unknown card is detected"""

    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration"""
        return FooterConfig(
            button1=ButtonAction(
                label="Eject",
                handler=lambda: self._eject_card()
            ),
            button2=ButtonAction(
                label="Sync",
                handler=lambda: self._sync_unknown()
            ),
            button3=ButtonAction(
                label="Mk Known",
                handler=lambda: self._mark_known()
            ),
            button4=ButtonAction(
                label="Settings",
                handler=lambda: self.navigator.push_screen('settings')
            )
        )

    def _eject_card(self):
        """Handle eject button press"""
        logger.info("Eject unknown card button pressed - sending command to Go service")
        self.navigator.server.send_command("eject_unknown_card")
        self.navigator.server.state['operation_detail'] = "Ejecting card..."
        self.navigator.mark_render_needed()

    def _sync_unknown(self):
        """Handle sync unknown button press"""
        logger.info("Sync unknown button pressed - sending manual sync command to Go service")
        self.navigator.server.send_command("manual_sync_unknown")
        self.navigator.server.state['operation_detail'] = "Starting sync..."
        self.navigator.mark_render_needed()

    def _mark_known(self):
        """Handle mark known button press (placeholder)"""
        logger.info("Mark Known button pressed (placeholder - not implemented)")
        # TODO: Implement card labeling flow
        # Could navigate to text input screen for label entry

    def render_content(self, draw, state, y_start, y_end):
        """Render unknown card info and options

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

        # Get unknown card info from state
        unknown_card = state.get('unknown_card')
        if not unknown_card:
            # Fallback if no card info
            draw.text((5, y), "No unknown card", font=font_medium, fill=0)
            return

        # --- Title ---
        draw.text((5, y), "Unknown Card Detected", font=font_large, fill=0)
        y += 18  # REDUCED from 20

        # --- UUID (abbreviated) ---
        uuid = unknown_card.get('uuid', '')
        uuid_short = uuid[:8] if len(uuid) >= 8 else uuid
        draw.text((5, y), f"UUID: {uuid_short}", font=font_small, fill=0)
        y += 14  # REDUCED from 16

        # --- Space Info (single line, two columns) ---
        total_gb = unknown_card.get('total_gb', 0)
        used_gb = unknown_card.get('used_gb', 0)
        free_gb = total_gb - used_gb if total_gb > 0 else 0

        if total_gb > 0:
            # Left side: Total
            draw.text((5, y), f"Total: {total_gb:.1f} GB", font=font_medium, fill=0)
            # Right side: Used | Free
            right_text = f"Used: {used_gb:.1f} | Free: {free_gb:.1f}"
            draw.text((135, y), right_text, font=font_small, fill=0)
            y += 18  # REDUCED from 46 (was 3 lines)
        else:
            draw.text((5, y), "Space: Unknown", font=font_medium, fill=0)
            y += 18

        # --- Action Prompt ---
        draw.text((5, y), "Not registered - choose action:", font=font_small, fill=0)
        y += 14  # REMOVED second line
