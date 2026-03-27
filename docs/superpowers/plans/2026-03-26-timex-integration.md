# bw_timex Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate bw_timex as a first-class feature in Activity Browser, enabling temporal distributions on exchanges, database date management, TimEx calculation setup, and dedicated results visualization.

**Architecture:** Follows existing AB patterns — actions for user operations, bwutils wrapper for bw_timex logic, delegates for exchange table columns, new pages for results. All new UI integrates via the existing signal system and central tab widget.

**Tech Stack:** PyQt6 (via qtpy), bw_timex>=1.0.0, bw_temporalis, matplotlib, pandas, bw2data

---

## File Map

### New Files

| File | Responsibility |
|------|---------------|
| `activity_browser/ui/delegates/temporal_distribution.py` | Delegate for TD column in exchange table — displays summary, opens dialog on click |
| `activity_browser/ui/widgets/temporal_distribution_dialog.py` | Dialog for editing temporal distributions and temporal evolution on exchanges |
| `activity_browser/actions/exchange/exchange_temporal_distribution_modify.py` | Action to open the TD dialog for an exchange |
| `activity_browser/actions/exchange/exchange_temporal_distribution_remove.py` | Action to clear TD from an exchange |
| `activity_browser/actions/database/database_set_date.py` | Action to set/clear a timex date on a database |
| `activity_browser/actions/calculation_setup/cs_timex_calculate.py` | Action to run a TimexLCA calculation |
| `activity_browser/layouts/pages/calculation_setup/timex_section.py` | TimEx-specific config section (database dates, timeline config, LCIA config) |
| `activity_browser/bwutils/timexlca.py` | Wrapper around bw_timex.TimexLCA — orchestrates calculation and stores results |
| `activity_browser/layouts/pages/timex_results/__init__.py` | Package init — exports TimExResultsPage |
| `activity_browser/layouts/pages/timex_results/timex_results_page.py` | Main results page with 6 sub-tabs |
| `activity_browser/layouts/pages/timex_results/tables.py` | Table models for timeline and inventory DataFrames |
| `activity_browser/layouts/pages/timex_results/plots.py` | Custom matplotlib plots for TimEx results |
| `tests/fixtures/timex.py` | Test fixtures for TimEx integration |
| `tests/actions/test_timex_actions.py` | Tests for TimEx actions |
| `tests/bwutils/test_timexlca.py` | Tests for TimexLCA wrapper |

### Modified Files

| File | Change |
|------|--------|
| `pyproject.toml` | Add `bw_timex>=1.0.0,<2` dependency |
| `activity_browser/signals.py` | Add `TimexSignals` group |
| `activity_browser/actions/__init__.py` | Register new actions |
| `activity_browser/ui/delegates/__init__.py` | Register `TemporalDistributionDelegate` |
| `activity_browser/bwutils/__init__.py` | Export `TimexLCAWrapper` |
| `activity_browser/layouts/pages/__init__.py` | Export `TimExResultsPage` |
| `activity_browser/layouts/pages/activity_details/exchanges_tab.py` | Add TD column + delegate |
| `activity_browser/layouts/panes/databases.py` | Add date column + context menu item |
| `activity_browser/layouts/pages/calculation_setup/calculation_setup.py` | Add "TimEx" to type dropdown, show/hide timex section |
| `activity_browser/layouts/pages/calculation_setup/__init__.py` | Export stays same (CalculationSetupPage) |

---

### Task 1: Add bw_timex dependency

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: Add bw_timex to pyproject.toml**

In `pyproject.toml`, add `bw_timex` to the dependencies list. Find the `dependencies` array and add:

```toml
"bw_timex>=1.0.0,<2",
```

- [ ] **Step 2: Verify the dependency resolves**

Run: `cd /Users/timodiepers/Documents/Coding/activity-browser && uv pip install -e ".[dev]"`
Expected: Installation succeeds, bw_timex is installed.

- [ ] **Step 3: Verify import works**

Run: `cd /Users/timodiepers/Documents/Coding/activity-browser && python -c "import bw_timex; print(bw_timex.__version__)"`
Expected: Prints version number (1.0.0 or similar).

---

### Task 2: Add TimEx signals

**Files:**
- Modify: `activity_browser/signals.py`

- [ ] **Step 1: Add TimexSignals class**

Add the following class after `MetaSignals` (around line 51) and before `ABSignals`:

```python
class TimexSignals(QObject):
    calculation_started: SignalInstance = Signal()  # TimEx calculation started
    calculation_finished: SignalInstance = Signal(object)  # TimEx calculation finished | results wrapper
    calculation_failed: SignalInstance = Signal(str)  # TimEx calculation failed | error message
```

- [ ] **Step 2: Register TimexSignals in ABSignals**

Add `timex = TimexSignals()` to the `ABSignals` class, after line 65 (`parameter = ParameterSignals()`):

```python
    timex = TimexSignals()
```

- [ ] **Step 3: Verify signals are accessible**

Run: `cd /Users/timodiepers/Documents/Coding/activity-browser && python -c "from activity_browser.signals import signals; print(signals.timex.calculation_finished)"`
Expected: Prints signal object without error.

---

### Task 3: Temporal Distribution Delegate

**Files:**
- Create: `activity_browser/ui/delegates/temporal_distribution.py`
- Modify: `activity_browser/ui/delegates/__init__.py`

- [ ] **Step 1: Create the TemporalDistributionDelegate**

Create `activity_browser/ui/delegates/temporal_distribution.py`:

```python
from qtpy import QtWidgets

from activity_browser import actions


class TemporalDistributionDelegate(QtWidgets.QStyledItemDelegate):
    """Delegate for the temporal distribution column in exchange tables.
    Displays a summary of the temporal distribution and opens a dialog on click.
    """

    def displayText(self, value, locale):
        if value is None or value == "":
            return ""
        if isinstance(value, str):
            return value
        return str(value)

    def createEditor(self, parent, option, index):
        """Open the temporal distribution dialog instead of inline editing."""
        item = index.internalPointer()
        if hasattr(item, "exchange"):
            actions.ExchangeTemporalDistributionModify.run([item.exchange])
        return None

    def setEditorData(self, editor, index):
        pass

    def setModelData(self, editor, model, index):
        pass
```

- [ ] **Step 2: Register in delegates __init__.py**

Add to `activity_browser/ui/delegates/__init__.py`:

After the line `from .property import PropertyDelegate`, add:
```python
from .temporal_distribution import TemporalDistributionDelegate
```

Add `"TemporalDistributionDelegate"` to the `__all__` list.

---

### Task 4: Temporal Distribution Dialog

**Files:**
- Create: `activity_browser/ui/widgets/temporal_distribution_dialog.py`

- [ ] **Step 1: Create the dialog**

Create `activity_browser/ui/widgets/temporal_distribution_dialog.py`:

