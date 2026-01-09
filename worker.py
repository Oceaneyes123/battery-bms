import asyncio
from typing import Dict, Any

from PySide6 import QtCore

from app_settings import Settings
from bms_client import scan_batteries, BatteryClient


class BmsWorker(QtCore.QThread):
    update_signal = QtCore.Signal(object)
    status_signal = QtCore.Signal(str)

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.loop = None
        self.stop_event = None

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.stop_event = asyncio.Event()
        try:
            self.loop.run_until_complete(self._run())
        finally:
            self.loop.close()

    async def _run(self):
        def status_cb(msg: str):
            self.status_signal.emit(msg)

        states = await scan_batteries(self.settings, status_cb)
        if not states:
            self.status_signal.emit("No matching batteries found.")
            return

        self.status_signal.emit(f"Tracking {len(states)} battery(s).")

        clients = [BatteryClient(s, self.settings, self._emit_update) for s in states]
        tasks = [asyncio.create_task(c.run(self.stop_event)) for c in clients]

        await self.stop_event.wait()

        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _emit_update(self, payload: Dict[str, Any]):
        self.update_signal.emit(payload)

    def stop(self):
        if self.loop and self.stop_event:
            self.loop.call_soon_threadsafe(self.stop_event.set)
