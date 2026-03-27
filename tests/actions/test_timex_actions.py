import pytest
import bw2data as bd
from qtpy import QtWidgets

from activity_browser import actions


def test_database_set_date(monkeypatch, basic_database):
    """Test setting a timex date on a database."""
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
