# Python E-Paper Display Service

## Overview

The Python service (`epaper-display`) is responsible solely for controlling the Waveshare 2.7" e-Paper HAT V2. It runs as a separate systemd service (as root for GPIO access) and receives status updates from the Go application via Unix domain socket.

## Service Architecture

```
┌─────────────────────────────┐
│ epaper_server.py            │
│                             │
│ ┌─────────────────────────┐ │
│ │ Unix Socket Server      │ │
│ │ - Listen on socket      │ │
│ │ - Parse JSON messages   │ │
│ │ - Update internal state │ │
│ └───────┬─────────────────┘ │
│         │                   │
│         ▼                   │
│ ┌─────────────────────────┐ │
│ │ Display Renderer        │ │
│ │ - Format layout         │ │
│ │ - Draw to e-Paper       │ │
│ │ - Manage refresh cycles │ │
│ └─────────────────────────┘ │
│                             │
│ ┌─────────────────────────┐ │
│ │ Button Handler (stub)   │ │
│ │ - GPIO monitoring       │ │
│ │ - Debouncing            │ │
│ └─────────────────────────┘ │
└─────────────────────────────┘
```

## File Structure

```
epaper-service/
├── requirements.txt          # Python dependencies
├── epaper_server.py         # Main service (socket server)
├── display_renderer.py      # E-Paper rendering logic
├── button_handler.py        # Button event handling
└── protocol.py              # Message protocol definitions
```

## Implementation

### epaper_server.py

```python
#!/usr/bin/env python3
"""
E-Paper Display Service for SD Card Manager

Receives status updates via Unix domain socket and renders
them to the Waveshare 2.7" e-Paper HAT.
"""

import socket
import os
import json
import signal
import sys
import logging
from datetime import datetime

from display_renderer import DisplayRenderer
from button_handler import ButtonHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class EPaperServer:
    """Unix socket server for e-Paper display updates"""

    def __init__(self, socket_path='/var/lib/sdcard-manager/epaper-display.sock'):
        self.socket_path = socket_path
        self.renderer = DisplayRenderer()
        self.button_handler = ButtonHandler()
        self.running = True

        # Current display state
        self.state = {
            'time': datetime.now().strftime('%H:%M:%S'),
            'operation': 'Starting...',
            'operation_detail': '',
            'progress': None,
            'ssd_space_gb': 0.0,
            'ip_address': 'No network',
            'network_status': 'Disconnected',
            'errors': []
        }

    def run(self):
        """Main server loop"""
        # Remove existing socket if present
        if os.path.exists(self.socket_path):
            os.remove(self.socket_path)
            logger.info(f"Removed existing socket: {self.socket_path}")

        # Create Unix domain socket
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(self.socket_path)

        # Set permissions so Go app can connect
        os.chmod(self.socket_path, 0o666)

        server.listen(5)
        server.settimeout(1.0)  # Allow checking self.running

        logger.info(f"E-Paper display server listening on {self.socket_path}")

        # Initial display render
        self.renderer.render(self.state)

        # Main server loop
        while self.running:
            try:
                conn, _ = server.accept()
                self.handle_connection(conn)
            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"Error accepting connection: {e}")

        # Cleanup
        server.close()
        os.remove(self.socket_path)
        logger.info("Server shut down cleanly")

    def handle_connection(self, conn):
        """Handle incoming connection"""
        try:
            # Read data (max 4KB)
            data = conn.recv(4096)
            if not data:
                return

            # Parse and handle message
            message = data.decode('utf-8')
            self.handle_message(message)

        except Exception as e:
            logger.error(f"Error handling connection: {e}")
        finally:
            conn.close()

    def handle_message(self, message):
        """Parse and process incoming message"""
        try:
            msg = json.loads(message)

            if msg.get('type') != 'status_update':
                logger.warning(f"Unknown message type: {msg.get('type')}")
                return

            # Update state from message data
            data = msg.get('data', {})

            if 'time' in data:
                self.state['time'] = data['time']
            else:
                self.state['time'] = datetime.now().strftime('%H:%M:%S')

            if 'operation' in data:
                self.state['operation'] = data['operation']

            if 'operation_detail' in data:
                self.state['operation_detail'] = data['operation_detail']

            if 'progress' in data:
                self.state['progress'] = data['progress']

            if 'ssd_space_gb' in data:
                self.state['ssd_space_gb'] = data['ssd_space_gb']

            if 'ip_address' in data:
                self.state['ip_address'] = data['ip_address']

            if 'network_status' in data:
                self.state['network_status'] = data['network_status']

            if 'errors' in data:
                self.state['errors'] = data['errors']

            # Render updated display
            logger.info(f"Rendering: {self.state['operation']}")
            self.renderer.render(self.state)

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON: {e}")
        except Exception as e:
            logger.error(f"Error processing message: {e}")

    def shutdown(self):
        """Graceful shutdown"""
        logger.info("Shutting down...")
        self.running = False


def main():
    """Main entry point"""
    server = EPaperServer()

    # Setup signal handlers
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        server.shutdown()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run server
    try:
        server.run()
    except Exception as e:
        logger.error(f"Server error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
```

