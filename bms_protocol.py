def u16be(b: bytes) -> int:
    return (b[0] << 8) | b[1]


def s16be(b: bytes) -> int:
    v = u16be(b)
    return v - 65536 if v >= 32768 else v


def decode_prod_date(raw: int):
    year = 2000 + ((raw >> 9) & 0x7F)
    month = (raw >> 5) & 0x0F
    day = raw & 0x1F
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
        return "In Use"
    return "Standby"


class FrameAssembler:
    """
    Reassembles JBD frames: DD <cmd> <status> <len> <data...> <chk_hi><chk_lo> 77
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
                try:
                    next_dd = self.buf.index(0xDD, 1)
                    del self.buf[:next_dd]
                except ValueError:
                    pass
                break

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
        cells_mv = [u16be(data[i:i + 2]) for i in range(0, len(data), 2)]
        return {"type": "cells", "cells_v": [mv / 1000.0 for mv in cells_mv]}

    if cmd == 0x03:
        if len(data) < 23:
            return {"type": "basic", "error": "too short"}

        pack_v = u16be(data[0:2]) / 100.0
        pack_a = s16be(data[2:4]) / 100.0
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
            t_raw = u16be(data[idx:idx + 2])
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
