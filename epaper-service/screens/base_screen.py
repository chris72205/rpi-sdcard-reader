"""
Base screen abstraction for ePaper display

Provides abstract base class for all screens and related data structures.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Callable


@dataclass
class ButtonAction:
    """Defines a button's label and action"""
    label: str  # e.g., "↑", "Select", "Back", "Settings"
    handler: Callable  # Function to call when pressed
    enabled: bool = True


@dataclass
class FooterConfig:
    """Footer button configuration"""
    button1: Optional[ButtonAction] = None
    button2: Optional[ButtonAction] = None
    button3: Optional[ButtonAction] = None
    button4: Optional[ButtonAction] = None


class BaseScreen(ABC):
    """Abstract base class for all screens"""

    def __init__(self, navigator):
        self.navigator = navigator

    @abstractmethod
    def get_footer_config(self) -> FooterConfig:
        """Return footer button configuration for this screen"""
        pass

    @abstractmethod
    def render_content(self, draw, state, y_start, y_end):
        """Render main content area (between header and footer)

        Args:
            draw: PIL ImageDraw object
            state: Display state dictionary
            y_start: Y coordinate where content area starts
            y_end: Y coordinate where content area ends
        """
        pass

    def on_enter(self):
        """Called when navigating to this screen"""
        pass

    def on_exit(self):
        """Called when leaving this screen"""
        pass
