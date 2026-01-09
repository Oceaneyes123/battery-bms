import asyncio
import time
from dataclasses import dataclass
from typing import Optional, List, Callable, Dict, Any

from bleak import BleakScanner, BleakClient

from app_settings import Settings
from config import CHAR_NOTIFY, CHAR_WRITE, POLL_FRAMES
from bms_protocol import FrameAssembler, parse_frame, decode, classify_status, fmt_eta


@dataclass
class BatteryState:
    address: str
    name: str
    batt_name: str
    model: Optional[str] = None
    basic: Optional[dict] = None
    cells: Optional[List[float]] = None
    last_emit: float = 0.0


class BatteryClient:
    def __init__(
        self,
        state: BatteryState,
        settings: Settings,
        on_update: Callable[[Dict[str, Any]], None],
    ):
        self.state = state
        self.settings = settings
        self.assembler = FrameAssembler()
        self.on_update = on_update

    def _emit_update(self, status_text: Optional[str] = None, error: Optional[str] = None):
        now = time.time()
        if now - self.state.last_emit < 0.5:
            return
        self.state.last_emit = now

        payload: Dict[str, Any] = {
            "batt_name": self.state.batt_name,
            "name": self.state.name,
            "model": self.state.model,
        }

        if status_text:
            payload["status_text"] = status_text
        if error:
            payload["error"] = error

        b = self.state.basic
        if b:
            v = b["pack_v"]
            a = b["pack_a"]
            soc = b["soc"]
            rem_ah = b["rem_ah"]
            temps = b["temps_c"] or []

            power_w = v * a
            status = classify_status(a)

            eta = "--"
            if a < -0.15:
                drain_a = -a
                eta_h = rem_ah / drain_a if drain_a > 0 else 0
                eta = fmt_eta(eta_h)

            payload.update(
                {
                    "pack_v": v,
                    "pack_a": a,
                    "soc": soc,
                    "rem_ah": rem_ah,
                    "power_w": power_w,
                    "status": status,
                    "eta": eta,
                    "temps_c": temps,
                }
            )

        if self.state.cells:
            payload["cells"] = self.state.cells

        self.on_update(payload)

    def _on_notify(self, _, payload: bytearray):
        for frame in self.assembler.feed(bytes(payload)):
            parsed = parse_frame(frame)
            if not parsed:
                continue
            cmd, data = parsed
            info = decode(cmd, data)

            if info["type"] == "model":
                self.state.model = info["text"]
                self._emit_update()
            elif info["type"] == "basic":
                if "error" not in info:
                    self.state.basic = info
                    self._emit_update()
            elif info["type"] == "cells":
                if info["cells_v"]:
                    self.state.cells = info["cells_v"]
                    self._emit_update()

    async def run(self, stop_event: asyncio.Event):
        backoff_s = 2.0
        while not stop_event.is_set():
            client = None
            try:
                async with BleakClient(self.state.address, timeout=15) as client:
                    if not client.is_connected:
                        raise ConnectionError("Failed to connect")

                    self._emit_update(status_text="Connected")
                    await client.start_notify(CHAR_NOTIFY, self._on_notify)

                    backoff_s = 2.0
                    while not stop_event.is_set():
                        for f in POLL_FRAMES:
                            await client.write_gatt_char(CHAR_WRITE, f, response=False)
                            await asyncio.sleep(self.settings.frame_interval_s)
                        await asyncio.sleep(self.settings.poll_interval_s)
            except Exception as exc:
                self._emit_update(error=str(exc))
            finally:
                if client is not None:
                    try:
                        await client.stop_notify(CHAR_NOTIFY)
                    except Exception:
                        pass
                if stop_event.is_set():
                    break
                self._emit_update(status_text=f"Reconnecting in {backoff_s:.0f}s")
                await asyncio.sleep(backoff_s)
                backoff_s = min(backoff_s * 2.0, 60.0)


def matches_name(name: Optional[str], settings: Settings) -> bool:
    n = (name or "").lower()
    if not settings.name_filters:
        return True
    return any(s.lower() in n for s in settings.name_filters)


async def scan_batteries(settings: Settings, status_cb: Callable[[str], None]) -> List[BatteryState]:
    status_cb(f"Scanning for {settings.scan_seconds}s...")
    devices = await BleakScanner.discover(timeout=settings.scan_seconds)

    found = []
    for d in devices:
        if matches_name(d.name, settings):
            addr = d.address
            batt_name = f"BATT_{addr.replace(':', '')[-4:].upper()}"
            found.append(BatteryState(address=addr, name=d.name or "", batt_name=batt_name))

    uniq = {}
    for s in found:
        uniq[s.address] = s
    found = list(uniq.values())

    status_cb(f"Matching devices: {len(found)}")
    return found
