from PySide6 import QtWidgets

from app_settings import Settings, parse_name_filters, format_name_filters


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(420, 260)
        self.settings = settings
        self._build()

    def _build(self):
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.scan_spin = QtWidgets.QSpinBox()
        self.scan_spin.setRange(3, 60)
        self.scan_spin.setValue(self.settings.scan_seconds)

        self.filter_edit = QtWidgets.QLineEdit()
        self.filter_edit.setText(format_name_filters(self.settings.name_filters))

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

        form.addRow("Scan seconds", self.scan_spin)
        form.addRow("Name filters (comma)", self.filter_edit)
        form.addRow("Frame interval", self.frame_spin)
        form.addRow("Poll interval", self.poll_spin)

        layout.addLayout(form)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        layout.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

    def apply_to(self, settings: Settings):
        settings.scan_seconds = int(self.scan_spin.value())
        settings.name_filters = parse_name_filters(self.filter_edit.text())
        settings.frame_interval_s = float(self.frame_spin.value())
        settings.poll_interval_s = float(self.poll_spin.value())
