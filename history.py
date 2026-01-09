from collections import deque
from typing import Deque, Tuple, List, Optional


class BatteryHistory:
    def __init__(self, max_hours: float = 8.0):
        self.max_seconds = max_hours * 3600.0
        self.points: Deque[Tuple[float, float, float, float, Optional[float]]] = deque()

    def add(self, ts: float, voltage: float, current: float, soc: float, temp_c: Optional[float] = None):
        self.points.append((ts, voltage, current, soc, temp_c))
        self._prune(ts)

    def _prune(self, now_ts: float):
        cutoff = now_ts - self.max_seconds
        while self.points and self.points[0][0] < cutoff:
            self.points.popleft()

    def series(self) -> List[Tuple[float, float, float, float, Optional[float]]]:
        return list(self.points)
