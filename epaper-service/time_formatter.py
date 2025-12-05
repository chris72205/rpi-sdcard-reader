"""Time formatting utilities with timezone support"""
from datetime import datetime
import pytz
import logging

logger = logging.getLogger(__name__)


class TimeFormatter:
    """Handles time formatting based on display preferences"""

    @staticmethod
    def format_time(format_setting):
        """Format current time based on setting

        Args:
            format_setting: One of UTC_24HR, CENTRAL_24HR, UTC_12HR, CENTRAL_12HR

        Returns:
            Formatted time string
        """
        try:
            logger.info(f"TimeFormatter called with format_setting: {format_setting}")

            # Get actual UTC time (not system local time) and make it timezone-aware
            now = datetime.utcnow()
            logger.info(f"UTC time (naive): {now.strftime('%Y-%m-%d %H:%M:%S')}")

            now = pytz.utc.localize(now)
            logger.info(f"UTC time (aware): {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")

            # Apply timezone conversion if needed
            if 'CENTRAL' in format_setting:
                tz = pytz.timezone('America/Chicago')
                now = now.astimezone(tz)
                logger.info(f"Central time (after conversion): {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            else:
                logger.info(f"Using UTC (no conversion)")

            # Apply format
            if '12HR' in format_setting:
                # %I = 12-hour with leading zero, %M = minutes, %S = seconds, %p = AM/PM
                # Example: 08:34:15AM -> convert to lowercase: 08:34:15am
                result = now.strftime('%I:%M:%S%p').lower()
                logger.info(f"Formatted time (12HR): {result}")
                return result
            else:
                # 24-hour format: HH:MM:SS
                result = now.strftime('%H:%M:%S')
                logger.info(f"Formatted time (24HR): {result}")
                return result

        except Exception as e:
            logger.error(f"Error formatting time: {e}", exc_info=True)
            # Fallback to system local time
            return datetime.now().strftime('%H:%M:%S')
