# Inter-Process Communication

## Overview

The Go application and Python service communicate via **ZeroMQ** message queues. This provides fast, non-blocking, asynchronous communication for status updates and button events.

## ZeroMQ Architecture

### Why ZeroMQ?

**Migration Context**: Originally used Unix domain sockets, but experienced 5-second blocking delays on connections, preventing immediate display updates when unknown SD cards were inserted.

**Advantages over Unix Sockets**:
- **Non-blocking**: PUSH/PULL pattern never blocks sender
- **Zero connection overhead**: Persistent connections, no dial/accept delays
- **Async message passing**: Fire-and-forget sends with internal queuing
- **Bidirectional**: Independent channels for each direction
- **Event-driven**: Perfect for immediate display updates

**Compared to other alternatives**:
- **Unix Sockets**: Blocking connection setup, request/response coupling
- **TCP/IP**: Unnecessary network stack overhead for local communication
- **Shared Memory**: More complex, no built-in synchronization
- **Message Queue (POSIX)**: Less flexible, requires cleanup
- **DBus**: Additional dependency, more complex

### Socket Configuration

**Transport**: IPC (Inter-Process Communication) via Unix domain socket files

**Endpoints**:
- Status updates (Go → Python): `ipc:///var/lib/sdcard-manager/zmq-display-in`
- Button events (Python → Go): `ipc:///var/lib/sdcard-manager/zmq-display-out`

**Patterns**:
- Go: PUSH socket (connect) + PULL socket (connect)
- Python: PULL socket (bind) + PUSH socket (bind)

**Protocol**: JSON messages over ZeroMQ frames

### Architecture Diagram

```
┌─────────────────────┐                    ┌──────────────────────┐
│   Go Application    │                    │   Python Service     │
│  (sdcard-manager)   │                    │  (epaper-display)    │
├─────────────────────┤                    ├──────────────────────┤
│                     │                    │                      │
│  PUSH Socket        │───────────────────>│  PULL Socket         │
│  (connect)          │  Status Updates    │  (bind)              │
│                     │  zmq-display-in    │                      │
│                     │                    │                      │
│  PULL Socket        │<───────────────────│  PUSH Socket         │
│  (connect)          │  Button Events     │  (bind)              │
│                     │  zmq-display-out   │                      │
└─────────────────────┘                    └──────────────────────┘
```

## Message Protocol

### Message Structure

All messages use JSON format with consistent structure:

```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T15:45:30Z",
  "data": {
    "time": "15:45:30",
    "operation": "Copying files",
    "operation_detail": "SD: TrailCam-1 → SSD",
    "progress": {
      "current": 145,
      "total": 320,
      "bytes_copied": 2147483648,
      "bytes_total": 4831838208
    },
    "ssd_space_gb": 234.5,
    "ip_address": "192.168.1.150",
    "network_status": "Home WiFi",
    "errors": []
  }
}
```

### Message Types

#### status_update (Go → Python)

Full status update sent immediately on events or periodically.

**Fields**:
- `type`: Always `"status_update"`
- `timestamp`: ISO 8601 timestamp
- `data`: Status data object

**Data Object Fields**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `time` | string | No | Current time (HH:MM:SS) |
| `operation` | string | Yes | Current operation ("Idle", "Copying files", "Unknown Card Present") |
| `operation_detail` | string | No | Additional detail ("SD: Card-1 → SSD", "UUID: xxx \| 32.0 GB total") |
| `progress` | object | No | Progress information (see below) |
| `ssd_space_gb` | number | No | Free space on SSD in GB |
| `ip_address` | string | No | Current IP address |
| `network_status` | string | No | Network status ("Home WiFi", "Disconnected") |
| `errors` | array | No | List of error messages |
| `display_time_format` | string | No | Time format setting ("UTC_24HR", "CENTRAL_12HR", etc.) |

**Progress Object**:

| Field | Type | Description |
|-------|------|-------------|
| `current` | number | Files completed |
| `total` | number | Total files |
| `bytes_copied` | number | Bytes transferred |
| `bytes_total` | number | Total bytes |

#### button_event (Python → Go)

Sent when user presses button on display.

```json
{
  "type": "button_event",
  "timestamp": "2025-12-03T15:45:32Z",
  "button": "button1",
  "screen": "HomeScreen",
  "action": "navigate"
}
```

**Fields**:
- `type`: Always `"button_event"`
- `timestamp`: ISO 8601 timestamp
- `button`: Button identifier ("button1", "button2", "button3", "button4")
- `screen`: Current screen class name
- `action`: Action taken ("button_press", "navigate", "toggle_setting")

