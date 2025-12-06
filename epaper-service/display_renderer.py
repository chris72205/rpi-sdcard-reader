"""
E-Paper Display Renderer

Renders status information to Waveshare 2.7" e-Paper HAT.
Display resolution: 264x176 pixels (landscape)
"""

import logging
import sys
import time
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

        # Fast refresh tracking
        self.partial_refresh_count = 0  # For logging only
        self.last_full_refresh_time = None  # Track time for 180s forced full refresh
        self.partial_refresh_available = False
        self.current_mode = 'full'
        self.last_rendered_state = {}

        # Persistent image buffer for partial refresh
        self.persistent_image = None
        self.persistent_draw = None

        # Time region for partial refresh (top-left corner)
        # Coordinates: (x, y) where time is at (5, 5) with 12pt font
        # Region needs padding for clean refresh
        self.TIME_REGION = {
            'x_start': 0,
            'y_start': 0,
            'x_end': 80,
            'y_end': 22
        }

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

                # Enable fast refresh mode (full screen but faster than normal)
                try:
                    self.epd.init_Fast()
                    self.partial_refresh_available = True
                    self.current_mode = 'fast'
                    logger.info("Fast refresh mode available")
                    # Switch back to full mode for initial display
                    self.epd.init()
                    self.current_mode = 'full'
                except Exception as e:
                    logger.warning(f"Fast refresh not available: {e}")
                    self.partial_refresh_available = False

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
        """Send image to e-Paper display (full refresh)"""
        if self.epd:
            try:
                # Switch to full refresh mode if needed
                if self.current_mode != 'full':
                    self.epd.init()
                    self.current_mode = 'full'

                # Display to actual e-Paper
                self.epd.display(self.epd.getbuffer(image))
                self.refresh_count += 1

                # Save copy for partial refresh
                self.persistent_image = image.copy()
                self.persistent_draw = ImageDraw.Draw(self.persistent_image)

                # Reset partial refresh counter after full refresh
                self.partial_refresh_count = 0
                self.last_full_refresh_time = time.time()

                logger.debug(f"Full refresh (count: {self.refresh_count})")
            except Exception as e:
                logger.error(f"Failed to update display: {e}")
                # Fall back to mock mode
                self._save_mock_image(image)
        else:
            # Mock mode - save to file
            self._save_mock_image(image)

    def display_image_partial(self, state):
        """Update display using fast refresh (compromise: whole screen but faster)

        Note: True partial refresh (display_Partial) causes severe garbling on this display.
        Instead, we use fast refresh which updates the whole screen but is faster than full refresh.
        Called every 20 seconds for time updates - a compromise between responsiveness and disruption.
        """
        if not self.epd or not self.partial_refresh_available:
            return False

        try:
            # Switch to fast mode if needed
            if self.current_mode != 'fast':
                self.epd.init_Fast()
                self.current_mode = 'fast'

            # Create a fresh image with current state
            image = Image.new('1', (self.width, self.height), 255)
            draw = ImageDraw.Draw(image)

            # Render header (shared across all screens)
            self._render_header(draw, state)

            # Render content based on screen mode
            screen_mode = state.get('_screen_mode', ScreenMode.HOME)

            if screen_mode == ScreenMode.SETTINGS:
                # Render settings content
                y = 32
                draw.text((5, y), "SETTINGS", font=self.font_bold, fill=0)

                y += 20
                settings_items = [
                    "Sync: Enabled",
                    "Network: Auto-connect"
                ]
                selected_index = state.get('_selected_menu_index', 0)

                for index, item in enumerate(settings_items):
                    indicator = "(●)" if index == selected_index else "( )"
                    menu_text = f"{indicator} {item}"
                    draw.text((10, y), menu_text, font=self.font_small, fill=0)
                    y += 13

                # Uptime
                uptime_text = f"Uptime: {self._format_uptime()}"
                uptime_y = self.height - 44
                try:
                    bbox = draw.textbbox((0, 0), uptime_text, font=self.font_small)
                    text_width = bbox[2] - bbox[0]
                    uptime_x = self.width - text_width - 5
                except:
                    uptime_x = self.width - 80
                draw.text((uptime_x, uptime_y), uptime_text, font=self.font_small, fill=0)

                # Footer
                footer_y = self.height - 28
                draw.line([(0, footer_y), (self.width, footer_y)], fill=0)
                footer_y += 4
                quarter_width = self.width // 4
                button_actions = [
                    ("1: ↑", 0 * quarter_width),
                    ("2: ↓", 1 * quarter_width),
                    ("3: Select", 2 * quarter_width),
                    ("4: Back", 3 * quarter_width)
                ]
                for text, x_pos in button_actions:
                    if text:
                        draw.text((x_pos + 5, footer_y), text, font=self.font_small, fill=0)
            else:
                # Render home screen content (simplified for fast refresh)
                y = 28
                draw.text((5, y), f"Status: {state.get('operation', 'Unknown')}", font=self.font_large, fill=0)

                # Storage space (SSD + System)
                y = self.height - 50
                ssd_gb = int(round(state.get('ssd_space_gb', 0)))
                system_gb = int(round(state.get('system_space_gb', 0)))
                logger.info(f"Fast refresh - SSD: {state.get('ssd_space_gb')}, System: {state.get('system_space_gb')} (rounded: {system_gb}GB)")
                space_text = f"Free Space – SSD: {ssd_gb}GB | System: {system_gb}GB"
                draw.text((5, y), space_text, font=self.font_medium, fill=0)

            # Use fast refresh (faster than full, but still whole screen)
            self.epd.display_Fast(self.epd.getbuffer(image))

            self.partial_refresh_count += 1
            self.refresh_count += 1

            # Calculate time until next forced full refresh
            time_since_full = time.time() - self.last_full_refresh_time if self.last_full_refresh_time else 0
            time_until_full = 180 - time_since_full

            logger.debug(
                f"Fast refresh #{self.partial_refresh_count} "
                f"(will force full in {time_until_full:.0f}s)"
            )

            return True

        except Exception as e:
            logger.warning(f"Fast refresh failed: {e}, falling back to full")
            self.partial_refresh_available = False
            return False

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

    def has_state_changed(self, new_state, ignore_time=False):
        """Check if state has changed (optionally ignoring time field)"""
        if not self.last_rendered_state:
            return True

        for key in new_state:
            if ignore_time and key == 'time':
                continue
            if key not in self.last_rendered_state:
                return True
            if new_state[key] != self.last_rendered_state[key]:
                return True

        return False

    def update_last_state(self, state):
        """Update cached state with deep copy"""
        import copy
        self.last_rendered_state = copy.deepcopy(state)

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
