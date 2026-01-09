from typing import Dict, Any, List, Tuple

from PySide6 import QtCore, QtGui, QtWidgets, QtCharts

from app_settings import BatteryThresholds


class HistoryChart(QtWidgets.QWidget):
    def __init__(self, title: str, unit: str, parent=None):
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.series = QtCharts.QLineSeries()
        self.chart = QtCharts.QChart()
        self.chart.addSeries(self.series)
        self.chart.legend().hide()
        self.chart.setBackgroundVisible(False)
        self.chart.setPlotAreaBackgroundVisible(False)

        self.axis_x = QtCharts.QValueAxis()
        self.axis_x.setTitleText("Hours")
        self.axis_x.setLabelFormat("%.1f")
        self.axis_y = QtCharts.QValueAxis()
        self.axis_y.setTitleText(unit)
        self.axis_y.setLabelFormat("%.1f")
        label_color = QtGui.QColor(220, 220, 220)
        self.axis_x.setLabelsColor(label_color)
        self.axis_y.setLabelsColor(label_color)
        self.axis_x.setTitleBrush(QtGui.QBrush(label_color))
        self.axis_y.setTitleBrush(QtGui.QBrush(label_color))

        self.chart.addAxis(self.axis_x, QtCore.Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, QtCore.Qt.AlignLeft)
        self.series.attachAxis(self.axis_x)
        self.series.attachAxis(self.axis_y)

        self.view = QtCharts.QChartView(self.chart)
        self.view.setRenderHint(QtGui.QPainter.Antialiasing)
        self.view.setStyleSheet("background: transparent;")

        layout = QtWidgets.QVBoxLayout(self)
        header = QtWidgets.QLabel(title)
        header.setObjectName("DetailHeader")
        layout.addWidget(header)
        layout.addWidget(self.view)

    def set_points(self, points: List[Tuple[float, float]]):
        self.series.clear()
        if not points:
            self.axis_x.setRange(0, 1)
            self.axis_y.setRange(0, 1)
            return

        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        for x, y in points:
            self.series.append(x, y)

        if min_x == max_x:
            max_x += 1.0
        if min_y == max_y:
            max_y += 1.0

        self.axis_x.setRange(min_x, max_x)
        self.axis_y.setRange(min_y, max_y)