#### command (Python → Go)

Command from Python service requesting action.

```json
{
  "type": "command",
  "timestamp": "2025-12-03T15:45:35Z",
  "message_id": "550e8400-e29b-41d4-a716-446655440000",
  "command": "request_full_update",
  "params": {}
}
```

**Fields**:
- `type`: Always `"command"`
- `timestamp`: ISO 8601 timestamp
- `message_id`: UUID for tracking response
- `command`: Command name
- `params`: Command-specific parameters

**Available Commands**:
- `request_full_update`: Request immediate status update (used on service startup)
- `set_display_time_format`: Change time format (params: `{"format": "UTC_24HR"}`)

### Example Messages

**Unknown Card Detected** (immediate update):
```json
{
  "type": "status_update",
  "timestamp": "2025-12-04T19:08:38Z",
  "data": {
    "time": "19:08:38",
    "operation": "Unknown Card Present",
    "operation_detail": "UUID: 1234-5678 | 32.0 GB total, 24.5 GB used",
    "ssd_space_gb": 450.2,
    "ip_address": "192.168.1.100",
    "network_status": "Home WiFi"
  }
}
```

**Copying Files**:
```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T14:35:15Z",
  "data": {
    "time": "14:35:15",
    "operation": "Copying files",
    "operation_detail": "SD: TrailCam-North → SSD",
    "progress": {
      "current": 42,
      "total": 180,
      "bytes_copied": 524288000,
      "bytes_total": 2251799813685248
    },
    "ssd_space_gb": 423.1,
    "ip_address": "192.168.1.100",
    "network_status": "Home WiFi"
  }
}
```

## Communication Flow

### Server Side (Python)

```python
import zmq

# 1. Create ZeroMQ context
context = zmq.Context()

# 2. Create PULL socket for receiving status updates
pull_socket = context.socket(zmq.PULL)
pull_socket.bind("ipc:///var/lib/sdcard-manager/zmq-display-in")

# 3. Create PUSH socket for sending button events
push_socket = context.socket(zmq.PUSH)
push_socket.bind("ipc:///var/lib/sdcard-manager/zmq-display-out")

# 4. Create poller for non-blocking receive
poller = zmq.Poller()
poller.register(pull_socket, zmq.POLLIN)

# 5. Main loop
while running:
    # Poll with timeout (50ms for responsiveness)
    socks = dict(poller.poll(50))

    if pull_socket in socks:
        # Receive message (instant, non-blocking)
        message_bytes = pull_socket.recv()
        message = json.loads(message_bytes.decode('utf-8'))

        # Process message
        handle_message(message)

    # ... periodic tasks ...

# 6. Cleanup
pull_socket.close()
push_socket.close()
context.term()
```

### Client Side (Go)

```go
import zmq "github.com/pebbe/zmq4"

// 1. Create PUSH socket for sending status updates
pushSocket, _ := zmq.NewSocket(zmq.PUSH)
pushSocket.Connect("ipc:///var/lib/sdcard-manager/zmq-display-in")

// 2. Create PULL socket for receiving button events
pullSocket, _ := zmq.NewSocket(zmq.PULL)
pullSocket.Connect("ipc:///var/lib/sdcard-manager/zmq-display-out")

// 3. Send status update (non-blocking, fire-and-forget)
msg := DisplayMessage{
    Type:      "status_update",
    Timestamp: time.Now().Format(time.RFC3339),
    Data:      statusData,
}

data, _ := json.Marshal(msg)
pushSocket.SendBytes(data, zmq.DONTWAIT)  // Never blocks!

// 4. Receive button events in goroutine
go func() {
    pullSocket.SetRcvtimeo(100 * time.Millisecond)

    for {
        data, err := pullSocket.RecvBytes(0)
        if err != nil {
            continue  // Timeout, check again
        }

        var event ButtonEvent
        json.Unmarshal(data, &event)
        handleButtonEvent(event)
    }
}()

// 5. Cleanup
defer pushSocket.Close()
defer pullSocket.Close()
```

## Performance Characteristics

### Latency

**Before (Unix Sockets)**:
- Connection setup: 5+ seconds (blocking)
- Message send after connect: <1ms
- Total latency: **5+ seconds**

**After (ZeroMQ)**:
- Message send: <0.5ms (non-blocking)
- Network delivery: <0.5ms
- Total latency: **<1ms**

**Improvement**: **5000x faster** for immediate updates

### Throughput

