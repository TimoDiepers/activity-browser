from collections import defaultdict
from time import time
from typing import Optional, Union
from logging import getLogger

import bw2calc as bc
import bw2data as bd
import bw_processing as bp
import numpy as np
import pandas as pd
from stats_arrays import MCRandomNumberGenerator

from activity_browser.mod import bw2data as bd

from .manager import MonteCarloParameterManager

log = getLogger(__name__)


class MonteCarloLCA(object):
    """A Monte Carlo LCA for multiple reference flows and methods loaded from a calculation setup."""

    def __init__(self, cs_name):
        if cs_name not in bd.calculation_setups:
            raise ValueError("{} is not a known `calculation_setup`.".format(cs_name))

        self.cs_name = cs_name
        self.cs = bd.calculation_setups[cs_name]
        self.seed = None
        self.cf_rngs = {}
        self.CF_rng_vectors = {}
        self.include_technosphere = True
        self.include_biosphere = True
        self.include_cfs = False
        # Needs substantial rework for BW 2.5
        self.include_parameters = False
        # self.param_rng = None
        self.param_cols = ["row", "col", "type"]

        # self.tech_rng: Optional[Union[MCRandomNumberGenerator, np.ndarray]] = None
        # self.bio_rng: Optional[Union[MCRandomNumberGenerator, np.ndarray]] = None
        # self.cf_rng: Optional[Union[MCRandomNumberGenerator, np.ndarray]] = None

        # reference flows
        self.func_units = self.cs["inv"]
        self.rev_fu_index = {i: fu for i, fu in enumerate(self.func_units)}
        self.func_units_multilca = {str(i): fu for i, fu in enumerate(self.func_units)}

        # activities
        self.activity_keys = [list(fu.keys())[0] for fu in self.func_units]
        self.activity_index = {
            key: index for index, key in enumerate(self.activity_keys)
        }
        self.rev_activity_index = {
            index: key for index, key in enumerate(self.activity_keys)
        }

        # methods
        self.methods = list(self.cs["ia"])
        self.method_index = {m: i for i, m in enumerate(self.methods)}
        self.rev_method_index = {i: m for i, m in enumerate(self.methods)}

        # GSA calculation variables
        self.A_matrices = list()
        self.B_matrices = list()
        self.CF_dict = defaultdict(list)
        self.parameter_exchanges = list()
        self.parameters = list()
        self.parameter_data = defaultdict(dict)

        self.results = list()

        # Not needed - always call .calculate?
        # self.lca = self.construct_lca(
        #     demands=self.func_units,
        #     method_config={"impact_categories": self.methods},
        #     technosphere=self.include_technosphere,
        #     biosphere=self.include_biosphere,
        #     characterization=self.include_cfs,
        # )

    def construct_lca(
        self,
        demands: dict,
        method_config: dict,
        technosphere: bool = True,
        biosphere: bool = True,
        characterization: bool = True,
        seed_override: Optional[int] = None,
        extra_data_objs: Optional[list] = None,
        use_arrays: bool = False,
    ) -> bc.MultiLCA:
        log.info(f"Monte Carlo demands: {demands}")
        log.info(f"Monte Carlo impact categories: {method_config}")
        demands = {
            index: {bd.get_activity(k).id: v for k, v in fu.items()}
            for index, fu in demands.items()
        }
        data_objs = bd.get_multilca_data_objs(
            functional_units=demands,
            method_config=method_config
        )
        # Append any extra data objects (e.g., presampled parameter datapackages)
        if extra_data_objs:
            data_objs.extend(extra_data_objs)

        return bc.MultiLCA(
            demands=demands,
            method_config=method_config,
            data_objs=data_objs,
            selective_use={
                "technosphere_matrix": {"use_distributions": technosphere, "use_arrays": use_arrays},
                "biosphere_matrix": {"use_distributions": biosphere, "use_arrays": use_arrays},
                "characterization_matrix": {"use_distributions": characterization},
            },
            seed_override=seed_override,
            use_arrays=use_arrays,
        )

    # def unify_param_exchanges(self, data: np.ndarray) -> np.ndarray:
    #     """Convert an array of parameterized exchanges from input/output keys
    #     into row/col values using dicts generated in bw.LCA object.

    #     If any given exchange does not exist in the current LCA matrix,
    #     it will be dropped from the returned array.
    #     """

    #     def key_to_rowcol(x) -> Optional[tuple]:
    #         if x["type"] in [0, 1]:
    #             row = self.lca.activity_dict.get(x["input"], None)
    #             col = self.lca.product_dict.get(x["output"], None)
    #         else:
    #             row = self.lca.biosphere_dict.get(x["input"], None)
    #             col = self.lca.activity_dict.get(x["output"], None)
    #         # if either the row or the column is None, return np.NaN.
    #         if row is None or col is None:
    #             return None
    #         return row, col, x["type"], x["amount"]

    #     # Convert the data and store in a new array, dropping Nones.
    #     converted = (key_to_rowcol(d) for d in data)
    #     unified = np.array(
    #         [x for x in converted if x is not None],
    #         dtype=[("row", "<u4"), ("col", "<u4"), ("type", "u1"), ("amount", "<f4")],
    #     )
    #     return unified

    # def load_data(self) -> None:
    #     """Constructs the random number generators for all of the matrices that
    #     can be altered by uncertainty.

    #     If any of these uncertain calculations are not included, the initial
    #     amounts of the 'params' matrices are used in place of generating
    #     a vector
    #     """
    #     self.lca.load_lci_data()

    #     self.tech_rng = (
    #         MCRandomNumberGenerator(self.lca.tech_params, seed=self.seed)
    #         if self.include_technosphere
    #         else self.lca.tech_params["amount"].copy()
    #     )
    #     self.bio_rng = (
    #         MCRandomNumberGenerator(self.lca.bio_params, seed=self.seed)
    #         if self.include_biosphere
    #         else self.lca.bio_params["amount"].copy()
    #     )

    #     if self.lca.lcia:
    #         self.cf_rngs = (
    #             {}
    #         )  # we need as many cf_rng as impact categories, because they are of different size
    #         for m in self.methods:
    #             self.lca.switch_method(m)
    #             self.lca.load_lcia_data()
    #             self.cf_rngs[m] = (
    #                 MCRandomNumberGenerator(self.lca.cf_params, seed=self.seed)
    #                 if self.include_cfs
    #                 else self.lca.cf_params["amount"].copy()
    #             )
    #     # Construct the MC parameter manager
    #     if self.include_parameters:
    #         self.param_rng = MonteCarloParameterManager(seed=self.seed)

    #     (
    #         self.lca.activity_dict_rev,
    #         self.lca.product_dict_rev,
    #         self.lca.biosphere_dict_rev,
    #     ) = self.lca.reverse_dict()

    def calculate(self, iterations: int = 10, seed: Optional[int] = None, **kwargs):
        """Main calculate method for the MC LCA class, allows fine-grained control
        over which uncertainties are included when running MC sampling.
        """
        start = time()
        self.iterations = iterations
        self.seed = seed or bc.utils.get_seed()
        self.include_technosphere = kwargs.get("technosphere", True)
        self.include_biosphere = kwargs.get("biosphere", True)
        self.include_cfs = kwargs.get("cf", True)
        self.include_parameters = kwargs.get("parameters", False)

        # Initialize parameter manager if needed
        self.param_manager = None
        self._param_datapackage = None
        if self.include_parameters:
            self.param_manager = MonteCarloParameterManager(seed=self.seed)
            # Presample all parameter-derived exchange values upfront
            self._param_datapackage = self._create_parameter_datapackage(iterations)

        self._run_calculation(iterations)

        log.info(
            f"Monte Carlo LCA: finished {iterations} iterations for {len(self.func_units)} reference flows and "
            f"{len(self.methods)} methods in {np.round(time() - start, 2)} seconds."
        )

    def _create_parameter_datapackage(self, iterations: int) -> bp.Datapackage:
        """Presample parameter values and create a datapackage with exchange amounts.

        This approach uses in-memory formula evaluation for efficiency:
        1. All parameter samples are generated upfront in one batch
        2. Exchange formulas are evaluated in-memory using Interpreter (no DB writes)
        3. Results are stored in a datapackage for use during MC iterations

        Args:
            iterations: Number of MC iterations to presample

        Returns:
            Datapackage with presampled exchange amounts as arrays
        """
        # Check if there are any parameterized exchanges via the param_manager indices
        if not self.param_manager.indices:
            return bp.create_datapackage(sequential=True)

        # Build a temporary LCA to get the correct matrix index mappings
        # This handles functional databases where process exchanges map to products
        temp_lca = self.construct_lca(
            demands=self.func_units_multilca,
            method_config={"impact_categories": self.methods},
            technosphere=False,
            biosphere=False,
            characterization=False,
        )
        temp_lca.lci()

        # Build index mapping once (before iteration loop)
        # Maps each exchange index to (row_id, col_id, is_biosphere, flow_type)
        index_info = []
        for idx in self.param_manager.indices:
            input_act = bd.get_activity(idx.input)
            output_act = bd.get_activity(idx.output)
            is_biosphere = idx.flow_type == "biosphere"

            row_id = input_act.id
            col_id = output_act.id

            # Handle functional databases where process exchanges map to products
            if col_id not in temp_lca.dicts.activity:
                col_id = self._find_matrix_col_id(output_act, temp_lca.dicts.activity)

            index_info.append((row_id, col_id, is_biosphere, idx.flow_type))

        # Initialize parameter_data for GSA - store sampled values for each parameter
        # Use composite key (group:name) to avoid collisions between parameters
        # with the same name in different groups
        self.parameter_data = {}
        for param in self.param_manager.parameters:
            param_key = f"{param.group}:{param.name}"
            self.parameter_data[param_key] = {
                "name": param.name,
                "group": param.group,
                "values": [],
                "uncertainty type": param.data.get("uncertainty type", 0),
                "loc": param.data.get("loc", param.amount),
                "minimum": param.data.get("minimum"),
                "maximum": param.data.get("maximum"),
            }

        # OPTIMIZATION: Generate all parameter samples upfront in one batch
        # For parameters without uncertainty (type 0), mc_generator returns nan,
        # so we need to replace those with the parameter's amount value
        keys = [(p.group, p.name) for p in self.param_manager.parameters]

        # Generate samples - shape: (num_params, iterations)
        random_values = self.param_manager.mc_generator.generate(iterations)

        # Replace nan values (from parameters without uncertainty) with their amount
        for i, param in enumerate(self.param_manager.parameters):
            unc_type = param.data.get("uncertainty type", 0)
            if unc_type == 0 or unc_type is None:
                # No uncertainty - use the parameter's amount for all iterations
                random_values[i] = param.amount


        # Store sampled parameter values for GSA (directly from the batch)
        for i, param in enumerate(self.param_manager.parameters):
            param_key = f"{param.group}:{param.name}"
            self.parameter_data[param_key]["values"] = random_values[i].tolist()

        # Collect exchange amounts using in-memory formula evaluation
        # No database writes - just Interpreter-based calculation
        exchange_amounts = []
        for iteration in range(iterations):
            # Get sampled values for this iteration
            values = random_values.take(iteration, axis=1)
            values_dict = {key: val for key, val in zip(keys, values)}

            # Update parameters in-memory (not database!)
            self.param_manager.parameters.update(values_dict)

            # Calculate exchange amounts using Interpreter (no DB writes)
            amounts = self.param_manager.calculate()
            exchange_amounts.append(amounts)

        # Build datapackage with presampled arrays
        dp = bp.create_datapackage(sequential=True)

        # Separate into technosphere and biosphere based on index_info
        # Also track flip status for technosphere exchanges
        tech_indices = []
        tech_data = []
        tech_flip = []
        bio_indices = []
        bio_data = []

        # Get negative edge types for determining flip
        negative_edge_types = bd.configuration.labels.technosphere_negative_edge_types

        for i, (row_id, col_id, is_biosphere, flow_type) in enumerate(index_info):
            if col_id is None:
                # Skip exchanges we couldn't map
                log.warning(f"Could not find matrix column for exchange at index {i}, skipping")
                continue

            # Collect amounts for this exchange across all iterations
            amounts = [exchange_amounts[iteration][i] for iteration in range(iterations)]

            if is_biosphere:
                bio_indices.append((row_id, col_id))
                bio_data.append(amounts)
            else:
                tech_indices.append((row_id, col_id))
                tech_data.append(amounts)
                # Flip sign for negative edge types (technosphere consumption)
                tech_flip.append(flow_type in negative_edge_types)

        if tech_indices:
            indices_array = np.array(tech_indices, dtype=[("row", "<i8"), ("col", "<i8")])
            data_array = np.array(tech_data, dtype=np.float32)
            flip_array = np.array(tech_flip, dtype=bool)
            dp.add_persistent_array(
                matrix="technosphere_matrix",
                data_array=data_array,
                indices_array=indices_array,
                flip_array=flip_array,
                name="parameter_technosphere",
            )

        if bio_indices:
            indices_array = np.array(bio_indices, dtype=[("row", "<i8"), ("col", "<i8")])
            data_array = np.array(bio_data, dtype=np.float32)
            dp.add_persistent_array(
                matrix="biosphere_matrix",
                data_array=data_array,
                indices_array=indices_array,
                name="parameter_biosphere",
            )

        return dp

    def _find_matrix_col_id(self, activity, activity_dict: dict) -> Optional[int]:
        """Find the matrix column ID for an activity, handling functional databases.

        In functional databases, a process's exchanges may be mapped to its products.
        This method tries to find the correct ID that's present in the activity_dict.

        Args:
            activity: The activity whose column ID we need
            activity_dict: The LCA's activity dictionary mapping IDs to indices

        Returns:
            The activity ID that appears in activity_dict, or None if not found
        """
        # First try the activity itself
        if activity.id in activity_dict:
            return activity.id

        # For multifunctional processes, try to find associated products
        if activity.get("type") == "multifunctional":
            # Look for products that reference this process
            for exc in activity.production():
                prod_key = exc.input
                try:
                    prod = bd.get_activity(prod_key)
                    if prod.id in activity_dict:
                        return prod.id
                except Exception:
                    continue

        return None

    def _run_calculation(self, iterations: int):
        """Internal method to run the MC iterations."""
        # Determine if we need arrays for parameter presampling
        use_arrays = self.include_parameters and self._param_datapackage is not None

        # Build data_objs list with parameter datapackage if needed
        extra_data_objs = []
        if use_arrays:
            extra_data_objs.append(self._param_datapackage)

        self.lca = self.construct_lca(
            demands=self.func_units_multilca,
            method_config={"impact_categories": self.methods},
            technosphere=self.include_technosphere,
            biosphere=self.include_biosphere,
            characterization=self.include_cfs,
            seed_override=self.seed,
            extra_data_objs=extra_data_objs,
            use_arrays=use_arrays,
        )
        self.lca.lci()
        self.lca.lcia()
        self.lca.keep_first_iteration_flag = True

        self.results = np.zeros((iterations, len(self.func_units), len(self.methods)))

        # Reset GSA variables to empty.
        self.A_matrices = list()
        self.B_matrices = list()
        self.CF_dict = defaultdict(list)
        self.parameter_exchanges = list()
        self.parameters = list()

        for iteration in range(iterations):
            next(self.lca)

            # store matrices for GSA
            self.A_matrices.append(self.lca.technosphere_matrix)
            self.B_matrices.append(self.lca.biosphere_matrix)

            for row, func_unit in self.func_units_multilca.items():
                for col, m in enumerate(self.methods):
                    self.results[iteration, int(row), col] = self.lca.scores[(m, row)]

    @property
    def func_units_dict(self) -> dict:
        """Return a dictionary of reference flows (key, demand)."""
        return {key: 1 for func_unit in self.func_units for key in func_unit}

    def get_results_by(self, act_key=None, method=None):
        """Get a slice or all of the results.
        - if a method is provided, results will be given for all reference flows and runs
        - if a reference flow is provided, results will be given for all impact categories and runs
        - if a reference flow and impact category is provided, results will be given for all runs of that combination
        - if nothing is given, all results are returned
        """

        if not self.results.any():
            raise ValueError("You need to perform a Monte Carlo Simulation first.")
            return None

        if act_key:
            act_index = self.activity_index.get(act_key)
            log.info(f"Activity key provided: {act_key} {act_index}")
        if method:
            method_index = self.method_index.get(method)
            log.info(f"Method provided: {method} {method_index}")

        if not act_key and not method:
            return self.results
        elif act_key and not method:
            return np.squeeze(self.results[:, act_index, :])
        elif method and not act_key:
            return np.squeeze(self.results[:, :, method_index])
        elif method and act_key:
            return np.squeeze(self.results[:, act_index, method_index])

    def get_results_dataframe(self, act_key=None, method=None, labelled=True):
        """Return a Pandas DataFrame with results for all runs either for
        - all reference flows and a selected impact categories or
        - all impact categories and a selected reference flow.

        If labelled=True, then the activity keys are converted to a human
        readable format.
        """

        if not self.results.any():
            raise ValueError("You need to perform a Monte Carlo Simulation first.")
            return None

        if act_key and method or not act_key and not method:
            raise ValueError("Must provide activity key or method, but not both.")
        data = self.get_results_by(act_key=act_key, method=method)

        if method:
            labels = self.activity_keys
        elif act_key:
            labels = self.methods

        df = pd.DataFrame(data, columns=labels)

        # optionally convert activity keys to human readable output
        if labelled and method:
            df.columns = self.get_labels(df.columns, max_length=20)

        return df

    @staticmethod
    def get_labels(
        key_list, fields: list = None, separator=" | ", max_length: int = None
    ) -> list:
        fields = fields or ["name", "reference product", "location", "database"]
        # need to do this as the keys come from a pd.Multiindex
        acts = (bd.get_activity(key).as_dict() for key in (k for k in key_list))
        translated_keys = [
            separator.join([act.get(field, "") for field in fields]) for act in acts
        ]
        # if max_length:
        #     translated_keys = [wrap_text(k, max_length=max_length) for k in translated_keys]
        return translated_keys


def perform_MonteCarlo_LCA(project="default", cs_name=None, iterations=10):
    """Performs Monte Carlo LCA based on a calculation setup and returns the
    Monte Carlo LCA object."""
    log.info(f"-- Monte Carlo LCA --\n Project: {project} CS: {cs_name}")
    bd.projects.set_current(project, update=False)

    # perform Monte Carlo simulation
    mc = MonteCarloLCA(cs_name)
    mc.calculate(iterations=iterations)
    return mc


if __name__ == "__main__":
    mc = perform_MonteCarlo_LCA(project="ei34", cs_name="kraft paper", iterations=15)

    # test the get_results_by() method
    #    print('\nTesting the get_results_by() method')
    act_key = mc.activity_keys[0]
    method = mc.methods[0]
#    print(mc.get_results_by(act_key=act_key, method=method))
#    print(mc.get_results_by(act_key=act_key, method=None))
#    print(mc.get_results_by(act_key=None, method=method))
#    print(mc.get_results_by(act_key=None, method=None))

# testing the dataframe output
#    print(mc.get_results_dataframe(method=mc.methods[0]))
#    print(mc.get_results_dataframe(act_key=mc.activity_keys[0]))
