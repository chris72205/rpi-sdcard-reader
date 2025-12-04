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
import queue
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from display_renderer import DisplayRenderer, ScreenMode
from button_handler import ButtonHandler
from screens import ScreenNavigator, HomeScreen, SettingsScreen
from protocol import MessageType, ButtonEvent, Command, Response, ErrorMessage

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

        # Screen state management (legacy - will be replaced by navigator)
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
            'ip_address': '...',
            'network_status': 'Awaiting network info',
            'errors': []
        }

        # Last update time for periodic refresh
        self.last_update = 0
        self.update_interval = 180  # 3 minutes when idle (was 300)

        # Time-only update tracking
        self.last_time_update = 0
        self.time_update_interval = 20  # Update time every 20 seconds (compromise: fast refresh)

        # Screen navigation system (new architecture)
        self.navigator = ScreenNavigator(self.renderer, self)

        # Register available screens
        self.navigator.register_screen('home', HomeScreen)
        self.navigator.register_screen('settings', SettingsScreen)

        # Outgoing message queue (Python → Go)
        self.outgoing_queue = queue.Queue()

        # Track if we've received initial data from Go service
        self.has_network_data = False

        logger.info("ScreenNavigator initialized and screens registered")

    def update_system_info(self):
        """Update system info (time only - network status comes from Go service)"""
        self.state['time'] = datetime.now().strftime('%H:%M:%S')
        # Note: ip_address, ssd_space_gb, and network_status are updated
        # by the Go service via status_update messages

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

    def send_button_event(self, button_name: str, screen_name: str, action: str = "button_press"):
        """Send button event to Go service

        Args:
            button_name: Name of button pressed (e.g., 'button1')
            screen_name: Name of current screen class
            action: Action taken (e.g., 'button_press', 'navigate', 'toggle_setting')
        """
        event = ButtonEvent(
            type=MessageType.BUTTON_EVENT.value,
            timestamp=datetime.now().isoformat(),
            button=button_name,
            screen=screen_name,
            action=action
        )
        self.outgoing_queue.put(event)
        logger.debug(f"Queued button event: {button_name} on {screen_name} ({action})")

    def send_command(self, command: str, params: dict = None) -> Optional[str]:
        """Send command to Go service

        Args:
            command: Command to execute (e.g., 'toggle_sync', 'set_interval')
            params: Optional command parameters

        Returns:
            Message ID for tracking response (if needed)
        """
        msg_id = str(uuid.uuid4())
        cmd = Command(
            type=MessageType.COMMAND.value,
            timestamp=datetime.now().isoformat(),
            message_id=msg_id,
            command=command,
            params=params or {}
        )
        self.outgoing_queue.put(cmd)
        logger.info(f"Queued command: {command} (id: {msg_id})")
        return msg_id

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

    def should_update_time_only(self):
        """Check if we should do a time-only fast refresh (works on all screens)"""
        now = time.time()

        # Only do time updates when idle (no active transfer)
        if self.state['progress'] is not None:
            return False

        # Check if time interval has passed
        if now - self.last_time_update >= self.time_update_interval:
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

                    # Check if we should do a time-only fast refresh
                    if self.should_update_time_only():
                        # Update time only (no network info update)
                        self.state['time'] = datetime.now().strftime('%H:%M:%S')
                        self.renderer.render(self.state, self.current_screen)
                        self.last_time_update = time.time()
                        logger.debug("Time-only fast refresh (every 20s)")

                    # Periodic full display update (content changes)
                    elif self.should_update_display():
                        self.update_system_info()
                        self.renderer.render(self.state, self.current_screen)
                        self.last_update = time.time()
                        self.last_time_update = time.time()
                        logger.debug("Full content update")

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
        """Handle incoming connection and send any queued messages"""
        try:
            # Read data (max 4KB)
            data = conn.recv(4096)
            if not data:
                return

            # Parse and handle message
            message = data.decode('utf-8')
            self.handle_message(message)

            # If we don't have network data yet, request a full update
            if not self.has_network_data:
                from protocol import Command
                import uuid
                request_cmd = Command(
                    type='command',
                    timestamp=datetime.now().isoformat(),
                    message_id=str(uuid.uuid4()),
                    command='request_full_update',
                    params={}
                )
                # Add to front of queue (high priority)
                try:
                    conn.sendall(request_cmd.to_json().encode('utf-8') + b'\n')
                    logger.info("Requested full update from Go service (no network data yet)")
                except Exception as e:
                    logger.error(f"Failed to request full update: {e}")

            # Send any queued outgoing messages on this connection
            while not self.outgoing_queue.empty():
                try:
                    msg = self.outgoing_queue.get_nowait()
                    msg_json = msg.to_json()
                    conn.sendall(msg_json.encode('utf-8') + b'\n')
                    logger.debug(f"Sent queued message: {msg.type}")
                except queue.Empty:
                    break
                except Exception as e:
                    logger.error(f"Failed to send queued message: {e}")
                    # Re-queue the message for next connection
                    self.outgoing_queue.put(msg)
                    break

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
                self.has_network_data = True  # Mark that we've received network data

            if 'errors' in data:
                self.state['errors'] = data['errors']

            # Update system info and render
            self.update_system_info()
            self.renderer.render(self.state, self.current_screen)
            self.last_update = time.time()
            self.last_time_update = time.time()  # Reset time update timer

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
