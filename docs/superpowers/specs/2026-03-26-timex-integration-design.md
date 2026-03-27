# bw_timex Integration into Activity Browser — Design Spec

## Overview

Integrate the `bw_timex` package (v1.0.0+) as a first-class feature in Activity Browser, enabling time-explicit LCA calculations with full UI support for temporal distributions, database dates, TimEx-specific calculation setup, and dedicated results visualization.

## Dependency

Add `bw_timex>=1.0.0,<2` to `pyproject.toml` dependencies.

---

## 1. Temporal Distributions on Exchanges

### Exchange Table Column

Add a "Temporal Distribution" column to both input and output exchange tables in `exchanges_tab.py`.

- Cell displays a summary string, e.g., "TD: 3 steps, 0-10Y" or empty if none set.
- Uses a custom `TemporalDistributionDelegate` — clicking opens `TemporalDistributionDialog`.

### TemporalDistributionDialog

A dialog with two tabs: **Temporal Distribution** and **Temporal Evolution**.

**Temporal Distribution tab:**
- Table of (time offset, amount) pairs. Users can add/remove/edit rows.
- Time offset: integer value + unit dropdown (years, months, days, hours).
- Amount: float values (shares that should sum to 1, or raw amounts).
- "Normalize" button to auto-normalize amounts to sum to 1.
- Preview: small matplotlib plot showing the distribution shape, updates live.
- Presets dropdown: uniform, triangular, normal — auto-fills the table using `easy_timedelta_distribution` from `bw_temporalis`.
- OK/Cancel buttons.

**Temporal Evolution tab:**
- Radio buttons to switch between "Factors" and "Amounts" mode (mutually exclusive per bw_timex API).
- Table of (absolute datetime, value) pairs. Users can add/remove/edit rows.
- Datetime: QDateTimeEdit widget per row.
- Value: float (factor or absolute amount depending on mode).

**Data flow:**
- On OK (temporal distribution): calls `add_temporal_distribution_to_exchange()` from bw_timex.
- On OK (temporal evolution): calls `add_temporal_evolution_to_exchange()` from bw_timex.
- On load: reads exchange properties for `temporal_distribution` and `temporal_evolution` to populate the dialog.
- "Clear" button removes the temporal distribution/evolution from the exchange.

---

## 2. Database Dates

### Database Pane (Left Side)

- Add a "Date" column to the database list table in `databases.py`.
- Displays the date if set, "dynamic" if marked dynamic, empty otherwise.
- Right-click context menu gets a new "Set Database Date" action.

### Database Date Dialog

- Radio buttons: "Dynamic" (for foreground DBs) or "Specific Date".
- QDateEdit widget for specific dates, enabled only when "Specific Date" is selected.
- OK/Cancel.

### Storage

- Stored in database metadata via `bd.databases[name]['timex_date']` — persists with the Brightway project.
- Values: `'dynamic'` string or ISO datetime string.

### Calculation Setup Override

- In the TimEx calculation setup, a "Database Dates" table shows all databases with stored dates pre-filled.
- Users can override dates for a specific calculation without changing stored metadata.
- Columns: Database Name | Date (editable) | Type (Dynamic/Static/Not Set).
- Databases without dates show a warning indicator.

### Signal

- `signals.database.date_changed` emitted when a database date is set/changed in the pane.
- Connected to: refresh database dates table in any open TimEx calculation setup.

---

## 3. TimEx Calculation Setup

### Integration Point

Add "TimEx" as a third option in the calculation type dropdown in `CalculationSetupPage` (alongside "Standard" and "Scenario").

### UI Sections (visible when "TimEx" is selected)

1. **Functional Unit** — reuse existing FU section, restricted to a single reference flow.

2. **Starting Datetime** — QDateTimeEdit widget for when the FU occurs.

3. **Impact Category** — reuse existing section, restricted to a single method.

4. **Database Dates Table** — pre-filled from metadata, editable overrides. Columns: Database Name, Date, Type (Dynamic/Static/Not Set).

5. **Timeline Configuration:**
   - Temporal grouping: dropdown (year/month/day/hour), default "year".
   - Interpolation type: dropdown (linear/nearest), default "linear".
   - Collapsible "Advanced" section:
     - Cutoff: float spin box, default 1e-9.
     - Max calculations: int spin box, default 2000.
     - Graph traversal: dropdown (priority/bfs), default "priority".

6. **LCIA Configuration:**
   - LCIA type: dropdown (Static / Dynamic).
   - When "Dynamic" is selected:
     - Metric: dropdown (radiative_forcing / GWP).
     - Time horizon: int spin box, default 100.
     - Fixed time horizon: checkbox, default unchecked.

7. **Calculate button** — triggers the `timex_calculate` action.

### Validation (before calculate)

- At least one FU activity selected.
- Exactly one method selected.
- At least one database marked as "dynamic".
- All databases referenced by FU activities have dates set.
- Starting datetime is set.

