from typing import Dict, Any, List, Tuple, Optional

from PySide6 import QtCore, QtGui, QtWidgets, QtCharts

from app_settings import BatteryThresholds


class HistoryChart(QtWidgets.QWidget):
    def __init__(self, title: str, unit: str, color: Optional[QtGui.QColor] = None, parent=None):
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.color = color or QtGui.QColor(230, 230, 230)
        self.upper_series = QtCharts.QSplineSeries()
        self.lower_series = QtCharts.QLineSeries()
        self.series = QtCharts.QAreaSeries(self.upper_series, self.lower_series)
        self.chart = QtCharts.QChart()
        self.chart.addSeries(self.series)
        self.chart.legend().hide()
        self.chart.setBackgroundVisible(False)
        self.chart.setPlotAreaBackgroundVisible(False)
        self.chart.setAnimationOptions(QtCharts.QChart.SeriesAnimations)

        pen = QtGui.QPen(self.color, 2.5)
        pen.setCapStyle(QtCore.Qt.RoundCap)
        self.series.setPen(pen)
        self.series.setBrush(self._series_brush(self.color))

        self.axis_x = QtCharts.QValueAxis()
        self.axis_x.setTitleText("Hours")
        self.axis_x.setLabelFormat("%.1f")
        self.axis_y = QtCharts.QValueAxis()
        self.axis_y.setTitleText(unit)
        self.axis_y.setLabelFormat("%.1f")
        label_color = QtGui.QColor(220, 220, 220)
        grid_color = QtGui.QColor(255, 255, 255, 18)
        minor_grid_color = QtGui.QColor(255, 255, 255, 10)
        self.axis_x.setLabelsColor(label_color)
        self.axis_y.setLabelsColor(label_color)
        self.axis_x.setTitleBrush(QtGui.QBrush(label_color))
        self.axis_y.setTitleBrush(QtGui.QBrush(label_color))
        self.axis_x.setLinePenColor(QtGui.QColor(255, 255, 255, 30))
        self.axis_y.setLinePenColor(QtGui.QColor(255, 255, 255, 30))
        self.axis_x.setGridLineColor(grid_color)
        self.axis_y.setGridLineColor(grid_color)
        self.axis_x.setMinorGridLineColor(minor_grid_color)
        self.axis_y.setMinorGridLineColor(minor_grid_color)
        self.axis_x.setMinorTickCount(1)
        self.axis_y.setMinorTickCount(1)

        self.chart.addAxis(self.axis_x, QtCore.Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, QtCore.Qt.AlignLeft)
        self.series.attachAxis(self.axis_x)
        self.series.attachAxis(self.axis_y)

        self.view = QtCharts.QChartView(self.chart)
        self.view.setRenderHint(QtGui.QPainter.Antialiasing)
        self.view.setStyleSheet("background: transparent;")
        self.view.setRubberBand(QtCharts.QChartView.RectangleRubberBand)

        layout = QtWidgets.QVBoxLayout(self)
        header = QtWidgets.QLabel(title)
        header.setObjectName("DetailHeader")
        layout.addWidget(header)
        layout.addWidget(self.view)

    @staticmethod
    def _series_brush(color: QtGui.QColor) -> QtGui.QBrush:
        top = QtGui.QColor(color)
        top.setAlpha(70)
        bottom = QtGui.QColor(color)
        bottom.setAlpha(0)
        grad = QtGui.QLinearGradient(0, 0, 0, 1)
        grad.setCoordinateMode(QtGui.QGradient.ObjectBoundingMode)
        grad.setColorAt(0.0, top)
        grad.setColorAt(1.0, bottom)
        return QtGui.QBrush(grad)

    def set_points(self, points: List[Tuple[float, float]], include_zero: bool = False):
        self.upper_series.clear()
        self.lower_series.clear()
        if not points:
            self.axis_x.setRange(0, 1)
            self.axis_y.setRange(0, 1)
            return

        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        if include_zero:
            min_y = min(min_y, 0.0)
            max_y = max(max_y, 0.0)

        if min_x == max_x:
            max_x += 1.0
        if min_y == max_y:
            max_y += 1.0

        pad_y = (max_y - min_y) * 0.06
        y0 = 0.0 if include_zero else min_y

        for x, y in points:
            self.upper_series.append(x, y)
            self.lower_series.append(x, y0)

        self.axis_x.setRange(min_x, max_x)
        self.axis_y.setRange(min_y - pad_y, max_y + pad_y)


