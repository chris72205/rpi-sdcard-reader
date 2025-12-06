package display

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/chris72205/rpi-sdcard-reader/internal/network"
	"github.com/chris72205/rpi-sdcard-reader/internal/state"
	"github.com/chris72205/rpi-sdcard-reader/internal/storage"
	zmq "github.com/pebbe/zmq4"
	"go.uber.org/zap"
)

// Client handles communication with the e-Paper display service
type Client struct {
	pushSocket         *zmq.Socket   // For sending status updates to Python
	pullSocket         *zmq.Socket   // For receiving button events from Python
	logger             *zap.Logger
	ssdPath            string
	buttonEventHandler ButtonEventHandler
	commandHandler     CommandHandler
	updateTrigger      chan struct{} // Channel to trigger immediate display updates
}

// NewClient creates a new display client with ZeroMQ sockets
func NewClient(ssdPath string, logger *zap.Logger) (*Client, error) {
	// Create PUSH socket for sending status updates to Python
	pushSocket, err := zmq.NewSocket(zmq.PUSH)
	if err != nil {
		return nil, fmt.Errorf("failed to create push socket: %w", err)
	}

	// Connect to Python's PULL socket
	err = pushSocket.Connect("ipc:///var/lib/sdcard-manager/zmq-display-in")
	if err != nil {
		pushSocket.Close()
		return nil, fmt.Errorf("failed to connect push socket: %w", err)
	}

	// Create PULL socket for receiving button events from Python
	pullSocket, err := zmq.NewSocket(zmq.PULL)
	if err != nil {
		pushSocket.Close()
		return nil, fmt.Errorf("failed to create pull socket: %w", err)
	}

	// Connect to Python's PUSH socket
	err = pullSocket.Connect("ipc:///var/lib/sdcard-manager/zmq-display-out")
	if err != nil {
		pushSocket.Close()
		pullSocket.Close()
		return nil, fmt.Errorf("failed to connect pull socket: %w", err)
	}

	logger.Info("Display client initialized with ZeroMQ",
		zap.String("push_to", "ipc:///var/lib/sdcard-manager/zmq-display-in"),
		zap.String("pull_from", "ipc:///var/lib/sdcard-manager/zmq-display-out"))

	return &Client{
		pushSocket:    pushSocket,
		pullSocket:    pullSocket,
		logger:        logger,
		ssdPath:       ssdPath,
		updateTrigger: make(chan struct{}, 10), // Buffered channel for non-blocking triggers
	}, nil
}

// SetHandlers configures the button event and command handlers
func (c *Client) SetHandlers(buttonHandler ButtonEventHandler, cmdHandler CommandHandler) {
	c.buttonEventHandler = buttonHandler
	c.commandHandler = cmdHandler
	c.logger.Info("Display client handlers configured")
}

