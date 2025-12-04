"""
E-Paper Display Renderer

Renders status information to Waveshare 2.7" e-Paper HAT.
Display resolution: 264x176 pixels (landscape)
"""

import logging
import sys
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# Try to import Waveshare library
WAVESHARE_AVAILABLE = False
try:
    from waveshare_epd import epd2in7_V2
    WAVESHARE_AVAILABLE = True
    logger.info("Waveshare e-Paper library loaded successfully")
except ImportError:
    logger.warning("Waveshare library not available, using mock mode")
    logger.warning("Display will be saved as PNG files instead")


class DisplayRenderer:
    """Renders status to e-Paper display"""

    def __init__(self):
        self.width = 264
        self.height = 176
        self.last_full_refresh = None
        self.refresh_count = 0

        # Mock mode directory
        self.mock_output_dir = "/tmp/epaper-display"

        # Initialize display
        if WAVESHARE_AVAILABLE:
            try:
                self.epd = epd2in7_V2.EPD()
                self.epd.init()
                self.epd.Clear()
                logger.info("E-Paper display initialized")
            except Exception as e:
                logger.error(f"Failed to initialize e-Paper: {e}")
                self.epd = None
                self._enable_mock_mode()
        else:
            self.epd = None
            self._enable_mock_mode()

        # Load fonts
        self._load_fonts()

    def _enable_mock_mode(self):
        """Enable mock mode - save to PNG files"""
        import os
        os.makedirs(self.mock_output_dir, exist_ok=True)
        logger.info(f"Mock mode enabled - output to {self.mock_output_dir}")

    def _load_fonts(self):
        """Load fonts for rendering"""
        try:
            # Try to load TrueType fonts
            font_paths = [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
                '/System/Library/Fonts/Helvetica.ttc',  # macOS
            ]

            font_found = False
            for font_path in font_paths:
                try:
                    self.font_small = ImageFont.truetype(font_path, 10)
                    self.font_medium = ImageFont.truetype(font_path, 12)
                    self.font_large = ImageFont.truetype(font_path, 14)
                    self.font_bold = ImageFont.truetype(font_path, 16)
                    font_found = True
                    logger.info(f"Loaded fonts from {font_path}")
                    break
                except:
                    continue

            if not font_found:
                raise Exception("No fonts found")

        except Exception as e:
            logger.warning(f"Could not load TrueType fonts: {e}")
            logger.warning("Using default font")
            self.font_small = ImageFont.load_default()
            self.font_medium = ImageFont.load_default()
            self.font_large = ImageFont.load_default()
            self.font_bold = ImageFont.load_default()

    def render(self, state):
        """Render state to display"""
        # Create image (1-bit color, white background)
        image = Image.new('1', (self.width, self.height), 255)
        draw = ImageDraw.Draw(image)

        # --- Header (time and IP) ---
        y = 5
        draw.text((5, y), state['time'], font=self.font_medium, fill=0)

        # Right-align IP address
        ip_text = state['ip_address']
        try:
            # Get text width for right alignment
            bbox = draw.textbbox((0, 0), ip_text, font=self.font_small)
            text_width = bbox[2] - bbox[0]
            ip_x = self.width - text_width - 5
        except:
            ip_x = 180
        draw.text((ip_x, y), ip_text, font=self.font_small, fill=0)

        # Divider line
        y = 22
        draw.line([(0, y), (self.width, y)], fill=0)

        # --- Operation status ---
        y = 28
        operation_text = f"Status: {state['operation']}"
        draw.text((5, y), operation_text, font=self.font_large, fill=0)

        # Operation detail (if present)
        if state['operation_detail']:
            y += 18
            draw.text((5, y), state['operation_detail'], font=self.font_small, fill=0)

        # --- Progress bar (if transferring) ---
        if state['progress']:
            y += 22
            prog = state['progress']

            # Progress text
            progress_text = f"{prog['current']}/{prog['total']} files"
            draw.text((5, y), progress_text, font=self.font_medium, fill=0)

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
            draw.text((5, y), pct_text, font=self.font_small, fill=0)

            # Bytes transferred (if available)
            if 'bytes_copied' in prog and 'bytes_total' in prog:
                bytes_text = f"{self.format_bytes(prog['bytes_copied'])} / {self.format_bytes(prog['bytes_total'])}"
                draw.text((60, y), bytes_text, font=self.font_small, fill=0)

        # --- SSD space ---
        y = self.height - 40
        ssd_text = f"SSD: {state['ssd_space_gb']:.1f} GB free"
        draw.text((5, y), ssd_text, font=self.font_medium, fill=0)

        # --- Network status ---
        y += 16
        network_text = f"Network: {state['network_status']}"
        draw.text((5, y), network_text, font=self.font_small, fill=0)

        # --- Errors (if any) ---
        if state['errors']:
            y = self.height - 20
            error_text = "! ERROR - Check logs"
            draw.text((5, y), error_text, font=self.font_small, fill=0)

        # Display the image
        self.display_image(image)

    def display_image(self, image):
        """Send image to e-Paper display"""
        if self.epd:
            try:
                # Display to actual e-Paper
                self.epd.display(self.epd.getbuffer(image))
                self.refresh_count += 1
                logger.debug(f"Display updated (refresh #{self.refresh_count})")
            except Exception as e:
                logger.error(f"Failed to update display: {e}")
                # Fall back to mock mode
                self._save_mock_image(image)
        else:
            # Mock mode - save to file
            self._save_mock_image(image)

    def _save_mock_image(self, image):
        """Save image to file (mock mode)"""
        try:
            import os
            from datetime import datetime

            # Save as PNG
            filename = f"display-{self.refresh_count:04d}.png"
            filepath = os.path.join(self.mock_output_dir, filename)

            # Convert 1-bit to RGB for PNG
            image_rgb = image.convert('RGB')
            image_rgb.save(filepath)

            # Also save as "latest"
            latest_path = os.path.join(self.mock_output_dir, "latest.png")
            image_rgb.save(latest_path)

            self.refresh_count += 1
            logger.info(f"Mock display saved to {filepath}")

        except Exception as e:
            logger.error(f"Failed to save mock image: {e}")

    def format_bytes(self, bytes_count):
        """Format bytes to human-readable string"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_count < 1024.0:
                return f"{bytes_count:.1f} {unit}"
            bytes_count /= 1024.0
        return f"{bytes_count:.1f} TB"

    def __del__(self):
        """Cleanup on exit"""
        if self.epd and WAVESHARE_AVAILABLE:
            try:
                self.epd.sleep()
                logger.info("E-Paper display put to sleep")
            except:
                pass
