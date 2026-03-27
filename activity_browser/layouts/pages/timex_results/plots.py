from logging import getLogger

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
    """Scatter plot of biosphere flows over time.

    Matches bw_timex's ``plot_dynamic_inventory``: marker="o", no line.
    """

    def plot(self, df: pd.DataFrame, selected_flows: list = None,
             cumulative: bool = False):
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
            self.ax.text(0.5, 0.5, "No matching flows", ha="center",
                         va="center", transform=self.ax.transAxes)
            self.canvas.draw()
            return

        aggregated = plot_df.groupby("date")["amount"].sum().reset_index()
        aggregated = aggregated.sort_values("date")

        if cumulative:
            aggregated["amount"] = aggregated["amount"].cumsum()

        self.ax.plot(
            aggregated["date"], aggregated["amount"],
            marker="o", linestyle="none",
        )

        ymin = 0 if aggregated["amount"].min() >= 0 else aggregated["amount"].min() * 1.1
        self.ax.set_ylim(bottom=ymin)
        self.ax.set_xlabel("time")
        self.ax.set_ylabel("amount [kg]")
        self.ax.grid(True)
        self.ax.set_title("Dynamic Inventory")
        self.figure.autofmt_xdate()
        self.canvas.draw()


class CharacterizedInventoryPlot(TimexPlot):
    """Scatter plot of characterized inventory over time.

    Matches bw_timex's ``plot_dynamic_characterized_inventory``:
    scatter with hue=activity_label.
    """

    def plot(self, df: pd.DataFrame, session=None, cumsum: bool = False,
             sum_by_activity: bool = False, sum_all: bool = False):
        self.reset_plot()
        self.plot_name = "Characterized Inventory"

        if df is None or df.empty:
            self.ax.text(0.5, 0.5, "No data", ha="center", va="center",
                         transform=self.ax.transAxes)
            self.canvas.draw()
            return

        plot_data = df.copy()
        amount_col = "amount"

        if cumsum:
            plot_data["amount_cum"] = plot_data["amount"].cumsum()
            amount_col = "amount_cum"

        if sum_all:
            plot_data = plot_data.groupby("date").sum(numeric_only=True).reset_index()
            if cumsum:
                plot_data["amount_cum"] = plot_data["amount"].cumsum()
            plot_data["activity_label"] = "All activities"
        elif sum_by_activity and "activity" in plot_data.columns:
            plot_data = plot_data.groupby(["date", "activity"]).sum(numeric_only=True).reset_index()
            if cumsum:
                plot_data["amount_cum"] = plot_data["amount"].cumsum()
            if session is not None:
                plot_data = session.add_activity_labels(plot_data)
            else:
                plot_data["activity_label"] = plot_data["activity"].astype(str)
        else:
            if session is not None:
                plot_data = session.add_activity_labels(plot_data)
            elif "activity" in plot_data.columns:
                plot_data["activity_label"] = plot_data["activity"].astype(str)
            else:
                plot_data["activity_label"] = "unknown"

        labels = plot_data["activity_label"].unique()
        for label in labels:
            sub = plot_data[plot_data["activity_label"] == label]
            self.ax.scatter(sub["date"], sub[amount_col], label=label, s=20)

        ymin = 0 if plot_data[amount_col].min() >= 0 else plot_data[amount_col].min() * 1.1
        self.ax.set_ylim(bottom=ymin)
        self.ax.set_xlabel("time")

        ylabel = "characterized amount"
        if session is not None and session.tlca is not None:
            metric = getattr(session.tlca, "current_metric", None)
            th = getattr(session.tlca, "current_time_horizon", None)
            if metric == "radiative_forcing":
                ylabel = "radiative forcing [W/m\u00b2]"
            elif metric == "GWP" and th is not None:
                ylabel = f"GWP{th} [kg CO\u2082-eq]"
        self.ax.set_ylabel(ylabel)

        self.ax.grid(True)
        self.ax.set_title("Characterized Inventory")

        handles, lab = self.ax.get_legend_handles_labels()
        if len(handles) <= 20:
            self.ax.legend(handles[::-1], lab[::-1], fontsize="small",
                           bbox_to_anchor=(1.05, 1), loc="upper left")
        self.figure.autofmt_xdate()
        self.canvas.draw()


_TIME_RES_DICT = {
    "year": "%Y",
    "month": "%Y-%m",
    "day": "%Y-%m-%d",
    "hour": "%Y-%m-%d %H",
}


class WaterfallPlot(TimexPlot):
    """Stacked waterfall bar chart of GWP contributions per time period.

    Replicates bw_timex's ``plot_characterized_inventory_as_waterfall``:
    x = time periods, y = GWP [kg CO2-eq], stacked by activity,
    each bar's bottom offset by the cumulative sum of previous periods.
    """

    def plot(self, df: pd.DataFrame, session=None):
        self.reset_plot()
        self.plot_name = "Waterfall"

        if df is None or df.empty:
            self.ax.text(0.5, 0.5, "No data", ha="center", va="center",
                         transform=self.ax.transAxes)
            self.canvas.draw()
            return

        plot_data = df.copy()

        # Determine time resolution format
        temporal_grouping = "year"
        if session is not None and session.config is not None:
            temporal_grouping = session.config.temporal_grouping
        time_fmt = _TIME_RES_DICT.get(temporal_grouping, "%Y")

        plot_data["period"] = plot_data["date"].dt.strftime(time_fmt)

        # Resolve activity names
        if session is not None:
            plot_data = session.add_activity_labels(plot_data)
        elif "activity" in plot_data.columns:
            plot_data["activity_label"] = plot_data["activity"].astype(str)
        else:
            plot_data["activity_label"] = "unknown"

        # Group and pivot: rows = periods, columns = activity labels
        grouped = plot_data.groupby(["period", "activity_label"], as_index=False)["amount"].sum()
        pivoted = grouped.pivot(index="period", columns="activity_label", values="amount").fillna(0)

        # Calculate waterfall bottoms: each bar starts where the previous
        # bar's total ended.
        bottom = pivoted.sum(axis=1).cumsum().shift(1).fillna(0)

        # Plot stacked bars — use pandas .plot(kind="bar", stacked=True)
        # exactly like bw_timex does
        pivoted.plot(
            kind="bar", stacked=True, ax=self.ax,
            bottom=bottom.values,
            edgecolor="black", linewidth=0.5,
        )

        self.ax.set_xticklabels(pivoted.index, rotation=45, ha="right")
        self.ax.set_ylabel("GWP [kg CO\u2082-eq]")
        self.ax.set_xlabel("")
        self.ax.set_axisbelow(True)
        self.ax.grid(True)
        self.ax.set_title("Waterfall")

        handles, labels = self.ax.get_legend_handles_labels()
        self.ax.legend(
            handles[::-1], labels[::-1], fontsize="small",
            bbox_to_anchor=(1.02, 0.5), loc="center left",
        )

        self.canvas.draw()
