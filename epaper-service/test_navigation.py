#!/usr/bin/env python3
"""
Test script for screen navigation system

Tests the new screen abstraction and navigation without requiring hardware.
"""

import sys
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_navigation():
    """Test screen navigation system"""
    from display_renderer import DisplayRenderer
    from screens import ScreenNavigator, HomeScreen, SettingsScreen

    logger.info("=== Testing Screen Navigation System ===")

    # Create mock server object
    class MockServer:
        def __init__(self):
            self.state = {
                'time': datetime.now().strftime('%H:%M:%S'),
                'operation': 'Idle',
                'operation_detail': '',
                'progress': None,
                'ssd_space_gb': 123.4,
                'ip_address': '192.168.1.100',
                'network_status': 'WiFi: TestNetwork',
                'errors': []
            }

        def send_button_event(self, button_name, screen_name):
            logger.info(f"Mock: Button event sent - {button_name} on {screen_name}")

    # Create renderer and server
    renderer = DisplayRenderer()
    server = MockServer()

    # Create navigator
    navigator = ScreenNavigator(renderer, server)

    # Test 1: Screen Registration
    logger.info("\nTest 1: Screen Registration")
    navigator.register_screen('home', HomeScreen)
    navigator.register_screen('settings', SettingsScreen)
    logger.info("✓ Screens registered successfully")

    # Test 2: Push Home Screen
    logger.info("\nTest 2: Push Home Screen")
    navigator.push_screen('home')
    current = navigator.get_current_screen()
    assert current is not None, "Current screen should not be None"
    assert isinstance(current, HomeScreen), "Current screen should be HomeScreen"
    assert len(navigator.screen_stack) == 1, "Stack depth should be 1"
    logger.info(f"✓ Home screen pushed, stack depth: {len(navigator.screen_stack)}")

    # Test 3: Push Settings Screen
    logger.info("\nTest 3: Push Settings Screen")
    navigator.push_screen('settings')
    current = navigator.get_current_screen()
    assert isinstance(current, SettingsScreen), "Current screen should be SettingsScreen"
    assert len(navigator.screen_stack) == 2, "Stack depth should be 2"
    logger.info(f"✓ Settings screen pushed, stack depth: {len(navigator.screen_stack)}")

    # Test 4: Button Handling
    logger.info("\nTest 4: Button Handling")
    footer = current.get_footer_config()
    assert footer.button1 is not None, "Button 1 (Up) should be configured"
    assert footer.button2 is not None, "Button 2 (Down) should be configured"
    assert footer.button3 is not None, "Button 3 (Select) should be configured"
    assert footer.button4 is not None, "Button 4 (Back) should be configured"
    logger.info("✓ All footer buttons configured on settings screen")

    # Test 5: Button Press Routing
    logger.info("\nTest 5: Button Press Routing")
    navigator.handle_button_press('button1')  # Up
    logger.info("✓ Button 1 (Up) handled")

    # Test 6: Pop Screen (Back)
    logger.info("\nTest 6: Pop Screen")
    navigator.pop_screen()
    current = navigator.get_current_screen()
    assert isinstance(current, HomeScreen), "Should return to HomeScreen"
    assert len(navigator.screen_stack) == 1, "Stack depth should be 1"
    logger.info(f"✓ Screen popped, back to home, stack depth: {len(navigator.screen_stack)}")

    # Test 7: Cannot Pop Home Screen
    logger.info("\nTest 7: Cannot Pop Home Screen")
    navigator.pop_screen()
    assert len(navigator.screen_stack) == 1, "Should still have 1 screen (home)"
    logger.info("✓ Home screen cannot be popped (as expected)")

    # Test 8: Render Current
    logger.info("\nTest 8: Render Current Screen")
    navigator.render_current()
    logger.info("✓ Rendered current screen successfully")

    logger.info("\n=== All Tests Passed ===")
    return True


def test_menu_navigation():
    """Test menu navigation within settings screen"""
    from display_renderer import DisplayRenderer
    from screens import ScreenNavigator, SettingsScreen

    logger.info("\n=== Testing Menu Navigation ===")

    class MockServer:
        def __init__(self):
            self.state = {
                'time': '12:34:56',
                'operation': 'Idle',
                'operation_detail': '',
                'progress': None,
                'ssd_space_gb': 100.0,
                'ip_address': '192.168.1.100',
                'network_status': 'Connected',
                'errors': []
            }

        def send_button_event(self, button_name, screen_name):
            pass

    renderer = DisplayRenderer()
    server = MockServer()
    navigator = ScreenNavigator(renderer, server)

    # Create settings screen
    navigator.register_screen('settings', SettingsScreen)
    navigator.push_screen('settings')
    screen = navigator.get_current_screen()

    # Test menu navigation
    logger.info(f"\nInitial selected index: {screen.selected_index}")
    assert screen.selected_index == 0, "Should start at index 0"

    # Move down
    screen.move_down()
    logger.info(f"After move_down: {screen.selected_index}")
    assert screen.selected_index == 1, "Should move to index 1"

    # Move down (should stop at max)
    screen.move_down()
    logger.info(f"After move_down (at limit): {screen.selected_index}")
    assert screen.selected_index == 1, "Should stay at index 1 (max)"

    # Move up
    screen.move_up()
    logger.info(f"After move_up: {screen.selected_index}")
    assert screen.selected_index == 0, "Should return to index 0"

    # Move up (should stop at min)
    screen.move_up()
    logger.info(f"After move_up (at limit): {screen.selected_index}")
    assert screen.selected_index == 0, "Should stay at index 0 (min)"

    logger.info("✓ Menu navigation works correctly")
    return True


if __name__ == '__main__':
    try:
        success = test_navigation()
        if success:
            success = test_menu_navigation()

        if success:
            logger.info("\n✓✓✓ ALL TESTS PASSED ✓✓✓")
            sys.exit(0)
        else:
            logger.error("\n✗✗✗ TESTS FAILED ✗✗✗")
            sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗✗✗ TEST ERROR: {e} ✗✗✗", exc_info=True)
        sys.exit(1)