// TriggerUpdate triggers an immediate display update (non-blocking)
func (c *Client) TriggerUpdate() {
	select {
	case c.updateTrigger <- struct{}{}:
		c.logger.Info("Display update triggered")
	default:
		// Channel full, update will happen soon anyway
		c.logger.Warn("Display update trigger skipped (channel full)")
	}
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
func (c *Client) SendUpdate(operation, detail string, progress *state.TransferProgress, netState network.NetworkState, settings map[string]string, unknownCard *storage.UnknownCardInfo, knownCard *storage.CardInfo) error {
	// Get current time
	now := time.Now()

	// Get SSD space
	ssdSpace, err := storage.GetFreeSpaceGB(c.ssdPath)
	if err != nil {
		c.logger.Warn("Failed to get SSD space", zap.Error(err))
		ssdSpace = 0
	}

	// Get system (root partition) space
	systemSpace, err := storage.GetFreeSpaceGB("/")
	if err != nil {
		c.logger.Warn("Failed to get system space", zap.Error(err))
		systemSpace = 0
	}
	c.logger.Debug("System space calculated", zap.Float64("system_space_gb", systemSpace))

	// Build message data
	data := map[string]interface{}{
		"time":             now.Format("15:04:05"),
		"operation":        operation,
		"operation_detail": detail,
		"ssd_space_gb":     ssdSpace,
		"system_space_gb":  systemSpace,
		"ip_address":       netState.IPAddress,
		"network_status":   network.FormatState(netState),
		"errors":           []string{},
	}

	// Always include unknown_card field (null if no card, so Python clears state)
	if unknownCard != nil {
		data["unknown_card"] = map[string]interface{}{
			"uuid":        unknownCard.UUID,
			"mount_point": unknownCard.MountPoint,
			"total_gb":    unknownCard.TotalGB,
			"used_gb":     unknownCard.UsedGB,
		}
	} else {
		data["unknown_card"] = nil
	}

	// Always include known_card field (null if no card, so Python clears state)
	if knownCard != nil {
		data["known_card"] = map[string]interface{}{
			"label":       knownCard.Label,
			"uuid":        knownCard.UUID,
			"mount_point": knownCard.MountPoint,
			"total_gb":    knownCard.TotalGB,
			"used_gb":     knownCard.UsedGB,
		}
	} else {
		data["known_card"] = nil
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

// sendMessage sends a message via ZeroMQ (non-blocking, fire-and-forget)
func (c *Client) sendMessage(msg DisplayMessage) error {
	startTime := time.Now()

	// Marshal to JSON
	data, err := json.Marshal(msg)
	if err != nil {
		return fmt.Errorf("failed to marshal message: %w", err)
	}

	// Send non-blocking via PUSH socket
	// DONTWAIT flag ensures this never blocks - message is queued or dropped
	_, err = c.pushSocket.SendBytes(data, zmq.DONTWAIT)
	if err != nil {
		c.logger.Warn("Failed to send display update",
			zap.Error(err),
			zap.Duration("elapsed", time.Since(startTime)))
		return fmt.Errorf("failed to send to display: %w", err)
	}

	c.logger.Debug("Display update sent via ZeroMQ",
		zap.Duration("elapsed", time.Since(startTime)),
		zap.Any("ssd_space_gb", msg.Data["ssd_space_gb"]),
		zap.Any("system_space_gb", msg.Data["system_space_gb"]))

	return nil
}

// StartButtonListener starts a goroutine that listens for button events from Python
func (c *Client) StartButtonListener(ctx context.Context) {
	c.logger.Info("Starting button event listener goroutine")

	go func() {
		// Set receive timeout to allow checking context cancellation
		c.pullSocket.SetRcvtimeo(100 * time.Millisecond)

		for {
			select {
			case <-ctx.Done():
				c.logger.Info("Button listener stopped")
				return
			default:
				// Try to receive a message (non-blocking with timeout)
				data, err := c.pullSocket.RecvBytes(0)
				if err != nil {
					// Timeout or error - just continue
					// This is expected behavior when no messages are available
					continue
				}

				// Parse and handle the message
				var baseMsg map[string]interface{}
				if err := json.Unmarshal(data, &baseMsg); err != nil {
					c.logger.Error("Failed to unmarshal message from display",
						zap.Error(err))
					continue
				}

				c.handleIncomingMessage(baseMsg)
			}
		}
	}()
}

// Close cleans up ZeroMQ sockets
func (c *Client) Close() error {
	c.logger.Info("Closing display client sockets")

	var errs []error

	if c.pushSocket != nil {
		if err := c.pushSocket.Close(); err != nil {
			errs = append(errs, fmt.Errorf("failed to close push socket: %w", err))
		}
	}

	if c.pullSocket != nil {
		if err := c.pullSocket.Close(); err != nil {
			errs = append(errs, fmt.Errorf("failed to close pull socket: %w", err))
		}
	}

	if len(errs) > 0 {
		return fmt.Errorf("errors closing sockets: %v", errs)
	}

	return nil
}

// handleIncomingMessage processes messages received from the display service
func (c *Client) handleIncomingMessage(data map[string]interface{}) {
	msgType, ok := data["type"].(string)
	if !ok {
		c.logger.Warn("Received message without type field")
		return
	}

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
	getUnknownCard func() *storage.UnknownCardInfo,
	getKnownCard func() *storage.CardInfo,
) {
	c.logger.Info("Starting display update loop")

	// Send initial update
	c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState(), getSettings(), getUnknownCard(), getKnownCard())

	ticker := time.NewTicker(1 * time.Second)
	defer ticker.Stop()

	lastUpdate := time.Now()

	for {
		select {
		case <-ctx.Done():
			c.logger.Info("Display update loop stopped")
			return

		case <-c.updateTrigger:
			// Immediate update triggered by an event
			operation := getOperation()
			c.logger.Info("Processing triggered display update", zap.String("operation", operation))
			c.sendUpdateSafe(operation, getDetail(), getProgress(), getNetworkState(), getSettings(), getUnknownCard(), getKnownCard())
			lastUpdate = time.Now()

		case <-ticker.C:
			// Check if it's time for a periodic update
			interval := getUpdateInterval()
			if time.Since(lastUpdate) >= interval {
				c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState(), getSettings(), getUnknownCard(), getKnownCard())
				lastUpdate = time.Now()
			}
		}
	}
}

// sendUpdateSafe sends an update and logs errors instead of returning them
func (c *Client) sendUpdateSafe(operation, detail string, progress *state.TransferProgress, netState network.NetworkState, settings map[string]string, unknownCard *storage.UnknownCardInfo, knownCard *storage.CardInfo) {
	if err := c.SendUpdate(operation, detail, progress, netState, settings, unknownCard, knownCard); err != nil {
		c.logger.Warn("Failed to send display update", zap.Error(err))
	}
}
