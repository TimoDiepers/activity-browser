from logging import getLogger

import bw2data as bd

from activity_browser import application, bwutils
from activity_browser.actions.base import ABAction, exception_dialogs
from activity_browser.ui.icons import qicons

log = getLogger(__name__)


class CSTimexCalculate(ABAction):
    """ABAction to set up a TimexLCA session and open the results page."""

    icon = qicons.calculate
    text = "Calculate (Time-explicit)"

    @staticmethod
    @exception_dialogs
    def run(cs_name: str, timex_config: dict):
        from activity_browser.layouts import pages

        if cs_name not in bd.calculation_setups:
            raise Exception(f"Calculation setup '{cs_name}' not found.")
        cs = bd.calculation_setups[cs_name]
        if not cs.get("inv"):
            raise Exception(f"Calculation setup '{cs_name}' has no functional units.")
        if not cs.get("ia"):
            raise Exception(f"Calculation setup '{cs_name}' has no impact categories.")

        fu_list = cs["inv"]
        if len(fu_list) != 1:
            raise Exception("Time-explicit LCA requires exactly one functional unit.")
        method_list = cs["ia"]
        if len(method_list) != 1:
            raise Exception("Time-explicit LCA requires exactly one impact category.")

        db_dates = timex_config.get("database_dates", {})
        if not db_dates:
            raise Exception("No database dates configured.")
        if "dynamic" not in db_dates.values():
            raise Exception("At least one database must be set to 'Dynamic'.")

        config = bwutils.TimexLCAConfig(
            demand=fu_list[0],
            method=method_list[0],
            database_dates=db_dates,
            starting_datetime=timex_config["starting_datetime"],
            temporal_grouping=timex_config.get("temporal_grouping", "year"),
            interpolation_type=timex_config.get("interpolation_type", "linear"),
            cutoff=timex_config.get("cutoff", 1e-9),
            max_calc=timex_config.get("max_calc", 2000),
            graph_traversal=timex_config.get("graph_traversal", "priority"),
        )

        session = bwutils.TimexSession(config)

        # Open the results page — it drives the three-stage calculation.
        page = pages.TimExResultsPage(cs_name, session)
        central = application.main_window.centralWidget()
        central.addToGroup("Time-explicit Results", page)
