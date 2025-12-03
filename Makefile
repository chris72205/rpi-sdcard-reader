# Makefile for SD Card Manager

.PHONY: all deps test build build-arm clean deploy logs status help

# Configuration
APP_NAME := sdcard-manager
GO_FILES := $(shell find . -name '*.go' -type f)
VERSION := $(shell git describe --tags --always --dirty 2>/dev/null || echo "dev")
BUILD_TIME := $(shell date -u '+%Y-%m-%d_%H:%M:%S')
LDFLAGS := -X main.Version=$(VERSION) -X main.BuildTime=$(BUILD_TIME)

# Deployment
PI_HOST ?= raspberrypi.local
PI_USER ?= pi

all: test build

## deps: Install Go and Python dependencies
deps:
	@echo "Installing Go dependencies..."
	go mod download
	go mod verify
	@echo "Installing Python dependencies..."
	cd epaper-service && pip3 install -r requirements.txt

## test: Run all tests with coverage
test:
	@echo "Running tests..."
	go test -v -race -coverprofile=coverage.out ./...
	go tool cover -html=coverage.out -o coverage.html
	@echo "Coverage report generated: coverage.html"

## build: Build for current platform
build:
	@echo "Building $(APP_NAME) for current platform..."
	go build -ldflags "$(LDFLAGS)" -o bin/$(APP_NAME) ./cmd/sdcard-manager
	@echo "Build complete: bin/$(APP_NAME)"

## build-arm: Cross-compile for Raspberry Pi (ARM64)
build-arm:
	@echo "Building $(APP_NAME) for ARM64..."
	GOOS=linux GOARCH=arm64 go build -ldflags "$(LDFLAGS)" -o bin/$(APP_NAME)-arm64 ./cmd/sdcard-manager
	@echo "Build complete: bin/$(APP_NAME)-arm64"

## clean: Remove build artifacts
clean:
	@echo "Cleaning build artifacts..."
	rm -rf bin/ coverage.out coverage.html
	find . -name "*.tmp" -delete
	@echo "Clean complete"

## deploy: Build and deploy to Raspberry Pi
deploy: build-arm
	@echo "Deploying to $(PI_HOST)..."
	ssh $(PI_USER)@$(PI_HOST) "sudo systemctl stop sdcard-manager epaper-display || true"
	scp bin/$(APP_NAME)-arm64 $(PI_USER)@$(PI_HOST):/tmp/$(APP_NAME)
	scp -r epaper-service $(PI_USER)@$(PI_HOST):/tmp/
	scp -r systemd/*.service $(PI_USER)@$(PI_HOST):/tmp/
	scp scripts/install.sh $(PI_USER)@$(PI_HOST):/tmp/
	ssh $(PI_USER)@$(PI_HOST) "chmod +x /tmp/install.sh && sudo /tmp/install.sh"
	@echo "Deployment complete!"

## logs: Tail logs from Raspberry Pi services
logs:
	@echo "Tailing logs from $(PI_HOST)..."
	ssh $(PI_USER)@$(PI_HOST) "journalctl -u sdcard-manager -u epaper-display -f"

## status: Check service status on Raspberry Pi
status:
	@echo "Checking service status on $(PI_HOST)..."
	ssh $(PI_USER)@$(PI_HOST) "systemctl status sdcard-manager epaper-display"

## help: Show this help message
help:
	@echo "SD Card Manager - Makefile Commands"
	@echo ""
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@sed -n 's/^##//p' $(MAKEFILE_LIST) | column -t -s ':' | sed -e 's/^/ /'
