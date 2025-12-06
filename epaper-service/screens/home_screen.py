"""
Home Screen

Main status display screen showing operation status, progress, and system info.
"""

import logging
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


class HomeScreen(BaseScreen):
    """Main status display screen"""

    def on_enter(self):
        """Called when entering home screen - apply any pending updates"""
        super().on_enter()

        # Apply pending updates if any (when returning from settings)
        if self.navigator.server.pending_update:
            logger.info("Applying buffered update")
            # Update state with buffered data
            for key, value in self.navigator.server.pending_update.items():
                self.navigator.server.state[key] = value
            self.navigator.server.pending_update = None

    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration for home screen"""
        # Check if unknown card is present
        unknown_card = self.navigator.server.state.get('unknown_card')

        button1 = None
        if unknown_card:
            button1 = ButtonAction(
                label="Eject",
                handler=lambda: self._eject_unknown_card()
            )

        return FooterConfig(
            button1=button1,
            button4=ButtonAction(
                label="Settings",
                handler=lambda: self.navigator.push_screen('settings')
            )
        )

    def _eject_unknown_card(self):
        """Handle eject button press - send command to Go service"""
        logger.info("Eject button pressed - sending command to Go service")
        self.navigator.server.send_command("eject_unknown_card")
        # Optional: Show immediate feedback
        self.navigator.server.state['operation_detail'] = "Ejecting card..."
        self.navigator.mark_render_needed()

    def render_content(self, draw, state, y_start, y_end):
        """Render operation status, progress, SSD space, errors

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
            y_start: Y coordinate where content area starts
            y_end: Y coordinate where content area ends
        """
        y = y_start

        # Get fonts from renderer
        font_large = self.navigator.renderer.font_large
        font_medium = self.navigator.renderer.font_medium
        font_small = self.navigator.renderer.font_small

        # --- Operation status ---
        operation_text = f"Status: {state['operation']}"
        draw.text((5, y), operation_text, font=font_large, fill=0)

        # Operation detail (if present)
        if state['operation_detail']:
            y += 18
            draw.text((5, y), state['operation_detail'], font=font_small, fill=0)

        # --- Progress bar (if transferring) ---
        if state['progress']:
            y += 22
            prog = state['progress']

            # Progress text
            progress_text = f"{prog['current']}/{prog['total']} files"
            draw.text((5, y), progress_text, font=font_medium, fill=0)

            y += 16

            # Progress bar
            bar_width = 250
            bar_height = 10
            bar_x = 7
            progress_pct = prog['current'] / prog['total'] if prog['total'] > 0 else 0

            # Outline
            draw.rectangle(
                [(bar_x, y), (bar_x + bar_width, y + bar_height)],
                outline=0, fill=255
            )

            # Fill
            fill_width = int(bar_width * progress_pct)
            if fill_width > 0:
                draw.rectangle(
                    [(bar_x, y), (bar_x + fill_width, y + bar_height)],
                    outline=0, fill=0
                )

            # Percentage
            y += 12
            pct_text = f"{int(progress_pct * 100)}%"
            draw.text((5, y), pct_text, font=font_small, fill=0)

            # Bytes transferred (if available)
            if 'bytes_copied' in prog and 'bytes_total' in prog:
                bytes_text = f"{self._format_bytes(prog['bytes_copied'])} / {self._format_bytes(prog['bytes_total'])}"
                draw.text((60, y), bytes_text, font=font_small, fill=0)

        # --- Storage space (positioned above errors if present, or near bottom) ---
        # Calculate position: if errors exist, place above them; otherwise near bottom
        if state['errors']:
            space_y = y_end - 28  # Leave room for error message
        else:
            space_y = y_end - 14  # Near bottom

        # Format both SSD and system space (no decimals for cleaner display)
        ssd_gb = int(round(state['ssd_space_gb']))
        system_gb = int(round(state.get('system_space_gb', 0)))
        logger.info(f"Rendering space - SSD: {state.get('ssd_space_gb')}, System: {state.get('system_space_gb')} (rounded: {system_gb}GB)")
        space_text = f"Free Space – SSD: {ssd_gb}GB | System: {system_gb}GB"
        draw.text((5, space_y), space_text, font=font_medium, fill=0)

        # --- Errors (if any) ---
        if state['errors']:
            error_y = y_end - 14
            error_text = "! ERROR - Check logs"
            draw.text((5, error_y), error_text, font=font_small, fill=0)

    def _format_bytes(self, bytes_count):
        """Format bytes to human-readable string"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_count < 1024.0:
                return f"{bytes_count:.1f} {unit}"
            bytes_count /= 1024.0
        return f"{bytes_count:.1f} TB"
