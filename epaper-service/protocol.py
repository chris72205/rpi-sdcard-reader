"""
Message Protocol Definitions

Defines the structure of messages sent from Go app to Python service.
"""

from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class ProgressInfo:
    """File transfer progress information"""
    current: int
    total: int
    bytes_copied: int
    bytes_total: int


@dataclass
class DisplayMessage:
    """Message sent to display service"""
    type: str  # "status_update"
    timestamp: str  # ISO 8601
    data: Dict[str, Any]  # Status data

    # Data fields:
    # - time: str (HH:MM:SS)
    # - operation: str ("Idle", "Copying files", "Syncing to NAS", etc.)
    # - operation_detail: str (Optional detail like "SD: TrailCam-1 → SSD")
    # - progress: Optional[ProgressInfo]
    # - ssd_space_gb: float
    # - ip_address: str
    # - network_status: str ("WiFi: SSID", "Ethernet", "Disconnected")
    # - errors: list[str]


# Example message format (JSON):
EXAMPLE_MESSAGE = """
{
    "type": "status_update",
    "timestamp": "2025-12-03T15:45:30Z",
    "data": {
        "time": "15:45:30",
        "operation": "Copying files",
        "operation_detail": "SD: TrailCam-North → SSD",
        "progress": {
            "current": 145,
            "total": 320,
            "bytes_copied": 2147483648,
            "bytes_total": 4831838208
        },
        "ssd_space_gb": 234.5,
        "ip_address": "192.168.1.150",
        "network_status": "WiFi: HQ-5G",
        "errors": []
    }
}
"""
