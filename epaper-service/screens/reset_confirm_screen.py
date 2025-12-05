"""
Reset Confirmation Screen

Displays warning and confirmation buttons for reset operation.
"""

import logging
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


class ResetConfirmScreen(BaseScreen):
    """Confirmation screen for reset all data operation"""

    def __init__(self, navigator):
        super().__init__(navigator)
        self.title = "RESET ALL DATA"

    def render_content(self, draw, state, y_start, y_end):
        """Render warning message"""
        font_large = self.navigator.renderer.font_large
        font_small = self.navigator.renderer.font_small

        y = y_start + 10

        # Warning header
        draw.text((10, y), "⚠ WARNING", font=font_large, fill=0)
        y += 20

        # Warning messages
        warnings = [
            "This will permanently delete:",
            "• All settings",
            "• All known SD cards",
            "• All transfer history",
            "",
            "This cannot be undone!"
        ]

        for line in warnings:
            draw.text((10, y), line, font=font_small, fill=0)
            y += 14

    def get_footer_config(self):
        """Footer: Confirm | Cancel | - | Back"""
        return FooterConfig(
            button1=ButtonAction("Confirm", self._confirm_reset),
            button2=ButtonAction("Cancel", self._cancel),
            button3=None,  # Not used
            button4=ButtonAction("Back", self._cancel)
        )

    def _confirm_reset(self):
        """User confirmed - send reset command"""
        logger.warning("User confirmed reset all data")

        try:
            # Send command to Go service
            self.navigator.server.send_command('reset_all_data')
            logger.info("Reset command sent successfully")
        except Exception as e:
            logger.error(f"Failed to send reset command: {e}")

        # Pop back to settings menu
        # Go service will trigger state update after reset completes
        self.navigator.pop_screen()
        logger.info("Returned to settings after reset command")

    def _cancel(self):
        """User cancelled - return to settings"""
        logger.info("Reset cancelled by user")
        self.navigator.pop_screen()
