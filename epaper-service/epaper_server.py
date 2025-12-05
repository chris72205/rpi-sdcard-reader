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
from screens import ScreenNavigator, HomeScreen, SettingsScreen, DisplayTimeScreen
from protocol import MessageType, ButtonEvent, Command, Response, ErrorMessage
from time_formatter import TimeFormatter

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
        self.navigator.register_screen('display_time', DisplayTimeScreen)

        # Start with home screen
        self.navigator.push_screen('home')

        # Render debouncing for button-triggered updates
        self.last_render_time = 0
        self.render_debounce_delay = 0.15  # 150ms debounce for menu navigation (shorter for better responsiveness)

        # Outgoing message queue (Python → Go)
        self.outgoing_queue = queue.Queue()

        # Track if we've received initial data from Go service
        self.has_network_data = False

        logger.info("ScreenNavigator initialized and screens registered")

    def update_system_info(self):
        """Update system info (time only - network status comes from Go service)"""
        # Get format from state (set by Go service)
        time_format = self.state.get('display_time_format', 'UTC_24HR')
        logger.debug(f"Formatting time with format: {time_format}")

        # Format time using TimeFormatter
        self.state['time'] = TimeFormatter.format_time(time_format)
        # Note: ip_address, ssd_space_gb, and network_status are updated
        # by the Go service via status_update messages

    def handle_button_press(self, button_name):
        """Handle button press from button handler

        Args:
            button_name: Name of the button that was pressed
        """
        # Route button press through navigator (new architecture)
        self.navigator.handle_button_press(button_name)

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
        logger.info(f"Queued command: {command} with params: {params} (id: {msg_id})")
        return msg_id

    def should_update_display(self):
        """Check if display should be updated"""
        # Don't update if not on home screen
        current_screen = self.navigator.get_current_screen()
        if not current_screen:
            return False

        # Only update if on home screen
        from screens import HomeScreen
        if not isinstance(current_screen, HomeScreen):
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
            self.navigator.render_current()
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
                        self.update_system_info()
                        self.navigator.render_current()
                        self.last_time_update = time.time()
                        logger.debug("Time-only fast refresh (every 20s)")

                    # Periodic full display update (content changes)
                    elif self.should_update_display():
                        self.update_system_info()
                        self.navigator.render_current()
                        self.last_update = time.time()
                        self.last_time_update = time.time()
                        self.last_render_time = time.time()
                        logger.debug("Full content update")

                    # Process pending renders with debounce (menu navigation)
                    if self.navigator.has_pending_render():
                        # Check time since pending render was marked (not last render)
                        time_since_pending = time.time() - self.navigator.pending_render_time
                        if time_since_pending >= self.render_debounce_delay:
                            self.update_system_info()
                            self.navigator.render_current()
                            self.last_render_time = time.time()
                            logger.debug(f"Debounced render after {time_since_pending:.3f}s delay")

                    # Check if display is stale (events occurred after last render)
                    elif self.navigator.epoch_tracker.is_stale() and not self.navigator.epoch_tracker.is_rendering():
                        # Add minimum render interval to prevent render storm
                        time_since_last_render = time.time() - self.last_render_time
                        if time_since_last_render >= 0.5:  # Minimum 500ms between renders
                            logger.info("Display stale, triggering sync render")
                            self.navigator.pending_render = False  # Clear pending flag
                            self.update_system_info()
                            self.navigator.render_current()
                            self.last_render_time = time.time()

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
            queue_size = self.outgoing_queue.qsize()
            if queue_size > 0:
                logger.info(f"Processing {queue_size} queued messages")

            while not self.outgoing_queue.empty():
                try:
                    msg = self.outgoing_queue.get_nowait()
                    msg_json = msg.to_json()
                    logger.info(f"Sending message: type={msg.type}, has_command={hasattr(msg, 'command')}")
                    conn.sendall(msg_json.encode('utf-8') + b'\n')
                    if hasattr(msg, 'command'):
                        logger.info(f"✓ Sent command via socket: {msg.command}")
                    else:
                        logger.info(f"✓ Sent message: {msg.type}")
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

            # Check if we're on home screen
            current_screen = self.navigator.get_current_screen()
            from screens import HomeScreen
            on_home = isinstance(current_screen, HomeScreen)

            if not on_home:
                # Buffer the update instead of rendering (we're on settings or sub-menu)
                self.pending_update = data.copy()
                logger.info(f"Update buffered (not on home screen): {data.get('operation', 'N/A')}")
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

            # Update display_time_format if provided
            if 'display_time_format' in data:
                old_format = self.state.get('display_time_format')
                new_format = data['display_time_format']
                logger.info(f"Received display_time_format in status update: {new_format} (previous: {old_format})")
                if old_format != new_format:
                    logger.info(f"Display time format changed: {old_format} -> {new_format}")
                    self.state['display_time_format'] = new_format
                    # Time format change should trigger full refresh
                    self.last_full_refresh_time = 0
                else:
                    # Even if unchanged, update state to ensure consistency
                    self.state['display_time_format'] = new_format
                    logger.debug(f"Display time format unchanged: {new_format}")

            # Update system info
            self.update_system_info()

            # Only render if on home screen (other screens manage their own rendering)
            from screens import HomeScreen
            current_screen = self.navigator.get_current_screen()
            if isinstance(current_screen, HomeScreen):
                self.navigator.render_current()
                self.last_update = time.time()
                self.last_time_update = time.time()  # Reset time update timer
                logger.info(f"Rendered: {self.state['operation']}")
            else:
                logger.debug(f"Status update received while on {type(current_screen).__name__}, not rendering")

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
