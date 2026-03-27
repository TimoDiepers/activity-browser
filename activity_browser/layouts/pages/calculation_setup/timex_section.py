from datetime import datetime
from logging import getLogger

import bw2data as bd
from qtpy import QtCore, QtWidgets

from activity_browser import signals

log = getLogger(__name__)


class TimexSection(QtWidgets.QWidget):
    """TimEx-specific configuration section for calculation setup page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.build_layout()
        signals.database.date_changed.connect(self._on_database_date_changed)

    def _on_database_date_changed(self, db_name: str):
        """Refresh database dates table when a database date changes externally."""
        if self.isVisible():
            self.sync()

    def build_layout(self):
        layout = QtWidgets.QVBoxLayout()
        layout.setContentsMargins(10, 5, 10, 5)

        # Starting datetime
        dt_layout = QtWidgets.QHBoxLayout()
        dt_layout.addWidget(QtWidgets.QLabel("Starting datetime:"))
        self.starting_datetime = QtWidgets.QDateTimeEdit(QtCore.QDateTime.currentDateTime())
        self.starting_datetime.setCalendarPopup(True)
        self.starting_datetime.setDisplayFormat("yyyy-MM-dd HH:mm")
        dt_layout.addWidget(self.starting_datetime)
        dt_layout.addStretch()
        layout.addLayout(dt_layout)

        # Database dates table
        layout.addWidget(QtWidgets.QLabel("Database Dates:"))
        self.db_dates_table = QtWidgets.QTableWidget(0, 3)
        self.db_dates_table.setHorizontalHeaderLabels(["Database", "Type", "Date"])
        self.db_dates_table.horizontalHeader().setStretchLastSection(True)
        self.db_dates_table.setMaximumHeight(200)
        layout.addWidget(self.db_dates_table)

        # Timeline configuration
        timeline_layout = QtWidgets.QHBoxLayout()
        timeline_layout.addWidget(QtWidgets.QLabel("Temporal grouping:"))
        self.temporal_grouping = QtWidgets.QComboBox()
        self.temporal_grouping.addItems(["year", "month", "day", "hour"])
        timeline_layout.addWidget(self.temporal_grouping)

        timeline_layout.addWidget(QtWidgets.QLabel("Interpolation:"))
        self.interpolation_type = QtWidgets.QComboBox()
        self.interpolation_type.addItems(["linear", "nearest"])
        timeline_layout.addWidget(self.interpolation_type)
        timeline_layout.addStretch()
        layout.addLayout(timeline_layout)

        # Advanced section (collapsible)
        self.advanced_group = QtWidgets.QGroupBox("Advanced")
        self.advanced_group.setCheckable(True)
        self.advanced_group.setChecked(False)
        adv_layout = QtWidgets.QHBoxLayout()

        adv_layout.addWidget(QtWidgets.QLabel("Cutoff:"))
        self.cutoff = QtWidgets.QDoubleSpinBox()
        self.cutoff.setDecimals(12)
        self.cutoff.setRange(0, 1)
        self.cutoff.setValue(1e-9)
        self.cutoff.setSingleStep(1e-9)
        adv_layout.addWidget(self.cutoff)

        adv_layout.addWidget(QtWidgets.QLabel("Max calc:"))
        self.max_calc = QtWidgets.QSpinBox()
        self.max_calc.setRange(1, 100000)
        self.max_calc.setValue(2000)
        adv_layout.addWidget(self.max_calc)

        adv_layout.addWidget(QtWidgets.QLabel("Traversal:"))
        self.graph_traversal = QtWidgets.QComboBox()
        self.graph_traversal.addItems(["priority", "bfs"])
        adv_layout.addWidget(self.graph_traversal)

        adv_layout.addStretch()
        self.advanced_group.setLayout(adv_layout)
        layout.addWidget(self.advanced_group)

        self.setLayout(layout)

    def sync(self):
        """Refresh the database dates table from current project databases."""
        self.db_dates_table.setRowCount(0)
        for name in sorted(bd.databases):
            row = self.db_dates_table.rowCount()
            self.db_dates_table.insertRow(row)

            # Database name (read-only)
            name_item = QtWidgets.QTableWidgetItem(name)
            name_item.setFlags(name_item.flags() & ~QtCore.Qt.ItemIsEditable)
            self.db_dates_table.setItem(row, 0, name_item)

            # Type combo
            type_combo = QtWidgets.QComboBox()
            type_combo.addItems(["Not Set", "Dynamic", "Date"])
            self.db_dates_table.setCellWidget(row, 1, type_combo)

            # Date edit
            date_edit = QtWidgets.QDateEdit()
            date_edit.setCalendarPopup(True)
            date_edit.setDisplayFormat("yyyy-MM-dd")
            date_edit.setDate(QtCore.QDate.currentDate())
            date_edit.setEnabled(False)
            self.db_dates_table.setCellWidget(row, 2, date_edit)

            # Connect type change to enable/disable date
            type_combo.currentTextChanged.connect(
                lambda text, de=date_edit: de.setEnabled(text == "Date")
            )

            # Pre-fill from database metadata
            stored = bd.databases[name].get("timex_date")
            if stored == "dynamic":
                type_combo.setCurrentText("Dynamic")
            elif stored is not None:
                type_combo.setCurrentText("Date")
                try:
                    dt = datetime.fromisoformat(stored) if isinstance(stored, str) else stored
                    date_edit.setDate(QtCore.QDate(dt.year, dt.month, dt.day))
                except (ValueError, AttributeError):
                    pass

    def get_database_dates(self) -> dict:
        """Return database dates dict for TimexLCA."""
        dates = {}
        for row in range(self.db_dates_table.rowCount()):
            name = self.db_dates_table.item(row, 0).text()
            type_combo = self.db_dates_table.cellWidget(row, 1)
            date_edit = self.db_dates_table.cellWidget(row, 2)

            type_text = type_combo.currentText()
            if type_text == "Dynamic":
                dates[name] = "dynamic"
            elif type_text == "Date":
                qd = date_edit.date()
                dates[name] = datetime(qd.year(), qd.month(), qd.day()).isoformat()
        return dates

    def get_config(self) -> dict:
        """Return all TimEx config as a dict."""
        qdt = self.starting_datetime.dateTime()
        starting = datetime(
            qdt.date().year(), qdt.date().month(), qdt.date().day(),
            qdt.time().hour(), qdt.time().minute()
        )
        return {
            "starting_datetime": starting,
            "database_dates": self.get_database_dates(),
            "temporal_grouping": self.temporal_grouping.currentText(),
            "interpolation_type": self.interpolation_type.currentText(),
            "cutoff": self.cutoff.value(),
            "max_calc": self.max_calc.value(),
            "graph_traversal": self.graph_traversal.currentText(),
        }

    def validate(self) -> str | None:
        """Validate the TimEx configuration. Returns error message or None."""
        dates = self.get_database_dates()
        if not dates:
            return "No database dates configured. At least one database must have a date."
        if "dynamic" not in dates.values():
            return "At least one database must be set to 'Dynamic'."
        return None
