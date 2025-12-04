#!/usr/bin/env python3
"""
Test script for e-Paper display service

Sends test messages to the display service via Unix socket.
"""

import socket
import json
import sys
import time


def send_message(socket_path, message):
    """Send a message to the display service"""
    try:
        # Connect to Unix socket
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(socket_path)

        # Send message
        sock.sendall(message.encode('utf-8'))

        sock.close()
        print(f"✓ Message sent successfully")
        return True

    except Exception as e:
        print(f"✗ Error sending message: {e}")
        return False


def test_idle():
    """Test idle status"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Idle",
            "operation_detail": "",
            "progress": None,
            "ssd_space_gb": 450.2,
            "ip_address": "192.168.1.100",
            "network_status": "WiFi: HomeNetwork-5G"
        }
    })

    print("\n=== Testing: Idle Status ===")
    return send_message('/var/run/epaper-display.sock', message)


def test_copying():
    """Test copying status with progress"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Copying files",
            "operation_detail": "SD: TrailCam-North → SSD",
            "progress": {
                "current": 145,
                "total": 320,
                "bytes_copied": 2147483648,
                "bytes_total": 4831838208
            },
            "ssd_space_gb": 423.1,
            "ip_address": "192.168.1.100",
            "network_status": "WiFi: HomeNetwork-5G"
        }
    })

    print("\n=== Testing: Copying Files (45% progress) ===")
    return send_message('/var/run/epaper-display.sock', message)


def test_waiting_network():
    """Test waiting for network status"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Waiting for network",
            "operation_detail": "Need HQ WiFi to sync",
            "progress": None,
            "ssd_space_gb": 398.5,
            "ip_address": "No network",
            "network_status": "Disconnected"
        }
    })

    print("\n=== Testing: Waiting for Network ===")
    return send_message('/var/run/epaper-display.sock', message)


def test_syncing():
    """Test syncing to NAS with progress"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Syncing to NAS",
            "operation_detail": "TrailCam-North → NAS",
            "progress": {
                "current": 520,
                "total": 2180,
                "bytes_copied": 3221225472,
                "bytes_total": 14680064000
            },
            "ssd_space_gb": 410.8,
            "ip_address": "192.168.1.100",
            "network_status": "WiFi: HQ-5G"
        }
    })

    print("\n=== Testing: Syncing to NAS (24% progress) ===")
    return send_message('/var/run/epaper-display.sock', message)


def test_error():
    """Test error status"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Error",
            "operation_detail": "Unknown SD card",
            "progress": None,
            "ssd_space_gb": 450.2,
            "ip_address": "192.168.1.100",
            "network_status": "WiFi: HomeNetwork-5G",
            "errors": ["SD card not labeled", "Insert labeled card"]
        }
    })

    print("\n=== Testing: Error Status ===")
    return send_message('/var/run/epaper-display.sock', message)


def test_complete():
    """Test completion status"""
    message = json.dumps({
        "type": "status_update",
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "data": {
            "time": time.strftime('%H:%M:%S'),
            "operation": "Complete",
            "operation_detail": "320 files transferred",
            "progress": None,
            "ssd_space_gb": 498.7,
            "ip_address": "192.168.1.100",
            "network_status": "WiFi: HQ-5G"
        }
    })

    print("\n=== Testing: Complete ===")
    return send_message('/var/run/epaper-display.sock', message)


def main():
    """Run all tests"""
    print("E-Paper Display Service Test Script")
    print("====================================")
    print("\nMake sure the epaper_server.py is running!")
    print("Run: sudo python3 epaper_server.py")
    print("\nPress Enter to continue...")
    input()

    tests = [
        ("Idle", test_idle),
        ("Copying", test_copying),
        ("Waiting Network", test_waiting_network),
        ("Syncing", test_syncing),
        ("Error", test_error),
        ("Complete", test_complete),
    ]

    results = []

    for name, test_func in tests:
        result = test_func()
        results.append((name, result))
        time.sleep(2)  # Wait between tests

    # Summary
    print("\n" + "="*50)
    print("TEST SUMMARY")
    print("="*50)
    for name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{name:20} {status}")

    passed = sum(1 for _, r in results if r)
    total = len(results)
    print(f"\nTotal: {passed}/{total} passed")

    if passed == total:
        print("\n✓ All tests passed!")
        return 0
    else:
        print(f"\n✗ {total - passed} test(s) failed")
        return 1


if __name__ == '__main__':
    sys.exit(main())
