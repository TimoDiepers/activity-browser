import numpy as np
import pytest
from copy import deepcopy

import bw2data as bd
import bw_functional as bf
from bw2data.parameters import ProjectParameter, ActivityParameter, ParameterizedExchange
from bw2data.tests import bw2test


DATABASE_WITH_PARAMS = {
    ("test_db", "elementary"): {
        "name": "elementary",
        "code": "elementary",
        "unit": "kg",
        "type": "emission",
        "categories": ("air",),
    },
    ("test_db", "process"): {
        "name": "process",
        "code": "process",
        "location": "GLO",
        "type": "multifunctional",
        "exchanges": [
            {
                "type": "production",
                "amount": 1,
                "input": ("test_db", "product"),
            },
            {
                "type": "biosphere",
                "amount": 10,
                "input": ("test_db", "elementary"),
            },
        ],
    },
    ("test_db", "product"): {
        "name": "product",
        "code": "product",
        "location": "GLO",
        "type": "product",
        "unit": "kg",
        "processor": ("test_db", "process"),
    },
}

METHOD = [(("test_db", "elementary"), {"amount": 1.0, "uncertainty type": 1})]

CALCULATION_SETUP = {
    "inv": [{("test_db", "product"): 1.0}],
    "ia": [("test_method",)],
}


@pytest.fixture
@bw2test
def database_with_parameterized_exchange(main_window):
    """Create a database with a parameterized exchange."""
    db = bf.FunctionalSQLiteDatabase("test_db")
    db.write(deepcopy(DATABASE_WITH_PARAMS), process=True)
    db.metadata["dirty"] = True
    bd.databases.flush()

    mthd = bd.Method(("test_method",))
    mthd.register(unit="kg", num_cfs=1)
    mthd.write(deepcopy(METHOD), process=True)

    # Create a project parameter with uncertainty (triangular = type 5)
    ProjectParameter.create(
        name="emission_factor",
        amount=10.0,
        data={
            "uncertainty type": 5,  # triangular
            "loc": 10.0,
            "minimum": 5.0,
            "maximum": 15.0,
        },
    )

    # Create activity parameter group and parameterized exchange
    process = bd.get_activity(("test_db", "process"))
    group = "test_db_process"

    ActivityParameter.create(
        group=group,
        database="test_db",
        code="process",
        name="local_factor",
        formula="emission_factor * 1",
        amount=10.0,
        data={},
    )

    # Find the biosphere exchange and parameterize it
    for exc in process.exchanges():
        if exc["type"] == "biosphere":
            ParameterizedExchange.create(
                group=group,
                exchange=exc._document.id,
                formula="local_factor",
            )
            break

    bd.parameters.recalculate()
    bd.calculation_setups["test_cs"] = CALCULATION_SETUP
    bd.calculation_setups.flush()

    yield db


class TestMonteCarloLCAWithParameters:
    def test_calculate_with_parameters_enabled(self, database_with_parameterized_exchange):
        """Test that MC calculation works with parameters enabled."""
        from activity_browser.bwutils.montecarlo import MonteCarloLCA

        mc = MonteCarloLCA("test_cs")
        mc.calculate(iterations=5, seed=42, parameters=True)

        # Should have results
        assert mc.results.shape == (5, 1, 1)
        # Results should vary (not all the same)
        assert not np.allclose(mc.results, mc.results[0])

    def test_parameters_restored_after_calculation(self, database_with_parameterized_exchange):
        """Test that parameter values are restored after MC calculation."""
        original_amount = ProjectParameter.get(name="emission_factor").amount

        from activity_browser.bwutils.montecarlo import MonteCarloLCA

        mc = MonteCarloLCA("test_cs")
        mc.calculate(iterations=5, seed=42, parameters=True)

        restored_amount = ProjectParameter.get(name="emission_factor").amount
        assert restored_amount == original_amount

    def test_calculate_without_parameters(self, database_with_parameterized_exchange):
        """Test that MC calculation still works with parameters disabled."""
        from activity_browser.bwutils.montecarlo import MonteCarloLCA

        mc = MonteCarloLCA("test_cs")
        mc.calculate(iterations=5, seed=42, parameters=False)

        assert mc.results.shape == (5, 1, 1)

    def test_results_vary_with_parameter_uncertainty(self, database_with_parameterized_exchange):
        """Test that results vary when parameter uncertainty is sampled."""
        from activity_browser.bwutils.montecarlo import MonteCarloLCA

        mc = MonteCarloLCA("test_cs")

        # Run without parameter uncertainty (and no other uncertainty)
        mc.calculate(iterations=10, seed=42, parameters=False, technosphere=False, biosphere=False)
        results_no_params = mc.results.copy()

        # Run with parameter uncertainty (and no other uncertainty)
        mc.calculate(iterations=10, seed=42, parameters=True, technosphere=False, biosphere=False)
        results_with_params = mc.results.copy()

        # Without parameters (and no other uncertainty), results should be identical
        assert np.allclose(results_no_params, results_no_params[0])

        # With parameters, results should vary
        assert not np.allclose(results_with_params, results_with_params[0])
