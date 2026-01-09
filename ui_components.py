from typing import Dict, Any

from PySide6 import QtCore, QtGui, QtWidgets


class SocGauge(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self.setMinimumSize(200, 200)
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)

    def sizeHint(self):
        return QtCore.QSize(200, 200)

    def minimumSizeHint(self):
        return QtCore.QSize(200, 200)

    def set_value(self, value: float):
        value = max(0.0, min(100.0, float(value)))
        if abs(self._value - value) < 0.1:
            return
        self._value = value
        self.update()

    def paintEvent(self, event):
        rect = self.rect().adjusted(10, 10, -10, -10)
        size = min(rect.width(), rect.height())
        rect = QtCore.QRectF(
            rect.center().x() - size / 2,
            rect.center().y() - size / 2,
            size,
            size,
        )

        start_angle = 225 * 16
        span_max = 270 * 16
        span_value = -int(span_max * (self._value / 100.0))

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        base_pen = QtGui.QPen(QtGui.QColor(60, 60, 60), 12)
        base_pen.setCapStyle(QtCore.Qt.RoundCap)
        painter.setPen(base_pen)
        painter.drawArc(rect, start_angle, -span_max)

        gradient = QtGui.QConicalGradient(rect.center(), -45)
        gradient.setColorAt(0.0, QtGui.QColor(62, 189, 126))
        gradient.setColorAt(0.5, QtGui.QColor(255, 201, 71))
        gradient.setColorAt(1.0, QtGui.QColor(236, 76, 94))

        value_pen = QtGui.QPen(QtGui.QBrush(gradient), 12)
        value_pen.setCapStyle(QtCore.Qt.RoundCap)
        painter.setPen(value_pen)
        painter.drawArc(rect, start_angle, span_value)

        painter.setPen(QtGui.QColor(245, 245, 245))
        font = painter.font()
        font.setPointSize(28)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect, QtCore.Qt.AlignCenter, f"{self._value:.0f}%")

        painter.end()


class BatteryCard(QtWidgets.QFrame):
    clicked = QtCore.Signal(str)

    def __init__(self, batt_name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumWidth(460)
        self._batt_name = batt_name

        self.batt_name_label = QtWidgets.QLabel(batt_name)
        self.batt_name_label.setObjectName("CardTitle")
        self.status_label = QtWidgets.QLabel("Connecting...")
        self.status_label.setObjectName("Pill")

        header = QtWidgets.QHBoxLayout()
        header.addWidget(self.batt_name_label)
        header.addStretch(1)
        header.addWidget(self.status_label)

        self.model_label = QtWidgets.QLabel("Model: --")
        self.model_label.setObjectName("Subtle")

        self.gauge = SocGauge()

        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addWidget(self.model_label)
        layout.addWidget(self.gauge, 0, QtCore.Qt.AlignHCenter)

        metrics = QtWidgets.QHBoxLayout()
        metrics.setSpacing(12)
        self.volt_value = QtWidgets.QLabel("0.00 V")
        self.current_value = QtWidgets.QLabel("0.00 A")
        volt_box = self._metric_box(self.volt_value, "Voltage")
        current_box = self._metric_box(self.current_value, "Current")
        metrics.addWidget(volt_box, 1)
        metrics.addWidget(current_box, 1)
        layout.addLayout(metrics)

        details = QtWidgets.QVBoxLayout()
        details.setSpacing(0)
        self.power_label = QtWidgets.QLabel("0.00 W")
        self.status_value = QtWidgets.QLabel("--")
        self.capacity_label = QtWidgets.QLabel("--")
        self.eta_label = QtWidgets.QLabel("--")
        self.temp_label = QtWidgets.QLabel("--")
        self.cells_label = QtWidgets.QLabel("--")
        self.cells_label.setWordWrap(True)
        details.addWidget(self._detail_row("Net Power", self.power_label))
        details.addWidget(self._detail_row("Battery Status", self.status_value))
        details.addWidget(self._detail_row("Remaining Capacity", self.capacity_label))
        details.addWidget(self._detail_row("Remaining Time", self.eta_label))
        details.addWidget(self._detail_row("Temperature", self.temp_label))
        details.addWidget(self._detail_row("Cells", self.cells_label))
        layout.addLayout(details)

    def _metric_box(self, value_label: QtWidgets.QLabel, label_text: str) -> QtWidgets.QFrame:
        box = QtWidgets.QFrame()
        box.setObjectName("MetricBox")
        layout = QtWidgets.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        value_label.setObjectName("MetricValue")
        label = QtWidgets.QLabel(label_text)
        label.setObjectName("MetricLabel")
        layout.addWidget(value_label)
        layout.addWidget(label)
        return box

    def _detail_row(self, label_text: str, value_label: QtWidgets.QLabel) -> QtWidgets.QFrame:
        row = QtWidgets.QFrame()
        row.setObjectName("DetailRow")
        layout = QtWidgets.QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        label = QtWidgets.QLabel(label_text)
        label.setObjectName("DetailLabel")
        value_label.setObjectName("DetailValue")
        value_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        layout.addWidget(label, 0)
        layout.addStretch(1)
        layout.addWidget(value_label, 1)
        return row

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.clicked.emit(self._batt_name)
        super().mousePressEvent(event)

    def update_data(self, data: Dict[str, Any]):
        if data.get("error"):
            self.status_label.setText("Error")
            self.status_label.setProperty("variant", "error")
            self.status_label.style().polish(self.status_label)
        elif data.get("status_text"):
            self.status_label.setText(data["status_text"])
            self.status_label.setProperty("variant", "ok")
            self.status_label.style().polish(self.status_label)

        model = data.get("model")
        if model:
            self.model_label.setText(f"Model: {model}")
        else:
            self.model_label.setText(f"Advertised: {data.get('name', '--')}")

        if "soc" in data:
            self.gauge.set_value(data["soc"])
        if "pack_v" in data:
            self.volt_value.setText(f"{data['pack_v']:.2f} V")
        if "pack_a" in data:
            self.current_value.setText(f"{data['pack_a']:.2f} A")
        if "power_w" in data:
            self.power_label.setText(f"{data['power_w']:.2f} W")
        if "status" in data:
            self.status_value.setText(data["status"])
        if "rem_ah" in data:
            self.capacity_label.setText(f"{data['rem_ah']:.2f} Ah")
        if "eta" in data:
            self.eta_label.setText(data["eta"])
        if "temps_c" in data:
            temps = data["temps_c"]
            if temps:
                temp_str = " / ".join(f"{t:.1f} C" for t in temps)
            else:
                temp_str = "--"
            self.temp_label.setText(temp_str)
        if "cells" in data:
            cells = data["cells"]
            cells_str = " | ".join(
                f"C{i + 1}:{v:.3f}V" for i, v in enumerate(cells)
            )
            self.cells_label.setText(cells_str or "--")
