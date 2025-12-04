"""
E-Paper Display Renderer

Renders status information to Waveshare 2.7" e-Paper HAT.
Display resolution: 264x176 pixels (landscape)
"""

import logging
import sys
from enum import Enum
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)


class ScreenMode(Enum):
    """Screen display modes"""
    HOME = "home"
    SETTINGS = "settings"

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

        # Layout constants
        self.header_height = 22
        self.footer_height = 28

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

    def render_screen(self, screen, state):
        """Render any screen with standard layout

        Args:
            screen: BaseScreen instance to render
            state: Display state dictionary
        """
        logger.info(f"render_screen() called for {screen.__class__.__name__}")

        # Create image (1-bit color, white background)
        image = Image.new('1', (self.width, self.height), 255)
        draw = ImageDraw.Draw(image)

        # --- HEADER (standard across all screens) ---
        self._render_header(draw, state)

        # --- CONTENT (delegated to screen) ---
        content_y_start = self.header_height + 6
        content_y_end = self.height - self.footer_height - 10

        try:
            screen.render_content(draw, state, content_y_start, content_y_end)
        except Exception as e:
            logger.error(f"Error rendering content for {screen.__class__.__name__}: {e}", exc_info=True)

        # --- FOOTER (configured by screen) ---
        try:
            footer_config = screen.get_footer_config()
            self._render_footer(draw, footer_config)
        except Exception as e:
            logger.error(f"Error rendering footer for {screen.__class__.__name__}: {e}", exc_info=True)

        # Display
        self.display_image(image)
        logger.info(f"Display updated for {screen.__class__.__name__}")

    def _render_header(self, draw, state):
        """Render standard header (time + network)

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
        """
        y = 5
        draw.text((5, y), state['time'], font=self.font_medium, fill=0)

        # Right-align network status and IP
        network_ip_text = f"Network: {state['network_status']} | {state['ip_address']}"
        try:
            bbox = draw.textbbox((0, 0), network_ip_text, font=self.font_small)
            text_width = bbox[2] - bbox[0]
            ip_x = self.width - text_width - 5
        except:
            ip_x = 100
        draw.text((ip_x, y), network_ip_text, font=self.font_small, fill=0)

        # Divider line
        draw.line([(0, self.header_height), (self.width, self.header_height)], fill=0)

    def _render_footer(self, draw, footer_config):
        """Render footer buttons based on configuration

        Args:
            draw: PIL ImageDraw object
            footer_config: FooterConfig with button actions
        """
        footer_y = self.height - self.footer_height
        draw.line([(0, footer_y), (self.width, footer_y)], fill=0)
        footer_y += 4

        quarter_width = self.width // 4

        # Render each button if configured
        buttons = [
            (footer_config.button1, 0),
            (footer_config.button2, 1),
            (footer_config.button3, 2),
            (footer_config.button4, 3),
        ]

        for action, index in buttons:
            if action and action.label:
                x_pos = index * quarter_width
                # Only show label if enabled
                if action.enabled:
                    label = f"{index+1}: {action.label}"
                    draw.text((x_pos + 5, footer_y), label, font=self.font_small, fill=0)

    def render(self, state, screen_mode=ScreenMode.HOME, selected_menu_index=0):
        """Render state to display

        Args:
            state: Display state dictionary
            screen_mode: Which screen to render (HOME or SETTINGS)
            selected_menu_index: Currently selected menu item index (for settings screen)
        """
        logger.info(f"render() called with screen_mode={screen_mode}")

        if screen_mode == ScreenMode.SETTINGS:
            logger.info("Routing to render_settings()")
            return self.render_settings(state, selected_menu_index)
        else:
            logger.info("Routing to render_home()")
            return self.render_home(state)

    def render_home(self, state):
        """Render home screen with status information"""
        # Create image (1-bit color, white background)
        image = Image.new('1', (self.width, self.height), 255)
        draw = ImageDraw.Draw(image)

        # --- Header (time on left, network + IP on right) ---
        y = 5
        draw.text((5, y), state['time'], font=self.font_medium, fill=0)

        # Right-align network status and IP: "Network: Ethernet | 192.168.0.25"
        network_ip_text = f"Network: {state['network_status']} | {state['ip_address']}"
        try:
            # Get text width for right alignment
            bbox = draw.textbbox((0, 0), network_ip_text, font=self.font_small)
            text_width = bbox[2] - bbox[0]
            ip_x = self.width - text_width - 5
        except:
            ip_x = 100
        draw.text((ip_x, y), network_ip_text, font=self.font_small, fill=0)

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

        # --- SSD space above footer ---
        y = self.height - 50
        ssd_text = f"SSD: {state['ssd_space_gb']:.1f} GB free"
        draw.text((5, y), ssd_text, font=self.font_medium, fill=0)

        # --- Errors (if any) ---
        if state['errors']:
            error_y = y + 14
            error_text = "! ERROR - Check logs"
            draw.text((5, error_y), error_text, font=self.font_small, fill=0)

        # --- Footer: Button actions (each button gets 1/4 of width) ---
        footer_y = self.height - 28
        draw.line([(0, footer_y), (self.width, footer_y)], fill=0)
        footer_y += 4

        # Each button occupies exactly 1/4 of the screen width (66 pixels each)
        quarter_width = self.width // 4
        button_actions = [
            ("", 0 * quarter_width),              # Button 1: hidden (no action)
            ("", 1 * quarter_width),              # Button 2: hidden (no action)
            ("", 2 * quarter_width),              # Button 3: hidden (no action)
            ("4: Settings", 3 * quarter_width)    # Button 4: Settings
        ]

        for text, x_pos in button_actions:
            if text:  # Only draw if there's text
                draw.text((x_pos + 5, footer_y), text, font=self.font_small, fill=0)

        # Display the image
        self.display_image(image)

    def render_settings(self, state, selected_menu_index=0):
        """Render settings screen with menu navigation

        Args:
            state: Display state dictionary
            selected_menu_index: Currently selected menu item index
        """
        logger.info("=== render_settings() START ===")
        logger.info(f"Creating settings image: {self.width}x{self.height}")
        logger.info(f"Selected menu index: {selected_menu_index}")

        # Create image (1-bit color, white background)
        image = Image.new('1', (self.width, self.height), 255)
        draw = ImageDraw.Draw(image)
        logger.info("Image created, drawing settings content...")

        # --- Header (same as home screen - time on left, network + IP on right) ---
        y = 5
        logger.info(f"Drawing time: {state['time']}")
        draw.text((5, y), state['time'], font=self.font_medium, fill=0)

        # Right-align network status and IP
        network_ip_text = f"Network: {state['network_status']} | {state['ip_address']}"
        try:
            bbox = draw.textbbox((0, 0), network_ip_text, font=self.font_small)
            text_width = bbox[2] - bbox[0]
            ip_x = self.width - text_width - 5
        except:
            ip_x = 100
        draw.text((ip_x, y), network_ip_text, font=self.font_small, fill=0)

        # Divider line
        y = 22
        draw.line([(0, y), (self.width, y)], fill=0)

        # --- Main content: "Settings" heading ---
        y = 32
        logger.info("Drawing SETTINGS heading")
        draw.text((5, y), "SETTINGS", font=self.font_bold, fill=0)

        # --- Settings items with selection indicators ---
        y += 20
        logger.info("Drawing settings items...")
        settings_items = [
            "Sync: Enabled",
            "Network: Auto-connect"
        ]

        for index, item in enumerate(settings_items):
            # Add selection indicator: (●) for selected, ( ) for unselected
            indicator = "(●)" if index == selected_menu_index else "( )"
            menu_text = f"{indicator} {item}"
            draw.text((10, y), menu_text, font=self.font_small, fill=0)
            y += 13

        # --- Uptime in bottom right of main content area ---
        uptime_text = f"Uptime: {self._format_uptime()}"
        uptime_y = self.height - 35  # Just above the footer
        try:
            # Right-align the uptime text
            bbox = draw.textbbox((0, 0), uptime_text, font=self.font_small)
            text_width = bbox[2] - bbox[0]
            uptime_x = self.width - text_width - 5
        except:
            uptime_x = self.width - 80
        draw.text((uptime_x, uptime_y), uptime_text, font=self.font_small, fill=0)

        # --- Footer: Button actions (each button gets 1/4 of width) ---
        footer_y = self.height - 28
        draw.line([(0, footer_y), (self.width, footer_y)], fill=0)
        footer_y += 4

        # Each button occupies exactly 1/4 of the screen width (66 pixels each)
        quarter_width = self.width // 4
        button_actions = [
            ("1: ↑", 0 * quarter_width),          # Button 1: Up
            ("2: ↓", 1 * quarter_width),          # Button 2: Down
            ("3: Select", 2 * quarter_width),     # Button 3: Select
            ("4: Back", 3 * quarter_width)        # Button 4: Back
        ]

        logger.info(f"Drawing footer with all button actions")
        for text, x_pos in button_actions:
            if text:  # Only draw if there's text
                draw.text((x_pos + 5, footer_y), text, font=self.font_small, fill=0)

        # Display the image
        logger.info("Calling display_image() for settings screen")
        self.display_image(image)
        logger.info("=== render_settings() END ===")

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
        except:
            return "--"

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
