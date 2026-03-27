from datetime import datetime
from logging import getLogger

from qtpy import QtCore, QtWidgets

from activity_browser.bwutils.timexlca import TimexSession
from activity_browser.signals import signals

from .plots import CharacterizedInventoryPlot, DynamicInventoryPlot, WaterfallPlot
from .tables import TimexDataFrameView

log = getLogger(__name__)


# ---------------------------------------------------------------------------
# Worker — "succeeded" instead of "finished" to avoid shadowing QThread.finished
# ---------------------------------------------------------------------------

class _StageWorker(QtCore.QThread):
    succeeded = QtCore.Signal()
    error = QtCore.Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self._fn()
            self.succeeded.emit()
        except Exception as e:
            log.error("Time-explicit stage failed: %s", e, exc_info=True)
            self.error.emit(str(e))


# ---------------------------------------------------------------------------
# Results page
# ---------------------------------------------------------------------------

class TimExResultsPage(QtWidgets.QWidget):
    """Time-explicit LCA results page.

    Stage 1 runs automatically on creation (timeline + LCI + static LCIA).
    Stage 2 (dynamic characterization) is triggered manually and re-runnable.
    """

    def __init__(self, cs_name: str, session: TimexSession, parent=None):
        super().__init__(parent)
        self.cs_name = cs_name
        self.session = session
        self._worker = None

        ts = datetime.now().strftime("%H:%M:%S")
        self.setObjectName(f"Time-explicit-{cs_name}-{ts}")
        self.setWindowTitle(f"Time-explicit: {cs_name} [{ts}]")

        # --- status ---
        self.status_label = QtWidgets.QLabel("Calculating...")
        self.status_label.setStyleSheet("font-weight: bold;")

        # --- tabs ---
        self.tabs = QtWidgets.QTabWidget()

        # --- characterization panel (shown after stage 1) ---
        self.char_panel = self._build_char_panel()
        self.char_panel.hide()

        # --- layout ---
        layout = QtWidgets.QVBoxLayout()
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.status_label)
        layout.addWidget(self.tabs, stretch=1)
        layout.addWidget(self.char_panel)
        self.setLayout(layout)

        # Auto-run stage 1
        self._run_stage1()

    # ------------------------------------------------------------------
    # Characterization panel
    # ------------------------------------------------------------------

    def _build_char_panel(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Dynamic Characterization")
        lay = QtWidgets.QHBoxLayout()

        lay.addWidget(QtWidgets.QLabel("Metric:"))
        self.metric_combo = QtWidgets.QComboBox()
        self.metric_combo.addItems(["radiative_forcing", "GWP"])
        lay.addWidget(self.metric_combo)

        lay.addWidget(QtWidgets.QLabel("Time horizon:"))
        self.time_horizon_spin = QtWidgets.QSpinBox()
        self.time_horizon_spin.setRange(1, 10000)
        self.time_horizon_spin.setValue(100)
        self.time_horizon_spin.setSuffix(" years")
        lay.addWidget(self.time_horizon_spin)

        self.fixed_th_check = QtWidgets.QCheckBox("Fixed time horizon")
        lay.addWidget(self.fixed_th_check)

        self.char_button = QtWidgets.QPushButton("Run Characterization")
        self.char_button.setStyleSheet("background-color: #57965C;")
        self.char_button.clicked.connect(self._run_stage2)
        lay.addWidget(self.char_button)

        lay.addStretch()
        box.setLayout(lay)
        return box

    # ------------------------------------------------------------------
    # Stage 1 – calculate (timeline + LCI + static LCIA) — auto-run
    # ------------------------------------------------------------------

    def _run_stage1(self):
        self._set_status("Building timeline + LCI + static LCIA...")
        self._run_worker(self.session.calculate, self._on_stage1_done)

    def _on_stage1_done(self):
        self._add_overview_tab()
        self._add_timeline_tab()
        self._add_dynamic_inventory_tab()
        self._add_inventory_table_tab()
        self.char_panel.show()
        self._set_status(
            "Calculation complete. Static score: "
            f"{self.session.static_score:.6g} — "
            "configure characterization below and click Run."
        )

    def _add_overview_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        self.overview_text = QtWidgets.QTextEdit()
        self.overview_text.setReadOnly(True)
        self._refresh_overview()
        layout.addWidget(self.overview_text)

        self.tabs.insertTab(0, tab, "Overview")
        self.tabs.setCurrentIndex(0)

    def _refresh_overview(self):
        s = self.session
        c = s.config
        lines = [
            f"<h3>Time-explicit Results — {self.cs_name}</h3>",
            f"<b>Method:</b> {c.method}",
            f"<b>Starting datetime:</b> {c.starting_datetime}",
            f"<b>Temporal grouping:</b> {c.temporal_grouping}",
            f"<b>Interpolation:</b> {c.interpolation_type}",
            "<hr>",
        ]
        if s.static_score is not None:
            lines.append(f"<b>Static score:</b> {s.static_score:.6g}")
        if s.dynamic_score is not None:
            lines.append(f"<b>Dynamic score:</b> {s.dynamic_score:.6g}")
        if s.static_score is not None and s.dynamic_score is not None and s.static_score != 0:
            diff = s.dynamic_score - s.static_score
            pct = diff / abs(s.static_score) * 100
            lines.append(f"<b>Difference:</b> {diff:.6g} ({pct:+.1f}%)")
        if s.timeline is not None:
            lines.append(f"<b>Timeline rows:</b> {len(s.timeline)}")
        if s.dynamic_inventory_df is not None:
            lines.append(f"<b>Inventory rows:</b> {len(s.dynamic_inventory_df)}")

        self.overview_text.setHtml("<br>".join(lines))

    def _add_timeline_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        view = TimexDataFrameView(tab)
        if self.session.timeline is not None:
            display_cols = [c for c in [
                "date_producer", "producer_name", "date_consumer", "consumer_name",
                "amount", "temporal_market_shares",
            ] if c in self.session.timeline.columns]
            view.set_dataframe(self.session.timeline[display_cols])
        layout.addWidget(view)

        btn = QtWidgets.QPushButton("Export CSV")
        btn.clicked.connect(view.export_csv)
        lay = QtWidgets.QHBoxLayout()
        lay.addStretch()
        lay.addWidget(btn)
        layout.addLayout(lay)

        self.tabs.addTab(tab, "Timeline")

    def _add_dynamic_inventory_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        ctrl = QtWidgets.QHBoxLayout()
        ctrl.addWidget(QtWidgets.QLabel("Flows:"))

        flow_list = QtWidgets.QListWidget()
        flow_list.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
        flow_list.setMaximumHeight(100)
        for f in self.session.bio_flows:
            flow_list.addItem(str(f))
        ctrl.addWidget(flow_list)

        cum_check = QtWidgets.QCheckBox("Cumulative")
        ctrl.addWidget(cum_check)
        ctrl.addStretch()
        layout.addLayout(ctrl)

        plot = DynamicInventoryPlot(tab)
        layout.addWidget(plot, stretch=1)

        export_lay = QtWidgets.QHBoxLayout()
        png_btn = QtWidgets.QPushButton("Export PNG")
        png_btn.clicked.connect(plot.to_png)
        svg_btn = QtWidgets.QPushButton("Export SVG")
        svg_btn.clicked.connect(plot.to_svg)
        export_lay.addWidget(png_btn)
        export_lay.addWidget(svg_btn)
        export_lay.addStretch()
        layout.addLayout(export_lay)

        def update():
            sel = [item.text() for item in flow_list.selectedItems()]
            try:
                sel_typed = [int(s) for s in sel]
            except ValueError:
                sel_typed = sel
            plot.plot(self.session.dynamic_inventory_df, sel_typed or None, cum_check.isChecked())

        flow_list.itemSelectionChanged.connect(update)
        cum_check.toggled.connect(lambda: update())
        update()

        self.tabs.addTab(tab, "Dynamic Inventory")

    def _add_inventory_table_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        view = TimexDataFrameView(tab)
        if self.session.dynamic_inventory_df is not None:
            view.set_dataframe(self.session.dynamic_inventory_df)
        layout.addWidget(view)

        btn = QtWidgets.QPushButton("Export CSV")
        btn.clicked.connect(view.export_csv)
        lay = QtWidgets.QHBoxLayout()
        lay.addStretch()
        lay.addWidget(btn)
        layout.addLayout(lay)

        self.tabs.addTab(tab, "Inventory Table")

    # ------------------------------------------------------------------
    # Stage 2 – dynamic LCIA (re-runnable)
    # ------------------------------------------------------------------

    def _run_stage2(self):
        metric = self.metric_combo.currentText()
        th = self.time_horizon_spin.value()
        fixed = self.fixed_th_check.isChecked()

        self.char_button.setEnabled(False)
        self._set_status(f"Dynamic LCIA (metric={metric}, horizon={th})...")

        fn = lambda: self.session.dynamic_lcia(metric=metric, time_horizon=th, fixed_time_horizon=fixed)
        self._run_worker(fn, self._on_stage2_done)

    def _on_stage2_done(self):
        self.char_button.setEnabled(True)

        # Remove old characterization tabs if re-running
        self._remove_tab("Characterized Inventory")
        self._remove_tab("Waterfall")

        self._add_characterized_tab()
        self._add_waterfall_tab()

        self._refresh_overview()
        self._set_status("All stages complete.")
        signals.timex.calculation_finished.emit(self.session)

    def _add_characterized_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        ctrl = QtWidgets.QHBoxLayout()
        cum_check = QtWidgets.QCheckBox("Cumulative")
        activity_check = QtWidgets.QCheckBox("Sum by activity")
        total_check = QtWidgets.QCheckBox("Sum all")
        ctrl.addWidget(cum_check)
        ctrl.addWidget(activity_check)
        ctrl.addWidget(total_check)
        ctrl.addStretch()
        layout.addLayout(ctrl)

        plot = CharacterizedInventoryPlot(tab)
        layout.addWidget(plot, stretch=1)

        export_lay = QtWidgets.QHBoxLayout()
        png_btn = QtWidgets.QPushButton("Export PNG")
        png_btn.clicked.connect(plot.to_png)
        svg_btn = QtWidgets.QPushButton("Export SVG")
        svg_btn.clicked.connect(plot.to_svg)
        export_lay.addWidget(png_btn)
        export_lay.addWidget(svg_btn)
        export_lay.addStretch()
        layout.addLayout(export_lay)

        def update():
            plot.plot(
                self.session.characterized_inventory,
                session=self.session,
                cumsum=cum_check.isChecked(),
                sum_by_activity=activity_check.isChecked(),
                sum_all=total_check.isChecked(),
            )

        cum_check.toggled.connect(lambda: update())
        activity_check.toggled.connect(lambda: update())
        total_check.toggled.connect(lambda: update())
        update()

        self.tabs.addTab(tab, "Characterized Inventory")
        self.tabs.setCurrentWidget(tab)

    def _add_waterfall_tab(self):
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        metric = getattr(self.session.tlca, "current_metric", None)
        if metric != "GWP":
            hint = QtWidgets.QLabel(
                "The waterfall plot is only available for the GWP metric.\n"
                "Please run characterization with metric set to GWP."
            )
            hint.setAlignment(QtCore.Qt.AlignCenter)
            hint.setStyleSheet("font-size: 14px; color: #888; padding: 40px;")
            layout.addWidget(hint, stretch=1)
            self.tabs.addTab(tab, "Waterfall")
            return

        plot = WaterfallPlot(tab)
        plot.plot(self.session.characterized_inventory, session=self.session)
        layout.addWidget(plot, stretch=1)

        export_lay = QtWidgets.QHBoxLayout()
        png_btn = QtWidgets.QPushButton("Export PNG")
        png_btn.clicked.connect(plot.to_png)
        svg_btn = QtWidgets.QPushButton("Export SVG")
        svg_btn.clicked.connect(plot.to_svg)
        export_lay.addWidget(png_btn)
        export_lay.addWidget(svg_btn)
        export_lay.addStretch()
        layout.addLayout(export_lay)

        self.tabs.addTab(tab, "Waterfall")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _run_worker(self, fn, on_done):
        worker = _StageWorker(fn, self)
        worker.succeeded.connect(on_done)
        worker.error.connect(self._on_error)
        self._worker = worker
        worker.start()

    def _on_error(self, msg: str):
        self._set_status(f"Error: {msg}")
        self.char_button.setEnabled(True)
        signals.timex.calculation_failed.emit(msg)
        QtWidgets.QMessageBox.critical(self, "Time-explicit Error", msg)

    def _set_status(self, text: str):
        self.status_label.setText(text)
        log.info(text)

    def _remove_tab(self, title: str):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == title:
                w = self.tabs.widget(i)
                self.tabs.removeTab(i)
                w.deleteLater()
                return
