# Inter-Process Communication

## Overview

The Go application and Python service communicate via Unix domain sockets. This provides a fast, secure, and simple communication channel for status updates.

## Unix Domain Socket

### Why Unix Domain Sockets?

**Advantages**:
- Faster than TCP/IP (no network stack overhead)
- File system permissions for access control
- Automatic cleanup on process termination
- Simple message passing
- No network exposure

**Compared to alternatives**:
- **TCP/IP**: Unnecessary overhead for local communication
- **Shared Memory**: More complex, no built-in synchronization
- **Message Queue**: Overkill for simple status updates
- **DBus**: Additional dependency, more complex

### Socket Configuration

**Path**: `/var/run/epaper-display.sock`

**Permissions**: `0666` (read/write for all)

**Type**: Stream socket (`SOCK_STREAM`)

**Protocol**: JSON over stream

## Message Protocol

### Message Structure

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

#### status_update

Full status update sent periodically or on events.

**Fields**:
- `type`: Always `"status_update"`
- `timestamp`: ISO 8601 timestamp
- `data`: Status data object

**Data Object Fields**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `time` | string | No | Current time (HH:MM:SS) |
| `operation` | string | Yes | Current operation ("Idle", "Copying files", etc.) |
| `operation_detail` | string | No | Additional detail ("SD: Card-1 → SSD") |
| `progress` | object | No | Progress information (see below) |
| `ssd_space_gb` | number | No | Free space on SSD in GB |
| `ip_address` | string | No | Current IP address |
| `network_status` | string | No | Network status ("Home WiFi", "Disconnected") |
| `errors` | array | No | List of error messages |

**Progress Object**:

| Field | Type | Description |
|-------|------|-------------|
| `current` | number | Files completed |
| `total` | number | Total files |
| `bytes_copied` | number | Bytes transferred |
| `bytes_total` | number | Total bytes |

### Example Messages

**Idle State**:
```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T10:00:00Z",
  "data": {
    "time": "10:00:00",
    "operation": "Idle",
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

**Error State**:
```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T16:20:00Z",
  "data": {
    "operation": "Error",
    "operation_detail": "Unknown SD card",
    "ssd_space_gb": 423.1,
    "ip_address": "No network",
    "network_status": "Disconnected",
    "errors": ["SD card not labeled", "Insert labeled card"]
  }
}
```

## Communication Flow

### Server Side (Python)

```python
# 1. Create socket
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)

# 2. Bind to path
server.bind('/var/run/epaper-display.sock')
os.chmod('/var/run/epaper-display.sock', 0o666)

# 3. Listen for connections
server.listen(5)

# 4. Accept connections
while running:
    conn, _ = server.accept()

    # 5. Receive data
    data = conn.recv(4096)

    # 6. Parse JSON
    message = json.loads(data.decode('utf-8'))

    # 7. Process message
    handle_message(message)

    # 8. Close connection
    conn.close()
```

### Client Side (Go)

```go
// 1. Connect to socket
conn, err := net.DialTimeout("unix", "/var/run/epaper-display.sock", 2*time.Second)
if err != nil {
    return err
}
defer conn.Close()

// 2. Create message
msg := Message{
    Type:      "status_update",
    Timestamp: time.Now(),
    Data:      status,
}

// 3. Marshal to JSON
data, _ := json.Marshal(msg)

// 4. Send
_, err = conn.Write(data)

return err
```

## Error Handling

### Connection Failures

**Python Service Not Running**:
- Go: Log warning, continue without display updates
- Service: N/A

**Socket File Missing**:
- Go: Attempt connection, fail gracefully
- Python: Create socket on startup

**Permission Denied**:
- Go: Log error
- Python: Set socket permissions to 0666

### Message Errors

**Invalid JSON**:
- Python: Log error, ignore message, continue
- Go: Should never happen (catch in development)

**Missing Required Fields**:
- Python: Use defaults, log warning
- Go: Ensure all required fields sent

**Socket Buffer Full**:
- Go: Timeout after 2 seconds, log warning
- Python: Increase buffer size if needed

## Performance Characteristics

### Latency

- Typical message send: <1ms
- Socket connection: <1ms
- JSON serialization: <0.5ms
- Total latency: <5ms

### Throughput

- Messages per second: >1000 (if needed)
- Actual usage: ~1 per 45 seconds (copying) or 5 minutes (idle)
- Not a bottleneck

### Message Size

- Typical message: 200-500 bytes
- Maximum message: 4KB (recv buffer)
- Plenty of headroom

## Security Considerations

### Socket Permissions

**File**: `/var/run/epaper-display.sock`

**Permissions**: `0666` (readable/writable by all)

**Why**: Both Go and Python services need access
- Go runs as `sdcard` user
- Python runs as `sdcard` user with `gpio` group
- Same user, safe to allow access

**Alternative**: Use group permissions if stricter security needed

### Message Validation

Python service validates:
- JSON syntax
- Message type
- Field types
- Array bounds

No executable code in messages, only data.

### DoS Protection

**Risk**: Malicious process floods socket

**Mitigation**:
- Service runs on isolated system (Raspberry Pi)
- No remote access to socket
- Timeout on accept (1 second)
- Limited buffer size (4KB)

## Testing

### Manual Testing

```bash
# Start Python service
sudo systemctl start epaper-display

# Send test message
echo '{"type":"status_update","data":{"operation":"Test"}}' | nc -U /var/run/epaper-display.sock

# Check logs
journalctl -u epaper-display -f
```

### Automated Testing

```go
// Go unit test
func TestDisplayClient_SendUpdate(t *testing.T) {
    // Start mock server
    server := startMockDisplayServer(t)
    defer server.Close()

    // Send update
    client := display.NewClient(server.SocketPath())
    err := client.SendUpdate(DisplayStatus{
        Operation: "Test",
    })

    assert.NoError(t, err)
    assert.Equal(t, "Test", server.LastMessage().Data.Operation)
}
```

```python
# Python unit test
def test_message_handling():
    server = EPaperServer()

    message = json.dumps({
        "type": "status_update",
        "data": {"operation": "Test"}
    })

    server.handle_message(message)

    assert server.state['operation'] == 'Test'
```

## Future Extensions

### Bidirectional Communication

Currently one-way (Go → Python). Future enhancements:

**Python → Go**:
- Button events
- Display errors
- System status

**Implementation**:
- Go also creates Unix socket
- Python connects to send events
- Or use single bidirectional socket

### Alternative Protocols

**Protocol Buffers**:
- More efficient serialization
- Strongly typed
- More complex setup

**MessagePack**:
- Binary JSON alternative
- Smaller messages
- Good compromise

**Current JSON is sufficient** for this application due to:
- Low message frequency
- Small message sizes
- Easy debugging
- Good language support