class BatteryDetailDialog(QtWidgets.QDialog):
    thresholds_changed = QtCore.Signal(str, object, bool)

    def __init__(self, batt_name: str, parent=None):
        super().__init__(parent)
        self.batt_name = batt_name
        self.setWindowTitle(f"{batt_name} Details")
        self.resize(900, 700)

        self.history_voltage = HistoryChart("Voltage History", "V", QtGui.QColor(62, 189, 126))
        self.history_current = HistoryChart("Current History", "A", QtGui.QColor(236, 76, 94))
        self.history_soc = HistoryChart("SOC History", "%", QtGui.QColor(230, 230, 230))
        self.history_voltage.setMinimumHeight(240)
        self.history_current.setMinimumHeight(240)
        self.history_soc.setMinimumHeight(260)

        self.cells_chart = QtCharts.QChart()
        self.cells_chart.legend().hide()
        self.cells_chart.setBackgroundVisible(False)
        self.cells_series = QtCharts.QBarSeries()
        self.cells_chart.addSeries(self.cells_series)
        self.cells_series.setLabelsVisible(True)
        try:
            self.cells_series.setLabelsPrecision(3)
        except Exception:
            pass
        try:
            self.cells_series.setLabelsFormat("@value V")
            self.cells_series.setLabelsPosition(QtCharts.QAbstractBarSeries.LabelsCenter)
        except Exception:
            pass
        try:
            self.cells_series.setLabelsColor(QtGui.QColor(245, 245, 245))
        except Exception:
            pass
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
        self.cells_view.setStyleSheet("background: transparent;")

        self.temp_summary = QtWidgets.QLabel("--")
        self.temp_summary.setObjectName("Subtle")
        self.temp_summary.setWordWrap(True)

        self._build_thresholds()

        tabs = QtWidgets.QTabWidget()
        history_tab = QtWidgets.QWidget()
        history_layout = QtWidgets.QGridLayout(history_tab)
        history_layout.setSpacing(14)
        history_layout.addWidget(self.history_voltage, 0, 0)
        history_layout.addWidget(self.history_current, 0, 1)
        history_layout.addWidget(self.history_soc, 1, 0)

        temp_group = QtWidgets.QFrame()
        temp_group.setObjectName("Panel")
        temp_group_layout = QtWidgets.QVBoxLayout(temp_group)
        temp_group_layout.setContentsMargins(0, 0, 0, 0)
        temp_group_layout.setSpacing(10)
        self.history_temp = HistoryChart("Temperature History", "C", QtGui.QColor(255, 201, 71))
        self.history_temp.setMinimumHeight(260)
        temp_group_layout.addWidget(self.history_temp)
        temp_group_layout.addWidget(self.temp_summary)
        history_layout.addWidget(temp_group, 1, 1)

        cells_tab = QtWidgets.QWidget()
        cells_layout = QtWidgets.QVBoxLayout(cells_tab)
        cells_layout.addWidget(QtWidgets.QLabel("Cell Voltages"))
        cells_layout.addWidget(self.cells_view)

        temps_tab = QtWidgets.QWidget()
        temps_layout = QtWidgets.QVBoxLayout(temps_tab)
        thresholds_panel = QtWidgets.QFrame()
        thresholds_panel.setObjectName("Panel")
        thresholds_layout = QtWidgets.QVBoxLayout(thresholds_panel)
        thresholds_layout.setContentsMargins(0, 0, 0, 0)
        thresholds_layout.setSpacing(10)
        thresholds_layout.addWidget(self.thresholds_group)

        temps_layout.setSpacing(14)
        temps_layout.addWidget(thresholds_panel)

        tabs.addTab(history_tab, "History")
        tabs.addTab(cells_tab, "Cells")
        tabs.addTab(temps_tab, "Alerts")

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)

    def _build_thresholds(self):
        self.thresholds_group = QtWidgets.QGroupBox("Alert Thresholds")
        self.thresholds_group.setObjectName("ThresholdsGroup")
        self.thresholds_group.setFlat(True)
        outer = QtWidgets.QVBoxLayout(self.thresholds_group)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)

        info = QtWidgets.QLabel("Configure when to show alert notifications.")
        info.setObjectName("DialogSubtitle")
        info.setWordWrap(True)
        outer.addWidget(info)

        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        outer.addLayout(form)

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

        self.apply_all_toggle = QtWidgets.QCheckBox("Apply to all batteries (parallel)")
        form.addRow("", self.apply_all_toggle)

        apply_btn = QtWidgets.QPushButton("Apply Thresholds")
        apply_btn.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_DialogApplyButton))
        apply_btn.clicked.connect(self._emit_thresholds)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(apply_btn)
        outer.addLayout(btn_row)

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
        apply_to_all = bool(self.apply_all_toggle.isChecked())
        self.thresholds_changed.emit(self.batt_name, thresholds, apply_to_all)
        self.accept()

    def update_history(self, points: List[Tuple]):
        if not points:
            self.history_voltage.set_points([])
            self.history_current.set_points([])
            self.history_soc.set_points([])
            self.history_temp.set_points([])
            return

        start_ts = points[0][0]
        voltage_points = []
        current_points = []
        soc_points = []
        temp_points = []
        for row in points:
            ts, v, a, soc = row[0], row[1], row[2], row[3]
            t = row[4] if len(row) > 4 else None
            x = (ts - start_ts) / 3600.0
            voltage_points.append((x, v))
            current_points.append((x, abs(a)))
            soc_points.append((x, soc))
            if t is not None:
                temp_points.append((x, float(t)))

        self.history_voltage.set_points(voltage_points)
        self.history_current.set_points(current_points, include_zero=True)
        self.history_soc.set_points(soc_points)
        self.history_temp.set_points(temp_points)

    def update_cells(self, cells: List[float]):
        self.cells_series.clear()
        if not cells:
            self.cells_axis_x.clear()
            self.cells_axis_y.setRange(0, 1)
            return

        bar_set = QtCharts.QBarSet("Cells")
        bar_set.setColor(QtGui.QColor(62, 189, 126))
        try:
            bar_set.setLabelColor(QtGui.QColor(245, 245, 245))
        except Exception:
            pass
        for v in cells:
            bar_set.append(v)
        self.cells_series.append(bar_set)
        labels = [f"C{i + 1}" for i in range(len(cells))]
        self.cells_axis_x.clear()
        self.cells_axis_x.append(labels)
        self.cells_axis_y.setRange(min(cells) * 0.98, max(cells) * 1.02)

    def update_temps(self, temps: List[float]):
        if not temps:
            self.temp_summary.setText("Temperature sensors: --")
            return
        temp_str = " / ".join(f"{t:.1f} C" for t in temps)
        self.temp_summary.setText(f"Temperature sensors: {temp_str}")