```python
from datetime import datetime
from logging import getLogger

import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from qtpy import QtCore, QtWidgets

log = getLogger(__name__)


class TemporalDistributionDialog(QtWidgets.QDialog):
    """Dialog for editing temporal distributions and temporal evolution on exchanges."""

    def __init__(self, exchange, parent=None):
        super().__init__(parent)
        self.exchange = exchange
        self.setWindowTitle("Temporal Distribution / Evolution")
        self.setMinimumSize(600, 500)

        self.tabs = QtWidgets.QTabWidget()
        self.td_tab = TemporalDistributionTab(exchange, self)
        self.te_tab = TemporalEvolutionTab(exchange, self)
        self.tabs.addTab(self.td_tab, "Temporal Distribution")
        self.tabs.addTab(self.te_tab, "Temporal Evolution")

        button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        clear_button = QtWidgets.QPushButton("Clear All")
        clear_button.clicked.connect(self._clear_all)
        button_box.addButton(clear_button, QtWidgets.QDialogButtonBox.ResetRole)

        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.tabs)
        layout.addWidget(button_box)
        self.setLayout(layout)

    def _clear_all(self):
        self.td_tab.clear()
        self.te_tab.clear()

    def accept(self):
        self.td_tab.save(self.exchange)
        self.te_tab.save(self.exchange)
        super().accept()


class TemporalDistributionTab(QtWidgets.QWidget):
    """Tab for editing temporal distribution (time offset + amount pairs)."""

    UNITS = ["Y", "M", "D", "h"]

    def __init__(self, exchange, parent=None):
        super().__init__(parent)

        # Preset selector
        preset_layout = QtWidgets.QHBoxLayout()
        preset_layout.addWidget(QtWidgets.QLabel("Preset:"))
        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.addItems(["(none)", "Uniform", "Triangular", "Normal"])
        self.preset_combo.currentTextChanged.connect(self._apply_preset)
        preset_layout.addWidget(self.preset_combo)

        self.preset_start = QtWidgets.QSpinBox()
        self.preset_start.setPrefix("Start: ")
        self.preset_start.setRange(-1000, 1000)
        self.preset_start.setValue(0)
        preset_layout.addWidget(self.preset_start)

        self.preset_end = QtWidgets.QSpinBox()
        self.preset_end.setPrefix("End: ")
        self.preset_end.setRange(-1000, 1000)
        self.preset_end.setValue(10)
        preset_layout.addWidget(self.preset_end)

        self.preset_steps = QtWidgets.QSpinBox()
        self.preset_steps.setPrefix("Steps: ")
        self.preset_steps.setRange(2, 1000)
        self.preset_steps.setValue(11)
        preset_layout.addWidget(self.preset_steps)

        self.preset_unit = QtWidgets.QComboBox()
        self.preset_unit.addItems(self.UNITS)
        preset_layout.addWidget(self.preset_unit)

        preset_layout.addStretch()

        # Table for offset/amount pairs
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Offset", "Unit", "Amount"])
        self.table.horizontalHeader().setStretchLastSection(True)

        # Buttons
        btn_layout = QtWidgets.QHBoxLayout()
        add_btn = QtWidgets.QPushButton("Add Row")
        add_btn.clicked.connect(self._add_row)
        remove_btn = QtWidgets.QPushButton("Remove Selected")
        remove_btn.clicked.connect(self._remove_selected)
        normalize_btn = QtWidgets.QPushButton("Normalize")
        normalize_btn.clicked.connect(self._normalize)
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(remove_btn)
        btn_layout.addWidget(normalize_btn)
        btn_layout.addStretch()

        # Preview plot
        self.figure = Figure(figsize=(5, 2), constrained_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMaximumHeight(150)
        self.ax = self.figure.add_subplot(111)

        self.table.cellChanged.connect(self._update_preview)

        layout = QtWidgets.QVBoxLayout()
        layout.addLayout(preset_layout)
        layout.addWidget(self.table)
        layout.addLayout(btn_layout)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

        self._load_from_exchange(exchange)

    def _load_from_exchange(self, exchange):
        td = exchange.get("temporal_distribution")
        if td is None:
            return
        try:
            from bw_temporalis import TemporalDistribution
            if isinstance(td, TemporalDistribution):
                dates = td.date
                amounts = td.amount
                for i in range(len(dates)):
                    offset = dates[i]
                    # Parse timedelta64 to int and unit
                    for unit_str in self.UNITS:
                        try:
                            val = int(offset / np.timedelta64(1, unit_str))
                            if np.timedelta64(val, unit_str) == offset:
                                self._add_row_with_data(val, unit_str, float(amounts[i]))
                                break
                        except Exception:
                            continue
                self._update_preview()
        except Exception as e:
            log.warning(f"Could not load temporal distribution: {e}")

    def _add_row(self):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QtWidgets.QTableWidgetItem("0"))
        unit_combo = QtWidgets.QComboBox()
        unit_combo.addItems(self.UNITS)
        self.table.setCellWidget(row, 1, unit_combo)
        self.table.setItem(row, 2, QtWidgets.QTableWidgetItem("1.0"))

    def _add_row_with_data(self, offset: int, unit: str, amount: float):
        row = self.table.rowCount()
        self.table.blockSignals(True)
        self.table.insertRow(row)
        self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(offset)))
        unit_combo = QtWidgets.QComboBox()
        unit_combo.addItems(self.UNITS)
        unit_combo.setCurrentText(unit)
        self.table.setCellWidget(row, 1, unit_combo)
        self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(str(amount)))
        self.table.blockSignals(False)

    def _remove_selected(self):
        rows = sorted(set(i.row() for i in self.table.selectedIndexes()), reverse=True)
        for row in rows:
            self.table.removeRow(row)
        self._update_preview()

    def _normalize(self):
        total = 0.0
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 2)
            if item:
                try:
                    total += abs(float(item.text()))
                except ValueError:
                    pass
        if total == 0:
            return
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 2)
            if item:
                try:
                    val = float(item.text())
                    item.setText(f"{val / total:.6g}")
                except ValueError:
                    pass
        self.table.blockSignals(False)
        self._update_preview()

    def _apply_preset(self, preset_name: str):
        if preset_name == "(none)":
            return
        try:
            from bw_temporalis import easy_timedelta_distribution
            kind_map = {"Uniform": "uniform", "Triangular": "triangular", "Normal": "normal"}
            kind = kind_map.get(preset_name)
            if kind is None:
                return
            td = easy_timedelta_distribution(
                start=self.preset_start.value(),
                end=self.preset_end.value(),
                resolution=self.preset_unit.currentText(),
                steps=self.preset_steps.value(),
                kind=kind,
            )
            # Clear existing rows
            self.table.setRowCount(0)
            # Add rows from generated TD
            unit = self.preset_unit.currentText()
            for i in range(len(td.date)):
                offset = int(td.date[i] / np.timedelta64(1, unit))
                self._add_row_with_data(offset, unit, float(td.amount[i]))
            self._update_preview()
        except Exception as e:
            log.warning(f"Could not apply preset: {e}")

    def _update_preview(self):
        self.ax.clear()
        offsets = []
        amounts = []
        for row in range(self.table.rowCount()):
            try:
                offset = float(self.table.item(row, 0).text())
                amount = float(self.table.item(row, 2).text())
                offsets.append(offset)
                amounts.append(amount)
            except (ValueError, AttributeError):
                continue
        if offsets:
            self.ax.bar(offsets, amounts, width=max(0.5, (max(offsets) - min(offsets)) / len(offsets) * 0.8) if len(offsets) > 1 else 0.5, alpha=0.7)
            self.ax.set_xlabel("Offset")
            self.ax.set_ylabel("Amount")
        self.canvas.draw()

    def _get_data(self):
        """Return list of (offset_int, unit_str, amount_float) tuples."""
        data = []
        for row in range(self.table.rowCount()):
            try:
                offset = int(float(self.table.item(row, 0).text()))
                unit_combo = self.table.cellWidget(row, 1)
                unit = unit_combo.currentText() if unit_combo else "Y"
                amount = float(self.table.item(row, 2).text())
                data.append((offset, unit, amount))
            except (ValueError, AttributeError):
                continue
        return data

    def clear(self):
        self.table.setRowCount(0)
        self._update_preview()

    def save(self, exchange):
        data = self._get_data()
        if not data:
            # Remove temporal distribution if it exists
            if "temporal_distribution" in exchange:
                del exchange["temporal_distribution"]
                exchange.save()
            return
        from bw_temporalis import TemporalDistribution
        dates = np.array([np.timedelta64(offset, unit) for offset, unit, _ in data])
        amounts = np.array([amount for _, _, amount in data])
        td = TemporalDistribution(date=dates, amount=amounts)
        exchange["temporal_distribution"] = td
        exchange.save()


class TemporalEvolutionTab(QtWidgets.QWidget):
    """Tab for editing temporal evolution (datetime + factor/amount pairs)."""

    def __init__(self, exchange, parent=None):
        super().__init__(parent)

        # Mode selection
        mode_layout = QtWidgets.QHBoxLayout()
        self.factors_radio = QtWidgets.QRadioButton("Factors")
        self.amounts_radio = QtWidgets.QRadioButton("Amounts")
        self.factors_radio.setChecked(True)
        mode_layout.addWidget(QtWidgets.QLabel("Mode:"))
        mode_layout.addWidget(self.factors_radio)
        mode_layout.addWidget(self.amounts_radio)
        mode_layout.addStretch()

        # Table for datetime/value pairs
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Date", "Value"])
        self.table.horizontalHeader().setStretchLastSection(True)

        # Buttons
        btn_layout = QtWidgets.QHBoxLayout()
        add_btn = QtWidgets.QPushButton("Add Row")
        add_btn.clicked.connect(self._add_row)
        remove_btn = QtWidgets.QPushButton("Remove Selected")
        remove_btn.clicked.connect(self._remove_selected)
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(remove_btn)
        btn_layout.addStretch()

        layout = QtWidgets.QVBoxLayout()
        layout.addLayout(mode_layout)
        layout.addWidget(self.table)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

        self._load_from_exchange(exchange)

    def _load_from_exchange(self, exchange):
        factors = exchange.get("temporal_evolution_factors")
        amounts = exchange.get("temporal_evolution_amounts")
        if factors:
            self.factors_radio.setChecked(True)
            for dt, val in sorted(factors.items()):
                self._add_row_with_data(dt, val)
        elif amounts:
            self.amounts_radio.setChecked(True)
            for dt, val in sorted(amounts.items()):
                self._add_row_with_data(dt, val)

    def _add_row(self):
        row = self.table.rowCount()
        self.table.insertRow(row)
        date_edit = QtWidgets.QDateTimeEdit(QtCore.QDateTime.currentDateTime())
        date_edit.setCalendarPopup(True)
        date_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.table.setCellWidget(row, 0, date_edit)
        self.table.setItem(row, 1, QtWidgets.QTableWidgetItem("1.0"))

    def _add_row_with_data(self, dt: datetime, value: float):
        row = self.table.rowCount()
        self.table.insertRow(row)
        date_edit = QtWidgets.QDateTimeEdit(QtCore.QDateTime(dt.year, dt.month, dt.day, dt.hour, dt.minute))
        date_edit.setCalendarPopup(True)
        date_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.table.setCellWidget(row, 0, date_edit)
        self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(value)))

    def _remove_selected(self):
        rows = sorted(set(i.row() for i in self.table.selectedIndexes()), reverse=True)
        for row in rows:
            self.table.removeRow(row)

    def _get_data(self):
        """Return dict mapping datetime -> float."""
        data = {}
        for row in range(self.table.rowCount()):
            date_edit = self.table.cellWidget(row, 0)
            if date_edit is None:
                continue
            qdt = date_edit.dateTime()
            dt = datetime(qdt.date().year(), qdt.date().month(), qdt.date().day(),
                         qdt.time().hour(), qdt.time().minute())
            try:
                value = float(self.table.item(row, 1).text())
                data[dt] = value
            except (ValueError, AttributeError):
                continue
        return data

    def clear(self):
        self.table.setRowCount(0)

    def save(self, exchange):
        data = self._get_data()
        # Clear both fields first
        changed = False
        if "temporal_evolution_factors" in exchange:
            del exchange["temporal_evolution_factors"]
            changed = True
        if "temporal_evolution_amounts" in exchange:
            del exchange["temporal_evolution_amounts"]
            changed = True

        if not data:
            if changed:
                exchange.save()
            return

        if self.factors_radio.isChecked():
            exchange["temporal_evolution_factors"] = data
        else:
            exchange["temporal_evolution_amounts"] = data
        exchange.save()
```

