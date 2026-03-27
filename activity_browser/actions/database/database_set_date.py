from datetime import datetime
from logging import getLogger

import bw2data as bd
from qtpy import QtCore, QtWidgets

from activity_browser import application
from activity_browser.actions.base import ABAction, exception_dialogs
from activity_browser.signals import signals
from activity_browser.ui.icons import qicons

log = getLogger(__name__)


class DatabaseSetDate(ABAction):
    """ABAction to set a timex date on a database."""

    icon = qicons.edit
    text = "Set Time-explicit date..."

    @staticmethod
    @exception_dialogs
    def run(db_name: str):
        if db_name not in bd.databases:
            raise Exception(f"Database '{db_name}' not found.")

        current = bd.databases[db_name].get("timex_date")

        dialog = DatabaseDateDialog(db_name, current, application.main_window)
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return

        value = dialog.get_value()
        db_meta = bd.databases[db_name]
        if value is None:
            db_meta.pop("timex_date", None)
        else:
            db_meta["timex_date"] = value
        bd.databases[db_name] = db_meta
        bd.databases.flush()
        signals.database.date_changed.emit(db_name)
        log.info(f"Set timex_date for '{db_name}' to {value}")


class DatabaseDateDialog(QtWidgets.QDialog):
    """Dialog to set a database date for TimEx."""

    def __init__(self, db_name: str, current_value=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Set Time-explicit Date: {db_name}")

        self.none_radio = QtWidgets.QRadioButton("Not set")
        self.dynamic_radio = QtWidgets.QRadioButton("Dynamic (foreground)")
        self.date_radio = QtWidgets.QRadioButton("Specific date")

        self.date_edit = QtWidgets.QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setDate(QtCore.QDate.currentDate())
        self.date_edit.setEnabled(False)

        self.date_radio.toggled.connect(self.date_edit.setEnabled)

        if current_value is None:
            self.none_radio.setChecked(True)
        elif current_value == "dynamic":
            self.dynamic_radio.setChecked(True)
        else:
            self.date_radio.setChecked(True)
            try:
                dt = datetime.fromisoformat(current_value) if isinstance(current_value, str) else current_value
                self.date_edit.setDate(QtCore.QDate(dt.year, dt.month, dt.day))
            except (ValueError, AttributeError):
                pass

        button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.none_radio)
        layout.addWidget(self.dynamic_radio)
        date_layout = QtWidgets.QHBoxLayout()
        date_layout.addWidget(self.date_radio)
        date_layout.addWidget(self.date_edit)
        date_layout.addStretch()
        layout.addLayout(date_layout)
        layout.addWidget(button_box)
        self.setLayout(layout)

    def get_value(self):
        if self.none_radio.isChecked():
            return None
        elif self.dynamic_radio.isChecked():
            return "dynamic"
        else:
            qd = self.date_edit.date()
            return datetime(qd.year(), qd.month(), qd.day()).isoformat()
