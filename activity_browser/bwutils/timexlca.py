from dataclasses import dataclass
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


class TimexSession:
    """Holds a TimexLCA instance and exposes two calculation stages.

    Stage 1: calculate       → build_timeline + lci + static_lcia
    Stage 2: dynamic_lcia    → dynamic characterization (re-runnable)
    """

    def __init__(self, config: TimexLCAConfig):
        self.config = config
        self.tlca = None
        self.timeline: Optional[pd.DataFrame] = None
        self.dynamic_inventory_df: Optional[pd.DataFrame] = None
        self.static_score: Optional[float] = None
        self.characterized_inventory: Optional[pd.DataFrame] = None
        self.dynamic_score: Optional[float] = None
        self.bio_flows: list = []

    # -- helpers --

    def _parse_dates(self) -> dict:
        parsed = {}
        for db_name, date_val in self.config.database_dates.items():
            if date_val == "dynamic":
                parsed[db_name] = "dynamic"
            elif isinstance(date_val, str):
                parsed[db_name] = datetime.fromisoformat(date_val)
            else:
                parsed[db_name] = date_val
        return parsed

    def resolve_activity_name(self, activity_id: int) -> str:
        """Resolve a time-mapped activity ID to a human-readable name."""
        if self.tlca is None:
            return str(activity_id)
        try:
            return self.tlca.get_activity_name_from_time_mapped_id(activity_id)
        except (KeyError, AttributeError):
            return str(activity_id)

    def add_activity_labels(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add an 'activity_label' column with resolved names."""
        if df is None or "activity" not in df.columns:
            return df
        cache = {
            aid: self.resolve_activity_name(aid)
            for aid in df["activity"].unique()
        }
        df = df.copy()
        df["activity_label"] = df["activity"].map(cache)
        return df

    # -- stages --

    def calculate(self):
        """Stage 1: build timeline + LCI + static LCIA."""
        from bw_timex import TimexLCA

        log.info("Creating TimexLCA instance…")
        self.tlca = TimexLCA(
            demand=self.config.demand,
            method=self.config.method,
            database_dates=self._parse_dates(),
        )

        log.info("Building timeline…")
        self.tlca.build_timeline(
            starting_datetime=self.config.starting_datetime,
            temporal_grouping=self.config.temporal_grouping,
            interpolation_type=self.config.interpolation_type,
            cutoff=self.config.cutoff,
            max_calc=self.config.max_calc,
            graph_traversal=self.config.graph_traversal,
        )
        self.timeline = self.tlca.timeline

        log.info("Computing LCI…")
        self.tlca.lci()

        log.info("Running static LCIA…")
        self.tlca.static_lcia()

        self.static_score = self.tlca.static_score
        self.dynamic_inventory_df = self.tlca.dynamic_inventory_df
        if self.dynamic_inventory_df is not None and "flow" in self.dynamic_inventory_df.columns:
            self.bio_flows = list(self.dynamic_inventory_df["flow"].unique())
        log.info("Stage 1 complete. Static score: %s", self.static_score)

    def dynamic_lcia(self, metric: str = "radiative_forcing",
                     time_horizon: int = 100,
                     fixed_time_horizon: bool = False):
        """Stage 2: dynamic characterization (re-runnable)."""
        if self.tlca is None or not hasattr(self.tlca, "lca"):
            raise RuntimeError("Call calculate() first.")

        log.info("Running dynamic LCIA (metric=%s, horizon=%d)…", metric, time_horizon)
        self.tlca.dynamic_lcia(
            metric=metric,
            time_horizon=time_horizon,
            fixed_time_horizon=fixed_time_horizon,
        )
        self.characterized_inventory = self.tlca.characterized_inventory
        self.dynamic_score = self.tlca.dynamic_score
        log.info("Dynamic LCIA complete. Dynamic score: %s", self.dynamic_score)
