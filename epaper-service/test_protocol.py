#!/usr/bin/env python3
"""
Test script for bi-directional protocol

Tests the message queue and protocol without requiring socket connections.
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


def test_protocol_messages():
    """Test protocol message creation and serialization"""
    from protocol import MessageType, ButtonEvent, Command, Response, ErrorMessage

    logger.info("=== Testing Protocol Messages ===")

    # Test 1: ButtonEvent
    logger.info("\nTest 1: ButtonEvent")
    event = ButtonEvent(
        type=MessageType.BUTTON_EVENT.value,
        timestamp=datetime.now().isoformat(),
        button="button4",
        screen="SettingsScreen",
        action="navigate"
    )
    json_str = event.to_json()
    logger.info(f"ButtonEvent JSON: {json_str}")
    assert "button_event" in json_str
    assert "button4" in json_str
    logger.info("✓ ButtonEvent serialization works")

    # Test 2: Command
    logger.info("\nTest 2: Command")
    cmd = Command(
        type=MessageType.COMMAND.value,
        timestamp=datetime.now().isoformat(),
        message_id="test-123",
        command="toggle_sync",
        params={"enabled": True}
    )
    json_str = cmd.to_json()
    logger.info(f"Command JSON: {json_str}")
    assert "command" in json_str
    assert "toggle_sync" in json_str
    assert "test-123" in json_str
    logger.info("✓ Command serialization works")

    # Test 3: Response
    logger.info("\nTest 3: Response")
    resp = Response(
        type=MessageType.RESPONSE.value,
        timestamp=datetime.now().isoformat(),
        message_id="test-123",
        success=True,
        result={"sync_enabled": True}
    )
    json_str = resp.to_json()
    logger.info(f"Response JSON: {json_str}")
    assert "response" in json_str
    assert "success" in json_str
    logger.info("✓ Response serialization works")

    # Test 4: ErrorMessage
    logger.info("\nTest 4: ErrorMessage")
    err = ErrorMessage(
        type=MessageType.ERROR.value,
        timestamp=datetime.now().isoformat(),
        error="Connection timeout"
    )
    json_str = err.to_json()
    logger.info(f"ErrorMessage JSON: {json_str}")
    assert "error" in json_str
    assert "Connection timeout" in json_str
    logger.info("✓ ErrorMessage serialization works")

    return True


def test_message_queue():
    """Test message queue functionality"""
    import queue
    from protocol import ButtonEvent, Command, MessageType
    from datetime import datetime

    logger.info("\n=== Testing Message Queue ===")

    # Create queue
    msg_queue = queue.Queue()

    # Test 1: Queue button events
    logger.info("\nTest 1: Queue Button Events")
    for i in range(3):
        event = ButtonEvent(
            type=MessageType.BUTTON_EVENT.value,
            timestamp=datetime.now().isoformat(),
            button=f"button{i+1}",
            screen="HomeScreen",
            action="test"
        )
        msg_queue.put(event)

    assert msg_queue.qsize() == 3, f"Expected 3 messages, got {msg_queue.qsize()}"
    logger.info(f"✓ Queued 3 button events, queue size: {msg_queue.qsize()}")

    # Test 2: Queue commands
    logger.info("\nTest 2: Queue Commands")
    cmd = Command(
        type=MessageType.COMMAND.value,
        timestamp=datetime.now().isoformat(),
        command="test_command"
    )
    msg_queue.put(cmd)

    assert msg_queue.qsize() == 4, f"Expected 4 messages, got {msg_queue.qsize()}"
    logger.info(f"✓ Queued command, queue size: {msg_queue.qsize()}")

    # Test 3: Dequeue and verify
    logger.info("\nTest 3: Dequeue Messages")
    count = 0
    while not msg_queue.empty():
        msg = msg_queue.get()
        logger.info(f"Dequeued: {msg.type}")
        count += 1

    assert count == 4, f"Expected to dequeue 4 messages, got {count}"
    assert msg_queue.empty(), "Queue should be empty"
    logger.info(f"✓ Dequeued all {count} messages successfully")

    return True


def test_server_integration():
    """Test message queue integration with server (mock)"""
    logger.info("\n=== Testing Server Integration (Mock) ===")

    # Mock server class
    class MockServer:
        def __init__(self):
            import queue
            self.outgoing_queue = queue.Queue()

        def send_button_event(self, button_name, screen_name, action="button_press"):
            from protocol import ButtonEvent, MessageType
            event = ButtonEvent(
                type=MessageType.BUTTON_EVENT.value,
                timestamp=datetime.now().isoformat(),
                button=button_name,
                screen=screen_name,
                action=action
            )
            self.outgoing_queue.put(event)
            return event

        def send_command(self, command, params=None):
            import uuid
            from protocol import Command, MessageType
            msg_id = str(uuid.uuid4())
            cmd = Command(
                type=MessageType.COMMAND.value,
                timestamp=datetime.now().isoformat(),
                message_id=msg_id,
                command=command,
                params=params or {}
            )
            self.outgoing_queue.put(cmd)
            return msg_id

    # Create mock server
    server = MockServer()

    # Test button events
    logger.info("\nTest: Send Button Events")
    server.send_button_event("button1", "HomeScreen", "navigate")
    server.send_button_event("button4", "SettingsScreen", "back")
    assert server.outgoing_queue.qsize() == 2
    logger.info(f"✓ Sent 2 button events, queue size: {server.outgoing_queue.qsize()}")

    # Test commands
    logger.info("\nTest: Send Commands")
    msg_id1 = server.send_command("toggle_sync")
    msg_id2 = server.send_command("set_interval", {"interval": 300})
    assert server.outgoing_queue.qsize() == 4
    logger.info(f"✓ Sent 2 commands, queue size: {server.outgoing_queue.qsize()}")
    logger.info(f"  Command IDs: {msg_id1}, {msg_id2}")

    # Verify messages
    logger.info("\nTest: Verify Queued Messages")
    msg_types = []
    while not server.outgoing_queue.empty():
        msg = server.outgoing_queue.get()
        msg_types.append(msg.type)
        logger.info(f"  - {msg.type}")

    assert len(msg_types) == 4
    assert msg_types.count("button_event") == 2
    assert msg_types.count("command") == 2
    logger.info("✓ All messages verified")

    return True


if __name__ == '__main__':
    try:
        success = test_protocol_messages()
        if success:
            success = test_message_queue()
        if success:
            success = test_server_integration()

        if success:
            logger.info("\n✓✓✓ ALL PROTOCOL TESTS PASSED ✓✓✓")
            sys.exit(0)
        else:
            logger.error("\n✗✗✗ TESTS FAILED ✗✗✗")
            sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗✗✗ TEST ERROR: {e} ✗✗✗", exc_info=True)
        sys.exit(1)