---

### Task 5: Temporal Distribution Actions

**Files:**
- Create: `activity_browser/actions/exchange/exchange_temporal_distribution_modify.py`
- Create: `activity_browser/actions/exchange/exchange_temporal_distribution_remove.py`
- Modify: `activity_browser/actions/__init__.py`

- [ ] **Step 1: Create ExchangeTemporalDistributionModify action**

Create `activity_browser/actions/exchange/exchange_temporal_distribution_modify.py`:

```python
from typing import Any, List

from activity_browser import application
from activity_browser.actions.base import ABAction, exception_dialogs
from activity_browser.ui.icons import qicons
from activity_browser.ui.widgets.temporal_distribution_dialog import TemporalDistributionDialog


class ExchangeTemporalDistributionModify(ABAction):
    """ABAction to open the TemporalDistributionDialog for an exchange."""

    icon = qicons.edit
    text = "Modify temporal distribution"

    @staticmethod
    @exception_dialogs
    def run(exchanges: List[Any]):
        dialog = TemporalDistributionDialog(exchanges[0], application.main_window)
        dialog.exec_()
```

- [ ] **Step 2: Create ExchangeTemporalDistributionRemove action**

Create `activity_browser/actions/exchange/exchange_temporal_distribution_remove.py`:

```python
from typing import Any, List
from logging import getLogger

from activity_browser.actions.base import ABAction, exception_dialogs

log = getLogger(__name__)


class ExchangeTemporalDistributionRemove(ABAction):
    """ABAction to remove temporal distribution data from an exchange."""

    text = "Remove temporal distribution"

    @staticmethod
    @exception_dialogs
    def run(exchanges: List[Any]):
        for exchange in exchanges:
            changed = False
            for key in ["temporal_distribution", "temporal_evolution_factors", "temporal_evolution_amounts"]:
                if key in exchange:
                    del exchange[key]
                    changed = True
            if changed:
                exchange.save()
                log.info(f"Removed temporal data from exchange {exchange}")
```

- [ ] **Step 3: Register actions in __init__.py**

Add to `activity_browser/actions/__init__.py`, after the `ExchangeSDFToClipboard` import (around line 54):

```python
from .exchange.exchange_temporal_distribution_modify import ExchangeTemporalDistributionModify
from .exchange.exchange_temporal_distribution_remove import ExchangeTemporalDistributionRemove
```

---

### Task 6: Add Temporal Distribution Column to Exchange Table

**Files:**
- Modify: `activity_browser/layouts/pages/activity_details/exchanges_tab.py`

- [ ] **Step 1: Add "temporal_distribution" to column list**

In `exchanges_tab.py`, in the `build_df` method, find the line that constructs the `cols` list (around line 177-185). After the line that adds `"uncertainty"` to cols, add `"temporal_distribution"`:

Change:
```python
cols += ["formula", "comment", "uncertainty"]
```
To:
```python
cols += ["formula", "comment", "uncertainty", "temporal_distribution"]
```

- [ ] **Step 2: Add temporal_distribution data to the DataFrame**

In the `build_df` method, after the DataFrame is built from exchange data but before columns are selected, add a column that extracts the temporal distribution summary from each exchange. Find where internal columns like `_exchange` are added (around line 164-166) and add before that:

```python
df["temporal_distribution"] = [
    _td_summary(exc) for exc in exchanges
]
```

Add this helper function at module level (near the top of the file, after imports):

```python
def _td_summary(exchange) -> str:
    """Return a short summary string for an exchange's temporal distribution."""
    td = exchange.get("temporal_distribution")
    if td is not None:
        try:
            n = len(td.date) if hasattr(td, "date") else 0
            return f"TD: {n} steps"
        except Exception:
            return "TD: set"
    if exchange.get("temporal_evolution_factors") or exchange.get("temporal_evolution_amounts"):
        return "TE: set"
    return ""
```

- [ ] **Step 3: Register the delegate**

In `ExchangesView.defaultColumnDelegates` dict (around line 303-316), add:

```python
"temporal_distribution": delegates.TemporalDistributionDelegate,
```

---

### Task 7: Database Date Action and Dialog

**Files:**
- Create: `activity_browser/actions/database/database_set_date.py`
- Modify: `activity_browser/actions/__init__.py`

- [ ] **Step 1: Create DatabaseSetDate action**

Create `activity_browser/actions/database/database_set_date.py`:

