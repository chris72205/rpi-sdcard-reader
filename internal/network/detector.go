package network

import (
	"context"
	"net"
	"os/exec"
	"strings"
	"time"

	"github.com/chris72205/rpi-sdcard-reader/internal/config"
	"go.uber.org/zap"
)

// NetworkState represents the current network state
type NetworkState struct {
	Connected    bool
	Type         string // "wifi", "ethernet", "none"
	SSID         string // For WiFi
	IPAddress    string
	IsSafe       bool
	NASReachable bool
}

// Detector monitors network connectivity and safety
type Detector struct {
	cfg        *config.NetworkConfigFile
	logger     *zap.Logger
	stateChan  chan NetworkState
	lastState  NetworkState
}

// NewDetector creates a new network detector
func NewDetector(cfg *config.NetworkConfigFile, logger *zap.Logger) *Detector {
	return &Detector{
		cfg:       cfg,
		logger:    logger,
		stateChan: make(chan NetworkState, 10),
	}
}

// StateChannel returns the channel that receives network state updates
func (d *Detector) StateChannel() <-chan NetworkState {
	return d.stateChan
}

// Watch starts monitoring network state
func (d *Detector) Watch(ctx context.Context, checkInterval time.Duration) error {
	d.logger.Info("Starting network detector", zap.Duration("interval", checkInterval))

	ticker := time.NewTicker(checkInterval)
	defer ticker.Stop()

	// Check immediately on start
	d.check()

	for {
		select {
		case <-ctx.Done():
			d.logger.Info("Network detector stopped")
			close(d.stateChan)
			return nil

		case <-ticker.C:
			d.check()
		}
	}
}

// check performs a network state check
func (d *Detector) check() {
	state := d.detectState()

	// Only send update if state changed
	if d.stateChanged(state) {
		d.logger.Info("Network state changed",
			zap.Bool("connected", state.Connected),
			zap.String("type", state.Type),
			zap.String("ssid", state.SSID),
			zap.Bool("safe", state.IsSafe),
			zap.Bool("nas_reachable", state.NASReachable))

		d.lastState = state

		select {
		case d.stateChan <- state:
		case <-time.After(5 * time.Second):
			d.logger.Warn("Timeout sending network state to channel")
		}
	}
}

// detectState detects the current network state
func (d *Detector) detectState() NetworkState {
	state := NetworkState{
		Connected:    false,
		Type:         "none",
		IsSafe:       false,
		NASReachable: false,
	}

	// Check Ethernet first (preferred connection)
	if d.isEthernetConnected() {
		state.Connected = true
		state.Type = "ethernet"
		state.IsSafe = d.cfg.IsEthernetSafe()
		state.IPAddress = d.getInterfaceIPAddress("eth0")
	} else if ssid := d.getWiFiSSID(); ssid != "" {
		// Check WiFi if Ethernet not connected
		state.Connected = true
		state.Type = "wifi"
		state.SSID = ssid
		state.IsSafe = d.cfg.IsSafeNetwork(ssid)
		state.IPAddress = d.getInterfaceIPAddress("wlan0")
	}

	// Check if NAS is reachable (only if on safe network)
	if state.IsSafe {
		state.NASReachable = d.isNASReachable()
	}

	return state
}

// getWiFiSSID returns the current WiFi SSID or empty string
func (d *Detector) getWiFiSSID() string {
	// Try nmcli first (NetworkManager)
	cmd := exec.Command("nmcli", "-t", "-f", "active,ssid", "dev", "wifi")
	output, err := cmd.Output()
	if err == nil {
		lines := strings.Split(string(output), "\n")
		for _, line := range lines {
			parts := strings.Split(line, ":")
			if len(parts) == 2 && parts[0] == "yes" {
				return strings.TrimSpace(parts[1])
			}
		}
	}

	// Fallback: Try iwgetid
	cmd = exec.Command("iwgetid", "-r")
	output, err = cmd.Output()
	if err == nil {
		ssid := strings.TrimSpace(string(output))
		if ssid != "" {
			return ssid
		}
	}

	return ""
}

// isEthernetConnected checks if ethernet is connected
func (d *Detector) isEthernetConnected() bool {
	// Check if eth0 has an IP address
	cmd := exec.Command("ip", "addr", "show", "eth0")
	output, err := cmd.Output()
	if err != nil {
		return false
	}

	// Look for "inet " in the output (IPv4 address)
	return strings.Contains(string(output), "inet ")
}

// getInterfaceIPAddress returns the IP address for a specific network interface
func (d *Detector) getInterfaceIPAddress(interfaceName string) string {
	iface, err := net.InterfaceByName(interfaceName)
	if err != nil {
		return ""
	}

	addrs, err := iface.Addrs()
	if err != nil {
		return ""
	}

	for _, addr := range addrs {
		if ipnet, ok := addr.(*net.IPNet); ok && !ipnet.IP.IsLoopback() {
			if ipnet.IP.To4() != nil {
				return ipnet.IP.String()
			}
		}
	}

	return ""
}

// getIPAddress returns the primary IP address
func (d *Detector) getIPAddress() string {
	// Get all network interfaces
	addrs, err := net.InterfaceAddrs()
	if err != nil {
		return ""
	}

	for _, addr := range addrs {
		// Check if it's an IP address (not loopback)
		if ipnet, ok := addr.(*net.IPNet); ok && !ipnet.IP.IsLoopback() {
			if ipnet.IP.To4() != nil {
				return ipnet.IP.String()
			}
		}
	}

	return ""
}

// isNASReachable checks if the NAS is reachable
func (d *Detector) isNASReachable() bool {
	// Try to ping the NAS hostname
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	cmd := exec.CommandContext(ctx, "ping", "-c", "1", "-W", "2", d.cfg.NAS.Hostname)
	err := cmd.Run()
	if err != nil {
		return false
	}

	// Check if NAS mount point is accessible
	return d.isMountAccessible(d.cfg.NAS.MountPoint)
}

// isMountAccessible checks if a mount point is accessible
func (d *Detector) isMountAccessible(mountPoint string) bool {
	// Try to stat the mount point
	cmd := exec.Command("mountpoint", "-q", mountPoint)
	err := cmd.Run()
	return err == nil
}

// stateChanged checks if the network state has changed
func (d *Detector) stateChanged(newState NetworkState) bool {
	return d.lastState.Connected != newState.Connected ||
		d.lastState.Type != newState.Type ||
		d.lastState.SSID != newState.SSID ||
		d.lastState.IsSafe != newState.IsSafe ||
		d.lastState.NASReachable != newState.NASReachable
}

// GetCurrentState returns the current network state (synchronous check)
func (d *Detector) GetCurrentState() NetworkState {
	return d.detectState()
}

// FormatState returns a human-readable network status string
func FormatState(state NetworkState) string {
	if !state.Connected {
		return "Disconnected"
	}

	switch state.Type {
	case "wifi":
		return state.SSID
	case "ethernet":
		return "Ethernet"
	default:
		return "Connected"
	}
}
