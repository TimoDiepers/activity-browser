from datetime import datetime
from logging import getLogger

import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from qtpy import QtCore, QtWidgets

log = getLogger(__name__)


class TemporalDistributionDialog(QtWidgets.QDialog):
    """Dialog for editing temporal distributions on exchanges.

    Modeled after the UncertaintyWizard: lets the user parameterize a
    distribution via ``easy_timedelta_distribution`` and shows a live
    preview plot of the result.
    """

    def __init__(self, exchange, parent=None):
        super().__init__(parent)
        self.exchange = exchange
        self.setWindowTitle("Temporal Distribution")
        self.setMinimumSize(550, 520)

        # --- Distribution type ---
        type_box = QtWidgets.QGroupBox("Distribution type")
        self.kind_combo = QtWidgets.QComboBox()
        self.kind_combo.addItems(["uniform", "triangular", "normal"])
        type_layout = QtWidgets.QHBoxLayout()
        type_layout.addWidget(QtWidgets.QLabel("Kind:"))
        type_layout.addWidget(self.kind_combo)
        type_layout.addStretch()
        type_box.setLayout(type_layout)

        # --- Parameters ---
        param_box = QtWidgets.QGroupBox("Parameters")
        grid = QtWidgets.QGridLayout()

        grid.addWidget(QtWidgets.QLabel("Start:"), 0, 0)
        self.start_spin = QtWidgets.QSpinBox()
        self.start_spin.setRange(-10000, 10000)
        self.start_spin.setValue(0)
        grid.addWidget(self.start_spin, 0, 1)

        grid.addWidget(QtWidgets.QLabel("End:"), 1, 0)
        self.end_spin = QtWidgets.QSpinBox()
        self.end_spin.setRange(-10000, 10000)
        self.end_spin.setValue(10)
        grid.addWidget(self.end_spin, 1, 1)

        grid.addWidget(QtWidgets.QLabel("Steps:"), 2, 0)
        self.steps_spin = QtWidgets.QSpinBox()
        self.steps_spin.setRange(2, 10000)
        self.steps_spin.setValue(11)
        grid.addWidget(self.steps_spin, 2, 1)

        grid.addWidget(QtWidgets.QLabel("Resolution:"), 3, 0)
        self.resolution_combo = QtWidgets.QComboBox()
        self.resolution_combo.addItems(["Y", "M", "D", "h", "m", "s"])
        grid.addWidget(self.resolution_combo, 3, 1)

        self.param_label = QtWidgets.QLabel("Param:")
        self.param_spin = QtWidgets.QDoubleSpinBox()
        self.param_spin.setRange(-1e9, 1e9)
        self.param_spin.setDecimals(4)
        self.param_spin.setValue(0)
        self.param_label.setVisible(False)
        self.param_spin.setVisible(False)
        grid.addWidget(self.param_label, 4, 0)
        grid.addWidget(self.param_spin, 4, 1)

        param_box.setLayout(grid)

        # --- Preview plot ---
        self.figure = Figure(figsize=(5, 2.5), constrained_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumHeight(150)
        self.ax = self.figure.add_subplot(111)

        # --- Buttons ---
        button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self._save_and_accept)
        button_box.rejected.connect(self.reject)

        clear_button = QtWidgets.QPushButton("Clear")
        clear_button.clicked.connect(self._clear)
        button_box.addButton(clear_button, QtWidgets.QDialogButtonBox.ResetRole)

        # --- Layout ---
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(type_box)
        layout.addWidget(param_box)
        layout.addWidget(self.canvas, stretch=1)
        layout.addWidget(button_box)
        self.setLayout(layout)

        # --- Connections ---
        self.kind_combo.currentTextChanged.connect(self._on_kind_changed)
        self.start_spin.valueChanged.connect(self._update_preview)
        self.end_spin.valueChanged.connect(self._update_preview)
        self.steps_spin.valueChanged.connect(self._update_preview)
        self.resolution_combo.currentIndexChanged.connect(self._update_preview)
        self.param_spin.valueChanged.connect(self._update_preview)

        # --- Load existing data ---
        self._load_from_exchange()
        self._on_kind_changed(self.kind_combo.currentText())

    # ---- Loading existing TD from exchange ----

    def _load_from_exchange(self):
        td = self.exchange.get("temporal_distribution")
        if td is None:
            return
        try:
            from bw_temporalis import TemporalDistribution
            if not isinstance(td, TemporalDistribution):
                return
            dates = td.date
            amounts = td.amount
            if len(dates) < 2:
                return

            # Detect resolution by converting from the internal
            # timedelta64[s] representation.  Y and M are nonlinear so we
            # use the same fixed approximations that numpy uses when
            # *creating* timedelta64[Y/M] values (1Y = 365.25 days avg,
            # but easy_timedelta_distribution uses exact integers so we
            # match on that).
            # Numpy's exact conversion factors for nonlinear units
            SECS = {"Y": 31556952, "M": 2629746,
                    "D": 86400, "h": 3600, "m": 60, "s": 1}
            raw_seconds = dates.astype("timedelta64[s]").astype(np.int64)

            best_unit = None
            best_offsets = None
            for unit, divisor in SECS.items():
                offsets = raw_seconds // divisor
                remainders = raw_seconds % divisor
                if np.all(remainders == 0):
                    # Check that offsets are evenly spaced (linspace pattern)
                    diffs = np.diff(offsets)
                    if len(diffs) > 0 and np.all(diffs == diffs[0]):
                        best_unit = unit
                        best_offsets = offsets.tolist()
                        break
            if best_unit is None:
                return

            self.resolution_combo.setCurrentText(best_unit)
            self.start_spin.setValue(min(best_offsets))
            self.end_spin.setValue(max(best_offsets))
            self.steps_spin.setValue(len(dates))

            # Try to detect the distribution kind from the shape.
            # If it's approximately uniform → uniform; peaked → triangular.
            # We can't perfectly reverse-engineer it, but the preview will
            # regenerate anyway.
        except Exception as e:
            log.warning(f"Could not load temporal distribution: {e}")

    # ---- UI updates ----

    def _on_kind_changed(self, kind: str):
        show_param = kind in ("triangular", "normal")
        self.param_label.setVisible(show_param)
        self.param_spin.setVisible(show_param)
        if kind == "triangular":
            self.param_label.setText("Mode:")
            mid = (self.start_spin.value() + self.end_spin.value()) / 2
            self.param_spin.setValue(mid)
        elif kind == "normal":
            self.param_label.setText("Std dev:")
            spread = max(1, self.end_spin.value() - self.start_spin.value())
            self.param_spin.setValue(spread / 4)
        self._update_preview()

    def _build_td(self):
        """Build a TemporalDistribution from the current parameters, or None."""
        from bw_temporalis import easy_timedelta_distribution

        start = self.start_spin.value()
        end = self.end_spin.value()
        if start >= end:
            return None

        kind = self.kind_combo.currentText()
        param = self.param_spin.value() if kind != "uniform" else None

        try:
            return easy_timedelta_distribution(
                start=start,
                end=end,
                resolution=self.resolution_combo.currentText(),
                steps=self.steps_spin.value(),
                kind=kind,
                param=param if param else None,
            )
        except (ValueError, Exception) as e:
            log.debug(f"Cannot build distribution: {e}")
            return None

    def _update_preview(self):
        self.ax.clear()
        td = self._build_td()
        if td is None:
            self.ax.text(
                0.5, 0.5, "Invalid parameters",
                ha="center", va="center", transform=self.ax.transAxes
            )
            self.canvas.draw()
            return

        # Use the spinbox values directly for the x-axis instead of
        # converting back from td.date (which is timedelta64[s] internally
        # and can't be divided by nonlinear units like Y or M).
        start = self.start_spin.value()
        end = self.end_spin.value()
        steps = len(td.amount)
        offsets = np.linspace(start, end, steps)
        unit = self.resolution_combo.currentText()

        width = max(0.4, (end - start) / steps * 0.8) if steps > 1 else 0.4
        self.ax.bar(offsets, td.amount, width=width, alpha=0.7, color="#4a86c8")
        self.ax.set_xlabel(f"Offset ({unit})")
        self.ax.set_ylabel("Share")
        self.ax.set_title(f"{self.kind_combo.currentText()} — {steps} steps")
        self.canvas.draw()

    # ---- Save / Clear ----

    def _save_and_accept(self):
        td = self._build_td()
        if td is not None:
            self.exchange["temporal_distribution"] = td
            self.exchange.save()
        self.accept()

    def _clear(self):
        if "temporal_distribution" in self.exchange:
            del self.exchange["temporal_distribution"]
            self.exchange.save()
        self.accept()