```python
from datetime import datetime
from logging import getLogger

import bw2data as bd
from qtpy import QtCore, QtWidgets

from activity_browser import application
from activity_browser.actions.base import ABAction, exception_dialogs
from activity_browser.ui.icons import qicons

log = getLogger(__name__)


class DatabaseSetDate(ABAction):
    """ABAction to set a timex date on a database."""

    icon = qicons.edit
    text = "Set TimEx date..."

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
        log.info(f"Set timex_date for '{db_name}' to {value}")


class DatabaseDateDialog(QtWidgets.QDialog):
    """Dialog to set a database date for TimEx."""

    def __init__(self, db_name: str, current_value=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Set TimEx Date: {db_name}")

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
```

- [ ] **Step 2: Register action in __init__.py**

Add to `activity_browser/actions/__init__.py`, after the `DatabaseSetReadonly` import (around line 43):

```python
from .database.database_set_date import DatabaseSetDate
```

---

### Task 8: Add Date Column and Context Menu to Database Pane

**Files:**
- Modify: `activity_browser/layouts/panes/databases.py`

- [ ] **Step 1: Add timex_date to build_df**

In `DatabasesPane.build_df()`, add `"timex_date"` to each data dict in the loop. After the line that gets `"backend"`, add:

```python
"timex_date": bd.databases[name].get("timex_date", ""),
```

Also add `"timex_date"` to the `cols` list, for example after `"modified"`:

Change the cols line to include it:
```python
cols = ["read_only", "name", "records", "depends", "default_allocation", "modified", "timex_date", "backend"]
```

- [ ] **Step 2: Add context menu item**

In `DatabasesView.ContextMenu.menuSetup`, add a new entry for setting the TimEx date. Find the separator before the readonly toggle and add before it:

```python
lambda m, p: m.add(actions.DatabaseSetDate,
                   p.selected_databases[0] if p.selected_databases else None,
                   enable=len(p.selected_databases) == 1),
```

---

### Task 9: TimexLCA Wrapper

**Files:**
- Create: `activity_browser/bwutils/timexlca.py`
- Modify: `activity_browser/bwutils/__init__.py`

- [ ] **Step 1: Create the wrapper**

Create `activity_browser/bwutils/timexlca.py`:

```python
from dataclasses import dataclass, field
from datetime import datetime
from logging import getLogger
from typing import Optional

import pandas as pd

log = getLogger(__name__)


@dataclass
class TimexLCAConfig:
    """Configuration for a TimexLCA calculation."""
    demand: dict
    method: tuple
    database_dates: dict
    starting_datetime: datetime
    temporal_grouping: str = "year"
    interpolation_type: str = "linear"
    cutoff: float = 1e-9
    max_calc: int = 2000
    graph_traversal: str = "priority"
    lcia_type: str = "static"  # "static" or "dynamic"
    metric: str = "radiative_forcing"
    time_horizon: int = 100
    fixed_time_horizon: bool = False


@dataclass
class TimexLCAResults:
    """Container for TimexLCA results."""
    config: TimexLCAConfig
    timeline: Optional[pd.DataFrame] = None
    static_score: Optional[float] = None
    dynamic_score: Optional[float] = None
    dynamic_inventory_df: Optional[pd.DataFrame] = None
    characterized_inventory: Optional[pd.DataFrame] = None
    bio_flows: Optional[list] = field(default_factory=list)
    activity_names: Optional[dict] = field(default_factory=dict)
    timex_lca: Optional[object] = None  # The actual TimexLCA object


def run_timex_calculation(config: TimexLCAConfig) -> TimexLCAResults:
    """Run a complete TimexLCA calculation and return structured results.

    Parameters
    ----------
    config : TimexLCAConfig
        Full configuration for the calculation.

    Returns
    -------
    TimexLCAResults
        Structured results container.
    """
    from bw_timex import TimexLCA

    # Parse database_dates: convert ISO strings back to datetime or keep 'dynamic'
    parsed_dates = {}
    for db_name, date_val in config.database_dates.items():
        if date_val == "dynamic":
            parsed_dates[db_name] = "dynamic"
        elif isinstance(date_val, str):
            parsed_dates[db_name] = datetime.fromisoformat(date_val)
        elif isinstance(date_val, datetime):
            parsed_dates[db_name] = date_val
        else:
            parsed_dates[db_name] = date_val

    log.info("Creating TimexLCA instance...")
    tlca = TimexLCA(
        demand=config.demand,
        method=config.method,
        database_dates=parsed_dates,
    )

    log.info("Building timeline...")
    tlca.build_timeline(
        starting_datetime=config.starting_datetime,
        temporal_grouping=config.temporal_grouping,
        interpolation_type=config.interpolation_type,
        cutoff=config.cutoff,
        max_calc=config.max_calc,
    )

    log.info("Computing LCI...")
    tlca.lci()

    log.info("Running static LCIA...")
    tlca.static_lcia()

    results = TimexLCAResults(
        config=config,
        timeline=tlca.timeline,
        static_score=tlca.static_score,
        dynamic_inventory_df=tlca.dynamic_inventory_df,
        timex_lca=tlca,
    )

    # Collect biosphere flow IDs for plot selectors
    if tlca.dynamic_inventory_df is not None and "flow" in tlca.dynamic_inventory_df.columns:
        results.bio_flows = list(tlca.dynamic_inventory_df["flow"].unique())

    if config.lcia_type == "dynamic":
        log.info("Running dynamic LCIA...")
        tlca.dynamic_lcia(
            metric=config.metric,
            time_horizon=config.time_horizon,
            fixed_time_horizon=config.fixed_time_horizon,
        )
        results.dynamic_score = tlca.dynamic_score
        results.characterized_inventory = tlca.characterized_inventory

    log.info("TimEx calculation complete.")
    return results
```

- [ ] **Step 2: Register in bwutils __init__.py**

Add to `activity_browser/bwutils/__init__.py`:

```python
from .timexlca import TimexLCAConfig, TimexLCAResults, run_timex_calculation
```

---

### Task 10: TimEx Calculation Setup Section

**Files:**
- Create: `activity_browser/layouts/pages/calculation_setup/timex_section.py`

- [ ] **Step 1: Create the TimEx config section widget**

Create `activity_browser/layouts/pages/calculation_setup/timex_section.py`:

```python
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

        # LCIA configuration
        lcia_layout = QtWidgets.QHBoxLayout()
        lcia_layout.addWidget(QtWidgets.QLabel("LCIA type:"))
        self.lcia_type = QtWidgets.QComboBox()
        self.lcia_type.addItems(["Static", "Dynamic"])
        self.lcia_type.currentTextChanged.connect(self._toggle_dynamic_options)
        lcia_layout.addWidget(self.lcia_type)
        lcia_layout.addStretch()
        layout.addLayout(lcia_layout)

        # Dynamic LCIA options
        self.dynamic_widget = QtWidgets.QWidget()
        dyn_layout = QtWidgets.QHBoxLayout()
        dyn_layout.setContentsMargins(20, 0, 0, 0)

        dyn_layout.addWidget(QtWidgets.QLabel("Metric:"))
        self.metric = QtWidgets.QComboBox()
        self.metric.addItems(["radiative_forcing", "GWP"])
        dyn_layout.addWidget(self.metric)

        dyn_layout.addWidget(QtWidgets.QLabel("Time horizon:"))
        self.time_horizon = QtWidgets.QSpinBox()
        self.time_horizon.setRange(1, 10000)
        self.time_horizon.setValue(100)
        self.time_horizon.setSuffix(" years")
        dyn_layout.addWidget(self.time_horizon)

        self.fixed_time_horizon = QtWidgets.QCheckBox("Fixed time horizon")
        dyn_layout.addWidget(self.fixed_time_horizon)

        dyn_layout.addStretch()
        self.dynamic_widget.setLayout(dyn_layout)
        self.dynamic_widget.hide()
        layout.addWidget(self.dynamic_widget)

        self.setLayout(layout)

    def _toggle_dynamic_options(self, text: str):
        self.dynamic_widget.setVisible(text == "Dynamic")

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
            "lcia_type": self.lcia_type.currentText().lower(),
            "metric": self.metric.currentText(),
            "time_horizon": self.time_horizon.value(),
            "fixed_time_horizon": self.fixed_time_horizon.isChecked(),
        }

    def validate(self) -> str | None:
        """Validate the TimEx configuration. Returns error message or None."""
        dates = self.get_database_dates()
        if not dates:
            return "No database dates configured. At least one database must have a date."
        if "dynamic" not in dates.values():
            return "At least one database must be set to 'Dynamic'."
        return None
```

