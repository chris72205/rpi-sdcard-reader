#!/usr/bin/env python3
"""
E-Paper Display Service for SD Card Manager

Receives status updates via Unix domain socket and renders
them to the Waveshare 2.7" e-Paper HAT.

Can run standalone and will display default system info.
"""

import socket
import os
import json
import signal
import sys
import logging
import time
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from display_renderer import DisplayRenderer, ScreenMode
from button_handler import ButtonHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/var/log/sdcard-manager/epaper-display.log')
    ]
)
logger = logging.getLogger(__name__)


class EPaperServer:
    """Unix socket server for e-Paper display updates"""

    def __init__(self, socket_path='/var/lib/sdcard-manager/epaper-display.sock'):
        self.socket_path = socket_path
        self.renderer = DisplayRenderer()
        self.button_handler = ButtonHandler()
        self.running = True

        # Screen state management
        self.screen_lock = threading.Lock()
        self.current_screen = ScreenMode.HOME
        self.pending_update = None
        self.selected_menu_index = 0  # Currently selected menu item in settings

        # Current display state
        self.state = {
            'time': '',
            'operation': 'Idle',
            'operation_detail': '',
            'progress': None,
            'ssd_space_gb': 0.0,
            'ip_address': 'No network',
            'network_status': 'Disconnected',
            'errors': []
        }

        # Last update time for periodic refresh
        self.last_update = 0
        self.update_interval = 300  # 5 minutes when idle

    def get_ip_address(self):
        """Get current IP address"""
        try:
            # Try to get WiFi IP first
            result = subprocess.run(
                ['hostname', '-I'],
                capture_output=True,
                text=True,
                timeout=2
            )
            ips = result.stdout.strip().split()
            if ips:
                return ips[0]  # Return first IP
        except Exception as e:
            logger.debug(f"Could not get IP address: {e}")

        return "No network"

    def get_ssd_space(self):
        """Get available space on SSD in GB"""
        try:
            result = subprocess.run(
                ['df', '-BG', '/mnt/ssd'],
                capture_output=True,
                text=True,
                timeout=2
            )
            lines = result.stdout.strip().split('\n')
            if len(lines) >= 2:
                fields = lines[1].split()
                if len(fields) >= 4:
                    # Available space is 4th field
                    avail = fields[3].rstrip('G')
                    return float(avail)
        except Exception as e:
            logger.debug(f"Could not get SSD space: {e}")

        return 0.0

    def get_network_status(self):
        """Get network status"""
        try:
            # Check WiFi connection
            result = subprocess.run(
                ['nmcli', '-t', '-f', 'active,ssid', 'dev', 'wifi'],
                capture_output=True,
                text=True,
                timeout=2
            )

            lines = result.stdout.strip().split('\n')
            for line in lines:
                if line.startswith('yes:'):
                    ssid = line.split(':', 1)[1]
                    return f"WiFi: {ssid}"

            # Check ethernet
            result = subprocess.run(
                ['nmcli', '-t', '-f', 'STATE', 'general'],
                capture_output=True,
                text=True,
                timeout=2
            )

            if 'connected' in result.stdout.lower():
                return "Ethernet"

        except Exception as e:
            logger.debug(f"Could not get network status: {e}")

        return "Disconnected"

    def update_system_info(self):
        """Update system info (time, IP, SSD space, etc.)"""
        self.state['time'] = datetime.now().strftime('%H:%M:%S')
        self.state['ip_address'] = self.get_ip_address()
        self.state['ssd_space_gb'] = self.get_ssd_space()
        self.state['network_status'] = self.get_network_status()

    def handle_button_press(self, button_name):
        """Handle button press from button handler

        Args:
            button_name: Name of the button that was pressed
        """
        with self.screen_lock:
            current_screen = self.current_screen

        # Button 4: Toggle between home and settings
        if button_name == 'button4':
            with self.screen_lock:
                # Toggle screen mode
                if self.current_screen == ScreenMode.HOME:
                    self.current_screen = ScreenMode.SETTINGS
                    self.selected_menu_index = 0  # Reset menu selection
                    logger.info("Switched to SETTINGS screen")
                else:
                    self.current_screen = ScreenMode.HOME
                    logger.info("Switched to HOME screen")

                    # Returning to home - apply pending update if any
                    if self.pending_update:
                        logger.info("Applying buffered update")
                        # Update state with buffered data
                        for key, value in self.pending_update.items():
                            self.state[key] = value
                        self.pending_update = None

            # Render appropriate screen
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen, self.selected_menu_index)
            logger.info(f"Display updated to {self.current_screen.name} screen")

        # Button 1: Move up (only in settings)
        elif button_name == 'button1' and current_screen == ScreenMode.SETTINGS:
            with self.screen_lock:
                # Move selection up
                self.selected_menu_index = max(self.selected_menu_index - 1, 0)
                logger.info(f"Menu up: selected index {self.selected_menu_index}")

            # Re-render settings screen
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen, self.selected_menu_index)

        # Button 2: Move down (only in settings)
        elif button_name == 'button2' and current_screen == ScreenMode.SETTINGS:
            with self.screen_lock:
                # Move selection down (max 2 items: index 0-1)
                self.selected_menu_index = min(self.selected_menu_index + 1, 1)
                logger.info(f"Menu down: selected index {self.selected_menu_index}")

            # Re-render settings screen
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen, self.selected_menu_index)

        # Button 3: Select current item (only in settings)
        elif button_name == 'button3' and current_screen == ScreenMode.SETTINGS:
            with self.screen_lock:
                selected_index = self.selected_menu_index

            logger.info(f"Menu item selected: index {selected_index}")
            # TODO: Implement actual setting changes here
            # For now, just log the selection

    def should_update_display(self):
        """Check if display should be updated"""
        # Don't update if on settings screen
        with self.screen_lock:
            if self.current_screen == ScreenMode.SETTINGS:
                return False

        now = time.time()

        # Always update if actively transferring
        if self.state['progress'] is not None:
            # Update every 45 seconds during transfer
            if now - self.last_update >= 45:
                return True
        else:
            # Update every 5 minutes when idle
            if now - self.last_update >= self.update_interval:
                return True

        return False

    def run(self):
        """Main server loop"""
        # Remove existing socket if present
        if os.path.exists(self.socket_path):
            os.remove(self.socket_path)
            logger.info(f"Removed existing socket: {self.socket_path}")

        # Ensure directory exists
        socket_dir = os.path.dirname(self.socket_path)
        os.makedirs(socket_dir, exist_ok=True)

        # Create Unix domain socket
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)

        try:
            server.bind(self.socket_path)

            # Set permissions so Go app can connect
            os.chmod(self.socket_path, 0o666)

            server.listen(5)
            server.settimeout(1.0)  # Allow checking self.running

            logger.info(f"E-Paper display server listening on {self.socket_path}")

            # Enable button handler with callback
            self.button_handler.enable(button_callback=self.handle_button_press)

            # Initial display render
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen)
            self.last_update = time.time()

            # Main server loop
            while self.running:
                try:
                    # Check for incoming connections
                    try:
                        conn, _ = server.accept()
                        self.handle_connection(conn)
                    except socket.timeout:
                        pass

                    # Periodic display update
                    if self.should_update_display():
                        self.update_system_info()
                        self.renderer.render(self.state, self.current_screen)
                        self.last_update = time.time()
                        logger.debug("Periodic display update")

                    # Small sleep to prevent CPU spinning
                    time.sleep(0.1)

                except KeyboardInterrupt:
                    logger.info("Received keyboard interrupt")
                    break
                except Exception as e:
                    logger.error(f"Error in main loop: {e}", exc_info=True)

        finally:
            # Cleanup
            self.button_handler.disable()
            server.close()
            if os.path.exists(self.socket_path):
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

            # Check if we're on settings screen
            with self.screen_lock:
                on_settings = self.current_screen == ScreenMode.SETTINGS

            if on_settings:
                # Buffer the update instead of rendering
                self.pending_update = data.copy()
                logger.info(f"Update buffered (on settings screen): {data.get('operation', 'N/A')}")
                return

            # Update state and render (only if on home screen)
            # Update fields if provided
            if 'time' in data:
                self.state['time'] = data['time']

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

            # Update system info and render
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen)
            self.last_update = time.time()

            logger.info(f"Rendered: {self.state['operation']}")

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON: {e}")
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)

    def shutdown(self):
        """Graceful shutdown"""
        logger.info("Shutting down...")
        self.running = False


def main():
    """Main entry point"""
    # Ensure log directory exists
    os.makedirs('/var/log/sdcard-manager', exist_ok=True)

    logger.info("Starting E-Paper Display Service")
    logger.info(f"Python version: {sys.version}")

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

    logger.info("E-Paper Display Service stopped")


if __name__ == '__main__':
    main()
