package config

import (
	"encoding/json"
	"fmt"
	"os"
	"sort"
)

// LoadNetworkConfig reads and parses the network configuration file
func LoadNetworkConfig(path string) (*NetworkConfigFile, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("failed to read network config file: %w", err)
	}

	var cfg NetworkConfigFile
	if err := json.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("failed to parse network config file: %w", err)
	}

	// Sort networks by priority
	sort.Slice(cfg.SafeNetworks, func(i, j int) bool {
		return cfg.SafeNetworks[i].Priority < cfg.SafeNetworks[j].Priority
	})

	return &cfg, nil
}

// IsSafeNetwork checks if the given network is in the safe list
func (nc *NetworkConfigFile) IsSafeNetwork(ssid string) bool {
	for _, network := range nc.SafeNetworks {
		if network.Type == "wifi" && network.SSID == ssid {
			return true
		}
	}
	return false
}

// IsEthernetSafe checks if ethernet is considered safe
func (nc *NetworkConfigFile) IsEthernetSafe() bool {
	for _, network := range nc.SafeNetworks {
		if network.Type == "ethernet" {
			return true
		}
	}
	return false
}

// GetHighestPriorityNetwork returns the safe network with the highest priority (lowest number)
func (nc *NetworkConfigFile) GetHighestPriorityNetwork() *SafeNetwork {
	if len(nc.SafeNetworks) == 0 {
		return nil
	}
	return &nc.SafeNetworks[0]
}
