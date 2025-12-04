"""
Message Protocol Definitions

Defines the structure of messages for bi-directional communication
between Go service and Python display service.
"""

from typing import Optional, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum
import json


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


# ============================================================================
# Bi-directional Protocol (Phase 3)
# ============================================================================


class MessageType(Enum):
    """Message types for bi-directional communication"""
    STATUS_UPDATE = "status_update"      # Go → Python: Display state update
    BUTTON_EVENT = "button_event"        # Python → Go: Button pressed
    COMMAND = "command"                  # Python → Go: Execute command
    RESPONSE = "response"                # Go → Python: Command response
    ERROR = "error"                      # Both: Error notification


@dataclass
class BaseMessage:
    """Base message structure"""
    type: str
    timestamp: str
    message_id: Optional[str] = None  # For request-response matching

    def to_json(self) -> str:
        """Convert to JSON string"""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict):
        """Create from dictionary"""
        return cls(**data)


@dataclass
class StatusUpdate(BaseMessage):
    """Go → Python: Update display state"""
    data: Dict[str, Any] = None

    def __post_init__(self):
        if self.type != MessageType.STATUS_UPDATE.value:
            self.type = MessageType.STATUS_UPDATE.value


@dataclass
class ButtonEvent(BaseMessage):
    """Python → Go: Button was pressed"""
    button: str = None  # "button1", "button2", etc.
    screen: str = None  # Current screen name
    action: str = None  # Action taken (e.g., "navigate", "toggle_setting")

    def __post_init__(self):
        if self.type != MessageType.BUTTON_EVENT.value:
            self.type = MessageType.BUTTON_EVENT.value


@dataclass
class Command(BaseMessage):
    """Python → Go: Execute command"""
    command: str = None  # e.g., "toggle_sync", "set_interval"
    params: Dict[str, Any] = None

    def __post_init__(self):
        if self.type != MessageType.COMMAND.value:
            self.type = MessageType.COMMAND.value
        if self.params is None:
            self.params = {}


@dataclass
class Response(BaseMessage):
    """Go → Python: Command result"""
    success: bool = None
    result: Any = None
    error: Optional[str] = None

    def __post_init__(self):
        if self.type != MessageType.RESPONSE.value:
            self.type = MessageType.RESPONSE.value


@dataclass
class ErrorMessage(BaseMessage):
    """Error notification"""
    error: str = None

    def __post_init__(self):
        if self.type != MessageType.ERROR.value:
            self.type = MessageType.ERROR.value