---

## 4. Calculation Execution

### Action: `timex_calculate`

Collects all config from the setup page and runs the calculation in a background QThread.

### Execution Steps

1. Create `TimexLCA(demand, method, database_dates)`.
2. Call `build_timeline(starting_datetime, temporal_grouping, interpolation_type, cutoff, max_calc, graph_traversal)`.
3. Call `lci()`.
4. Call `static_lcia()`.
5. If dynamic LCIA selected: call `dynamic_lcia(metric, time_horizon, fixed_time_horizon)`.

### bwutils Wrapper (`bwutils/timexlca.py`)

- Wraps the sequential TimexLCA workflow.
- Assembles parameters from setup page data.
- Captures and stores all result objects: timeline DataFrame, scores, characterized inventory DataFrame, dynamic inventory DataFrame.
- Provides structured result access for the results page.
- Error handling: catches Pydantic validation errors from bw_timex and surfaces user-friendly messages.

### Threading

- Calculation runs in a QThread worker.
- Worker emits progress signals for status bar updates: "Building timeline...", "Computing LCI...", "Running LCIA...".
- UI remains responsive during calculation.
- Cancel button on progress dialog.

### After Completion

- Emits `signals.timex.calculation_finished` with results wrapper.
- Opens a new `TimExResultsPage` tab in the central widget.

---

## 5. TimEx Results Page

`TimExResultsPage` extends QTabWidget with the following sub-tabs:

### Tab 1: Overview

- Summary card: FU description, method, starting datetime, temporal grouping.
- Static score (from `static_lcia()`).
- Dynamic score (from `dynamic_lcia()`, if run) with metric and time horizon.
- Side-by-side comparison if both are available.

### Tab 2: Timeline

- Table view of the timeline DataFrame.
- Columns: date_producer, producer_name, date_consumer, consumer_name, amount, temporal_market_shares.
- Sortable, filterable.
- Export to CSV button.

### Tab 3: Dynamic Inventory Plot

Custom matplotlib plot showing biosphere flows over time (reimplemented, not using bw_timex's plot methods directly).

- Controls: flow selector (multi-select list of biosphere flows), cumulative toggle checkbox.
- Plot updates on control change.
- Export plot as image button.

### Tab 4: Characterized Inventory Plot

Custom matplotlib plot of characterized emissions over time.

- Controls: cumulative sum toggle, sum by activity toggle, sum all activities toggle.
- Stacked area or line chart depending on toggles.
- Export button.

### Tab 5: Waterfall

Waterfall bar chart showing contribution of activities to total score.

- Bars for each activity, ordered by contribution magnitude.
- Static score baseline shown as reference line if available.

### Tab 6: Inventory Table

- Table view of `dynamic_inventory_df` — date, amount, flow, activity columns.
- Sortable, filterable, exportable to CSV.

### Plot Implementation

All plots are embedded as `FigureCanvasQTAgg` matplotlib widgets, consistent with existing AB plot patterns. Plots are reimplemented from bw_timex's plotting logic to allow full control over styling, interactivity, and Qt integration.

---

## 6. Signals

### New Signals

| Signal | Payload | Emitted When |
|--------|---------|--------------|
| `signals.timex.calculation_started` | None | TimEx calculation begins |
| `signals.timex.calculation_finished` | Results wrapper object | Calculation completes successfully |
| `signals.timex.calculation_failed` | Error message string | Calculation fails |
| `signals.database.date_changed` | Database name string | Database date set/changed in pane |

### Signal Connections

- `calculation_finished` → opens TimExResultsPage with results.
- `calculation_failed` → shows error dialog.
- `database.date_changed` → refreshes database dates table in open TimEx calculation setups.
- Existing `signals.edge.changed` → refreshes temporal distribution column in exchange table.

---

## 7. File Structure

### New Files

```
activity_browser/
├── actions/
│   ├── exchange_temporal_distribution.py
│   ├── database_set_date.py
│   └── timex_calculate.py
├── bwutils/
│   └── timexlca.py
├── layouts/
│   └── pages/
│       └── timex_results/
│           ├── __init__.py
│           ├── timex_results_page.py
│           ├── tables.py
│           └── plots.py
└── ui/
    └── widgets/
        └── temporal_distribution_dialog.py
```

### Modified Files

| File | Change |
|------|--------|
| `pyproject.toml` | Add `bw_timex>=1.0.0,<2` dependency |
| `layouts/pages/activity_details/exchanges_tab.py` | Add temporal distribution column + delegate |
| `layouts/panes/databases.py` | Add date column + context menu action |
| `layouts/pages/calculation_setup/` | Add TimEx type + config sections |
| `layouts/pages/__init__.py` | Register TimExResultsPage |
| `signals.py` | Add timex and database.date_changed signals |