class BatteryDetailDialog(QtWidgets.QDialog):
    thresholds_changed = QtCore.Signal(str, object)

    def __init__(self, batt_name: str, parent=None):
        super().__init__(parent)
        self.batt_name = batt_name
        self.setWindowTitle(f"{batt_name} Details")
        self.resize(900, 700)

        self.history_voltage = HistoryChart("Voltage History", "V")
        self.history_current = HistoryChart("Current History", "A")
        self.history_soc = HistoryChart("SOC History", "%")

        self.cells_chart = QtCharts.QChart()
        self.cells_chart.legend().hide()
        self.cells_chart.setBackgroundVisible(False)
        self.cells_series = QtCharts.QBarSeries()
        self.cells_chart.addSeries(self.cells_series)
        self.cells_axis_x = QtCharts.QBarCategoryAxis()
        self.cells_axis_y = QtCharts.QValueAxis()
        self.cells_axis_y.setTitleText("V")
        label_color = QtGui.QColor(220, 220, 220)
        self.cells_axis_x.setLabelsColor(label_color)
        self.cells_axis_y.setLabelsColor(label_color)
        self.cells_axis_x.setTitleBrush(QtGui.QBrush(label_color))
        self.cells_axis_y.setTitleBrush(QtGui.QBrush(label_color))
        self.cells_chart.addAxis(self.cells_axis_x, QtCore.Qt.AlignBottom)
        self.cells_chart.addAxis(self.cells_axis_y, QtCore.Qt.AlignLeft)
        self.cells_series.attachAxis(self.cells_axis_x)
        self.cells_series.attachAxis(self.cells_axis_y)
        self.cells_view = QtCharts.QChartView(self.cells_chart)
        self.cells_view.setRenderHint(QtGui.QPainter.Antialiasing)

        self.temp_list = QtWidgets.QListWidget()
        self.temp_list.setMinimumHeight(120)

        self._build_thresholds()

        tabs = QtWidgets.QTabWidget()
        history_tab = QtWidgets.QWidget()
        history_layout = QtWidgets.QVBoxLayout(history_tab)
        history_layout.addWidget(self.history_voltage)
        history_layout.addWidget(self.history_current)
        history_layout.addWidget(self.history_soc)

        cells_tab = QtWidgets.QWidget()
        cells_layout = QtWidgets.QVBoxLayout(cells_tab)
        cells_layout.addWidget(QtWidgets.QLabel("Cell Voltages"))
        cells_layout.addWidget(self.cells_view)

        temps_tab = QtWidgets.QWidget()
        temps_layout = QtWidgets.QVBoxLayout(temps_tab)
        temps_layout.addWidget(QtWidgets.QLabel("Temperature Sensors"))
        temps_layout.addWidget(self.temp_list)
        temps_layout.addWidget(self.thresholds_group)

        tabs.addTab(history_tab, "History")
        tabs.addTab(cells_tab, "Cells")
        tabs.addTab(temps_tab, "Alerts")

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)

    def _build_thresholds(self):
        self.thresholds_group = QtWidgets.QGroupBox("Alert Thresholds")
        form = QtWidgets.QFormLayout(self.thresholds_group)

        self.temp_enabled = QtWidgets.QCheckBox("Enable")
        self.temp_spin = QtWidgets.QDoubleSpinBox()
        self.temp_spin.setRange(-40.0, 120.0)
        self.temp_spin.setSuffix(" C")

        self.soc_enabled = QtWidgets.QCheckBox("Enable")
        self.soc_spin = QtWidgets.QDoubleSpinBox()
        self.soc_spin.setRange(0.0, 100.0)
        self.soc_spin.setSuffix(" %")

        self.vmin_enabled = QtWidgets.QCheckBox("Enable")
        self.vmin_spin = QtWidgets.QDoubleSpinBox()
        self.vmin_spin.setRange(0.0, 200.0)
        self.vmin_spin.setSuffix(" V")

        self.vmax_enabled = QtWidgets.QCheckBox("Enable")
        self.vmax_spin = QtWidgets.QDoubleSpinBox()
        self.vmax_spin.setRange(0.0, 200.0)
        self.vmax_spin.setSuffix(" V")

        temp_row = QtWidgets.QHBoxLayout()
        temp_row.addWidget(self.temp_enabled)
        temp_row.addWidget(self.temp_spin)
        soc_row = QtWidgets.QHBoxLayout()
        soc_row.addWidget(self.soc_enabled)
        soc_row.addWidget(self.soc_spin)
        vmin_row = QtWidgets.QHBoxLayout()
        vmin_row.addWidget(self.vmin_enabled)
        vmin_row.addWidget(self.vmin_spin)
        vmax_row = QtWidgets.QHBoxLayout()
        vmax_row.addWidget(self.vmax_enabled)
        vmax_row.addWidget(self.vmax_spin)

        form.addRow("Max Temp", temp_row)
        form.addRow("Min SOC", soc_row)
        form.addRow("Min Voltage", vmin_row)
        form.addRow("Max Voltage", vmax_row)

        apply_btn = QtWidgets.QPushButton("Apply Thresholds")
        apply_btn.clicked.connect(self._emit_thresholds)
        form.addRow("", apply_btn)

    def load_thresholds(self, thresholds: BatteryThresholds):
        self.temp_enabled.setChecked(thresholds.temp_max_enabled)
        self.temp_spin.setValue(thresholds.temp_max_c)
        self.soc_enabled.setChecked(thresholds.soc_min_enabled)
        self.soc_spin.setValue(thresholds.soc_min_pct)
        self.vmin_enabled.setChecked(thresholds.volt_min_enabled)
        self.vmin_spin.setValue(thresholds.volt_min_v)
        self.vmax_enabled.setChecked(thresholds.volt_max_enabled)
        self.vmax_spin.setValue(thresholds.volt_max_v)

    def _emit_thresholds(self):
        thresholds = BatteryThresholds(
            temp_max_enabled=self.temp_enabled.isChecked(),
            temp_max_c=self.temp_spin.value(),
            soc_min_enabled=self.soc_enabled.isChecked(),
            soc_min_pct=self.soc_spin.value(),
            volt_min_enabled=self.vmin_enabled.isChecked(),
            volt_min_v=self.vmin_spin.value(),
            volt_max_enabled=self.vmax_enabled.isChecked(),
            volt_max_v=self.vmax_spin.value(),
        )
        self.thresholds_changed.emit(self.batt_name, thresholds)

    def update_history(self, points: List[Tuple[float, float, float, float]]):
        if not points:
            self.history_voltage.set_points([])
            self.history_current.set_points([])
            self.history_soc.set_points([])
            return

        start_ts = points[0][0]
        voltage_points = []
        current_points = []
        soc_points = []
        for ts, v, a, soc in points:
            x = (ts - start_ts) / 3600.0
            voltage_points.append((x, v))
            current_points.append((x, a))
            soc_points.append((x, soc))

        self.history_voltage.set_points(voltage_points)
        self.history_current.set_points(current_points)
        self.history_soc.set_points(soc_points)

    def update_cells(self, cells: List[float]):
        self.cells_series.clear()
        if not cells:
            self.cells_axis_x.clear()
            self.cells_axis_y.setRange(0, 1)
            return

        bar_set = QtCharts.QBarSet("Cells")
        for v in cells:
            bar_set.append(v)
        self.cells_series.append(bar_set)
        labels = [f"C{i + 1}" for i in range(len(cells))]
        self.cells_axis_x.clear()
        self.cells_axis_x.append(labels)
        self.cells_axis_y.setRange(min(cells) * 0.98, max(cells) * 1.02)

    def update_temps(self, temps: List[float]):
        self.temp_list.clear()
        if not temps:
            self.temp_list.addItem("--")
            return
        for idx, t in enumerate(temps, start=1):
            self.temp_list.addItem(f"Sensor {idx}: {t:.1f} C")
