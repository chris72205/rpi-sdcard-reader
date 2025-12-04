"""
Button Handler for Waveshare 2.7" e-Paper HAT

The Waveshare 2.7" e-Paper HAT has 4 buttons.
Handles button press events via GPIO interrupts.
"""

import logging
import time

logger = logging.getLogger(__name__)

# Try to import GPIO library
GPIO_AVAILABLE = False
GPIO = None
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
except Exception as e:
    logger.warning(f"RPi.GPIO not available: {e}")


class ButtonHandler:
    """Handles button inputs from e-Paper HAT"""

    def __init__(self):
        self.enabled = False
        self.button_callback = None
        self.last_button_time = 0  # For software debouncing

        # Button GPIO pins for Waveshare 2.7" e-Paper HAT
        self.button_pins = {
            'button1': 5,
            'button2': 6,
            'button3': 13,
            'button4': 19
        }

        if GPIO_AVAILABLE:
            logger.info("Button handler initialized (GPIO available)")
        else:
            logger.info("Button handler initialized (mock mode - no GPIO)")

    def enable(self, button_callback=None):
        """Enable button monitoring with callback

        Args:
            button_callback: Function to call when button pressed, receives button name
        """
        self.button_callback = button_callback

        if not GPIO_AVAILABLE:
            logger.info("Button monitoring enabled (mock mode)")
            self.enabled = True
            return

        try:
            # Initialize GPIO
            GPIO.setmode(GPIO.BCM)

            # Setup each button pin
            for name, pin in self.button_pins.items():
                GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
                GPIO.add_event_detect(
                    pin,
                    GPIO.FALLING,  # Button press pulls pin low
                    callback=self._button_callback,
                    bouncetime=300  # Hardware debounce (milliseconds)
                )
                logger.debug(f"Configured {name} on GPIO {pin}")

            self.enabled = True
            logger.info("Button monitoring enabled (GPIO active)")

        except Exception as e:
            logger.error(f"Failed to enable button monitoring: {e}")
            self.enabled = False

    def disable(self):
        """Disable button monitoring and cleanup GPIO"""
        self.enabled = False

        if GPIO_AVAILABLE and GPIO:
            try:
                GPIO.cleanup()
                logger.info("Button monitoring disabled (GPIO cleaned up)")
            except Exception as e:
                logger.error(f"Error during GPIO cleanup: {e}")
        else:
            logger.info("Button monitoring disabled")

    def _button_callback(self, channel):
        """Handle button press (runs in GPIO interrupt thread)

        Args:
            channel: GPIO pin number that triggered the interrupt
        """
        # Software debounce - ignore presses within 300ms
        now = time.time()
        if now - self.last_button_time < 0.3:
            logger.debug(f"Button press ignored (debounce) on GPIO {channel}")
            return

        self.last_button_time = now

        # Identify which button was pressed
        for name, pin in self.button_pins.items():
            if pin == channel:
                logger.info(f"Button pressed: {name}")

                # Call the registered callback if available
                if self.button_callback:
                    try:
                        self.button_callback(name)
                    except Exception as e:
                        logger.error(f"Error in button callback: {e}")
                else:
                    logger.warning(f"No callback registered for button press: {name}")

                break

    def simulate_button_press(self, button_name):
        """Simulate a button press (for testing/mock mode)

        Args:
            button_name: Name of button to simulate (e.g., 'button4')
        """
        if button_name not in self.button_pins:
            logger.error(f"Invalid button name: {button_name}")
            return

        logger.info(f"Simulating button press: {button_name}")
        if self.button_callback:
            self.button_callback(button_name)
