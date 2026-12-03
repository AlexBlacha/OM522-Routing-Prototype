"""Reproducible final comparisons, fixed-plan executions, figures and report."""

import json
from pathlib import Path
import platform
from time import perf_counter

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .checker import check_file
from .cli import DEFAULT_EVALUATIONS, DEFAULT_TIME_LIMIT, compare_instances, solve_instance
from .data import load_instance
from .files import write_csv, write_json
from .stress import (execute_fixed_plan, file_hash, generate_scenarios,
                     independently_verify_execution, load_scenarios, summarize_scenarios)


LABELS = {"baseline": "Baseline", "improved": "Local search"}
COLORS = {"baseline": "#687c91", "improved": "#147d92"}


def separate_output(input_directory, output_directory):
    source, target = Path(input_directory).resolve(), Path(output_directory).resolve()
    if target.is_relative_to(source) or source.is_relative_to(target):
        raise ValueError("input and output directories must be separate and must not contain each other")


def evaluate_saved_plans(input_directory, output_directory, plan_directories):
    """Load previously saved days and plans, then independently verify every day."""
    source, target = Path(input_directory), Path(output_directory)
    separate_output(source, target)
    manifest, scenarios = load_scenarios(source, target / "scenarios")
    instance = load_instance(source)
    plans, hashes, nominal_checks = {}, {}, {}
    for method, directory in plan_directories.items():
        path = Path(directory) / "decision.json"
        nominal_checks[method] = check_file(source, path)
        if not nominal_checks[method]["feasible"]:
            raise RuntimeError(f"cannot stress-test an invalid nominal {method} plan")
        plans[method] = json.loads(path.read_text())
        hashes[method] = file_hash(path)
    rows, stop_rows, return_rows = [], [], []
    for scenario in scenarios:
        for method, plan in plans.items():
            execution = execute_fixed_plan(instance, plan, scenario["travel_factor"])
            oracle = independently_verify_execution(instance, execution, scenario["travel_factor"])
            # The independent checker verifies clocks and constraints. A late day
            # is a measured outcome, not an incorrectly exported nominal plan.
            row = {"scenario_id": scenario["scenario_id"], "method": method,
                   "travel_factor": scenario["travel_factor"],
                   **{key: value for key, value in execution.items() if key != "decision"},
                   "independent_calculations_agree": True}
            rows.append(row)
            context = {"scenario_id": scenario["scenario_id"], "method": method}
            stop_rows.extend({**context, **stop} for stop in oracle["stops"])
            return_rows.extend({**context, **route} for route in oracle["route_summaries"])
            write_json(target / "executions" / method / f"scenario_{scenario['scenario_id']:03d}.json", {
                **context, "travel_factor": scenario["travel_factor"],
                "nominal_plan_sha256": hashes[method], "executed_decision": execution["decision"],
                "independent_metrics": oracle["metrics"], "violations": oracle["violations"],
            })
    for method, directory in plan_directories.items():
        if hashes[method] != file_hash(Path(directory) / "decision.json"):
            raise RuntimeError("a nominal plan changed during execution")
    summaries = summarize_scenarios(rows)
    write_json(target / "scenario_results.json", rows)
    write_csv(target / "scenario_results.csv", rows)
    write_json(target / "summary.json", summaries)
    write_csv(target / "summary.csv", summaries)
    write_csv(target / "stops.csv", stop_rows)
    write_csv(target / "returns.csv", return_rows)
    write_json(target / "run_information.json", {
        "order": ["all scenarios saved", "nominal plans constructed and independently checked",
                  "saved scenarios reloaded", "each fixed plan executed and independently verified"],
        "scenario_manifest_sha256": file_hash(target / "scenarios" / "manifest.json"),
        "plan_sha256": hashes, "nominal_plans_pass_independent_checker": True,
        "scenario_executions": len(rows), "all_execution_calculations_independently_verified": True,
        "percentile_definition": "sort n values; linearly interpolate at index (n-1)*0.90",
        "failed_days_included_in_all_statistics": True,
        "replanning": "none; assignments, order and departures remain fixed",
        "secondary_measure": "vehicle count is constant within each method because its plan is fixed",
        "primary_measure_caveat": "a common positive factor preserves the ranking of total travel; violations assess timing robustness",
        "scenario_assumptions": {key: manifest[key] for key in (
            "seed", "count", "population_mean_factor", "coefficient_of_variation", "assumption_status")},
    })
    plot_stress(rows, target / "per_scenario.png")
    plot_reliability(summaries, target / "reliability.png")
    return summaries