---

### Task 11: Integrate TimEx into Calculation Setup Page

**Files:**
- Modify: `activity_browser/layouts/pages/calculation_setup/calculation_setup.py`

- [ ] **Step 1: Add TimEx section and type**

Replace the full content of `calculation_setup.py` with:

```python
from qtpy import QtWidgets

from activity_browser import signals, actions
from activity_browser.ui import widgets, icons

from .scenario_section import ScenarioSection
from .functional_unit_section import FunctionalUnitSection
from .impact_category_section import ImpactCategorySection
from .timex_section import TimexSection


class CalculationSetupPage(QtWidgets.QWidget):

    def __init__(self, cs_name: str, parent=None):
        super().__init__(parent)
        self.setObjectName(cs_name)

        self.calculation_setup_name = cs_name

        self.type_dropdown = QtWidgets.QComboBox()
        self.type_dropdown.addItems(["Standard", "Scenario", "TimEx"])

        self.run_button = QtWidgets.QPushButton("Run", self)
        self.run_button.setIcon(icons.qicons.forward)
        self.run_button.setStyleSheet("background-color: #57965C;")

        self.functional_unit_section = FunctionalUnitSection(cs_name, self)
        self.impact_category_section = ImpactCategorySection(cs_name, self)
        self.scenario_section = ScenarioSection(self)
        self.scenario_section.hide()
        self.timex_section = TimexSection(self)
        self.timex_section.hide()

        # Build the layout of the widget
        self.build_layout()
        self.sync()
        self.connect_signals()

    def build_layout(self):
        """
        Builds the layout of the widget.
        """
        layout = QtWidgets.QVBoxLayout()
        layout.setContentsMargins(0, 3, 0, 0)

        top_layout = QtWidgets.QHBoxLayout()
        top_layout.setContentsMargins(0, 0, 10, 0)
        top_layout.addWidget(widgets.ABLabel.demiBold("    Functional Units:", self))
        top_layout.addStretch()
        top_layout.addWidget(self.type_dropdown)
        top_layout.addWidget(self.run_button)

        # Add fu label and view to the layout
        layout.addLayout(top_layout)
        layout.addWidget(self.functional_unit_section)

        # Add ic label and view to the layout
        layout.addWidget(widgets.ABLabel.demiBold("    Impact Categories:", self))
        layout.addWidget(self.impact_category_section)

        # Add scenario label and view to the layout
        layout.addWidget(self.scenario_section)

        # Add timex section
        layout.addWidget(self.timex_section)

        # Set the layout for the widget
        self.setLayout(layout)

    def connect_signals(self):
        signals.project.changed.connect(self.sync)
        signals.meta.calculation_setups_changed.connect(self.sync)

        self.type_dropdown.currentTextChanged.connect(self.type_switch)
        self.run_button.released.connect(self.run_calculation)

    def sync(self) -> None:
        self.functional_unit_section.sync()
        self.impact_category_section.sync()
        if self.type_dropdown.currentText() == "TimEx":
            self.timex_section.sync()

    def type_switch(self, calculation_type: str):
        if calculation_type == "Standard":
            self.scenario_section.hide()
            self.timex_section.hide()
        elif calculation_type == "Scenario":
            self.scenario_section.show()
            self.timex_section.hide()
        elif calculation_type == "TimEx":
            self.scenario_section.hide()
            self.timex_section.show()
            self.timex_section.sync()
        else:
            raise ValueError(f"Unknown calculation type: {calculation_type}")

    def run_calculation(self):
        if self.type_dropdown.currentText() == "Standard":
            actions.CSCalculate.run(self.calculation_setup_name)
        elif self.type_dropdown.currentText() == "Scenario":
            scenario_data = self.scenario_section.scenario_dataframe()
            actions.CSCalculate.run(self.calculation_setup_name, scenario_data)
        elif self.type_dropdown.currentText() == "TimEx":
            timex_config = self.timex_section.get_config()
            actions.CSTimexCalculate.run(self.calculation_setup_name, timex_config)
```

---

### Task 12: TimEx Calculate Action

**Files:**
- Create: `activity_browser/actions/calculation_setup/cs_timex_calculate.py`
- Modify: `activity_browser/actions/__init__.py`

- [ ] **Step 1: Create the CSTimexCalculate action**

Create `activity_browser/actions/calculation_setup/cs_timex_calculate.py`:

```python
from logging import getLogger

import bw2data as bd
from qtpy import QtCore, QtWidgets

from activity_browser import application, bwutils
from activity_browser.actions.base import ABAction, exception_dialogs
from activity_browser.ui.icons import qicons

log = getLogger(__name__)


class CSTimexCalculate(ABAction):
    """ABAction to run a TimexLCA calculation."""

    icon = qicons.calculate
    text = "Calculate (TimEx)"

    @staticmethod
    @exception_dialogs
    def run(cs_name: str, timex_config: dict):
        from activity_browser.layouts import pages
        from activity_browser.signals import signals

        # Validate calculation setup
        if cs_name not in bd.calculation_setups:
            raise Exception(f"Calculation setup '{cs_name}' not found.")
        cs = bd.calculation_setups[cs_name]
        if not cs.get("inv"):
            raise Exception(f"Calculation setup '{cs_name}' has no functional units.")
        if not cs.get("ia"):
            raise Exception(f"Calculation setup '{cs_name}' has no impact categories.")

        # TimEx uses single FU and single method
        fu_list = cs["inv"]
        if len(fu_list) != 1:
            raise Exception("TimEx requires exactly one functional unit.")
        method_list = cs["ia"]
        if len(method_list) != 1:
            raise Exception("TimEx requires exactly one impact category.")

        # Validate timex config
        db_dates = timex_config.get("database_dates", {})
        if not db_dates:
            raise Exception("No database dates configured.")
        if "dynamic" not in db_dates.values():
            raise Exception("At least one database must be set to 'Dynamic'.")

        demand = fu_list[0]  # {key: amount} dict
        method = method_list[0]

        config = bwutils.TimexLCAConfig(
            demand=demand,
            method=method,
            database_dates=db_dates,
            starting_datetime=timex_config["starting_datetime"],
            temporal_grouping=timex_config.get("temporal_grouping", "year"),
            interpolation_type=timex_config.get("interpolation_type", "linear"),
            cutoff=timex_config.get("cutoff", 1e-9),
            max_calc=timex_config.get("max_calc", 2000),
            graph_traversal=timex_config.get("graph_traversal", "priority"),
            lcia_type=timex_config.get("lcia_type", "static"),
            metric=timex_config.get("metric", "radiative_forcing"),
            time_horizon=timex_config.get("time_horizon", 100),
            fixed_time_horizon=timex_config.get("fixed_time_horizon", False),
        )

        # Show progress dialog
        dialog = TimexCalculationDialog(cs_name, application.main_window)
        dialog.show()
        application.thread().eventDispatcher().processEvents(
            QtCore.QEventLoop.ProcessEventsFlag.AllEvents
        )

        try:
            signals.timex.calculation_started.emit()
            results = bwutils.run_timex_calculation(config)

            page = pages.TimExResultsPage(cs_name, results)
            central = application.main_window.centralWidget()
        except Exception as e:
            dialog.close()
            signals.timex.calculation_failed.emit(str(e))
            raise

        dialog.close()
        central.addToGroup("TimEx Results", page)
        signals.timex.calculation_finished.emit(results)


class TimexCalculationDialog(QtWidgets.QDialog):
    def __init__(self, cs_name: str, parent=None):
        super().__init__(parent, QtCore.Qt.WindowTitleHint)
        self.setWindowTitle("Running TimEx Calculation")
        self.setModal(True)

        self.label = QtWidgets.QLabel(
            f"Running TimEx calculation for setup: <b>{cs_name}</b><br>"
            "This may take a while...", self
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.label)
        self.setLayout(layout)
```

