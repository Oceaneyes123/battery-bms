import time
from typing import Dict, Any, List

from PySide6 import QtGui, QtWidgets

from app_settings import Settings, BatteryThresholds
from history import BatteryHistory
from ui_detail import BatteryDetailDialog
from ui_settings import SettingsDialog
from ui_components import BatteryCard
from worker import BmsWorker


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BMS Dashboard")
        self.resize(1100, 720)

        self.settings = Settings()
        self.cards: List[BatteryCard] = []
        self.card_map: Dict[str, BatteryCard] = {}
        self.histories: Dict[str, BatteryHistory] = {}
        self.thresholds: Dict[str, BatteryThresholds] = {}
        self.last_alerts: Dict[str, Dict[str, float]] = {}
        self.detail_dialogs: Dict[str, BatteryDetailDialog] = {}
        self.worker = None
        self.tray = None

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(18)

        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Battery Monitor")
        title.setObjectName("Title")
        self.status_bar = QtWidgets.QLabel("Ready")
        self.status_bar.setObjectName("Status")
        settings_btn = QtWidgets.QPushButton("Settings")
        settings_btn.clicked.connect(self.open_settings)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(settings_btn)
        header.addWidget(self.status_bar)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.card_container = QtWidgets.QWidget()
        self.card_layout = QtWidgets.QGridLayout(self.card_container)
        self.card_layout.setSpacing(18)
        self.card_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll.setWidget(self.card_container)

        root.addLayout(header)
        root.addWidget(self.scroll)

        self._apply_style()
        self._init_tray()
        self.start_worker()

    def _apply_style(self):
        font = QtGui.QFont("Bahnschrift")
        font.setPointSize(10)
        self.setFont(font)

        self.setStyleSheet(
            """
            QMainWindow {
                background: #222222;
            }
            QLabel {
                color: #f3f3f3;
            }
            QLabel#Title {
                color: #ffffff;
                font-size: 26px;
                font-weight: 600;
            }
            QLabel#Status {
                color: #ffffff;
                padding: 6px 12px;
                background: #2a2a2a;
                border-radius: 12px;
            }
            QPushButton {
                background: #2f2f2f;
                color: #ffffff;
                padding: 6px 12px;
                border-radius: 10px;
                border: 1px solid #3d3d3d;
            }
            QPushButton:hover {
                background: #3a3a3a;
            }
            QFrame#Card {
                background: #2b2b2b;
                border-radius: 18px;
                border: 1px solid #3a3a3a;
                padding: 14px;
            }
            QLabel#CardTitle {
                color: #ffffff;
                font-size: 18px;
                font-weight: 600;
            }
            QLabel#Subtle {
                color: #c7c7c7;
                margin-bottom: 4px;
            }
            QLabel#Chip {
                background: #333333;
                color: #ffffff;
                padding: 8px 14px;
                border-radius: 14px;
                font-weight: 600;
            }
            QLabel#Pill {
                padding: 6px 12px;
                border-radius: 12px;
                background: #1f3b2b;
                color: #b9f2d2;
                font-weight: 600;
            }
            QLabel#Pill[variant="error"] {
                background: #3a1f23;
                color: #ffb3bd;
            }
            QLabel#Pill[variant="ok"] {
                background: #1f3b2b;
                color: #b9f2d2;
            }
            QScrollArea {
                background: transparent;
            }
            QScrollBar:vertical {
                width: 10px;
                background: transparent;
            }
            QScrollBar::handle:vertical {
                background: rgba(200, 200, 200, 0.4);
                border-radius: 5px;
                min-height: 40px;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox, QListWidget, QTabWidget::pane, QGroupBox {
                background: #2b2b2b;
                color: #ffffff;
                border: 1px solid #3a3a3a;
                border-radius: 8px;
            }
            QGroupBox {
                margin-top: 12px;
                padding: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 6px;
                color: #ffffff;
            }
            QCheckBox {
                color: #ffffff;
            }
            QTabBar::tab {
                background: #2b2b2b;
                color: #ffffff;
                padding: 6px 12px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
            }
            QTabBar::tab:selected {
                background: #3a3a3a;
            }
            """
        )

    def _init_tray(self):
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = self.style().standardIcon(QtWidgets.QStyle.SP_ComputerIcon)
        self.tray = QtWidgets.QSystemTrayIcon(icon, self)
        self.tray.setToolTip("BMS Dashboard")
        self.tray.show()

    def add_or_update(self, data: Dict[str, Any]):
        batt_name = data.get("batt_name")
        if not batt_name:
            return
        card = self.card_map.get(batt_name)
        if not card:
            card = BatteryCard(batt_name)
            card.clicked.connect(self.open_detail)
            self.cards.append(card)
            self.card_map[batt_name] = card
            self._reflow_cards()
        card.update_data(data)
        self._update_history(batt_name, data)
        self._update_detail_dialog(batt_name, data)
        self._check_alerts(batt_name, data)

    def update_status(self, message: str):
        self.status_bar.setText(message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_cards()

    def closeEvent(self, event):
        self.stop_worker()
        super().closeEvent(event)

    def _reflow_cards(self):
        while self.card_layout.count():
            item = self.card_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)

        width = self.card_container.width() or self.scroll.width()
        columns = max(1, width // 500)

        for idx, card in enumerate(self.cards):
            row = idx // columns
            col = idx % columns
            self.card_layout.addWidget(card, row, col)

    def start_worker(self):
        self.worker = BmsWorker(self.settings)
        self.worker.update_signal.connect(self.add_or_update)
        self.worker.status_signal.connect(self.update_status)
        self.worker.start()

    def stop_worker(self):
        if self.worker:
            self.worker.stop()
            self.worker.wait(2000)
            self.worker = None

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        dialog.setStyleSheet(self.styleSheet())
        if dialog.exec() == QtWidgets.QDialog.Accepted:
            dialog.apply_to(self.settings)
            self._reset_state()
            self.start_worker()

    def _reset_state(self):
        self.stop_worker()
        self.cards = []
        self.card_map = {}
        self.histories = {}
        self.thresholds = {}
        self.last_alerts = {}
        for dlg in self.detail_dialogs.values():
            dlg.close()
        self.detail_dialogs = {}
        self._reflow_cards()

    def open_detail(self, batt_name: str):
        dialog = self.detail_dialogs.get(batt_name)
        if not dialog:
            dialog = BatteryDetailDialog(batt_name, self)
            dialog.thresholds_changed.connect(self._on_thresholds_changed)
            dialog.setStyleSheet(self.styleSheet())
            self.detail_dialogs[batt_name] = dialog
        thresholds = self.thresholds.get(batt_name, BatteryThresholds())
        dialog.load_thresholds(thresholds)
        history = self.histories.get(batt_name)
        if history:
            dialog.update_history(history.series())
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _update_history(self, batt_name: str, data: Dict[str, Any]):
        if "pack_v" not in data or "pack_a" not in data or "soc" not in data:
            return
        history = self.histories.get(batt_name)
        if not history:
            history = BatteryHistory(max_hours=8.0)
            self.histories[batt_name] = history
        history.add(time.time(), data["pack_v"], data["pack_a"], data["soc"])

    def _update_detail_dialog(self, batt_name: str, data: Dict[str, Any]):
        dialog = self.detail_dialogs.get(batt_name)
        if not dialog:
            return
        history = self.histories.get(batt_name)
        if history:
            dialog.update_history(history.series())
        if "cells" in data:
            dialog.update_cells(data.get("cells") or [])
        if "temps_c" in data:
            dialog.update_temps(data.get("temps_c") or [])

    def _on_thresholds_changed(self, batt_name: str, thresholds: BatteryThresholds):
        self.thresholds[batt_name] = thresholds

    def _check_alerts(self, batt_name: str, data: Dict[str, Any]):
        thresholds = self.thresholds.get(batt_name)
        if not thresholds:
            return
        now = time.time()
        last = self.last_alerts.setdefault(batt_name, {})

        def should_alert(key: str, cooldown_s: float = 120.0):
            last_time = last.get(key, 0.0)
            if now - last_time >= cooldown_s:
                last[key] = now
                return True
            return False

        temps = data.get("temps_c") or []
        if thresholds.temp_max_enabled and temps:
            max_temp = max(temps)
            if max_temp >= thresholds.temp_max_c and should_alert("temp"):
                self._notify(batt_name, f"High temp: {max_temp:.1f} C")

        soc = data.get("soc")
        if thresholds.soc_min_enabled and soc is not None:
            if soc <= thresholds.soc_min_pct and should_alert("soc"):
                self._notify(batt_name, f"Low SOC: {soc:.0f}%")

        pack_v = data.get("pack_v")
        if thresholds.volt_min_enabled and pack_v is not None:
            if pack_v <= thresholds.volt_min_v and should_alert("volt_min"):
                self._notify(batt_name, f"Low voltage: {pack_v:.2f} V")

        if thresholds.volt_max_enabled and pack_v is not None:
            if pack_v >= thresholds.volt_max_v and should_alert("volt_max"):
                self._notify(batt_name, f"High voltage: {pack_v:.2f} V")

    def _notify(self, title: str, message: str):
        if self.tray:
            self.tray.showMessage(title, message)
        else:
            QtWidgets.QMessageBox.information(self, title, message)