def run_stress(input_directory, output_directory):
    """Standalone experiment: scenarios are saved before either method runs."""
    source, target = Path(input_directory), Path(output_directory)
    separate_output(source, target)
    load_instance(source)
    generate_scenarios(source, target / "scenarios")
    directories = {method: target / "plans" / method for method in LABELS}
    for method, directory in directories.items():
        summary = solve_instance(source, directory, method)
        if summary["status"] != "feasible":
            raise RuntimeError(f"no nominal {method} plan is available for the stress test")
    return evaluate_saved_plans(source, target, directories)


def plot_stress(rows, path):
    figure = Figure(figsize=(12, 8), layout="constrained")
    axes = figure.subplots(2, 2)
    measures = (("total_travel_time", "Travel minutes (waiting and service excluded)"),
                ("vehicles_used", "Vehicles used (fixed plan)"),
                ("late_services", "Services starting after their window"),
                ("late_returns", "Returns after shift end"))
    for ax, (measure, label) in zip(axes.flat, measures):
        for method in LABELS:
            selected = [row for row in rows if row["method"] == method]
            ax.plot([r["scenario_id"] for r in selected], [r[measure] for r in selected],
                    "o-", markersize=3, linewidth=1.3, label=LABELS[method], color=COLORS[method])
        ax.set(xlabel="Saved traffic day", ylabel=label, xlim=(0.5, 30.5))
        if measure != "total_travel_time":
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.grid(alpha=0.18)
        ax.legend(fontsize=9)
    figure.suptitle("Same 30 traffic days; each method keeps its original routes", fontweight="bold")
    figure.savefig(path, dpi=160)


def plot_reliability(summaries, path):
    figure = Figure(figsize=(9, 4.4), layout="constrained")
    ax = figure.subplots()
    counts = [s["scenarios_with_violations"] for s in summaries]
    bars = ax.bar([LABELS[s["method"]] for s in summaries], counts,
                  color=[COLORS[s["method"]] for s in summaries], width=0.55)
    ax.bar_label(bars, labels=[f"{n} / {s['scenarios']} days" for n, s in zip(counts, summaries)], padding=4)
    ax.set(ylim=(0, max(s["scenarios"] for s in summaries) + 4),
           ylabel="Traffic days with at least one violation",
           title="A missed service window or late return makes the day fail")
    ax.grid(axis="y", alpha=0.15)
    figure.savefig(path, dpi=160)


def plot_comparison(rows, path):
    figure = Figure(figsize=(12, 4.4), layout="constrained")
    axes = figure.subplots(1, 3)
    names = ("hand_checkable", "development_small", "development_medium", "development_large")
    for ax, (measure, title) in zip(axes, (("total_travel_time", "Travel minutes"),
                                         ("vehicles_used", "Vehicles used"),
                                         ("computation_seconds", "Computation seconds"))):
        for offset, method in ((-0.19, "baseline"), (0.19, "improved")):
            values = [next(r[measure] for r in rows if r["instance"] == name and r["method"] == method) for name in names]
            ax.bar([n + offset for n in range(4)], values, width=0.38, color=COLORS[method], label=LABELS[method])
        ax.set_xticks(range(4), ["6", "15", "45", "120"])
        ax.set(xlabel="Customers", title=title)
        ax.grid(axis="y", alpha=0.15)
    axes[0].legend(fontsize=8)
    figure.suptitle("Both methods pass the independent checker on all four supplied cases", fontweight="bold")
    figure.savefig(path, dpi=160)


def compare_search_budgets(data_directory, output_directory):
    """Retain evidence for the only post-prototype change to the method."""
    rows = []
    for profile in ("development_medium", "development_large"):
        for budget in (30000, DEFAULT_EVALUATIONS):
            summary = solve_instance(Path(data_directory) / profile,
                                     Path(output_directory) / profile / str(budget),
                                     "improved", budget)
            rows.append({"instance": profile, "max_evaluations": budget,
                         **summary["metrics"], "evaluations": summary["evaluations"],
                         "stop_reason": summary["stop_reason"],
                         "computation_seconds": summary["computation_seconds"],
                         "independent_check": summary["independent_check"]})
    write_json(Path(output_directory) / "comparison.json", rows)
    write_csv(Path(output_directory) / "comparison.csv", rows)
    return rows


