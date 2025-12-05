"""
Screen management system for ePaper display

Provides base classes and utilities for creating navigable screens.
"""

from .base_screen import BaseScreen, ButtonAction, FooterConfig
from .navigator import ScreenNavigator
from .menu_screen import MenuScreen, MenuItem
from .home_screen import HomeScreen
from .settings_screen import SettingsScreen
from .selection_menu_screen import SelectionMenuScreen
from .display_time_screen import DisplayTimeScreen
from .checkbox_menu_screen import CheckboxMenuScreen
from .sync_settings_screen import SyncSettingsScreen

__all__ = [
    'BaseScreen',
    'ButtonAction',
    'FooterConfig',
    'ScreenNavigator',
    'MenuScreen',
    'MenuItem',
    'HomeScreen',
    'SettingsScreen',
    'SelectionMenuScreen',
    'DisplayTimeScreen',
    'CheckboxMenuScreen',
    'SyncSettingsScreen',
]