- Messages per second: >10,000 (theoretical)
- Actual usage:
  - Immediate on events (e.g., unknown card detected)
  - Every 45 seconds during copying
  - Every 3 minutes when idle
- Not a bottleneck

### Message Size

- Typical message: 200-500 bytes
- Maximum practical: 4KB
- ZeroMQ handles fragmentation automatically

## Error Handling

### Connection Failures

**Python Service Not Running**:
- Go: ZeroMQ queues messages internally, sends when service starts
- Python: Binds sockets on startup, ready immediately

**Socket Already Bound**:
- Python: Error on startup, service fails to start (requires restart)
- Go: Connects regardless of server state

**Send Failures**:
- Go: `DONTWAIT` flag means message dropped if queue full (logs warning)
- Python: Same behavior for button events

### Message Errors

**Invalid JSON**:
- Receiver: Log error, skip message, continue
- Sender: Should never happen (catch in development)

**Missing Required Fields**:
- Receiver: Use defaults, log warning
- Sender: Validation in code

**Out of Memory**:
- ZeroMQ: Internal high-water mark prevents memory exhaustion
- Default: 1000 messages queued per socket

## Security Considerations

### Socket Permissions

**File Permissions**: IPC endpoints are Unix socket files in `/var/lib/sdcard-manager/`

**Directory Permissions**: `0755` owned by `sdcard:sdcard`

**Access Control**:
- Both services run as `sdcard` user (Go) or `root` (Python, for GPIO)
- Only local processes can connect (IPC, not TCP)
- No remote access possible

### Message Validation

Both services validate:
- JSON syntax
- Message type field
- Field types
- Array bounds

No executable code in messages, only data.

### DoS Protection

**Risk**: Malicious process floods sockets

**Mitigation**:
- Service runs on isolated system (Raspberry Pi)
- No remote access to IPC endpoints
- High-water mark limits queue size (1000 messages)
- `DONTWAIT` flag prevents blocking on send

## Testing

### Manual Testing

```bash
# Start Python service
sudo systemctl start epaper-display

# Monitor logs
journalctl -u epaper-display -u sdcard-manager -f

# Test will show instant message delivery:
# [Go]    19:08:38.430 - Unknown card detected, triggering update
# [Go]    19:08:38.430 - Display update sent via ZeroMQ (elapsed: 0.5ms)
# [Python] 19:08:38.431 - Received message from Go
```

### Performance Testing

```bash
# Build and deploy
make build-arm
rsync -avz . pi@rpi:/tmp/sdcard-reader/
ssh pi@rpi "cd /tmp/sdcard-reader && sudo ./scripts/install.sh"

# Test unknown card detection latency
# Insert unknown SD card
# Display should update in <100ms
```

### Troubleshooting

**Symptom**: Messages not received

**Check**:
1. Are both services running? `systemctl status epaper-display sdcard-manager`
2. Are socket files created? `ls -l /var/lib/sdcard-manager/zmq-*`
3. Check logs for connection errors: `journalctl -u sdcard-manager -n 50`

**Symptom**: "Failed to bind socket"

**Cause**: Python service restarted before ZeroMQ cleanup completed

**Solution**: Wait 5 seconds between stop/start, or use `systemctl restart`

## Migration Notes

### Breaking Changes

- Unix socket path `/var/lib/sdcard-manager/epaper-display.sock` **no longer used**
- Display client constructor signature changed: `NewClient(ssdPath, logger)` returns `(*Client, error)`
- Must call `displayClient.Close()` for cleanup
- Must call `displayClient.StartButtonListener(ctx)` to receive button events

### Deployment

Both services must be updated together. No backward compatibility with Unix socket version.

### Dependencies

**Go**:
```bash
go get github.com/pebbe/zmq4
```

**Python**:
```bash
pip3 install pyzmq
```

**System**:
```bash
apt-get install libzmq5
```

## Future Enhancements

### Potential Improvements

**Request/Reply Pattern** (for commands needing responses):
- Could add REQ/REP sockets for synchronous operations
- Current PUSH/PULL is optimal for status updates

**Protocol Buffers**:
- More efficient than JSON
- Strongly typed
- Current JSON is sufficient (low frequency, small messages)

**Monitoring**:
- ZeroMQ has built-in socket monitoring
- Could track connection state, message counts, errors

**Current Implementation is Optimal** for this use case:
- Non-blocking prevents UI delays
- JSON is debuggable and language-agnostic
- IPC is secure and fast
- Simple architecture with only 2 socket pairs