def write_recommendation(comparisons, summaries, output_directory):
    baseline, improved = summaries
    medium = {r["method"]: r for r in comparisons if r["instance"] == "development_medium"}
    saving = medium["baseline"]["total_travel_time"] - medium["improved"]["total_travel_time"]
    mean_saving = baseline["mean_total_travel_time"] - improved["mean_total_travel_time"]
    percent = 100 * saving / medium["baseline"]["total_travel_time"]
    failures_before, failures_after = baseline["scenarios_with_violations"], improved["scenarios_with_violations"]
    if failures_after == 0:
        recommendation = "Use local search under the tested assumptions, while monitoring delivery-window reliability."
    elif failures_after <= failures_before:
        recommendation = ("Use local search as the preferred planning method, conditional on an operational review of timing risk. "
                          "Neither fixed plan demonstrated reliable execution on every simulated day.")
    else:
        recommendation = ("Treat local search as a travel-saving candidate, not an unconditional replacement. "
                          "Its additional failed traffic days require an explicit service-risk decision; retain the baseline "
                          "when the additional timing risk is unacceptable.")
    lines = ["# Final evidence and recommendation", "", recommendation, "",
             "## Deterministic benefit", "",
             f"On the medium case, travel falls from {medium['baseline']['total_travel_time']:.3f} to "
             f"{medium['improved']['total_travel_time']:.3f} minutes: {saving:.3f} minutes ({percent:.1f}%). "
             f"Vehicles fall from {medium['baseline']['vehicles_used']} to {medium['improved']['vehicles_used']}. "
             "Both nominal decisions pass the independent checker.", "",
             "## Same 30 saved traffic days", "",
             "| Method | Mean travel (min) | 90th percentile travel | Mean vehicles | 90th percentile vehicles | Days with violations | Late services | Late returns |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for s in summaries:
        lines.append(f"| {LABELS[s['method']]} | {s['mean_total_travel_time']:.3f} | {s['p90_total_travel_time']:.3f} | "
                     f"{s['mean_vehicles_used']:.0f} | {s['p90_vehicles_used']:.0f} | {s['scenarios_with_violations']}/30 | "
                     f"{s['total_late_services']} | {s['total_late_returns']} |")
    lines.extend(["", f"Mean simulated travel saving is {mean_saving:.3f} minutes per day. All days, including failed days, are included. "
                  "This is an estimate under the stated distribution, not a measured real-world forecast.", "",
                  "## Assumptions, tradeoff and condition for changing the recommendation", "",
                  "Travel times share one lognormal factor per day, population mean 1.10 and coefficient of variation 0.15, "
                  "with seed 522. The factors are independent across days and may be below one. No observed traffic data were supplied. "
                  "Demands, service times and all decisions remain fixed. Early arrivals wait; late services continue and are counted. "
                  "A late depot return is counted separately. Every execution is cross-checked independently.", "",
                  f"Failed days change from {failures_before}/30 to {failures_after}/30. The travel objective does not optimize reliability, "
                  "paid driver hours, or waiting. Fewer vehicles and shorter routes can change timing buffers. "
                  "Do not adopt either plan solely because it has less travel if missed delivery windows are unacceptable.", "",
                  "Change the recommendation if real traffic, local congestion, service-time variability, or the organization's tolerance "
                  "for missed windows differs materially from these assumptions. A dispatcher requiring zero missed windows needs "
                  "additional buffers or a risk-aware planning method and a new validation before deployment.", "",
                  "One common positive factor mathematically preserves the travel ranking; the travel chart alone is not evidence "
                  "of robustness. Violation counts provide the timing-risk comparison. Vehicle counts remain constant because routes "
                  "are fixed. Thirty artificial scenarios are limited evidence, especially for rare disruptions.", "",
                  "## Scope and remaining limitations", "",
                  "The searched neighborhoods and larger evaluation budget do not establish a global optimum. The large case can "
                  "still stop at the evaluation limit. The instructor's 60-customer held-out case remains unseen, and improvement "
                  "there is not guaranteed. The method logic is "
                  "unchanged from the prototype; the evaluation budget increased from 30,000 to 200,000 based on saved development results.", ""])
    Path(output_directory, "recommendation.md").write_text("\n".join(lines))


def run_final(data_directory, output_directory):
    """The order deliberately saves every traffic realization before any solve."""
    source, target = Path(data_directory), Path(output_directory)
    separate_output(source, target)
    started = perf_counter()
    load_instance(source / "development_medium")
    generate_scenarios(source / "development_medium", target / "stress" / "scenarios")
    comparisons = compare_instances(source, target / "comparison")
    directories = {method: target / "comparison" / "development_medium" / method for method in LABELS}
    summaries = evaluate_saved_plans(source / "development_medium", target / "stress", directories)
    compare_search_budgets(source, target / "search_budget")
    plot_comparison(comparisons, target / "comparison" / "comparison.png")
    write_recommendation(comparisons, summaries, target)
    write_json(target / "final_run.json", {
        "workflow": ["save 30 scenarios", "solve and independently check all 4 cases with both methods",
                     "execute fixed medium plans under the saved scenarios", "independently verify all 60 executions",
                     "compare search budgets", "generate tables, plots and recommendation"],
        "all_nominal_decisions_feasible": all(row["feasible"] for row in comparisons),
        "max_evaluations": DEFAULT_EVALUATIONS, "time_safety_cap_seconds": DEFAULT_TIME_LIMIT,
        "computer": {"system": platform.system(), "machine": platform.machine(), "python": platform.python_version()},
        "elapsed_seconds": perf_counter() - started,
    })
    return comparisons, summaries