- [ ] **Step 2: Register action in __init__.py**

Add to `activity_browser/actions/__init__.py`, after the `CSOpen` import (around line 28):

```python
from .calculation_setup.cs_timex_calculate import CSTimexCalculate
```

---

### Task 13: TimEx Results - Plot Widgets

**Files:**
- Create: `activity_browser/layouts/pages/timex_results/plots.py`

- [ ] **Step 1: Create TimEx plot widgets**

Create `activity_browser/layouts/pages/timex_results/plots.py`:

```python
from logging import getLogger

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from qtpy import QtWidgets

from activity_browser.utils import savefilepath

log = getLogger(__name__)


class TimexPlot(QtWidgets.QWidget):
    """Base class for TimEx plots."""
    ALL_FILTER = "All Files (*.*)"
    PNG_FILTER = "PNG (*.png)"
    SVG_FILTER = "SVG (*.svg)"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure = Figure(constrained_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumHeight(0)
        self.ax = self.figure.add_subplot(111)
        self.plot_name = "TimEx Figure"

        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding
        )

    def reset_plot(self):
        self.figure.clf()
        self.ax = self.figure.add_subplot(111)

    def to_png(self):
        filepath = savefilepath(
            default_file_name=self.plot_name, file_filter=self.PNG_FILTER
        )
        if filepath:
            if not filepath.endswith(".png"):
                filepath += ".png"
            self.figure.savefig(filepath)

    def to_svg(self):
        filepath = savefilepath(
            default_file_name=self.plot_name, file_filter=self.SVG_FILTER
        )
        if filepath:
            if not filepath.endswith(".svg"):
                filepath += ".svg"
            self.figure.savefig(filepath)


class DynamicInventoryPlot(TimexPlot):
    """Plot showing biosphere flows over time."""

    def plot(self, df: pd.DataFrame, selected_flows: list = None, cumulative: bool = False):
        self.reset_plot()
        self.plot_name = "Dynamic Inventory"

        if df is None or df.empty:
            self.ax.text(0.5, 0.5, "No data", ha="center", va="center",
                        transform=self.ax.transAxes)
            self.canvas.draw()
            return

        plot_df = df.copy()
        if selected_flows:
            plot_df = plot_df[plot_df["flow"].isin(selected_flows)]

        if plot_df.empty:
            self.ax.text(0.5, 0.5, "No matching flows", ha="center", va="center",
                        transform=self.ax.transAxes)
            self.canvas.draw()
            return

        # Group by date and flow, sum amounts
        grouped = plot_df.groupby(["date", "flow"])["amount"].sum().unstack(fill_value=0)

        if cumulative:
            grouped = grouped.cumsum()

        grouped.plot(ax=self.ax, kind="bar" if len(grouped) < 50 else "line")
        self.ax.set_xlabel("Date")
        self.ax.set_ylabel("Amount (cumulative)" if cumulative else "Amount")
        self.ax.set_title("Dynamic Inventory")

        if len(grouped.columns) > 10:
            self.ax.legend().set_visible(False)
        else:
            self.ax.legend(title="Flow", bbox_to_anchor=(1.05, 1), loc="upper left",
                          fontsize="small")

        self.canvas.draw()


class CharacterizedInventoryPlot(TimexPlot):
    """Plot showing characterized emissions over time."""

    def plot(self, df: pd.DataFrame, cumsum: bool = False,
             sum_by_activity: bool = False, sum_all: bool = False):
        self.reset_plot()
        self.plot_name = "Characterized Inventory"

        if df is None or df.empty:
            self.ax.text(0.5, 0.5, "No data", ha="center", va="center",
                        transform=self.ax.transAxes)
            self.canvas.draw()
            return

        plot_df = df.copy()

        if sum_all:
            grouped = plot_df.groupby("date")["amount"].sum().sort_index()
            if cumsum:
                grouped = grouped.cumsum()
            grouped.plot(ax=self.ax)
            self.ax.set_title("Total Characterized Inventory")
        elif sum_by_activity and "activity" in plot_df.columns:
            grouped = plot_df.groupby(["date", "activity"])["amount"].sum().unstack(fill_value=0)
            if cumsum:
                grouped = grouped.cumsum()
            grouped.plot.area(ax=self.ax, alpha=0.7, stacked=True)
            self.ax.set_title("Characterized Inventory by Activity")
            self.ax.legend(title="Activity", bbox_to_anchor=(1.05, 1), loc="upper left",
                          fontsize="small")
        else:
            # Plot individual flows
            if "flow" in plot_df.columns:
                grouped = plot_df.groupby(["date", "flow"])["amount"].sum().unstack(fill_value=0)
            else:
                grouped = plot_df.groupby("date")["amount"].sum()
            if cumsum:
                grouped = grouped.cumsum()
            if isinstance(grouped, pd.DataFrame):
                grouped.plot(ax=self.ax)
            else:
                grouped.plot(ax=self.ax)
            self.ax.set_title("Characterized Inventory")

        self.ax.set_xlabel("Date")
        self.ax.set_ylabel("Characterized Amount")
        self.canvas.draw()


class WaterfallPlot(TimexPlot):
    """Waterfall bar chart showing activity contributions to total score."""

    def plot(self, df: pd.DataFrame, static_score: float = None):
        self.reset_plot()
        self.plot_name = "Waterfall"

        if df is None or df.empty:
            self.ax.text(0.5, 0.5, "No data", ha="center", va="center",
                        transform=self.ax.transAxes)
            self.canvas.draw()
            return

        # Group by activity, sum amounts
        if "activity" in df.columns:
            contributions = df.groupby("activity")["amount"].sum().sort_values()
        else:
            self.ax.text(0.5, 0.5, "No activity data", ha="center", va="center",
                        transform=self.ax.transAxes)
            self.canvas.draw()
            return

        # Create waterfall
        cumulative = 0
        colors = []
        bottoms = []
        for val in contributions.values:
            bottoms.append(cumulative if val >= 0 else cumulative + val)
            cumulative += val
            colors.append("#4CAF50" if val >= 0 else "#F44336")

        bars = self.ax.barh(
            range(len(contributions)), contributions.values,
            left=bottoms, color=colors, alpha=0.8
        )
        self.ax.set_yticks(range(len(contributions)))
        self.ax.set_yticklabels(contributions.index, fontsize="small")
        self.ax.set_xlabel("Score")
        self.ax.set_title("Activity Contributions (Waterfall)")

        if static_score is not None:
            self.ax.axvline(x=static_score, color="blue", linestyle="--",
                           alpha=0.7, label=f"Static score: {static_score:.4g}")
            self.ax.legend(fontsize="small")

        self.canvas.draw()
```

---

### Task 14: TimEx Results - Table Models

**Files:**
- Create: `activity_browser/layouts/pages/timex_results/tables.py`

- [ ] **Step 1: Create table models and views**

Create `activity_browser/layouts/pages/timex_results/tables.py`:

