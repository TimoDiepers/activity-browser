from datetime import datetime

import pytest

from activity_browser.bwutils.timexlca import TimexLCAConfig, TimexSession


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


def test_timex_session_creation():
    """Test that TimexSession can be created."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    session = TimexSession(config)
    assert session.static_score is None
    assert session.dynamic_score is None
    assert session.timeline is None
    assert session.bio_flows == []
    assert session.tlca is None


def test_timex_session_parse_dates():
    """Test that _parse_dates handles dynamic and ISO strings."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={
            "fg": "dynamic",
            "bg": "2020-01-01",
            "other": datetime(2025, 6, 15),
        },
        starting_datetime=datetime(2025, 1, 1),
    )
    session = TimexSession(config)
    parsed = session._parse_dates()
    assert parsed["fg"] == "dynamic"
    assert parsed["bg"] == datetime(2020, 1, 1)
    assert parsed["other"] == datetime(2025, 6, 15)


def test_timex_session_resolve_name_without_tlca():
    """resolve_activity_name returns str(id) when tlca is None."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    session = TimexSession(config)
    assert session.resolve_activity_name(42) == "42"


def test_timex_session_dynamic_lcia_requires_calculate():
    """dynamic_lcia raises RuntimeError before calculate() is called."""
    config = TimexLCAConfig(
        demand={("db", "code"): 1.0},
        method=("test_method",),
        database_dates={"db": "dynamic"},
        starting_datetime=datetime(2025, 1, 1),
    )
    session = TimexSession(config)
    with pytest.raises(RuntimeError, match="Call calculate"):
        session.dynamic_lcia()
