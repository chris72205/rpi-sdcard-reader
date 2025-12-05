package storage

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"github.com/chris72205/rpi-sdcard-reader/internal/database"
)

// CardInfo represents information about an SD card
type CardInfo struct {
	Label      string
	UUID       string
	MountPoint string
	Source     string // "file", "mapping", or "unknown"
}

// Identifier handles SD card identification
type Identifier struct {
	db              *database.DB
	labelFileName   string
}

// NewIdentifier creates a new SD card identifier
func NewIdentifier(db *database.DB, labelFileName string) *Identifier {
	return &Identifier{
		db:            db,
		labelFileName: labelFileName,
	}
}

// IdentifyCard identifies an SD card by label file or UUID mapping
func (id *Identifier) IdentifyCard(mountPoint string) (*CardInfo, error) {
	// Step 1: Check for label file
	labelPath := filepath.Join(mountPoint, id.labelFileName)
	if label, err := readLabelFile(labelPath); err == nil {
		// Get UUID for this card
		uuid, err := getBlockDeviceUUID(mountPoint)
		if err != nil {
			return nil, fmt.Errorf("failed to get UUID: %w", err)
		}

		return &CardInfo{
			Label:      label,
			UUID:       uuid,
			MountPoint: mountPoint,
			Source:     "file",
		}, nil
	}

	// Step 2: Get UUID and lookup in database
	uuid, err := getBlockDeviceUUID(mountPoint)
	if err != nil {
		return nil, fmt.Errorf("failed to get UUID: %w", err)
	}

	card, err := id.db.GetCardByUUID(uuid)
	if err != nil {
		return nil, fmt.Errorf("failed to query card by UUID: %w", err)
	}

	if card != nil {
		return &CardInfo{
			Label:      card.Label,
			UUID:       uuid,
			MountPoint: mountPoint,
			Source:     "mapping",
		}, nil
	}

	// Step 3: Unknown card
	return nil, fmt.Errorf("unknown SD card - no label file and no database mapping for UUID: %s", uuid)
}

// readLabelFile reads the card label from a file
func readLabelFile(path string) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}

	label := strings.TrimSpace(string(data))
	if label == "" {
		return "", fmt.Errorf("label file is empty")
	}

	return label, nil
}

// getBlockDeviceUUID gets the UUID of a block device by mount point
func getBlockDeviceUUID(mountPoint string) (string, error) {
	// Use findmnt to get the source device (use absolute path for systemd compatibility)
	cmd := exec.Command("/usr/bin/findmnt", "-n", "-o", "SOURCE", mountPoint)
	output, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("failed to find device: %w", err)
	}

	device := strings.TrimSpace(string(output))
	if device == "" {
		return "", fmt.Errorf("no device found for mount point: %s", mountPoint)
	}

	// Find blkid - try common paths (systemd services have restricted PATH)
	blkidPaths := []string{"/usr/sbin/blkid", "/sbin/blkid"}
	var blkidPath string
	for _, path := range blkidPaths {
		if _, err := os.Stat(path); err == nil {
			blkidPath = path
			break
		}
	}
	if blkidPath == "" {
		return "", fmt.Errorf("blkid not found in /usr/sbin or /sbin")
	}

	// Use blkid to get UUID
	cmd = exec.Command(blkidPath, "-s", "UUID", "-o", "value", device)
	output, err = cmd.Output()
	if err != nil {
		return "", fmt.Errorf("failed to get UUID for device %s: %w", device, err)
	}

	uuid := strings.TrimSpace(string(output))
	if uuid == "" {
		return "", fmt.Errorf("no UUID found for device: %s", device)
	}

	return uuid, nil
}

// CreateLabelFile creates a label file on an SD card
func CreateLabelFile(mountPoint, labelFileName, label string) error {
	labelPath := filepath.Join(mountPoint, labelFileName)

	if err := os.WriteFile(labelPath, []byte(label+"\n"), 0644); err != nil {
		return fmt.Errorf("failed to write label file: %w", err)
	}

	return nil
}
