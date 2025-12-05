package storage

import (
	"crypto/rand"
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
	Source     string  // "file", "mapping", or "unknown"
	TotalGB    float64 // Total space in GB (0 if not calculated)
	UsedGB     float64 // Used space in GB (0 if not calculated)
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

// GenerateCardLabel generates a unique label for an unknown card
// Format: CAMERA-{random}-{uuid[:8]}
func GenerateCardLabel(uuid string) string {
	// Use first 8 chars of UUID
	uuidPrefix := uuid
	if len(uuid) > 8 {
		uuidPrefix = uuid[:8]
	}

	// Generate 4-character random string (lowercase alphanumeric)
	const charset = "abcdefghijklmnopqrstuvwxyz0123456789"
	randomBytes := make([]byte, 4)
	if _, err := rand.Read(randomBytes); err != nil {
		// Fallback to timestamp-based random if crypto/rand fails
		randomBytes = []byte{0x61, 0x62, 0x63, 0x64} // "abcd"
	}

	var randomStr strings.Builder
	for _, b := range randomBytes {
		randomStr.WriteByte(charset[int(b)%len(charset)])
	}

	return fmt.Sprintf("CAMERA-%s-%s", randomStr.String(), uuidPrefix)
}

// ConfigureUnknownCard configures an unknown card by creating label file and adding to database
func (id *Identifier) ConfigureUnknownCard(mountPoint, uuid string) (string, error) {
	// Generate unique label
	label := GenerateCardLabel(uuid)

	// Create label file on SD card
	if err := CreateLabelFile(mountPoint, id.labelFileName, label); err != nil {
		return "", fmt.Errorf("failed to create label file: %w", err)
	}

	// Card info will be added to database when ProcessCard is called
	// (via GetOrCreateCard in state manager)

	return label, nil
}
