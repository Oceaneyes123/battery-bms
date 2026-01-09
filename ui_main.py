import ctypes
import os
import sys
import time
from typing import Dict, Any, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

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
        self.global_thresholds: Optional[BatteryThresholds] = None
        self.last_alerts: Dict[str, Dict[str, float]] = {}
        self.detail_dialogs: Dict[str, BatteryDetailDialog] = {}
        self.worker = None
        self.tray = None
        self._status_flash_token = 0
        self._alert_mp3_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "audio", "alert.mp3"))
        self._mci_alias = "bms_alert"
        self._mci_ready = False
        self._init_alert_sound()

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
        self.refresh_btn = QtWidgets.QToolButton()
        self.refresh_btn.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_BrowserReload))
        self.refresh_btn.setToolTip("Rescan batteries")
        self.refresh_btn.clicked.connect(self.refresh_batteries)
        self.refresh_btn.setVisible(False)
        settings_btn = QtWidgets.QPushButton("Settings")
        settings_btn.clicked.connect(self.open_settings)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.refresh_btn)
        header.addWidget(settings_btn)
        header.addWidget(self.status_bar)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setAlignment(QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop)
        self.card_container = QtWidgets.QWidget()
        self.card_container.setMaximumWidth(1400)
        self.card_layout = QtWidgets.QGridLayout(self.card_container)
        self.card_layout.setSpacing(24)
        self.card_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll.setWidget(self.card_container)

        root.addLayout(header)
        root.addWidget(self.scroll)

        self._apply_style()
        self._init_tray()
        self.start_worker()

    def _init_alert_sound(self):
        if sys.platform != "win32":
            return
        if not os.path.exists(self._alert_mp3_path):
            return
        try:
            winmm = ctypes.WinDLL("winmm")
            mci_send = winmm.mciSendStringW
            mci_send.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
            mci_send.restype = ctypes.c_uint
            self._mci_send = mci_send
        except Exception:
            return

        self._mci_ready = self._mci_cmd(f'open "{self._alert_mp3_path}" type mpegvideo alias {self._mci_alias}')

    def _play_alert_sound(self):
        if not getattr(self, "_mci_ready", False):
            QtWidgets.QApplication.beep()
            return
        try:
            self._mci_cmd(f"stop {self._mci_alias}")
            self._mci_cmd(f"seek {self._mci_alias} to start")
            self._mci_cmd(f"play {self._mci_alias}")
        except Exception:
            QtWidgets.QApplication.beep()

    def _mci_cmd(self, cmd: str) -> bool:
        buf = ctypes.create_unicode_buffer(256)
        err = self._mci_send(cmd, buf, 256, None)
        return int(err) == 0

    def _apply_style(self):
        font = QtGui.QFont("Bahnschrift")
        font.setPointSize(10)
        self.setFont(font)

        self.setStyleSheet(
            """
            QMainWindow {
                background: #222222;
            }
            QDialog {
                background: #222222;
            }
            QLabel {
                color: #f3f3f3;
            }
            QLabel#Title {
                color: #ffffff;
                font-size: 30px;
                font-weight: 800;
            }
            QLabel#DialogTitle {
                color: #ffffff;
                font-size: 20px;
                font-weight: 800;
            }
            QLabel#DialogSubtitle {
                color: #9fa6b2;
                font-size: 12px;
                font-weight: 600;
            }
            QLabel#Status {
                color: #ffffff;
                padding: 8px 16px;
                background: rgba(255, 255, 255, 0.05);
                border-radius: 18px;
                border: 1px solid rgba(255, 255, 255, 0.10);
            }
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #ffffff;
                padding: 8px 18px;
                border-radius: 18px;
                border: 1px solid rgba(255, 255, 255, 0.12);
                font-weight: 600;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.10);
            }
            QToolButton {
                background: rgba(255, 255, 255, 0.06);
                color: #ffffff;
                padding: 6px 8px;
                border-radius: 18px;
                border: 1px solid rgba(255, 255, 255, 0.12);
                min-width: 36px;
                min-height: 36px;
            }
            QToolButton:hover {
                background: rgba(255, 255, 255, 0.10);
            }
            QFrame#Card {
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-top: 3px solid rgba(255, 255, 255, 0.14);
                border-radius: 24px;
                padding: 22px;
            }
            QFrame#Card:hover {
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-top: 3px solid rgba(255, 255, 255, 0.22);
            }
            QLabel#CardTitle {
                color: #ffffff;
                font-size: 20px;
                font-weight: 700;
            }
            QLabel#Subtle {
                color: #c7c7c7;
                margin-bottom: 4px;
            }
            QLabel#DetailHeader {
                color: #ffffff;
                font-size: 14px;
                font-weight: 700;
                padding: 2px 0;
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
            QFrame#MetricBox {
                background: rgba(255, 255, 255, 0.04);
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 18px;
                padding: 10px 14px;
            }
            QFrame#Panel {
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 18px;
                padding: 16px;
            }
            QLabel#MetricValue {
                color: #ffffff;
                font-size: 18px;
                font-weight: 800;
            }
            QLabel#MetricLabel {
                color: #9fa6b2;
                font-size: 12px;
                font-weight: 600;
            }
            QFrame#DetailRow {
                border-bottom: 1px solid rgba(255, 255, 255, 0.06);
                padding: 8px 0;
            }
            QLabel#DetailLabel {
                color: #9fa6b2;
                font-size: 12px;
                font-weight: 600;
            }
            QLabel#DetailValue {
                color: #ffffff;
                font-weight: 600;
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
                background: rgba(255, 255, 255, 0.03);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 14px;
            }
            QLineEdit {
                padding: 10px 12px;
            }
            QAbstractSpinBox {
                padding: 10px 12px;
                padding-right: 44px;
            }
            QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {
                subcontrol-origin: border;
                width: 32px;
                background: rgba(255, 255, 255, 0.04);
                border-left: 1px solid rgba(255, 255, 255, 0.08);
            }
            QAbstractSpinBox::up-button {
                subcontrol-position: top right;
                border-top-right-radius: 14px;
            }
            QAbstractSpinBox::down-button {
                subcontrol-position: bottom right;
                border-bottom-right-radius: 14px;
            }
            QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {
                background: rgba(255, 255, 255, 0.08);
            }
            QAbstractSpinBox::up-button:pressed, QAbstractSpinBox::down-button:pressed {
                background: rgba(255, 255, 255, 0.12);
            }
            QGroupBox {
                margin-top: 12px;
                padding: 10px;
            }
            QGroupBox#ThresholdsGroup {
                border: none;
                margin-top: 0px;
                padding: 0px;
            }
            QGroupBox#ThresholdsGroup::title {
                padding: 0px;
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
                background: rgba(255, 255, 255, 0.03);
                color: #ffffff;
                padding: 8px 14px;
                border-radius: 14px;
                border: 1px solid rgba(255, 255, 255, 0.10);
                margin-right: 6px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.18);
            }
            QDialogButtonBox {
                background: transparent;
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
            self.refresh_btn.setVisible(True)
        card.update_data(data)
        self._update_history(batt_name, data)
        self._update_detail_dialog(batt_name, data)
        self._check_alerts(batt_name, data)

    def update_status(self, message: str):
        self._status_flash_token += 1
        self.status_bar.setText(message)
        if (
            message.startswith("Matching devices:")
            or message.startswith("Tracking ")
            or message.startswith("No matching batteries found.")
        ):
            self.refresh_btn.setVisible(True)

    def flash_status(self, message: str, duration_ms: int = 2500):
        self._status_flash_token += 1
        token = self._status_flash_token
        prev = self.status_bar.text()
        self.status_bar.setText(message)

        def restore():
            if token == self._status_flash_token:
                self.status_bar.setText(prev)

        QtCore.QTimer.singleShot(duration_ms, restore)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_cards()

    def closeEvent(self, event):
        self.stop_worker()
        if getattr(self, "_mci_ready", False):
            try:
                self._mci_cmd(f"close {self._mci_alias}")
            except Exception:
                pass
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
            self.worker.wait(5000)
            self.worker = None

    def refresh_batteries(self):
        self.flash_status("Refreshing…")
        self._reset_devices(preserve_thresholds=True)
        self.start_worker()

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        dialog.setStyleSheet(self.styleSheet())
        if dialog.exec() == QtWidgets.QDialog.Accepted:
            dialog.apply_to(self.settings)
            self._reset_state()
            self.start_worker()

    def _reset_state(self):
        self._reset_devices(preserve_thresholds=False)

    def _reset_devices(self, preserve_thresholds: bool):
        self.stop_worker()
        self.cards = []
        self.card_map = {}
        self.histories = {}
        self.last_alerts = {}
        if not preserve_thresholds:
            self.thresholds = {}
            self.global_thresholds = None
        for dlg in self.detail_dialogs.values():
            dlg.close()
        self.detail_dialogs = {}
        self.refresh_btn.setVisible(False)
        self._reflow_cards()

    def open_detail(self, batt_name: str):
        dialog = self.detail_dialogs.get(batt_name)
        if not dialog:
            dialog = BatteryDetailDialog(batt_name, self)
            dialog.thresholds_changed.connect(self._on_thresholds_changed)
            dialog.setStyleSheet(self.styleSheet())
            self.detail_dialogs[batt_name] = dialog
        thresholds = self.thresholds.get(batt_name) or self.global_thresholds or BatteryThresholds()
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
        temp_c = None
        temps = data.get("temps_c") or []
        if temps:
            temp_c = max(temps)
        history.add(time.time(), data["pack_v"], data["pack_a"], data["soc"], temp_c=temp_c)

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

    def _on_thresholds_changed(self, batt_name: str, thresholds: BatteryThresholds, apply_to_all: bool):
        if apply_to_all:
            self.global_thresholds = thresholds
            for name in self.card_map.keys():
                self.thresholds[name] = thresholds
            self.flash_status("Alert thresholds updated for all batteries.")
            if self.tray:
                self.tray.showMessage("Thresholds Updated", "Applied to all batteries.")
        else:
            self.thresholds[batt_name] = thresholds
            self.flash_status(f"Alert thresholds updated for {batt_name}.")
            if self.tray:
                self.tray.showMessage("Thresholds Updated", f"Applied to {batt_name}.")

    def _check_alerts(self, batt_name: str, data: Dict[str, Any]):
        thresholds = self.thresholds.get(batt_name) or self.global_thresholds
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
        self._play_alert_sound()
        if self.tray:
            self.tray.showMessage(title, message)
        else:
            QtWidgets.QMessageBox.information(self, title, message)
