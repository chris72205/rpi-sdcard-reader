#!/usr/bin/env python3
"""
E-Paper Display Service for SD Card Manager

Receives status updates via ZeroMQ and renders
them to the Waveshare 2.7" e-Paper HAT.

Can run standalone and will display default system info.
"""

import os
import json
import signal
import sys
import logging
import time
import subprocess
import uuid
import zmq
from datetime import datetime
from pathlib import Path
from typing import Optional

from display_renderer import DisplayRenderer, ScreenMode
from button_handler import ButtonHandler
from screens import (
    ScreenNavigator, HomeScreen, SettingsScreen, DisplayTimeScreen,
    SyncSettingsScreen, KnownCardSyncingScreen, KnownCardIdleScreen,
    UnknownCardScreen, ResetConfirmScreen
)
from protocol import MessageType, ButtonEvent, Command, Response, ErrorMessage
from time_formatter import TimeFormatter

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class EPaperServer:
    """ZeroMQ server for e-Paper display updates"""

    def __init__(self):
        self.renderer = DisplayRenderer()
        self.button_handler = ButtonHandler()
        self.running = True

        # ZeroMQ setup
        self.context = zmq.Context()

        # PULL socket for receiving status updates from Go
        self.pull_socket = self.context.socket(zmq.PULL)
        self.pull_socket.bind("ipc:///var/lib/sdcard-manager/zmq-display-in")

        # PUSH socket for sending button events to Go
        self.push_socket = self.context.socket(zmq.PUSH)
        self.push_socket.bind("ipc:///var/lib/sdcard-manager/zmq-display-out")

        # Current display state
        self.state = {
            'time': '',
            'operation': 'Idle',
            'operation_detail': '',
            'progress': None,
            'ssd_space_gb': 0.0,
            'ip_address': '...',
            'network_status': 'Awaiting network info',
            'errors': [],
            'unknown_card': None  # Will be populated when unknown card detected
        }

        # Last update time for periodic refresh
        self.last_update = 0
        self.update_interval = 180  # 3 minutes when idle

        # Time-only update tracking
        self.last_time_update = 0
        self.time_update_interval = 20  # Update time every 20 seconds

        # Pending update buffer (for when not on home screen)
        self.pending_update = None

        # Render debouncing for button-triggered updates
        self.last_render_time = 0
        self.render_debounce_delay = 0.15  # 150ms debounce for menu navigation

        # Screen navigation system
        self.navigator = ScreenNavigator(self.renderer, self)

        # Register available screens
        self.navigator.register_screen('home', HomeScreen)
        self.navigator.register_screen('settings', SettingsScreen)
        self.navigator.register_screen('display_time', DisplayTimeScreen)
        self.navigator.register_screen('sync_settings', SyncSettingsScreen)
        self.navigator.register_screen('reset_confirm', ResetConfirmScreen)

        # SD card status screens
        self.navigator.register_screen('known_card_syncing', KnownCardSyncingScreen)
        self.navigator.register_screen('known_card_idle', KnownCardIdleScreen)
        self.navigator.register_screen('unknown_card', UnknownCardScreen)

        # Start with home screen (requires pending_update to be defined first)
        self.navigator.push_screen('home')

        # Track if we've received initial data from Go service
        self.has_network_data = False

        logger.info("ZeroMQ EPaper server initialized")
        logger.info(f"Listening on: ipc:///var/lib/sdcard-manager/zmq-display-in")
        logger.info(f"Sending on: ipc:///var/lib/sdcard-manager/zmq-display-out")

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
        """Send button event to Go service via ZeroMQ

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
        # Send immediately via ZeroMQ PUSH socket (non-blocking)
        message_json = event.to_json()
        self.push_socket.send_string(message_json, zmq.DONTWAIT)
        logger.info(f"Sent button event via ZeroMQ: {button_name} on {screen_name} ({action})")

    def send_command(self, command: str, params: dict = None) -> Optional[str]:
        """Send command to Go service via ZeroMQ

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
        # Send immediately via ZeroMQ PUSH socket (non-blocking)
        message_json = cmd.to_json()
        self.push_socket.send_string(message_json, zmq.DONTWAIT)
        logger.info(f"Sent command via ZeroMQ: {command} with params: {params} (id: {msg_id})")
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
        """Main server loop with ZeroMQ"""
        logger.info("E-Paper display server starting with ZeroMQ")
        logger.info(f"Listening on: ipc:///var/lib/sdcard-manager/zmq-display-in")
        logger.info(f"Sending on: ipc:///var/lib/sdcard-manager/zmq-display-out")

        # Enable button handler with callback
        self.button_handler.enable(button_callback=self.handle_button_press)

        # Initial display render
        self.update_system_info()
        self.navigator.render_current()
        self.last_update = time.time()

        # Create poller for non-blocking receive
        poller = zmq.Poller()
        poller.register(self.pull_socket, zmq.POLLIN)

        try:
            while self.running:
                # Poll for messages (timeout 50ms for responsiveness)
                socks = dict(poller.poll(50))

                if self.pull_socket in socks:
                    # Receive message from Go (instant, no blocking!)
                    message_bytes = self.pull_socket.recv()
                    message = message_bytes.decode('utf-8')
                    logger.info(f"Received message from Go: {message[:100]}...")
                    self.handle_message(message)

                # Check if we should do a time-only fast refresh
                if self.should_update_time_only():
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
                    time_since_pending = time.time() - self.navigator.pending_render_time
                    if time_since_pending >= self.render_debounce_delay:
                        self.update_system_info()
                        self.navigator.render_current()
                        self.last_render_time = time.time()
                        logger.debug(f"Debounced render after {time_since_pending:.3f}s delay")

                # Check if display is stale (events occurred after last render)
                elif self.navigator.epoch_tracker.is_stale() and not self.navigator.epoch_tracker.is_rendering():
                    time_since_last_render = time.time() - self.last_render_time
                    if time_since_last_render >= 0.5:  # Minimum 500ms between renders
                        logger.info("Display stale, triggering sync render")
                        self.navigator.pending_render = False
                        self.update_system_info()
                        self.navigator.render_current()
                        self.last_render_time = time.time()

        except KeyboardInterrupt:
            logger.info("Received keyboard interrupt")
        finally:
            self.cleanup()

    def cleanup(self):
        """Clean up ZeroMQ resources"""
        logger.info("Cleaning up ZeroMQ resources")
        self.button_handler.disable()
        self.pull_socket.close()
        self.push_socket.close()
        self.context.term()
        logger.info("Server shut down cleanly")

    def handle_message(self, message):
        """Parse and process incoming message"""
        try:
            msg = json.loads(message)

            if msg.get('type') != 'status_update':
                logger.warning(f"Unknown message type: {msg.get('type')}")
                return

            # Update state from message data
            data = msg.get('data', {})

            # Always update state (don't buffer) so card screens can detect state changes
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

            if 'system_space_gb' in data:
                self.state['system_space_gb'] = data['system_space_gb']

            if 'ip_address' in data:
                self.state['ip_address'] = data['ip_address']

            if 'network_status' in data:
                self.state['network_status'] = data['network_status']
                self.has_network_data = True  # Mark that we've received network data

            if 'errors' in data:
                self.state['errors'] = data['errors']

            if 'unknown_card' in data:
                self.state['unknown_card'] = data['unknown_card']

            if 'known_card' in data:
                self.state['known_card'] = data['known_card']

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

            # Handle auto-navigation based on card state
            self.handle_card_state_navigation()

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

    def handle_card_state_navigation(self):
        """Handle automatic navigation based on card state changes"""
        # Check for card state changes
        known_card = self.state.get('known_card')
        unknown_card = self.state.get('unknown_card')
        operation = self.state.get('operation', 'Idle')

        current_screen = self.navigator.get_current_screen()

        # Known card syncing - show syncing screen during active operations
        # Match the actual operation strings sent by Go service
        syncing_operations = ['Copying files', 'Syncing to NAS', 'Cleaning SD card', 'Waiting for network', 'Processing']
        if known_card and operation in syncing_operations:
            if not isinstance(current_screen, KnownCardSyncingScreen):
                logger.info(f"Auto-navigating to known_card_syncing screen (operation: {operation})")
                self.navigator.push_screen('known_card_syncing')

        # Known card idle - show idle screen when card is present but not syncing
        elif known_card and operation in ['Idle', 'Complete']:
            if not isinstance(current_screen, KnownCardIdleScreen):
                logger.info(f"Auto-navigating to known_card_idle screen (operation: {operation})")
                self.navigator.push_screen('known_card_idle')

        # Unknown card - show unknown card screen
        elif unknown_card:
            if not isinstance(current_screen, UnknownCardScreen):
                logger.info("Auto-navigating to unknown_card screen")
                self.navigator.push_screen('unknown_card')

        # No card - return to home if we're on a card screen
        elif not known_card and not unknown_card:
            if isinstance(current_screen, (KnownCardSyncingScreen, KnownCardIdleScreen, UnknownCardScreen)):
                logger.info(f"No card detected, returning to home from {type(current_screen).__name__}")
                self.navigator.pop_screen()

    def shutdown(self):
        """Graceful shutdown"""
        logger.info("Shutting down...")
        self.running = False


def main():
    """Main entry point"""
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
