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
