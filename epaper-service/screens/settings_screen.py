"""
Settings Screen

Main settings menu with configurable options.
"""

import logging
from .menu_screen import MenuScreen, MenuItem

logger = logging.getLogger(__name__)


class SettingsScreen(MenuScreen):
    """Main settings menu"""

    def __init__(self, navigator):
        # Define menu items
        # Note: For Phase 2, we're using placeholder actions
        # These will be enhanced in later phases
        menu_items = [
            MenuItem(
                label="Sync",
                value_getter=lambda: "Enabled",  # TODO: Get actual value from config
                action=self._toggle_sync  # TODO: Implement or navigate to sync settings
            ),
            MenuItem(
                label="Network",
                value_getter=lambda: "Auto-connect",  # TODO: Get actual value
                action=self._configure_network  # TODO: Implement or navigate to network settings
            ),
        ]

        super().__init__(navigator, menu_items, title="SETTINGS")
        logger.info("SettingsScreen initialized")

    def _toggle_sync(self):
        """Toggle sync setting"""
        logger.info("Sync toggle requested - sending command to Go service")
        self.navigator.server.send_command('toggle_sync')
        # TODO: Wait for response and update display if needed

    def _configure_network(self):
        """Configure network settings"""
        logger.info("Network configuration requested")
        # TODO: Navigate to network settings screen or send command
        # For now, just log
        logger.info("Network configuration not yet implemented")

    def render_content(self, draw, state, y_start, y_end):
        """Render settings menu with uptime

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
            y_start: Y coordinate where content area starts
            y_end: Y coordinate where content area ends
        """
        # Render menu items using parent class
        super().render_content(draw, state, y_start, y_end)

        # Add uptime in bottom right of content area
        uptime_text = f"Uptime: {self._format_uptime()}"
        uptime_y = y_end - 7  # Just above the footer

        font_small = self.navigator.renderer.font_small

        try:
            # Right-align the uptime text
            bbox = draw.textbbox((0, 0), uptime_text, font=font_small)
            text_width = bbox[2] - bbox[0]
            uptime_x = self.navigator.renderer.width - text_width - 5
        except:
            uptime_x = self.navigator.renderer.width - 80

        draw.text((uptime_x, uptime_y), uptime_text, font=font_small, fill=0)

    def _format_uptime(self):
        """Get system uptime formatted as appropriate for duration"""
        try:
            with open('/proc/uptime', 'r') as f:
                total_seconds = int(float(f.readline().split()[0]))

                hours = total_seconds // 3600
                minutes = (total_seconds % 3600) // 60
                seconds = total_seconds % 60

                if hours > 0:
                    return f"{hours}h {minutes}m {seconds}s"
                elif minutes > 0:
                    return f"{minutes}m {seconds}s"
                else:
                    return f"{seconds}s"
        except Exception as e:
            logger.warning(f"Could not read uptime: {e}")
            return "--"
