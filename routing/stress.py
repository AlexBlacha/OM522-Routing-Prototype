"""Save common traffic scenarios and execute fixed routes without replanning.

Only travel times vary. All routes, demands, windows, service durations and
vehicle shifts remain fixed. Scenario execution does not call a routing method.
"""

from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import random

from .checker import TOLERANCE, check_decision
from .data import Instance, SCHEMA
from .files import write_csv, write_json


DEFAULT_SEED = 522
DEFAULT_SCENARIOS = 30
DEFAULT_MEAN_FACTOR = 1.10
DEFAULT_CV = 0.15


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_hashes(input_directory):
    return {name: file_hash(Path(input_directory) / name) for name in SCHEMA}


def generate_scenarios(input_directory, output_directory, seed=DEFAULT_SEED,
                       count=DEFAULT_SCENARIOS, mean_factor=DEFAULT_MEAN_FACTOR,
                       cv=DEFAULT_CV):
    """Save every realization before any route constructor is called.

    A day has one positive congestion factor shared by every directed travel
    entry, including returns to the depot. Days are independent draws. Factors
    below one are allowed. This is a stated assumption, not a fitted forecast.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("scenario count must be a positive integer")
    if not math.isfinite(mean_factor) or mean_factor <= 0:
        raise ValueError("mean travel factor must be positive and finite")
    if not math.isfinite(cv) or cv < 0:
        raise ValueError("coefficient of variation must be nonnegative and finite")
    directory = Path(output_directory)
    if directory.resolve().is_relative_to(Path(input_directory).resolve()):
        raise ValueError("scenario output must be outside the input directory")
    hashes = input_hashes(input_directory)
    directory.mkdir(parents=True, exist_ok=True)
    # Only remove files owned by this generator, never input or arbitrary files.
    for old in directory.glob("scenario_*.json"):
        old.unlink()
    rng = random.Random(seed)
    sigma = math.sqrt(math.log1p(cv * cv))
    mu = math.log(mean_factor) - sigma * sigma / 2
    scenarios = []
    for number in range(1, count + 1):
        factor = rng.lognormvariate(mu, sigma)
        scenario = {"scenario_id": number, "travel_factor": factor}
        filename = f"scenario_{number:03d}.json"
        write_json(directory / filename, scenario)
        scenarios.append({**scenario, "file": filename, "sha256": file_hash(directory / filename)})
    manifest = {
        "seed": seed, "count": count, "distribution": "lognormal",
        "population_mean_factor": mean_factor, "coefficient_of_variation": cv,
        "log_mu": mu, "log_sigma": sigma,
        "sample_mean_factor": math.fsum(s["travel_factor"] for s in scenarios) / count,
        "uncertain_input": "all directed travel times multiplied by one common factor per day",
        "unchanged": ["vehicle assignments", "visit order", "departure at shift start",
                      "demands", "capacities", "service times", "time windows", "shift ends"],
        "assumption_status": "illustrative assumption; no observed traffic data were supplied",
        "input_sha256": hashes, "scenarios": scenarios,
    }
    write_csv(directory / "factors.csv", [
        {"scenario_id": s["scenario_id"], "travel_factor": s["travel_factor"]} for s in scenarios
    ])
    write_json(directory / "manifest.json", manifest)
    return manifest


def load_scenarios(input_directory, scenario_directory):
    """Reload saved files and reject a modified scenario or different input."""
    directory = Path(scenario_directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest["input_sha256"] != input_hashes(input_directory):
        raise ValueError("scenario manifest does not match the input CSV files")
    scenarios, seen = [], set()
    for entry in manifest["scenarios"]:
        if entry["file"] != f"scenario_{entry['scenario_id']:03d}.json":
            raise ValueError("unexpected scenario filename")
        path = directory / entry["file"]
        if file_hash(path) != entry["sha256"]:
            raise ValueError(f"saved scenario changed: {path.name}")
        scenario = json.loads(path.read_text())
        if scenario != {"scenario_id": entry["scenario_id"], "travel_factor": entry["travel_factor"]}:
            raise ValueError(f"scenario differs from manifest: {path.name}")
        factor = scenario["travel_factor"]
        if isinstance(factor, bool) or not isinstance(factor, (int, float)) or not math.isfinite(factor) or factor <= 0:
            raise ValueError("scenario travel factor must be positive and finite")
        if scenario["scenario_id"] in seen:
            raise ValueError("duplicate scenario identifier")
        seen.add(scenario["scenario_id"])
        scenarios.append(scenario)
    if len(scenarios) != manifest["count"] or not scenarios:
        raise ValueError("scenario count does not match the manifest")
    return manifest, scenarios


def execute_fixed_plan(instance: Instance, decision: dict, travel_factor: float) -> dict:
    """Recompute actual clocks, keeping the vehicle and stop order unchanged.

    Continue after a missed window: each late service and each late depot return
    is a separate violation. Original planned timestamps are never reused.
    Callers first validate the nominal decision with the independent checker.
    """
    if not math.isfinite(travel_factor) or travel_factor <= 0:
        raise ValueError("travel factor must be positive and finite")
    routes, travel_legs, waiting_times = [], [], []
    late_services = late_returns = 0
    for planned in decision["routes"]:
        vehicle = instance.vehicles[planned["vehicle_id"]]
        clock, previous = vehicle.shift_start, instance.depot_id
        arrivals, starts = [], []
        for customer_id in planned["visits"]:
            customer = instance.customers[customer_id]
            leg = instance.travel[previous, customer_id] * travel_factor
            arrival = clock + leg
            start = max(arrival, customer.window_start)
            late_services += int(start > customer.window_end + TOLERANCE)
            travel_legs.append(leg)
            waiting_times.append(start - arrival)
            arrivals.append(arrival)
            starts.append(start)
            clock = start + customer.service_time
            previous = customer_id
        return_leg = instance.travel[previous, instance.depot_id] * travel_factor
        return_time = clock + return_leg
        travel_legs.append(return_leg)
        late_returns += int(return_time > vehicle.shift_end + TOLERANCE)
        routes.append({"vehicle_id": planned["vehicle_id"], "visits": list(planned["visits"]),
                       "arrivals": arrivals, "service_starts": starts, "return_time": return_time})
    return {
        "decision": {"routes": routes}, "total_travel_time": math.fsum(travel_legs),
        "vehicles_used": len(routes), "waiting_time": math.fsum(waiting_times),
        "late_services": late_services, "late_returns": late_returns,
        "total_violations": late_services + late_returns,
        "feasible": late_services + late_returns == 0,
    }


def independently_verify_execution(instance, execution, travel_factor):
    """Use the existing independent checker as a second calculation of the day."""
    varied = replace(instance, travel={key: value * travel_factor for key, value in instance.travel.items()})
    report = check_decision(varied, execution["decision"])
    late_services = sum(stop["service_start"] > stop["window_end"] + TOLERANCE for stop in report["stops"])
    late_returns = sum(route["return_time"] > route["shift_end"] + TOLERANCE for route in report["route_summaries"])
    for key in ("total_travel_time", "waiting_time", "vehicles_used"):
        if not math.isclose(execution[key], report["metrics"][key], rel_tol=0, abs_tol=TOLERANCE):
            raise RuntimeError(f"stress execution disagrees with independent checker: {key}")
    if (late_services, late_returns) != (execution["late_services"], execution["late_returns"]):
        raise RuntimeError("stress execution disagrees with independent violation counts")
    if report["feasible"] != execution["feasible"] or len(report["violations"]) != execution["total_violations"]:
        raise RuntimeError("stress execution has an unexpected constraint or timestamp error")
    return report


def percentile(values, probability=0.90):
    """Linear interpolation at (n-1)*p, explicitly defined for the report."""
    if not values or not 0 <= probability <= 1:
        raise ValueError("percentile requires values and a probability from zero to one")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


def summarize_scenarios(rows):
    summaries = []
    for method in ("baseline", "improved"):
        selected = [row for row in rows if row["method"] == method]
        if not selected:
            raise ValueError(f"no scenario results for {method}")
        summary = {"method": method, "scenarios": len(selected)}
        for measure in ("total_travel_time", "vehicles_used", "waiting_time", "total_violations"):
            values = [row[measure] for row in selected]
            summary[f"mean_{measure}"] = math.fsum(values) / len(values)
            summary[f"p90_{measure}"] = percentile(values)
        summary.update({
            "scenarios_with_violations": sum(not row["feasible"] for row in selected),
            "total_late_services": sum(row["late_services"] for row in selected),
            "total_late_returns": sum(row["late_returns"] for row in selected),
            "worst_total_violations": max(row["total_violations"] for row in selected),
        })
        summaries.append(summary)
    return summaries
