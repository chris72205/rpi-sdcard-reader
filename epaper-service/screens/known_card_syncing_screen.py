"""
Known Card Syncing Screen

Shows transfer progress when a known SD card is being synced.
"""

import logging
from .base_screen import BaseScreen, FooterConfig, ButtonAction

logger = logging.getLogger(__name__)


class KnownCardSyncingScreen(BaseScreen):
    """Screen displayed during known card sync operation"""

    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration"""
        return FooterConfig(
            button1=ButtonAction(
                label="Cancel",
                handler=lambda: self._cancel_sync()
            ),
            button4=ButtonAction(
                label="Settings",
                handler=lambda: self.navigator.push_screen('settings')
            )
        )

    def _cancel_sync(self):
        """Handle cancel button press (placeholder)"""
        logger.info("Cancel sync button pressed (placeholder - not implemented)")
        # TODO: Send cancel command to Go service
        # self.navigator.server.send_command("cancel_sync")

    def render_content(self, draw, state, y_start, y_end):
        """Render card info and transfer progress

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
        y += 14

        # --- Space Info ---
        total_gb = known_card.get('total_gb', 0)
        used_gb = known_card.get('used_gb', 0)
        free_gb = total_gb - used_gb if total_gb > 0 else 0

        if total_gb > 0:
            # Left side: Total
            draw.text((5, y), f"Total: {total_gb:.1f} GB", font=font_small, fill=0)
            # Right side: Used | Free
            right_text = f"Used: {used_gb:.1f} | Free: {free_gb:.1f}"
            draw.text((135, y), right_text, font=font_small, fill=0)
            y += 14

        # --- Operation Status ---
        operation = state.get('operation', 'Syncing...')
        draw.text((5, y), f"Status: {operation}", font=font_medium, fill=0)
        y += 18

        # --- Operation Detail ---
        detail = state.get('operation_detail', '')
        if detail:
            draw.text((5, y), detail, font=font_small, fill=0)
            y += 14

        # --- Progress Bar (if transferring) ---
        progress = state.get('progress')
        if progress:
            y += 8

            # Progress text
            current = progress.get('current', 0)
            total = progress.get('total', 0)
            progress_text = f"{current}/{total} files"
            draw.text((5, y), progress_text, font=font_medium, fill=0)
            y += 16

            # Progress bar
            bar_width = 250
            bar_height = 10
            bar_x = 7
            progress_pct = current / total if total > 0 else 0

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
            bytes_copied = progress.get('bytes_copied')
            bytes_total = progress.get('bytes_total')
            if bytes_copied is not None and bytes_total is not None:
                bytes_text = f"{self._format_bytes(bytes_copied)} / {self._format_bytes(bytes_total)}"
                draw.text((60, y), bytes_text, font=font_small, fill=0)

    def _format_bytes(self, bytes_count):
        """Format bytes to human-readable string"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_count < 1024.0:
                return f"{bytes_count:.1f} {unit}"
            bytes_count /= 1024.0
        return f"{bytes_count:.1f} TB"
