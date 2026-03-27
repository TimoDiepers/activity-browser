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
