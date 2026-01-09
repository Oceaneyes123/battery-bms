from PySide6 import QtCore, QtWidgets

from app_settings import Settings, parse_name_filters, format_name_filters


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(520, 360)
        self.settings = settings
        self._build()

    def _build(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        title = QtWidgets.QLabel("Settings")
        title.setObjectName("DialogTitle")
        subtitle = QtWidgets.QLabel("Scan and polling settings for discovering BMS devices.")
        subtitle.setObjectName("DialogSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        panel = QtWidgets.QFrame()
        panel.setObjectName("Panel")
        panel_layout = QtWidgets.QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(10)

        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignLeft)
        form.setFormAlignment(QtCore.Qt.AlignTop)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)

        self.scan_spin = QtWidgets.QSpinBox()
        self.scan_spin.setRange(3, 60)
        self.scan_spin.setValue(self.settings.scan_seconds)
        self.scan_spin.setSuffix(" s")

        self.filter_edit = QtWidgets.QLineEdit()
        self.filter_edit.setText(format_name_filters(self.settings.name_filters))
        self.filter_edit.setPlaceholderText("e.g. DP04, 100A")

        self.frame_spin = QtWidgets.QDoubleSpinBox()
        self.frame_spin.setRange(0.1, 5.0)
        self.frame_spin.setSingleStep(0.1)
        self.frame_spin.setValue(self.settings.frame_interval_s)
        self.frame_spin.setSuffix(" s")

        self.poll_spin = QtWidgets.QDoubleSpinBox()
        self.poll_spin.setRange(0.1, 10.0)
        self.poll_spin.setSingleStep(0.1)
        self.poll_spin.setValue(self.settings.poll_interval_s)
        self.poll_spin.setSuffix(" s")

        form.addRow("Scan duration", self.scan_spin)
        form.addRow("Name filters", self.filter_edit)
        form.addRow("Frame interval", self.frame_spin)
        form.addRow("Poll interval", self.poll_spin)

        panel_layout.addLayout(form)
        layout.addWidget(panel)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        layout.addWidget(buttons)
        ok_btn = buttons.button(QtWidgets.QDialogButtonBox.Ok)
        if ok_btn:
            ok_btn.setText("Save")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

    def apply_to(self, settings: Settings):
        settings.scan_seconds = int(self.scan_spin.value())
        settings.name_filters = parse_name_filters(self.filter_edit.text())
        settings.frame_interval_s = float(self.frame_spin.value())
        settings.poll_interval_s = float(self.poll_spin.value())
