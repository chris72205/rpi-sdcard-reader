package config

import (
	"fmt"
	"os"
	"time"

	"gopkg.in/yaml.v3"
)

// Config holds all application configuration
type Config struct {
	App      AppConfig      `yaml:"app"`
	Storage  StorageConfig  `yaml:"storage"`
	Transfer TransferConfig `yaml:"transfer"`
	Network  NetworkConfig  `yaml:"network"`
	Display  DisplayConfig  `yaml:"display"`
	Cards    CardsConfig    `yaml:"cards"`
	Paths    PathsConfig    `yaml:"paths"`
}

// AppConfig holds application-level settings
type AppConfig struct {
	StateDir string `yaml:"state_dir"`
	LogLevel string `yaml:"log_level"`
}

// StorageConfig holds storage-related settings
type StorageConfig struct {
	SSDMount       string  `yaml:"ssd_mount"`
	NASMount       string  `yaml:"nas_mount"`
	SDCardBase     string  `yaml:"sd_card_base"`
	MinSSDSpaceGB  float64 `yaml:"min_ssd_space_gb"`
}

// TransferConfig holds transfer-related settings
type TransferConfig struct {
	BufferSizeMB     int  `yaml:"buffer_size_mb"`
	VerifyChecksums  bool `yaml:"verify_checksums"`
	RetryCount       int  `yaml:"retry_count"`
}

// NetworkConfig holds network detection settings
type NetworkConfig struct {
	ConfigFile            string `yaml:"config_file"`
	CheckIntervalSeconds  int    `yaml:"check_interval_seconds"`
}

// DisplayConfig holds display update settings
type DisplayConfig struct {
	SocketPath               string `yaml:"socket_path"`
	UpdateDuringCopySeconds  int    `yaml:"update_during_copy_seconds"`
	UpdateIdleSeconds        int    `yaml:"update_idle_seconds"`
}

// CardsConfig holds SD card identification settings
type CardsConfig struct {
	LabelFile    string `yaml:"label_file"`
	MappingFile  string `yaml:"mapping_file"`
}

// PathsConfig holds path pattern settings
type PathsConfig struct {
	SSDPattern  string `yaml:"ssd_pattern"`
	NASPattern  string `yaml:"nas_pattern"`
	DateFormat  string `yaml:"date_format"`
}

// NetworkConfigFile represents the network configuration JSON file
type NetworkConfigFile struct {
	SafeNetworks []SafeNetwork `json:"safe_networks"`
	NAS          NASConfig     `json:"nas"`
}

// SafeNetwork represents a trusted network
type SafeNetwork struct {
	Type      string `json:"type"`       // "wifi" or "ethernet"
	SSID      string `json:"ssid"`       // For WiFi
	Interface string `json:"interface"`  // For Ethernet
	Priority  int    `json:"priority"`
}

// NASConfig represents NAS connection details
type NASConfig struct {
	Hostname   string `json:"hostname"`
	Share      string `json:"share"`
	MountPoint string `json:"mount_point"`
}

// Load reads and parses the configuration file
func Load(path string) (*Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("failed to read config file: %w", err)
	}

	var cfg Config
	if err := yaml.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("failed to parse config file: %w", err)
	}

	// Validate configuration
	if err := cfg.Validate(); err != nil {
		return nil, fmt.Errorf("invalid configuration: %w", err)
	}

	return &cfg, nil
}

// Validate checks if the configuration is valid
func (c *Config) Validate() error {
	// Validate state directory
	if c.App.StateDir == "" {
		return fmt.Errorf("app.state_dir is required")
	}

	// Validate storage paths
	if c.Storage.SSDMount == "" {
		return fmt.Errorf("storage.ssd_mount is required")
	}
	if c.Storage.NASMount == "" {
		return fmt.Errorf("storage.nas_mount is required")
	}
	if c.Storage.SDCardBase == "" {
		return fmt.Errorf("storage.sd_card_base is required")
	}

	// Validate transfer settings
	if c.Transfer.BufferSizeMB <= 0 {
		return fmt.Errorf("transfer.buffer_size_mb must be positive")
	}
	if c.Transfer.RetryCount < 0 {
		return fmt.Errorf("transfer.retry_count cannot be negative")
	}

	// Validate network settings
	if c.Network.ConfigFile == "" {
		return fmt.Errorf("network.config_file is required")
	}
	if c.Network.CheckIntervalSeconds <= 0 {
		return fmt.Errorf("network.check_interval_seconds must be positive")
	}

	// Validate display settings
	if c.Display.SocketPath == "" {
		return fmt.Errorf("display.socket_path is required")
	}
	if c.Display.UpdateDuringCopySeconds <= 0 {
		return fmt.Errorf("display.update_during_copy_seconds must be positive")
	}
	if c.Display.UpdateIdleSeconds <= 0 {
		return fmt.Errorf("display.update_idle_seconds must be positive")
	}

	// Validate card settings
	if c.Cards.LabelFile == "" {
		return fmt.Errorf("cards.label_file is required")
	}
	if c.Cards.MappingFile == "" {
		return fmt.Errorf("cards.mapping_file is required")
	}

	// Validate path patterns
	if c.Paths.SSDPattern == "" {
		return fmt.Errorf("paths.ssd_pattern is required")
	}
	if c.Paths.NASPattern == "" {
		return fmt.Errorf("paths.nas_pattern is required")
	}
	if c.Paths.DateFormat == "" {
		return fmt.Errorf("paths.date_format is required")
	}

	return nil
}

// GetNetworkCheckInterval returns the network check interval as a Duration
func (c *Config) GetNetworkCheckInterval() time.Duration {
	return time.Duration(c.Network.CheckIntervalSeconds) * time.Second
}

// GetDisplayUpdateInterval returns the display update interval based on state
func (c *Config) GetDisplayUpdateInterval(isTransferring bool) time.Duration {
	if isTransferring {
		return time.Duration(c.Display.UpdateDuringCopySeconds) * time.Second
	}
	return time.Duration(c.Display.UpdateIdleSeconds) * time.Second
}

// GetBufferSize returns the transfer buffer size in bytes
func (c *Config) GetBufferSize() int {
	return c.Transfer.BufferSizeMB * 1024 * 1024
}
