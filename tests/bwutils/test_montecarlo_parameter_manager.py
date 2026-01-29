import numpy as np
import pytest

import bw2data as bd
from bw2data.parameters import ProjectParameter
from bw2data.tests import bw2test


@pytest.fixture
@bw2test
def parameter_with_uncertainty(main_window):
    """Create a project parameter with uncertainty."""
    ProjectParameter.create(
        name="test_param",
        amount=10.0,
        data={
            "uncertainty type": 5,  # triangular (stats_arrays.TriangularUncertainty.id)
            "loc": 10.0,
            "minimum": 5.0,
            "maximum": 15.0,
        },
    )
    bd.parameters.recalculate()
    yield


class TestMonteCarloParameterManager:
    def test_sample_with_scenario_baseline(self, parameter_with_uncertainty):
        """Test that scenario values become the baseline for sampling."""
        from activity_browser.bwutils.manager import MonteCarloParameterManager

        manager = MonteCarloParameterManager(seed=42)

        # Sample with a different baseline (scenario value)
        scenario_values = {"test_param": 20.0}
        sampled = manager.sample_with_scenario_baseline(scenario_values, seed=42)

        # The sampled value should be around 20.0, not 10.0
        # With triangular(loc=20, min=15, max=25), values should be in [15, 25]
        assert len(sampled) == 1
        param_name, value = list(sampled.items())[0]
        assert param_name == ("project", "test_param")
        # Value should be shifted to be around 20 (the scenario baseline)
        # Original range was [5, 15], shifted by +10 gives [15, 25]
        assert 15.0 <= value <= 25.0

    def test_sample_preserves_original_when_no_scenario(self, parameter_with_uncertainty):
        """Test that without scenario, original loc is used."""
        from activity_browser.bwutils.manager import MonteCarloParameterManager

        manager = MonteCarloParameterManager(seed=42)

        sampled = manager.sample_with_scenario_baseline({}, seed=42)

        assert len(sampled) == 1
        param_name, value = list(sampled.items())[0]
        # Value should be in original range [5, 15]
        assert 5.0 <= value <= 15.0

    def test_get_original_values(self, parameter_with_uncertainty):
        """Test getting original parameter values."""
        from activity_browser.bwutils.manager import MonteCarloParameterManager

        manager = MonteCarloParameterManager(seed=42)
        original = manager.get_original_values()

        assert "test_param" in original
        assert original["test_param"] == 10.0

    def test_restore_values(self, parameter_with_uncertainty):
        """Test restoring parameter values."""
        from activity_browser.bwutils.manager import MonteCarloParameterManager

        manager = MonteCarloParameterManager(seed=42)
        original = manager.get_original_values()

        # Modify the parameter in the database
        param = ProjectParameter.get(name="test_param")
        param.amount = 99.0
        param.save()

        # Restore
        manager.restore_values(original)

        # Check it's restored
        param = ProjectParameter.get(name="test_param")
        assert param.amount == 10.0
