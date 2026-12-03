"""Check the new experiment against hand calculations and independent results."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from routing.checker import check_decision
from routing.cli import solve_instance
from routing.data import Customer, Instance, Vehicle, load_instance
from routing.experiments import evaluate_saved_plans, run_stress
from routing.methods import export_decision, nearest_feasible_neighbor
from routing.stress import (execute_fixed_plan, generate_scenarios, input_hashes,
                            independently_verify_execution, load_scenarios,
                            percentile, summarize_scenarios)


DATA = Path(__file__).resolve().parents[1] / "data"


class StressTests(unittest.TestCase):
    def test_factor_one_matches_the_worked_example(self):
        instance = load_instance(DATA / "hand_checkable")
        plan = json.loads((DATA / "worked-example" / "solution.json").read_text())
        before = copy.deepcopy(plan)
        result = execute_fixed_plan(instance, plan, 1.0)
        report = independently_verify_execution(instance, result, 1.0)
        self.assertEqual(plan, before)
        self.assertEqual(result["decision"], export_decision(instance, nearest_feasible_neighbor(instance).plan))
        self.assertAlmostEqual(result["total_travel_time"], 352.417, delta=1e-8)
        self.assertTrue(report["feasible"])
        self.assertEqual(result["total_violations"], 0)

    def test_traffic_changes_clocks_including_depot_return_and_continues_after_lateness(self):
        nodes = ("D", "A", "B")
        travel = {(a, b): 0.0 if a == b else 99.0 for a in nodes for b in nodes}
        travel.update({("D", "A"): 5, ("A", "B"): 8, ("B", "D"): 7})
        instance = Instance("D", 0, 0, {
            "A": Customer("A", 1, 0, 1, 3, 10, 12),
            "B": Customer("B", 2, 0, 1, 4, 20, 25),
        }, {"V": Vehicle("V", 2, 0, 40)}, travel)
        plan = {"routes": [{"vehicle_id": "V", "visits": ["A", "B"],
                            "arrivals": [5, 21], "service_starts": [10, 21], "return_time": 32}]}
        self.assertTrue(check_decision(instance, plan)["feasible"])
        # Hand calculation at factor 3: A arrives/starts 15, leaves 18;
        # B arrives/starts 42, leaves 46; depot return is 67.
        result = execute_fixed_plan(instance, plan, 3)
        self.assertEqual(result["decision"]["routes"][0]["arrivals"], [15, 42])
        self.assertEqual(result["decision"]["routes"][0]["return_time"], 67)
        self.assertEqual(result["total_travel_time"], 60)
        self.assertEqual(result["vehicles_used"], 1)
        self.assertEqual((result["late_services"], result["late_returns"]), (2, 1))
        self.assertFalse(result["feasible"])
        self.assertEqual(len(independently_verify_execution(instance, result, 3)["violations"]), 3)

    def test_window_start_and_return_boundaries_keep_the_checker_tolerance(self):
        instance = Instance("D", 0, 0, {"C": Customer("C", 1, 0, 1, 10, 0, 10)},
                            {"V": Vehicle("V", 1, 0, 25)},
                            {("D", "D"): 0, ("D", "C"): 10, ("C", "D"): 5, ("C", "C"): 0})
        plan = {"routes": [{"vehicle_id": "V", "visits": ["C"]}]}
        self.assertTrue(execute_fixed_plan(instance, plan, 1)["feasible"])
        self.assertTrue(execute_fixed_plan(instance, plan, 1 + 1e-10)["feasible"])
        self.assertEqual(execute_fixed_plan(instance, plan, 1 + 1e-6)["total_violations"], 2)
        # Service finishes after the window, which is allowed.
        self.assertEqual(execute_fixed_plan(instance, plan, 1)["decision"]["routes"][0]["return_time"], 25)

    def test_saved_scenarios_are_repeatable_and_do_not_change_inputs(self):
        source = DATA / "hand_checkable"
        original = input_hashes(source)
        with tempfile.TemporaryDirectory() as temporary:
            first, second = Path(temporary) / "one", Path(temporary) / "two"
            manifest = generate_scenarios(source, first)
            self.assertEqual(manifest, generate_scenarios(source, second))
            self.assertEqual(len(list(first.glob("scenario_*.json"))), 30)
            self.assertEqual(load_scenarios(source, first), load_scenarios(source, second))
            changed = generate_scenarios(source, Path(temporary) / "changed", seed=523)
            self.assertNotEqual(manifest["scenarios"], changed["scenarios"])
            generate_scenarios(source, first, count=2)
            self.assertEqual(len(list(first.glob("scenario_*.json"))), 2)
        self.assertEqual(original, input_hashes(source))

    def test_modified_scenarios_or_a_different_input_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            generate_scenarios(DATA / "hand_checkable", directory)
            with self.assertRaisesRegex(ValueError, "input CSV"):
                load_scenarios(DATA / "development_small", directory)
            (directory / "scenario_001.json").write_text('{"scenario_id": 1, "travel_factor": 0.01}')
            with self.assertRaisesRegex(ValueError, "scenario changed"):
                load_scenarios(DATA / "hand_checkable", directory)

    def test_bad_day_and_constant_vehicle_statistics_are_not_filtered_out(self):
        rows = []
        for method in ("baseline", "improved"):
            for value in (10, 20, 30, 40):
                rows.append({"method": method, "total_travel_time": value, "vehicles_used": 2,
                             "waiting_time": 0, "total_violations": int(value == 40),
                             "late_services": int(value == 40), "late_returns": 0,
                             "feasible": value != 40})
        for summary in summarize_scenarios(rows):
            self.assertEqual(summary["mean_total_travel_time"], 25)
            self.assertAlmostEqual(summary["p90_total_travel_time"], 37)
            self.assertEqual(summary["scenarios_with_violations"], 1)
            self.assertEqual(summary["mean_vehicles_used"], summary["p90_vehicles_used"])
        self.assertAlmostEqual(percentile([1, 2, 3, 4]), 3.7)

    def test_scenarios_exist_before_solving_and_no_routing_occurs_during_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            def verified_solve(source, target, method):
                self.assertEqual(len(list((directory / "scenarios").glob("scenario_*.json"))), 30)
                self.assertTrue((directory / "scenarios" / "manifest.json").is_file())
                return solve_instance(source, target, method)
            with patch("routing.experiments.solve_instance", side_effect=verified_solve) as solver:
                summaries = run_stress(DATA / "hand_checkable", directory)
                self.assertEqual(solver.call_count, 2)
            self.assertEqual(len(summaries), 2)
            self.assertEqual(len(list((directory / "executions").glob("*/*.json"))), 60)
            plans = {method: directory / "plans" / method for method in ("baseline", "improved")}
            with patch("routing.experiments.solve_instance", side_effect=AssertionError("replanning is forbidden")):
                self.assertEqual(summaries, evaluate_saved_plans(DATA / "hand_checkable", directory, plans))

    def test_invalid_nominal_plan_is_not_stress_tested(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            generate_scenarios(DATA / "hand_checkable", directory / "scenarios")
            plan = directory / "invalid"
            plan.mkdir()
            (plan / "decision.json").write_text('{"routes": []}')
            with self.assertRaisesRegex(RuntimeError, "invalid nominal"):
                evaluate_saved_plans(DATA / "hand_checkable", directory, {"baseline": plan})


if __name__ == "__main__":
    unittest.main()