### display_renderer.py

```python
"""
E-Paper Display Renderer

Renders status information to Waveshare 2.7" e-Paper HAT V2.
Display resolution: 264x176 pixels (landscape)
"""

import logging
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# Try to import Waveshare library (V2 module for 2.7" V2 display)
try:
    from waveshare_epd import epd2in7_V2
    WAVESHARE_AVAILABLE = True
except ImportError:
    logger.warning("Waveshare library not available, using mock mode")
    WAVESHARE_AVAILABLE = False


class DisplayRenderer:
    """Renders status to e-Paper display"""

    def __init__(self):
        self.width = 264
        self.height = 176
        self.last_full_refresh = None
        self.refresh_count = 0

        if WAVESHARE_AVAILABLE:
            try:
                self.epd = epd2in7_V2.EPD()
                self.epd.init()
                self.epd.Clear()
                logger.info("E-Paper display initialized")
            except Exception as e:
                logger.error(f"Failed to initialize e-Paper: {e}")
                self.epd = None
        else:
            self.epd = None

        # Load fonts (fallback to default if not found)
        try:
            self.font_small = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 10)
            self.font_medium = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 12)
            self.font_large = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 14)
        except:
            logger.warning("Using default font")
            self.font_small = ImageFont.load_default()
            self.font_medium = ImageFont.load_default()
            self.font_large = ImageFont.load_default()

    def render(self, state):
        """Render state to display"""
        # Create image (1-bit color, white background)
        image = Image.new('1', (self.width, self.height), 255)
        draw = ImageDraw.Draw(image)

        # Header (time and IP)
        y = 5
        draw.text((5, y), state['time'], font=self.font_medium, fill=0)
        draw.text((180, y), state['ip_address'], font=self.font_small, fill=0)

        # Divider line
        y = 22
        draw.line([(0, y), (self.width, y)], fill=0)

        # Operation status
        y = 28
        draw.text((5, y), f"Status: {state['operation']}", font=self.font_large, fill=0)

        # Operation detail (if present)
        if state['operation_detail']:
            y += 18
            draw.text((5, y), state['operation_detail'], font=self.font_small, fill=0)

        # Progress bar (if transferring)
        if state['progress']:
            y += 22
            prog = state['progress']

            # Progress text
            draw.text((5, y),
                     f"{prog['current']}/{prog['total']} files",
                     font=self.font_medium, fill=0)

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
            draw.text((5, y), f"{int(progress_pct * 100)}%", font=self.font_small, fill=0)

            # Bytes transferred
            if 'bytes_copied' in prog and 'bytes_total' in prog:
                bytes_str = f"{self.format_bytes(prog['bytes_copied'])} / {self.format_bytes(prog['bytes_total'])}"
                draw.text((60, y), bytes_str, font=self.font_small, fill=0)

        # SSD space
        y = self.height - 40
        draw.text((5, y),
                 f"SSD: {state['ssd_space_gb']:.1f} GB free",
                 font=self.font_medium, fill=0)

        # Network status
        y += 16
        draw.text((5, y),
                 f"Network: {state['network_status']}",
                 font=self.font_small, fill=0)

        # Errors (if any)
        if state['errors']:
            y = self.height - 20
            draw.text((5, y), "! ERROR - Check logs", font=self.font_small, fill=0)

        # Display the image
        self.display_image(image)

    def display_image(self, image):
        """Send image to e-Paper display"""
        if not self.epd:
            logger.debug("No e-Paper available (mock mode)")
            return

        try:
            # Rotate for landscape orientation
            image = image.rotate(0)  # Adjust if needed

            # Display
            self.epd.display(self.epd.getbuffer(image))
            self.refresh_count += 1

            logger.debug(f"Display updated (refresh #{self.refresh_count})")

        except Exception as e:
            logger.error(f"Failed to update display: {e}")

    def format_bytes(self, bytes_count):
        """Format bytes to human-readable string"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_count < 1024.0:
                return f"{bytes_count:.1f} {unit}"
            bytes_count /= 1024.0
        return f"{bytes_count:.1f} TB"

    def __del__(self):
        """Cleanup on exit"""
        if self.epd:
            try:
                self.epd.sleep()
                logger.info("E-Paper display put to sleep")
            except:
                pass
```

