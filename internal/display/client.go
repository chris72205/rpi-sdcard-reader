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
	socketPath string
	logger     *zap.Logger
	ssdPath    string
}

// NewClient creates a new display client
func NewClient(socketPath, ssdPath string, logger *zap.Logger) *Client {
	return &Client{
		socketPath: socketPath,
		logger:     logger,
		ssdPath:    ssdPath,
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

// SendUpdate sends a status update to the display
func (c *Client) SendUpdate(operation, detail string, progress *state.TransferProgress, netState network.NetworkState) error {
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

// sendMessage sends a message to the Unix socket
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

	return nil
}

// UpdateLoop runs a periodic display update loop
func (c *Client) UpdateLoop(
	ctx context.Context,
	getOperation func() string,
	getDetail func() string,
	getProgress func() *state.TransferProgress,
	getNetworkState func() network.NetworkState,
	getUpdateInterval func() time.Duration,
) {
	c.logger.Info("Starting display update loop")

	// Send initial update
	c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState())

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
				c.sendUpdateSafe(getOperation(), getDetail(), getProgress(), getNetworkState())
				lastUpdate = time.Now()
			}
		}
	}
}

// sendUpdateSafe sends an update and logs errors instead of returning them
func (c *Client) sendUpdateSafe(operation, detail string, progress *state.TransferProgress, netState network.NetworkState) {
	if err := c.SendUpdate(operation, detail, progress, netState); err != nil {
		c.logger.Warn("Failed to send display update", zap.Error(err))
	}
}
