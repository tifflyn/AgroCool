"""
AgroCool BioVault — USB Serial 3-Day Log Downloader (.json)
-----------------------------------------------------------
Pulls all locally stored LittleFS records from the ESP32 over the USB cable
WITHOUT rebooting the ESP32, automatically detects the ESP32 COM port,
back-calculates real wall-clock ISO-8601 timestamps from uptime_sec, and
saves a database-ready JSON array file (agrocool_log_YYYYMMDD_HHMMSS.json).

Requirements:
    pip install pyserial

Usage:
    py -3 download_log.py                # Auto-detects the ESP32 COM port
    py -3 download_log.py COM3           # Use a specific COM port
    py -3 download_log.py --clear        # Auto-detect & clear flash log after saving
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("Missing dependency: pyserial. Install it with:\n    py -3 -m pip install pyserial")
    sys.exit(1)

# Common USB-to-Serial vendor IDs used by ESP32 boards
# CP210x (Silicon Labs), CH340/CH9102 (WCH), FTDI, Espressif native USB
ESP32_USB_VIDS = {0x10C4, 0x1A86, 0x0403, 0x303A}
ESP32_KEYWORDS = (
    "cp210",
    "silicon labs",
    "ch340",
    "ch341",
    "ch9102",
    "wch",
    "ftdi",
    "ft232",
    "espressif",
    "esp32",
    "usb serial",
    "usb-serial",
    "uart",
)


def open_serial_no_reset(port: str, baud: int = 115200, timeout: float = 2.0) -> serial.Serial:
    """Open ESP32 serial port with DTR/RTS LOW so the ESP32 does NOT reboot."""
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = timeout
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def _port_priority(port_info) -> int:
    """Lower score = probed first. Skips Bluetooth virtual ports by ranking last."""
    desc = f"{port_info.description or ''} {port_info.manufacturer or ''} {port_info.hwid or ''}".lower()
    if "bluetooth" in desc:
        return 99
    if port_info.vid in ESP32_USB_VIDS:
        return 0
    if any(kw in desc for kw in ESP32_KEYWORDS):
        return 1
    return 2


def _probe_agrocool_port(port: str, baud: int) -> tuple[bool, str]:
    """Send log_status to verify an AgroCool BioVault ESP32 is on `port`."""
    try:
        ser = open_serial_no_reset(port, baud=baud, timeout=0.25)
    except serial.SerialException as exc:
        return False, f"busy/unavailable ({exc})"

    try:
        time.sleep(0.2)
        ser.reset_input_buffer()
        ser.write(b'{"cmd":"log_status"}\n')
        ser.flush()

        deadline = time.monotonic() + 1.8
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("{"):
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("log_status") is True or "crate_id" in msg:
                return True, "AgroCool ESP32 detected"
        return False, "no AgroCool response"
    finally:
        ser.close()


def auto_detect_port(baud: int) -> str:
    """Scan available serial ports and return the port connected to AgroCool ESP32."""
    ports = list(list_ports.comports())
    if not ports:
        print("ERROR: No serial (COM) ports found. Check your USB cable and ESP32 driver.")
        sys.exit(1)

    # Sort so likely ESP32 USB-UART bridges are checked first; ignore Bluetooth virtual ports
    candidates = [p for p in ports if _port_priority(p) < 99]
    if not candidates:
        candidates = ports
    candidates.sort(key=_port_priority)

    print("Auto-detecting AgroCool ESP32 port...")
    busy_ports = []
    for p in candidates:
        label = f"{p.device} ({p.description})" if p.description else p.device
        print(f"  Checking {label}...", end=" ", flush=True)
        ok, detail = _probe_agrocool_port(p.device, baud)
        print(detail)
        if ok:
            return p.device
        if detail.startswith("busy/"):
            busy_ports.append(p.device)

    print("\nERROR: Could not auto-detect AgroCool BioVault ESP32 on any COM port.")
    if busy_ports:
        print(
            f"Note: {', '.join(busy_ports)} could not be opened — close Arduino Serial Monitor "
            "or any other app using that port and try again."
        )
    print("You can also specify the port manually, e.g.:  py -3 download_log.py COM3")
    sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download AgroCool ESP32 local log as a JSON file.")
    parser.add_argument(
        "port",
        nargs="?",
        default=None,
        help="Serial COM port (optional — auto-detects ESP32 if omitted)",
    )
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--out", default="", help="Output .json filename (optional)")
    parser.add_argument("--clear", action="store_true", help="Clear ESP32 flash log after saving")
    args = parser.parse_args()

    port = args.port if args.port else auto_detect_port(args.baud)

    print(f"Connecting to {port} at {args.baud} baud (no-reset mode)...")
    try:
        ser = open_serial_no_reset(port, args.baud)
    except serial.SerialException as exc:
        print(f"ERROR: Could not open {port}: {exc}")
        print("Make sure Arduino Serial Monitor is closed before running this script.")
        sys.exit(1)

    try:
        time.sleep(0.25)
        ser.reset_input_buffer()

        # Request stored log dump over USB Serial
        ser.write(b'{"cmd":"dump_log"}\n')
        ser.flush()

        download_now = datetime.now().astimezone()
        now_boot_id = None
        now_uptime_sec = None
        expected_count = None
        started = False
        records = []

        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("{"):
                continue

            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            if msg.get("log_start") is True:
                started = True
                download_now = datetime.now().astimezone()
                now_boot_id = msg.get("now_boot_id")
                now_uptime_sec = msg.get("now_uptime_sec")
                expected_count = msg.get("count", 0)
                print(
                    f"ESP32 log dump started: {expected_count} record(s) "
                    f"(boot_id={now_boot_id}, uptime={now_uptime_sec}s)"
                )
                deadline = time.monotonic() + max(30.0, expected_count * 0.05)
                continue

            if not started:
                # Ignore normal 2-second live telemetry lines until log_start arrives
                continue

            if msg.get("log_end") is True:
                print(f"ESP32 log dump complete: received {len(records)} record(s).")
                break

            if msg.get("log_row") is True:
                rec_boot_id = msg.pop("boot_id", None)
                rec_uptime_sec = msg.pop("uptime_sec", None)
                msg.pop("log_row", None)

                # Back-calculate real wall-clock timestamp if record is from current power cycle
                if (
                    now_boot_id is not None
                    and now_uptime_sec is not None
                    and rec_boot_id == now_boot_id
                    and rec_uptime_sec is not None
                    and rec_uptime_sec <= now_uptime_sec
                ):
                    delta_sec = int(now_uptime_sec - rec_uptime_sec)
                    rec_time = download_now - timedelta(seconds=delta_sec)
                    recorded_at = rec_time.isoformat(timespec="seconds")
                else:
                    # Older boot session before a power loss (wall time unknown)
                    recorded_at = None

                # Build clean database-ready record with recorded_at first
                ordered = {
                    "recorded_at": recorded_at,
                    "uptime_sec": rec_uptime_sec,
                    **msg,
                }
                records.append(ordered)

        if not started:
            print("ERROR: Did not receive log_start from ESP32. Check firmware & COM port.")
            sys.exit(1)

        out_path = (
            Path(args.out)
            if args.out
            else Path(__file__).resolve().parent
            / f"agrocool_log_{download_now.strftime('%Y%m%d_%H%M%S')}.json"
        )
        out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
        print(f"Saved {len(records)} record(s) to: {out_path}")

        should_clear = args.clear
        if not should_clear and len(records) > 0:
            ans = input("Clear stored log on ESP32 now? [y/N]: ").strip().lower()
            should_clear = ans in ("y", "yes")

        if should_clear:
            ser.reset_input_buffer()
            ser.write(b'{"cmd":"clear_log"}\n')
            ser.flush()
            ack_line = ""
            ack_deadline = time.monotonic() + 3.0
            while time.monotonic() < ack_deadline:
                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line.startswith("{"):
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Skip normal live telemetry packets while waiting for the clear acknowledgement
                if "crate_id" in msg and not msg.get("ack") and not msg.get("log_cleared"):
                    continue
                ack_line = line
                break
            print(f"ESP32 clear response: {ack_line or 'sent (no distinct ACK seen within 3s)'}")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