### button_handler.py

```python
"""
Button Handler (Stub for future implementation)

The Waveshare 2.7" e-Paper HAT has 4 buttons.
Future implementation will handle button events.
"""

import logging

logger = logging.getLogger(__name__)

# Try to import GPIO library
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
except ImportError:
    logger.warning("RPi.GPIO not available")
    GPIO_AVAILABLE = False


class ButtonHandler:
    """Handles button inputs from e-Paper HAT"""

    def __init__(self):
        self.enabled = False

        if GPIO_AVAILABLE:
            # Button GPIO pins (adjust for your HAT)
            self.button_pins = {
                'button1': 5,
                'button2': 6,
                'button3': 13,
                'button4': 19
            }

            # Setup will be implemented when button features are added
            logger.info("Button handler initialized (disabled)")
        else:
            logger.info("Button handler not available (no GPIO)")

    def enable(self):
        """Enable button monitoring (future implementation)"""
        if not GPIO_AVAILABLE:
            return

        # Setup GPIO
        # GPIO.setmode(GPIO.BCM)
        # for pin in self.button_pins.values():
        #     GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

        self.enabled = True
        logger.info("Button monitoring enabled")

    def disable(self):
        """Disable button monitoring"""
        self.enabled = False
        if GPIO_AVAILABLE:
            # GPIO.cleanup()
            pass

        logger.info("Button monitoring disabled")
```

### protocol.py

```python
"""
Message Protocol Definitions

Defines the structure of messages sent from Go app to Python service.
"""

from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class ProgressInfo:
    """File transfer progress information"""
    current: int
    total: int
    bytes_copied: int
    bytes_total: int


@dataclass
class DisplayMessage:
    """Message sent to display service"""
    type: str  # "status_update"
    timestamp: str  # ISO 8601
    data: Dict[str, Any]  # Status data

    # Data fields:
    # - time: str
    # - operation: str
    # - operation_detail: str
    # - progress: Optional[ProgressInfo]
    # - ssd_space_gb: float
    # - ip_address: str
    # - network_status: str
    # - errors: list[str]
```

## Display Layout

### Screen Layout (264x176 pixels)