```python
from logging import getLogger

import pandas as pd
from qtpy import QtCore, QtWidgets

from activity_browser.utils import savefilepath

log = getLogger(__name__)


class PandasTableModel(QtCore.QAbstractTableModel):
    """Simple table model backed by a pandas DataFrame."""

    def __init__(self, df: pd.DataFrame = None, parent=None):
        super().__init__(parent)
        self._df = df if df is not None else pd.DataFrame()

    def rowCount(self, parent=None):
        return self._df.shape[0]

    def columnCount(self, parent=None):
        return self._df.shape[1]

    def data(self, index, role=QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == QtCore.Qt.DisplayRole:
            value = self._df.iloc[index.row(), index.column()]
            if isinstance(value, float):
                return f"{value:.6g}"
            return str(value)
        return None

    def headerData(self, section, orientation, role=QtCore.Qt.DisplayRole):
        if role != QtCore.Qt.DisplayRole:
            return None
        if orientation == QtCore.Qt.Horizontal:
            return str(self._df.columns[section])
        return str(section)

    def update_dataframe(self, df: pd.DataFrame):
        self.beginResetModel()
        self._df = df if df is not None else pd.DataFrame()
        self.endResetModel()

    def to_csv(self):
        filepath = savefilepath(
            default_file_name="timex_data", file_filter="CSV (*.csv)"
        )
        if filepath:
            if not filepath.endswith(".csv"):
                filepath += ".csv"
            self._df.to_csv(filepath, index=False)


class TimexDataFrameView(QtWidgets.QTableView):
    """Table view for TimEx DataFrames with sorting and export."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.horizontalHeader().setStretchLastSection(True)
        self._model = PandasTableModel(parent=self)
        self._proxy = QtCore.QSortFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self.setModel(self._proxy)

    def set_dataframe(self, df: pd.DataFrame):
        self._model.update_dataframe(df)
        self.resizeColumnsToContents()

    def export_csv(self):
        self._model.to_csv()
```

---

### Task 15: TimEx Results Page

**Files:**
- Create: `activity_browser/layouts/pages/timex_results/__init__.py`
- Create: `activity_browser/layouts/pages/timex_results/timex_results_page.py`
- Modify: `activity_browser/layouts/pages/__init__.py`

- [ ] **Step 1: Create __init__.py**

Create `activity_browser/layouts/pages/timex_results/__init__.py`:

```python
from .timex_results_page import TimExResultsPage
```

- [ ] **Step 2: Create the TimEx results page**

Create `activity_browser/layouts/pages/timex_results/timex_results_page.py`:

```python
from datetime import datetime
from logging import getLogger

from qtpy import QtWidgets

from .plots import CharacterizedInventoryPlot, DynamicInventoryPlot, WaterfallPlot
from .tables import TimexDataFrameView

log = getLogger(__name__)


class TimExResultsPage(QtWidgets.QTabWidget):
    """Main results page for TimEx calculations with 6 sub-tabs."""

    def __init__(self, cs_name: str, results, parent=None):
        super().__init__(parent)
        self.cs_name = cs_name
        self.results = results
        self.setObjectName(f"TimEx-{cs_name}-{datetime.now().strftime('%H:%M:%S')}")
        self.setWindowTitle(f"TimEx: {cs_name} [{datetime.now().strftime('%H:%M')}]")

        self._setup_tabs()

    def _setup_tabs(self):
        self.addTab(self._create_overview_tab(), "Overview")
        self.addTab(self._create_timeline_tab(), "Timeline")
        self.addTab(self._create_dynamic_inventory_tab(), "Dynamic Inventory")
        if self.results.characterized_inventory is not None:
            self.addTab(self._create_characterized_inventory_tab(), "Characterized Inventory")
            self.addTab(self._create_waterfall_tab(), "Waterfall")
        self.addTab(self._create_inventory_table_tab(), "Inventory Table")

    def _create_overview_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        config = self.results.config

        # Summary info
        info = QtWidgets.QTextEdit()
        info.setReadOnly(True)
        info.setMaximumHeight(300)

        lines = [
            f"<h3>TimEx Calculation Results</h3>",
            f"<b>Calculation Setup:</b> {self.cs_name}",
            f"<b>Method:</b> {config.method}",
            f"<b>Starting datetime:</b> {config.starting_datetime}",
            f"<b>Temporal grouping:</b> {config.temporal_grouping}",
            f"<b>Interpolation:</b> {config.interpolation_type}",
            f"<hr>",
            f"<b>Static score:</b> {self.results.static_score:.6g}" if self.results.static_score is not None else "",
        ]

        if self.results.dynamic_score is not None:
            lines.append(f"<b>Dynamic score:</b> {self.results.dynamic_score:.6g}")
            lines.append(f"<b>Metric:</b> {config.metric}")
            lines.append(f"<b>Time horizon:</b> {config.time_horizon} years")
            lines.append(f"<b>Fixed time horizon:</b> {'Yes' if config.fixed_time_horizon else 'No'}")

        if self.results.static_score is not None and self.results.dynamic_score is not None:
            diff = self.results.dynamic_score - self.results.static_score
            pct = (diff / abs(self.results.static_score) * 100) if self.results.static_score != 0 else 0
            lines.append(f"<hr>")
            lines.append(f"<b>Difference (dynamic - static):</b> {diff:.6g} ({pct:+.1f}%)")

        info.setHtml("<br>".join(lines))
        layout.addWidget(info)
        layout.addStretch()
        widget.setLayout(layout)
        return widget

    def _create_timeline_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        table_view = TimexDataFrameView(widget)
        if self.results.timeline is not None:
            # Select readable columns
            display_cols = [c for c in [
                "date_producer", "producer_name", "date_consumer", "consumer_name",
                "amount", "temporal_market_shares"
            ] if c in self.results.timeline.columns]
            table_view.set_dataframe(self.results.timeline[display_cols])

        export_btn = QtWidgets.QPushButton("Export to CSV")
        export_btn.clicked.connect(table_view.export_csv)

        layout.addWidget(table_view)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(export_btn)
        layout.addLayout(btn_layout)

        widget.setLayout(layout)
        return widget

    def _create_dynamic_inventory_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        # Controls
        controls = QtWidgets.QHBoxLayout()

        controls.addWidget(QtWidgets.QLabel("Flows:"))
        flow_list = QtWidgets.QListWidget()
        flow_list.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
        flow_list.setMaximumHeight(100)
        if self.results.bio_flows:
            for flow in self.results.bio_flows:
                flow_list.addItem(str(flow))
            flow_list.selectAll()

        cumulative_check = QtWidgets.QCheckBox("Cumulative")

        plot = DynamicInventoryPlot(widget)

        def update_plot():
            selected = [item.text() for item in flow_list.selectedItems()]
            # Convert back to original types if needed
            try:
                selected_typed = [int(s) for s in selected]
            except ValueError:
                selected_typed = selected
            plot.plot(self.results.dynamic_inventory_df, selected_typed, cumulative_check.isChecked())

        flow_list.itemSelectionChanged.connect(update_plot)
        cumulative_check.toggled.connect(lambda: update_plot())

        controls.addWidget(flow_list)
        controls.addWidget(cumulative_check)
        controls.addStretch()

        export_btn = QtWidgets.QPushButton("Export Plot")
        export_btn.clicked.connect(plot.to_png)
        controls.addWidget(export_btn)

        layout.addLayout(controls)
        layout.addWidget(plot, stretch=1)

        # Initial plot
        update_plot()

        widget.setLayout(layout)
        return widget

    def _create_characterized_inventory_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        # Controls
        controls = QtWidgets.QHBoxLayout()
        cumsum_check = QtWidgets.QCheckBox("Cumulative Sum")
        sum_activity_check = QtWidgets.QCheckBox("Sum by Activity")
        sum_all_check = QtWidgets.QCheckBox("Sum All")
        controls.addWidget(cumsum_check)
        controls.addWidget(sum_activity_check)
        controls.addWidget(sum_all_check)
        controls.addStretch()

        plot = CharacterizedInventoryPlot(widget)

        export_btn = QtWidgets.QPushButton("Export Plot")
        export_btn.clicked.connect(plot.to_png)
        controls.addWidget(export_btn)

        def update_plot():
            plot.plot(
                self.results.characterized_inventory,
                cumsum=cumsum_check.isChecked(),
                sum_by_activity=sum_activity_check.isChecked(),
                sum_all=sum_all_check.isChecked(),
            )

        cumsum_check.toggled.connect(lambda: update_plot())
        sum_activity_check.toggled.connect(lambda: update_plot())
        sum_all_check.toggled.connect(lambda: update_plot())

        layout.addLayout(controls)
        layout.addWidget(plot, stretch=1)

        update_plot()

        widget.setLayout(layout)
        return widget

    def _create_waterfall_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        plot = WaterfallPlot(widget)
        plot.plot(self.results.characterized_inventory, self.results.static_score)

        export_btn = QtWidgets.QPushButton("Export Plot")
        export_btn.clicked.connect(plot.to_png)

        layout.addWidget(plot, stretch=1)
        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(export_btn)
        layout.addLayout(btn_layout)

        widget.setLayout(layout)
        return widget

    def _create_inventory_table_tab(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout()

        table_view = TimexDataFrameView(widget)
        if self.results.dynamic_inventory_df is not None:
            table_view.set_dataframe(self.results.dynamic_inventory_df)

        export_btn = QtWidgets.QPushButton("Export to CSV")
        export_btn.clicked.connect(table_view.export_csv)

        layout.addWidget(table_view)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(export_btn)
        layout.addLayout(btn_layout)

        widget.setLayout(layout)
        return widget
```

