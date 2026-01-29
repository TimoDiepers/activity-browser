"""Tests for GSA (Global Sensitivity Analysis) parameter support.

These tests verify that:
1. Parameter data is correctly populated during Monte Carlo simulation
2. GSA includes parameters as variables when the option is enabled
3. GSA excludes parameters when the option is disabled
"""

import numpy as np
import pytest
from copy import deepcopy

import bw2data as bd
import bw_functional as bf
from bw2data.parameters import ProjectParameter, ActivityParameter, ParameterizedExchange
from bw2data.tests import bw2test


# Reuse the same database structure as test_montecarlo.py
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


class TestParameterDataDuringMC:
    """Test that parameter_data is correctly populated during MC with parameters=True."""

    def test_parameter_data_populated_during_mc(self, database_with_parameterized_exchange):
        """Run MC with parameters=True, verify mc.parameter_data is populated
        with correct structure and values list length == iterations.
        """
        from activity_browser.bwutils.montecarlo import MonteCarloLCA

        iterations = 5
        mc = MonteCarloLCA("test_cs")
        mc.calculate(iterations=iterations, seed=42, parameters=True)

        # parameter_data should be populated
        assert mc.parameter_data, "parameter_data should not be empty"

        # Check that we have entries for our parameters
        # The key format is "group:name"
        assert any("emission_factor" in key for key in mc.parameter_data.keys()), \
            "emission_factor should be in parameter_data"
        assert any("local_factor" in key for key in mc.parameter_data.keys()), \
            "local_factor should be in parameter_data"

        # Check structure of each parameter entry
        for param_key, param_info in mc.parameter_data.items():
            assert "name" in param_info, "parameter entry should have 'name'"
            assert "group" in param_info, "parameter entry should have 'group'"
            assert "values" in param_info, "parameter entry should have 'values'"
            assert "uncertainty type" in param_info, "parameter entry should have 'uncertainty type'"

            # Values list length should equal iterations
            assert len(param_info["values"]) == iterations, \
                f"values list length should be {iterations}, got {len(param_info['values'])}"

        # Check that emission_factor values are within expected range (triangular [5, 15])
        emission_factor_key = next(k for k in mc.parameter_data.keys() if "emission_factor" in k)
        emission_factor_values = mc.parameter_data[emission_factor_key]["values"]
        for val in emission_factor_values:
            assert 5.0 <= val <= 15.0, \
                f"emission_factor value {val} should be in range [5.0, 15.0]"


class TestGSAIncludesParameters:
    """Test that GSA includes parameters when the checkbox is checked."""

    def test_gsa_includes_parameters_when_checked(self, database_with_parameterized_exchange):
        """Run MC with parameters, then GSA with include_parameters_as_variables=True,
        verify parameters appear in GSA.df_final with 'P:' prefix in GSA name.
        """
        from activity_browser.bwutils.montecarlo import MonteCarloLCA
        from activity_browser.bwutils.sensitivity_analysis import GlobalSensitivityAnalysis

        # First run MC with ONLY parameter uncertainty enabled
        # This avoids complexity with biosphere/technosphere exchange filtering
        # which can have issues with functional databases in test setup
        iterations = 20  # Need enough iterations for GSA to work
        mc = MonteCarloLCA("test_cs")
        mc.calculate(
            iterations=iterations,
            seed=42,
            parameters=True,
            technosphere=False,
            biosphere=False,
            cf=False,
        )

        # Verify parameter_data is populated
        assert mc.parameter_data, "parameter_data should be populated"

        # Run GSA with parameters included
        gsa = GlobalSensitivityAnalysis(mc)
        gsa.perform_GSA(
            act_number=0,
            method_number=0,
            cutoff_technosphere=0.01,
            cutoff_biosphere=0.01,
            include_parameters_as_variables=True,
        )

        # Check that df_final exists and has results
        assert gsa.df_final is not None, "GSA df_final should not be None"
        assert len(gsa.df_final) > 0, "GSA df_final should have entries"

        # Check for parameter entries with "P:" prefix
        gsa_names = gsa.df_final["GSA name"].tolist()
        parameter_entries = [name for name in gsa_names if name.startswith("P:")]

        assert len(parameter_entries) > 0, \
            f"Should have parameter entries with 'P:' prefix, but found none. GSA names: {gsa_names}"

        # Check that our specific parameters are included
        param_names_str = " ".join(parameter_entries)
        assert "emission_factor" in param_names_str, \
            f"emission_factor should be in parameter GSA names: {parameter_entries}"
        assert "local_factor" in param_names_str, \
            f"local_factor should be in parameter GSA names: {parameter_entries}"


class TestGSAExcludesParameters:
    """Test that GSA excludes parameters when the checkbox is unchecked."""

    def test_gsa_excludes_parameters_when_unchecked(self, database_with_parameterized_exchange):
        """Run MC with parameters, then GSA with include_parameters_as_variables=False,
        verify no 'P:' entries in results.
        """
        from activity_browser.bwutils.montecarlo import MonteCarloLCA
        from activity_browser.bwutils.sensitivity_analysis import GlobalSensitivityAnalysis

        # First run MC with ONLY parameter uncertainty enabled
        iterations = 20
        mc = MonteCarloLCA("test_cs")
        mc.calculate(
            iterations=iterations,
            seed=42,
            parameters=True,
            technosphere=False,
            biosphere=False,
            cf=False,
        )

        # Verify parameter_data is populated
        assert mc.parameter_data, "parameter_data should be populated"

        # Run GSA with parameters EXCLUDED
        gsa = GlobalSensitivityAnalysis(mc)
        gsa.perform_GSA(
            act_number=0,
            method_number=0,
            cutoff_technosphere=0.01,
            cutoff_biosphere=0.01,
            include_parameters_as_variables=False,  # Exclude parameters
        )

        # When parameters are excluded and there's no other uncertainty source,
        # the GSA should have an empty or None df_final
        # Check that there are NO parameter entries with "P:" prefix
        if gsa.df_final is not None and len(gsa.df_final) > 0:
            gsa_names = gsa.df_final["GSA name"].tolist()
            parameter_entries = [name for name in gsa_names if name.startswith("P:")]
            assert len(parameter_entries) == 0, \
                f"Should NOT have parameter entries with 'P:' prefix when excluded, but found: {parameter_entries}"
