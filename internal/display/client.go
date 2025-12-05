package display

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"time"

	"github.com/chris72205/rpi-sdcard-reader/internal/network"
	"github.com/chris72205/rpi-sdcard-reader/internal/state"
	"github.com/chris72205/rpi-sdcard-reader/internal/storage"
	"go.uber.org/zap"
)

// Client handles communication with the e-Paper display service
type Client struct {
	socketPath         string
	logger             *zap.Logger
	ssdPath            string
	buttonEventHandler ButtonEventHandler
	commandHandler     CommandHandler
}

// NewClient creates a new display client
func NewClient(socketPath, ssdPath string, logger *zap.Logger) *Client {
	return &Client{
		socketPath: socketPath,
		logger:     logger,
		ssdPath:    ssdPath,
	}
}

// SetHandlers configures the button event and command handlers
func (c *Client) SetHandlers(buttonHandler ButtonEventHandler, cmdHandler CommandHandler) {
	c.buttonEventHandler = buttonHandler
	c.commandHandler = cmdHandler
	c.logger.Info("Display client handlers configured")
}

// DisplayMessage represents a message sent to the display service
type DisplayMessage struct {
	Type      string                 `json:"type"`
	Timestamp string                 `json:"timestamp"`
	Data      map[string]interface{} `json:"data"`
}

// ProgressInfo represents file transfer progress
type ProgressInfo struct {
	Current     int   `json:"current"`
	Total       int   `json:"total"`
	BytesCopied int64 `json:"bytes_copied"`
	BytesTotal  int64 `json:"bytes_total"`
}

// Message types for bi-directional communication
const (
	MessageTypeStatusUpdate = "status_update"
	MessageTypeButtonEvent  = "button_event"
	MessageTypeCommand      = "command"
	MessageTypeResponse     = "response"
	MessageTypeError        = "error"
)

// ButtonEvent represents a button press from the display
type ButtonEvent struct {
	Type      string `json:"type"`
	Timestamp string `json:"timestamp"`
	Button    string `json:"button"`    // "button1", "button2", etc.
	Screen    string `json:"screen"`    // Current screen name
	Action    string `json:"action"`    // Action taken
	MessageID string `json:"message_id,omitempty"`
}

// Command represents a command from the display service
type Command struct {
	Type      string                 `json:"type"`
	Timestamp string                 `json:"timestamp"`
	Command   string                 `json:"command"` // e.g., "toggle_sync"
	Params    map[string]interface{} `json:"params"`
	MessageID string                 `json:"message_id"`
}

// Response represents a response to a command
type Response struct {
	Type      string                 `json:"type"`
	Timestamp string                 `json:"timestamp"`
	Success   bool                   `json:"success"`
	Result    map[string]interface{} `json:"result,omitempty"`
	Error     string                 `json:"error,omitempty"`
	MessageID string                 `json:"message_id"`
}

// ErrorMessage represents an error notification
type ErrorMessage struct {
	Type      string `json:"type"`
	Timestamp string `json:"timestamp"`
	Error     string `json:"error"`
	MessageID string `json:"message_id,omitempty"`
}

// ButtonEventHandler is called when a button event is received
type ButtonEventHandler func(event ButtonEvent)

// CommandHandler is called when a command is received and should return a response
type CommandHandler func(cmd Command) Response

// SendUpdate sends a status update to the display
func (c *Client) SendUpdate(operation, detail string, progress *state.TransferProgress, netState network.NetworkState, settings map[string]string) error {
	// Get current time
	now := time.Now()

	// Get SSD space
	ssdSpace, err := storage.GetFreeSpaceGB(c.ssdPath)
	if err != nil {
		c.logger.Warn("Failed to get SSD space", zap.Error(err))
		ssdSpace = 0
	}

	// Build message data
	data := map[string]interface{}{
		"time":           now.Format("15:04:05"),
		"operation":      operation,
		"operation_detail": detail,
		"ssd_space_gb":   ssdSpace,
		"ip_address":     netState.IPAddress,
		"network_status": network.FormatState(netState),
		"errors":         []string{},
	}

	// Add display_time_format setting if available
	if settings != nil {
		if timeFormat, ok := settings["display_time_format"]; ok {
			data["display_time_format"] = timeFormat
		}
	}

	// Add progress if available
	if progress != nil {
		data["progress"] = ProgressInfo{
			Current:     progress.FilesCopied,
			Total:       progress.TotalFiles,
			BytesCopied: progress.BytesCopied,
			BytesTotal:  progress.TotalBytes,
		}
	}

	// Build message
	msg := DisplayMessage{
		Type:      "status_update",
		Timestamp: now.Format(time.RFC3339),
		Data:      data,
	}

	// Send to socket
	return c.sendMessage(msg)
}