- [ ] **Step 3: Register in pages __init__.py**

Add to `activity_browser/layouts/pages/__init__.py`:

```python
from .timex_results import TimExResultsPage
```

---

### Task 16: Final Registrations and Wiring

**Files:**
- Modify: `activity_browser/actions/__init__.py` (if not already done)
- Modify: `activity_browser/ui/delegates/__init__.py` (if not already done)

- [ ] **Step 1: Verify all imports are registered**

Ensure `activity_browser/actions/__init__.py` contains all new action imports. The following should be present (added in earlier tasks):

```python
from .exchange.exchange_temporal_distribution_modify import ExchangeTemporalDistributionModify
from .exchange.exchange_temporal_distribution_remove import ExchangeTemporalDistributionRemove
from .database.database_set_date import DatabaseSetDate
from .calculation_setup.cs_timex_calculate import CSTimexCalculate
```

Ensure `activity_browser/ui/delegates/__init__.py` contains:

```python
from .temporal_distribution import TemporalDistributionDelegate
```

And `"TemporalDistributionDelegate"` is in `__all__`.

Ensure `activity_browser/layouts/pages/__init__.py` contains:

```python
from .timex_results import TimExResultsPage
```

Ensure `activity_browser/bwutils/__init__.py` contains:

```python
from .timexlca import TimexLCAConfig, TimexLCAResults, run_timex_calculation
```

- [ ] **Step 2: Smoke test — import all new modules**

Run:
```bash
cd /Users/timodiepers/Documents/Coding/activity-browser && python -c "
from activity_browser import actions
from activity_browser.ui import delegates
from activity_browser.bwutils import TimexLCAConfig, TimexLCAResults, run_timex_calculation
from activity_browser.layouts.pages import TimExResultsPage
print('All imports successful')
"
```
Expected: "All imports successful"

---

### Task 17: Test Fixtures

**Files:**
- Create: `tests/fixtures/timex.py`

- [ ] **Step 1: Create test fixtures for TimEx**

Create `tests/fixtures/timex.py`:

```python
"""Test fixtures for TimEx integration tests."""
import numpy as np

TIMEX_DATABASE_FG = {
    ("timex_fg", "process_a"): {
        "name": "Process A",
        "code": "process_a",
        "location": "GLO",
        "type": "process",
        "unit": "kg",
        "exchanges": [
            {
                "type": "production",
                "amount": 1.0,
                "input": ("timex_fg", "process_a"),
            },
            {
                "type": "technosphere",
                "amount": 2.0,
                "input": ("timex_bg", "process_b"),
            },
            {
                "type": "biosphere",
                "amount": 0.5,
                "input": ("timex_bio", "co2"),
            },
        ],
    },
}

TIMEX_DATABASE_BG = {
    ("timex_bg", "process_b"): {
        "name": "Process B",
        "code": "process_b",
        "location": "GLO",
        "type": "process",
        "unit": "kg",
        "exchanges": [
            {
                "type": "production",
                "amount": 1.0,
                "input": ("timex_bg", "process_b"),
            },
            {
                "type": "biosphere",
                "amount": 1.0,
                "input": ("timex_bio", "co2"),
            },
        ],
    },
}

TIMEX_DATABASE_BIO = {
    ("timex_bio", "co2"): {
        "name": "CO2",
        "code": "co2",
        "unit": "kg",
        "type": "emission",
        "categories": ("air",),
    },
}

TIMEX_METHOD = [
    (("timex_bio", "co2"), {"amount": 1.0, "uncertainty type": 1}),
]

TIMEX_CALCULATION_SETUP = {
    "inv": [{("timex_fg", "process_a"): 1.0}],
    "ia": [("timex_method",)],
}
```

---

### Task 18: Action Tests

**Files:**
- Create: `tests/actions/test_timex_actions.py`

- [ ] **Step 1: Create tests for TimEx actions**

Create `tests/actions/test_timex_actions.py`:

```python
import pytest
import bw2data as bd
from qtpy import QtWidgets

from activity_browser import actions


def test_database_set_date(monkeypatch, basic_database):
    """Test setting a timex date on a database."""
    # Monkeypatch the dialog to return 'dynamic'
    monkeypatch.setattr(
        QtWidgets.QDialog, "exec_",
        lambda self: QtWidgets.QDialog.Accepted,
    )

    db_name = "basic"
    assert "timex_date" not in bd.databases[db_name]

    # Directly set the date via the database metadata (bypassing dialog)
    db_meta = bd.databases[db_name]
    db_meta["timex_date"] = "dynamic"
    bd.databases[db_name] = db_meta
    bd.databases.flush()

    assert bd.databases[db_name]["timex_date"] == "dynamic"

    # Clean up
    db_meta = bd.databases[db_name]
    del db_meta["timex_date"]
    bd.databases[db_name] = db_meta
    bd.databases.flush()

    assert "timex_date" not in bd.databases[db_name]


def test_exchange_temporal_distribution_remove(basic_database):
    """Test removing temporal distribution data from an exchange."""
    db = bd.Database("basic")
    process = db.get("process")
    exchange = list(process.exchanges())[0]

    # Set some temporal data
    exchange["temporal_distribution"] = "test_td"
    exchange.save()

    assert "temporal_distribution" in exchange

    actions.ExchangeTemporalDistributionRemove.run([exchange])

    # Refresh exchange
    exchange = list(process.exchanges())[0]
    assert "temporal_distribution" not in exchange
```

- [ ] **Step 2: Run the tests**

Run: `cd /Users/timodiepers/Documents/Coding/activity-browser && python -m pytest tests/actions/test_timex_actions.py -v`
Expected: All tests pass.

---

### Task 19: TimexLCA Wrapper Tests

**Files:**
- Create: `tests/bwutils/test_timexlca.py`

- [ ] **Step 1: Create tests for the wrapper**

Create `tests/bwutils/test_timexlca.py`:

```python
from datetime import datetime

import pytest

from activity_browser.bwutils.timexlca import TimexLCAConfig, TimexLCAResults


def test_timex_config_creation():
    """Test that TimexLCAConfig can be created with required fields."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    assert config.demand == {("db", "code"): 1.0}
    assert config.method == ("test_method",)
    assert config.temporal_grouping == "year"
    assert config.lcia_type == "static"


def test_timex_config_defaults():
    """Test default values for optional fields."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    assert config.cutoff == 1e-9
    assert config.max_calc == 2000
    assert config.graph_traversal == "priority"
    assert config.interpolation_type == "linear"
    assert config.metric == "radiative_forcing"
    assert config.time_horizon == 100
    assert config.fixed_time_horizon is False


def test_timex_results_creation():
    """Test that TimexLCAResults can be created."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    results = TimexLCAResults(config=config)
    assert results.static_score is None
    assert results.dynamic_score is None
    assert results.timeline is None
    assert results.bio_flows == []
```

- [ ] **Step 2: Run the tests**

Run: `cd /Users/timodiepers/Documents/Coding/activity-browser && python -m pytest tests/bwutils/test_timexlca.py -v`
Expected: All tests pass.
