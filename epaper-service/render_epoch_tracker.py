"""
Render Epoch Tracker

Tracks UI events and render epochs to ensure display synchronization.
Solves the problem of display showing stale state when button presses occur
faster than screen refreshes can complete (1-2 seconds for e-Paper).
"""

import threading
import logging

logger = logging.getLogger(__name__)


class RenderEpochTracker:
    """Track UI events and render epochs to ensure display sync

    Core concept:
    - event_counter: Increments on every UI event (button press, menu move)
    - render_start_epoch: Snapshot of event_counter when render starts
    - display_epoch: Snapshot of event_counter when render completes
    - Sync check: If event_counter > display_epoch, display is stale

    Thread-safe: All operations protected by lock.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._event_counter = 0          # Increments on every UI event
        self._render_start_epoch = 0     # Epoch when current render started
        self._display_epoch = 0          # Epoch currently displayed
        self._rendering = False          # True if render in progress

    def record_event(self, event_type: str = "button_press") -> int:
        """Record a UI event and return new event counter

        Args:
            event_type: Type of event (e.g., "button_press", "menu_move", "navigate")

        Returns:
            New event counter value
        """
        with self._lock:
            self._event_counter += 1
            logger.debug(f"Event recorded: {event_type}, epoch: {self._event_counter}")
            return self._event_counter

    def start_render(self) -> int:
        """Mark render start, return epoch being rendered

        Returns:
            Epoch number being rendered (snapshot of current event_counter)
        """
        with self._lock:
            self._render_start_epoch = self._event_counter
            self._rendering = True
            logger.debug(f"Render started at epoch {self._render_start_epoch}")
            return self._render_start_epoch

    def complete_render(self):
        """Mark render complete, update display epoch"""
        with self._lock:
            self._display_epoch = self._render_start_epoch
            self._rendering = False
            logger.debug(f"Render completed for epoch {self._display_epoch}")

    def is_stale(self) -> bool:
        """Check if display is stale (events occurred after displayed epoch)

        Returns:
            True if event_counter > display_epoch (display shows old state)
        """
        with self._lock:
            stale = self._event_counter > self._display_epoch
            if stale:
                logger.debug(f"Display stale: event_counter={self._event_counter}, display_epoch={self._display_epoch}")
            return stale

    def is_rendering(self) -> bool:
        """Check if render is currently in progress

        Returns:
            True if a render operation is in progress
        """
        with self._lock:
            return self._rendering

    def get_stats(self) -> dict:
        """Get current state for debugging

        Returns:
            Dictionary with current epoch tracking state
        """
        with self._lock:
            return {
                'event_counter': self._event_counter,
                'render_start_epoch': self._render_start_epoch,
                'display_epoch': self._display_epoch,
                'rendering': self._rendering,
                'stale': self._event_counter > self._display_epoch
            }