// sendMessage sends a message to the Unix socket and receives any queued messages
func (c *Client) sendMessage(msg DisplayMessage) error {
	// Marshal to JSON
	data, err := json.Marshal(msg)
	if err != nil {
		return fmt.Errorf("failed to marshal message: %w", err)
	}

	// Connect to Unix socket
	conn, err := net.DialTimeout("unix", c.socketPath, 2*time.Second)
	if err != nil {
		return fmt.Errorf("failed to connect to display socket: %w", err)
	}
	defer conn.Close()

	// Set write deadline
	conn.SetWriteDeadline(time.Now().Add(2 * time.Second))

	// Send data
	_, err = conn.Write(data)
	if err != nil {
		return fmt.Errorf("failed to write to socket: %w", err)
	}

	c.logger.Debug("Display update sent",
		zap.String("operation", msg.Data["operation"].(string)))

	// Receive any queued messages from Python service
	// Set read deadline for receiving responses (longer timeout for queued messages)
	conn.SetReadDeadline(time.Now().Add(3 * time.Second))

	// Read messages until connection closes or timeout
	decoder := json.NewDecoder(conn)
	for {
		var baseMsg map[string]interface{}
		err := decoder.Decode(&baseMsg)
		if err != nil {
			// EOF or timeout is expected - no more messages
			break
		}

		// Handle message based on type
		if msgType, ok := baseMsg["type"].(string); ok {
			c.handleIncomingMessage(msgType, baseMsg)
		}
	}

	return nil
}

// handleIncomingMessage processes messages received from the display service
func (c *Client) handleIncomingMessage(msgType string, data map[string]interface{}) {
	switch msgType {
	case MessageTypeButtonEvent:
		c.handleButtonEvent(data)
	case MessageTypeCommand:
		c.handleCommand(data)
	case MessageTypeError:
		c.handleError(data)
	default:
		c.logger.Warn("Received unknown message type from display",
			zap.String("type", msgType))
	}
}

// handleButtonEvent processes a button event
func (c *Client) handleButtonEvent(data map[string]interface{}) {
	// Parse button event
	jsonData, err := json.Marshal(data)
	if err != nil {
		c.logger.Error("Failed to marshal button event", zap.Error(err))
		return
	}

	var event ButtonEvent
	if err := json.Unmarshal(jsonData, &event); err != nil {
		c.logger.Error("Failed to unmarshal button event", zap.Error(err))
		return
	}

	c.logger.Info("Received button event",
		zap.String("button", event.Button),
		zap.String("screen", event.Screen),
		zap.String("action", event.Action))

	// Call handler if configured
	if c.buttonEventHandler != nil {
		c.buttonEventHandler(event)
	}
}

// handleCommand processes a command and sends a response
func (c *Client) handleCommand(data map[string]interface{}) {
	// Parse command
	jsonData, err := json.Marshal(data)
	if err != nil {
		c.logger.Error("Failed to marshal command", zap.Error(err))
		return
	}

	var cmd Command
	if err := json.Unmarshal(jsonData, &cmd); err != nil {
		c.logger.Error("Failed to unmarshal command", zap.Error(err))
		return
	}

	c.logger.Info("Received command",
		zap.String("command", cmd.Command),
		zap.String("message_id", cmd.MessageID))

	// Execute command if handler is configured
	if c.commandHandler != nil {
		response := c.commandHandler(cmd)
		// TODO: Send response back to Python service
		// For now, just log it
		c.logger.Debug("Command executed",
			zap.String("command", cmd.Command),
			zap.Bool("success", response.Success))
	} else {
		c.logger.Warn("No command handler configured")
	}
}

// handleError processes an error message
func (c *Client) handleError(data map[string]interface{}) {
	if errMsg, ok := data["error"].(string); ok {
		c.logger.Warn("Received error from display service",
			zap.String("error", errMsg))
	}
}

// UpdateLoop runs a periodic display update loop
func (c *Client) UpdateLoop(
	ctx context.Context,
	getOperation func() string,
	getDetail func() string,
	getProgress func() *state.TransferProgress,
	getNetworkState func() network.NetworkState,
	getSettings func() map[string]string,
	getUpdateInterval func() time.Duration,
) {
	c.logger.Info("Starting display update loop")

	// Send initial update
	c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState(), getSettings())

	ticker := time.NewTicker(1 * time.Second)
	defer ticker.Stop()

	lastUpdate := time.Now()

	for {
		select {
		case <-ctx.Done():
			c.logger.Info("Display update loop stopped")
			return

		case <-ticker.C:
			// Check if it's time for an update
			interval := getUpdateInterval()
			if time.Since(lastUpdate) >= interval {
				c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState(), getSettings())
				lastUpdate = time.Now()
			}
		}
	}
}

// sendUpdateSafe sends an update and logs errors instead of returning them
func (c *Client) sendUpdateSafe(operation, detail string, progress *state.TransferProgress, netState network.NetworkState, settings map[string]string) {
	if err := c.SendUpdate(operation, detail, progress, netState, settings); err != nil {
		c.logger.Warn("Failed to send display update", zap.Error(err))
	}
}