```
┌────────────────────────────────────────────────────┐
│ 15:45:30                        192.168.1.150      │ ← 22px
├────────────────────────────────────────────────────┤
│                                                    │
│ Status: Copying files                              │ ← 18px
│ SD: TrailCam-1 → SSD                               │ ← 14px
│                                                    │
│ 145/320 files                                      │ ← 16px
│ ████████████░░░░░░░░░░░  45%                       │ ← 22px
│ 2.0 GB / 4.5 GB                                    │ ← 12px
│                                                    │
│ SSD: 234.5 GB free                                 │ ← 16px
│                                                    │
│ Network: Home WiFi                                 │ ← 12px
└────────────────────────────────────────────────────┘
  Total: 176px height
```

## Dependencies

### Python Packages

From [requirements.txt](../../epaper-service/requirements.txt):

```
RPi.GPIO==0.7.1      # GPIO access for buttons
spidev==3.6          # SPI interface for e-Paper
Pillow==10.1.0       # Image rendering
```

### Waveshare Library

The Waveshare e-Paper library must be installed separately:

```bash
git clone https://github.com/waveshare/e-Paper
cd e-Paper/RaspberryPi_JetsonNano/python
sudo python3 setup.py install
```

## Testing

### Manual Testing

Test the service manually:

```bash
# Start service
python3 epaper_server.py

# In another terminal, send test message
echo '{"type":"status_update","data":{"operation":"Test","ip_address":"192.168.1.100"}}' | \
  nc -U /var/run/epaper-display.sock
```

### Mock Mode

The service runs in mock mode if Waveshare library is not available:

- No actual display updates
- Logs what would be displayed
- Useful for development on non-Raspberry Pi systems

## Error Handling

### Display Failures

If display initialization fails:
- Service continues running
- Accepts messages but doesn't render
- Logs errors for debugging

### Socket Errors

- Socket automatically recreated on restart
- Old socket file removed on startup
- Permissions set to allow Go app connection

## Performance Considerations

### E-Paper Refresh

The display uses a dual-mode refresh strategy:

**Fast Refresh (Time Updates)**:
- Updates time every 20 seconds when idle (compromise solution)
- Uses fast refresh mode (`init_Fast()` + `display_Fast()`)
- Refreshes entire screen with faster waveform
- ~1 second per update (brief disruption)
- Renders simplified screen (time, network, operation status only)

**Full Refresh (Content Updates & Burn-in Prevention)**:
- Updates every 45 seconds during file transfers
- Forced every 180 seconds (3 minutes) since last full refresh (Waveshare spec)
- Triggered by content changes (operations, progress, network changes)
- Triggered by user interactions (button presses, menu navigation)
- Uses standard refresh mode (`init()` + `display()`)
- ~2 seconds per update
- Clears ghosting artifacts completely
- Renders complete screen with all details

**Timing Logic**:
- Fast refreshes can continue indefinitely between user interactions
- 180-second timer ensures burn-in prevention regardless of interaction
- User-triggered full refreshes reset the 180-second timer

**Why Not Partial Refresh?**:
- True partial refresh (`display_Partial()`) causes severe display garbling on this hardware
- Tested extensively but produces corrupted/noisy output
- Fast refresh is the best compromise: updates more frequently than 3 min full refresh

**Fallback Behavior**:
- If fast refresh fails, automatically falls back to full refresh
- If fast mode initialization fails, uses full refresh only
- No user intervention required

### Memory Usage

- Minimal memory footprint (<50MB)
- Single image buffer in memory
- No caching or history

## Future Enhancements

### Button Interface

When buttons are implemented:

1. Button events captured via GPIO
2. Commands sent back to Go app via Unix socket
3. Go app processes commands and updates state
4. State update sent back to Python for display

### Possible Button Actions

- Button 1: Refresh display
- Button 2: Show detailed stats
- Button 3: Cancel current transfer
- Button 4: System menu
- Long press combinations for special functions
