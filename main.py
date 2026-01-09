"""
bms_multi_reader.py

Connects to MULTIPLE BMS batteries (BLE) at once:
- Scans for nearby devices
- Picks all devices whose name matches a pattern (default: "DP04" OR contains "100A")
- Connects to each device concurrently
- Polls 0x03/0x04/0x05
- Prints metrics per battery using: BATT_XXXX (last 4 of MAC)

Install:
  pip install -U bleak

Run:
  python bms_multi_reader.py
Stop:
  Ctrl+C

Notes:
- Make sure the phone app is NOT connected.
- If only 1 battery shows up, bring the 2nd closer / power-cycle its BMS, then rerun.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Optional, List

from bleak import BleakScanner, BleakClient


# ---------- Config ----------
SCAN_SECONDS = 10

# Match batteries by BLE advertised name (edit if needed)
NAME_MUST_CONTAIN_ANY = ["DP04", "100A"]  # will match if ANY of these substrings match (case-insensitive)

# Known UUIDs for your BMS family (JBD/Xiaoxiang style)
CHAR_NOTIFY = "0000ff01-0000-1000-8000-00805f9b34fb"
CHAR_WRITE  = "0000ff02-0000-1000-8000-00805f9b34fb"

POLL_FRAMES = [
    bytes.fromhex("DD A5 03 00 FF FD 77"),  # basic info
    bytes.fromhex("DD A5 04 00 FF FC 77"),  # cell voltages
    bytes.fromhex("DD A5 05 00 FF FB 77"),  # device string
]
# ---------------------------


def u16be(b: bytes) -> int:
    return (b[0] << 8) | b[1]

def s16be(b: bytes) -> int:
    v = u16be(b)
    return v - 65536 if v >= 32768 else v

def decode_prod_date(raw: int):
    year  = 2000 + ((raw >> 9) & 0x7F)
    month = (raw >> 5) & 0x0F
    day   = raw & 0x1F
    return year, month, day

def fmt_eta(hours: float) -> str:
    if hours <= 0 or hours != hours:
        return "--"
    total_minutes = int(round(hours * 60))
    h = total_minutes // 60
    m = total_minutes % 60
    if h >= 24:
        d = h // 24
        h2 = h % 24
        return f"{d}d {h2}h {m}m"
    return f"{h}h {m}m"

def classify_status(current_a: float, deadband_a: float = 0.15) -> str:
    if current_a > deadband_a:
        return "Charging"
    if current_a < -deadband_a:
        return "In Use (draining)"
    return "Standby"


class FrameAssembler:
    """
    Reassembles JBD frames: DD <cmd> <status> <len> <data...> <chk_hi><chk_lo> 77
    Also handles the occasional partial header glitch.
    """
    def __init__(self):
        self.buf = bytearray()

    def feed(self, chunk: bytes):
        self.buf.extend(chunk)
        frames = []

        while True:
            if not self.buf:
                break

            try:
                start = self.buf.index(0xDD)
            except ValueError:
                self.buf.clear()
                break

            if start > 0:
                del self.buf[:start]

            try:
                end77 = self.buf.index(0x77, 1)
            except ValueError:
                # resync if another DD appears
                try:
                    next_dd = self.buf.index(0xDD, 1)
                    del self.buf[:next_dd]
                except ValueError:
                    pass
                break

            # If another DD appears before 77, resync to that DD
            try:
                next_dd = self.buf.index(0xDD, 1)
                if next_dd < end77:
                    del self.buf[:next_dd]
                    continue
            except ValueError:
                pass

            frame = bytes(self.buf[: end77 + 1])
            del self.buf[: end77 + 1]
            frames.append(frame)

        return frames


def parse_frame(frame: bytes):
    if len(frame) < 8 or frame[0] != 0xDD or frame[-1] != 0x77:
        return None
    cmd = frame[1]
    ln = frame[3]
    data_end = 4 + ln
    if data_end + 2 > len(frame) - 1:
        return None
    data = frame[4:data_end]
    return cmd, data


def decode(cmd: int, data: bytes):
    if cmd == 0x05:
        return {"type": "model", "text": data.decode("ascii", errors="replace")}

    if cmd == 0x04:
        if len(data) % 2 != 0:
            return {"type": "cells", "cells_v": None}
        cells_mv = [u16be(data[i:i+2]) for i in range(0, len(data), 2)]
        return {"type": "cells", "cells_v": [mv / 1000.0 for mv in cells_mv]}

    if cmd == 0x03:
        if len(data) < 23:
            return {"type": "basic", "error": "too short"}

        pack_v = u16be(data[0:2]) / 100.0
        pack_a = s16be(data[2:4]) / 100.0  # +charge, -drain (typical)
        rem_ah = u16be(data[4:6]) / 100.0
        nom_ah = u16be(data[6:8]) / 100.0
        cycles = u16be(data[8:10])
        y, m, d = decode_prod_date(u16be(data[10:12]))

        version_raw = data[18]
        version = f"{(version_raw >> 4) & 0x0F}.{version_raw & 0x0F}"

        soc = data[19]
        cell_count = data[21]
        temp_sensors = data[22]

        temps_c = []
        idx = 23
        for _ in range(temp_sensors):
            if idx + 2 > len(data):
                break
            t_raw = u16be(data[idx:idx+2])
            idx += 2
            temps_c.append((t_raw / 10.0) - 273.15)

        return {
            "type": "basic",
            "pack_v": pack_v,
            "pack_a": pack_a,
            "soc": soc,
            "rem_ah": rem_ah,
            "nom_ah": nom_ah,
            "cycles": cycles,
            "prod_date": f"{y:04d}-{m:02d}-{d:02d}",
            "version": version,
            "cell_count": cell_count,
            "temps_c": temps_c,
        }

    return {"type": "other"}


@dataclass
class BatteryState:
    address: str
    name: str
    batt_name: str
    model: Optional[str] = None
    basic: Optional[dict] = None
    cells: Optional[List[float]] = None
    last_print: float = 0.0


class BatteryClient:
    def __init__(self, state: BatteryState):
        self.state = state
        self.assembler = FrameAssembler()

    def _print_metrics(self):
        now = time.time()
        if now - self.state.last_print < 0.8:
            return
        self.state.last_print = now

        b = self.state.basic
        if not b:
            return

        v = b["pack_v"]
        a = b["pack_a"]
        soc = b["soc"]
        rem_ah = b["rem_ah"]
        temps = b["temps_c"] or []
        temp_str = ", ".join(f"{t:.1f}°C" for t in temps) if temps else "--"

        power_w = v * a
        status = classify_status(a)

        eta = "--"
        if a < -0.15:
            drain_a = -a
            eta_h = rem_ah / drain_a if drain_a > 0 else 0
            eta = fmt_eta(eta_h)

        print(f"\n=== BMS Metrics ({self.state.batt_name}) ===")
        if self.state.model:
            print(f"Model: {self.state.model}")
        else:
            print(f"Advertised: {self.state.name}")
        print(f"Total Power (received - drain): {power_w:.2f} W")
        print(f"Battery Status: {status}")
        print(f"Remaining Battery Capacity: {rem_ah:.2f} Ah")
        print(f"Remaining Working Time: {eta}")
        print(f"Battery Temp: {temp_str}")
        print(f"Total Voltage: {v:.2f} V")
        print(f"Total Current: {a:.2f} A")
        print(f"Total Power: {power_w:.2f} W")
        print(f"SOC: {soc}%")

        if self.state.cells:
            cv = " | ".join(f"C{i+1}:{x:.3f}V" for i, x in enumerate(self.state.cells))
            print(f"Cells: {cv}")

    def _on_notify(self, _, payload: bytearray):
        for frame in self.assembler.feed(bytes(payload)):
            parsed = parse_frame(frame)
            if not parsed:
                continue
            cmd, data = parsed
            info = decode(cmd, data)

            if info["type"] == "model":
                self.state.model = info["text"]
                self._print_metrics()
            elif info["type"] == "basic":
                if "error" not in info:
                    self.state.basic = info
                    self._print_metrics()
            elif info["type"] == "cells":
                if info["cells_v"]:
                    self.state.cells = info["cells_v"]
                    self._print_metrics()

    async def run(self):
        async with BleakClient(self.state.address, timeout=15) as client:
            if not client.is_connected:
                print(f"[{self.state.batt_name}] Failed to connect.")
                return

            print(f"[{self.state.batt_name}] Connected ✅  ({self.state.address}, name={self.state.name!r})")
            await client.start_notify(CHAR_NOTIFY, self._on_notify)
            print(f"[{self.state.batt_name}] Notify started ✅")

            try:
                while True:
                    for f in POLL_FRAMES:
                        await client.write_gatt_char(CHAR_WRITE, f, response=False)
                        await asyncio.sleep(0.6)
                    await asyncio.sleep(1.5)
            finally:
                try:
                    await client.stop_notify(CHAR_NOTIFY)
                except Exception:
                    pass
                print(f"[{self.state.batt_name}] Stopped.")


def matches_name(name: Optional[str]) -> bool:
    n = (name or "").lower()
    if not NAME_MUST_CONTAIN_ANY:
        return True
    return any(s.lower() in n for s in NAME_MUST_CONTAIN_ANY)


async def scan_batteries() -> List[BatteryState]:
    print(f"[SCAN] Scanning for {SCAN_SECONDS}s ...")
    devices = await BleakScanner.discover(timeout=SCAN_SECONDS)

    found = []
    for d in devices:
        if matches_name(d.name):
            addr = d.address
            batt_name = f"BATT_{addr.replace(':','')[-4:].upper()}"
            found.append(BatteryState(address=addr, name=d.name or "", batt_name=batt_name))

    # de-dupe by address
    uniq = {}
    for s in found:
        uniq[s.address] = s
    found = list(uniq.values())

    print(f"[SCAN] Matching devices: {len(found)}")
    for s in found:
        print(f"  - {s.batt_name}: {s.name!r} @ {s.address}")

    return found


async def main():
    states = await scan_batteries()

    if not states:
        print("\nNo matching batteries found.")
        print("Tips:")
        print("- Make sure phone app is disconnected")
        print("- Move batteries closer")
        print("- Power-cycle the BMS and scan again")
        return

    # Run all found batteries concurrently
    clients = [BatteryClient(s) for s in states]
    await asyncio.gather(*(c.run() for c in clients))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
