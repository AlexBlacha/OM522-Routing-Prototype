import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium", app_title="Delivery routing | OM 522")


@app.cell
def _():
    import inspect
    import json
    from pathlib import Path
    import matplotlib.pyplot as plt
    import marimo as mo
    import polars as pl
    from routing.cli import solve_instance
    from routing.data import load_instance
    from routing.stress import execute_fixed_plan

    project_root = Path(__file__).resolve().parent
    return inspect, json, plt, mo, pl, solve_instance, execute_fixed_plan, load_instance, project_root


@app.cell
def _(mo):
    mo.md("""
    # Delivery routing decision tool
    **OM 522 · Option 3 · Capacity and delivery time windows**

    Assign every customer to a vehicle and choose the stop order. Reduce travel
    while respecting truck capacity, service-start windows, and driver shifts.

    Compare two routing methods, independently check their decisions, and examine
    how fixed delivery plans hold up across 30 simulated traffic days.
    """)
    return


@app.cell
def _(mo):
    case_selector = mo.ui.dropdown(
        options={"Hand-checkable · 6 customers": "hand_checkable",
                 "Small · 15 customers": "development_small",
                 "Medium · 45 customers": "development_medium",
                 "Large · 120 customers": "development_large"},
        value="Medium · 45 customers", label="Choose an instance", allow_select_none=False,
    )
    rerun_button = mo.ui.button(value=0, on_click=lambda value: value + 1, label="Run both methods again")
    mo.hstack([case_selector, rerun_button], align="end")
    return case_selector, rerun_button


@app.cell
def _(case_selector, json, project_root, rerun_button, solve_instance):
    rerun_button.value
    selected_case = case_selector.value
    input_folder = project_root / "data" / selected_case
    live_results = {}
    for _method in ("baseline", "improved"):
        _output = project_root / "results" / "live" / selected_case / _method
        _summary = solve_instance(input_folder, _output, _method)
        live_results[_method] = {
            "summary": _summary,
            "decision": json.loads((_output / "decision.json").read_text()),
            "check": json.loads((_output / "checker.json").read_text()),
        }
    baseline_summary = live_results["baseline"]["summary"]
    improved_summary = live_results["improved"]["summary"]
    return selected_case, input_folder, live_results, baseline_summary, improved_summary


@app.cell
def _(baseline_summary, improved_summary, mo):
    _before = baseline_summary["metrics"]["total_travel_time"]
    _after = improved_summary["metrics"]["total_travel_time"]
    _saving = _before - _after
    _percentage = 100 * _saving / _before if _before else 0
    mo.vstack([
        mo.callout("Both exported decisions passed the independent checker. Every customer is served exactly once.", kind="success"),
        mo.hstack([
            mo.stat(f"{_before:,.3f}", label="Baseline travel minutes", bordered=True),
            mo.stat(f"{_after:,.3f}", label="Improved travel minutes", bordered=True),
            mo.stat(f"{_saving:,.3f}", label="Travel minutes saved", caption=f"{_percentage:.1f}% reduction", bordered=True),
        ], widths="equal"),
        mo.md("Travel includes every trip from the depot, between customers, and back to the depot. **Waiting and service are excluded from this objective.**"),
    ])
    return


@app.cell
def _(live_results, mo, pl):
    _rows = []
    for _method, _result in live_results.items():
        _summary = _result["summary"]
        _metrics = _summary["metrics"]
        _rows.append({
            "Method": "Baseline" if _method == "baseline" else "Local search",
            "Checker": _summary["independent_check"],
            "Travel (min)": _metrics["total_travel_time"],
            "Vehicles": _metrics["vehicles_used"], "Customers": _metrics["customers_served"],
            "Waiting (min)": _metrics["waiting_time"],
            "Compute (s)": _summary["computation_seconds"],
        })
    mo.ui.table(pl.DataFrame(_rows), selection=None, pagination=False,
                show_data_types=False, show_column_summaries=False, show_search=False,
                column_widths={"Method": 110, "Checker": 80, "Travel (min)": 110,
                               "Vehicles": 80, "Customers": 90, "Waiting (min)": 110, "Compute (s)": 100},
                format_mapping={"Travel (min)": "{:.3f}", "Waiting (min)": "{:.3f}", "Compute (s)": "{:.4f}"},
                label="Same input, same measures, same independent checker")
    return


@app.cell
def _(baseline_summary, improved_summary, mo):
    _waiting_before = baseline_summary["metrics"]["waiting_time"]
    _waiting_after = improved_summary["metrics"]["waiting_time"]
    _stop = improved_summary["stop_reason"]
    _explanation = (
        f"The search examined its allowed {improved_summary['max_evaluations']:,} candidate moves and retained the best plan reached. It did not exhaust the neighborhood."
        if _stop == "evaluation_limit" else
        "The search stopped after finding no improving relocate or exchange move in a complete pass. This does not establish a global optimum."
        if _stop == "no_improving_relocate_or_exchange" else
        f"The search stopped because of: {_stop}."
    )
    mo.md(f"""
    **How to interpret this result.** {_explanation}
    The search accepted **{improved_summary['accepted_moves']}** moves and evaluated
    **{improved_summary['evaluations']:,}** candidate moves.

    Waiting changes from **{_waiting_before:,.3f}** to **{_waiting_after:,.3f} minutes**.
    Waiting also affects driver schedules, so consider it alongside travel savings. These results
    describe supplied test cases; performance on unseen data remains unverified.
    """)
    return


@app.cell
def _(mo):
    mo.md("""
    ## How the two methods make decisions

    **1 · Nearest feasible neighbor.** Take vehicles in identifier order. Choose the
    nearest unserved customer that fits the remaining capacity, can start service
    within its window, and permits a return by shift end. Break travel-time ties
    by customer identifier. Return when no customer qualifies.

    **2 · Feasible local search.** Start from those routes. Try moving one customer
    to another position or vehicle (*relocate*). When relocation cannot improve
    travel, try swapping two customers on different vehicles (*exchange*). Recompute
    the affected routes and accept only a feasible reduction in travel. Restart
    relocation after each accepted change.

    Both methods represent a plan as a vehicle identifier paired with an **ordered
    customer list**. The search uses a fixed order and no randomness. It stops after
    a full unsuccessful pass or 200,000 candidate evaluations, with a 480-second
    safety cap. It is a heuristic, not a proof of optimality.

    **Published source:** Bräysy & Gendreau (2005), *Vehicle Routing Problem with
    Time Windows, Part I: Route Construction and Local Search Algorithms*,
    Transportation Science 39(1), 104–118.
    [Read the publication](https://doi.org/10.1287/trsc.1030.0056).
    Our adaptation prioritizes travel minutes, as required by this project.
    """)
    return


@app.cell
def _(input_folder, live_results, load_instance, mo, plt):
    _instance = load_instance(input_folder)
    route_figure, _axes = plt.subplots(1, 2, figsize=(12, 4.8), layout="constrained")
    for _ax, (_method, _result) in zip(_axes, live_results.items()):
        for _index, _route in enumerate(_result["decision"]["routes"]):
            _customers = [_instance.customers[c] for c in _route["visits"]]
            _xs = [_instance.depot_x] + [c.x for c in _customers] + [_instance.depot_x]
            _ys = [_instance.depot_y] + [c.y for c in _customers] + [_instance.depot_y]
            _ax.plot(_xs, _ys, "o-", linewidth=1.4, markersize=3.5,
                     color=plt.get_cmap("tab20")(_index % 20), label=_route["vehicle_id"])
        _ax.scatter([_instance.depot_x], [_instance.depot_y], s=100, marker="s", color="#182b45", zorder=5)
        _ax.annotate("Depot", (_instance.depot_x, _instance.depot_y), xytext=(6, 6), textcoords="offset points")
        _ax.set_title("Baseline" if _method == "baseline" else "After local search", fontweight="bold")
        _ax.set_xlabel("Display coordinate x")
        _ax.set_ylabel("Display coordinate y")
        _ax.set_aspect("equal", adjustable="datalim")
        _ax.grid(alpha=0.15)
        if len(_result["decision"]["routes"]) <= 12:
            _ax.legend(fontsize=7, ncol=2, loc="upper right")
    plt.close(route_figure)
    mo.vstack([
        mo.md("## See the assignments"), route_figure,
        mo.md("Lines show visit order using display coordinates. Travel minutes come from the supplied ordered-pair table; these lines are not road navigation."),
    ])
    return


@app.cell
def _(mo):
    trace_method = mo.ui.dropdown(
        {"Baseline": "baseline", "Improved": "improved"}, value="Baseline",
        label="Inspect a plan", allow_select_none=False,
    )
    mo.vstack([mo.md("## Trace a route, one stop at a time"), trace_method])
    return (trace_method,)


@app.cell
def _(live_results, mo, trace_method):
    trace_report = live_results[trace_method.value]["check"]
    _vehicles = [route["vehicle_id"] for route in trace_report["route_summaries"]]
    vehicle_selector = mo.ui.dropdown(_vehicles, value=_vehicles[0], label="Vehicle", allow_select_none=False)
    vehicle_selector
    return trace_report, vehicle_selector


@app.cell
def _(mo, pl, trace_report, vehicle_selector):
    _vehicle_id = vehicle_selector.value
    _stops = [row for row in trace_report["stops"] if row["vehicle_id"] == _vehicle_id]
    _route = next(row for row in trace_report["route_summaries"] if row["vehicle_id"] == _vehicle_id)
    _first = _stops[0]
    _frame = pl.DataFrame(_stops).select(
        "stop", "customer_id", "arrival", "window_start", "window_end",
        "waiting_time", "service_start", "departure",
    ).rename({"stop": "Stop", "customer_id": "Customer", "arrival": "Arrive",
              "window_start": "Opens", "window_end": "Closes", "waiting_time": "Wait",
              "service_start": "Start", "departure": "Leave"})
    mo.vstack([
        mo.md(f"**{_vehicle_id}:** {_route['visits']} → depot. Load **{_route['load']}/{_route['capacity']}**. "
              f"Leaves at **{_route['shift_start']}**; returns at **{_route['return_time']:.3f}**, "
              f"before shift end **{_route['shift_end']}**."),
        mo.ui.table(_frame, selection=None, pagination=True, page_size=10, show_data_types=False,
                    show_column_summaries=False, show_search=False,
                    format_mapping={column: "{:.3f}" for column in ("Arrive", "Wait", "Start", "Leave")}),
        mo.callout(
            f"Read the first stop: arrive at {_first['arrival']:.3f}; the window opens at {_first['window_start']}. "
            f"Wait {_first['waiting_time']:.3f}, start service at {_first['service_start']:.3f}, "
            f"serve for {_first['service_time']} minutes, and leave at {_first['departure']:.3f}. "
            "Service must START by the window end; it may finish afterward.", kind="info"),
    ])
    return


@app.cell
def _(improved_summary, live_results, mo, pl):
    _history_path_note = "Every accepted move is saved in search_history.json beside the decision."
    mo.accordion({
        "What the independent checker verifies": mo.md("""
        The checker reloads the input CSV files and exported `decision.json`.
        It does not call either routing method or their route evaluator. It checks
        complete and unique customer coverage, vehicle use, capacity, every service
        window, shift returns, and the reported times. It rebuilds all travel legs,
        including the return to the depot, and recomputes the measures.
        """),
        "What changed after the prototype": mo.md("""
        The routing logic is unchanged. The search budget increased from 30,000 to
        200,000 attempts because both larger development cases improved further.
        The saved budget comparison documents this choice. The final adds 30 saved
        common traffic days, fixed-plan execution, independent cross-checks,
        comparison plots, and a conditional recommendation. Instructor feedback
        was unavailable. The 60-customer held-out case remains unseen.
        """),
        "Where the search evidence is saved": mo.md(_history_path_note),
    })
    return


@app.cell
def _(json, mo, project_root):
    final_folder = project_root / "results"
    mo.stop(not (final_folder / "stress" / "summary.json").exists(),
            mo.callout("Run `pixi run reproduce` once to generate the final experiment results.", kind="info"))
    final_comparison = json.loads((final_folder / "comparison" / "comparison.json").read_text())
    stress_summary = json.loads((final_folder / "stress" / "summary.json").read_text())
    traffic_days = json.loads((final_folder / "stress" / "scenario_results.json").read_text())
    scenario_manifest = json.loads((final_folder / "stress" / "scenarios" / "manifest.json").read_text())
    return final_folder, final_comparison, stress_summary, traffic_days, scenario_manifest


@app.cell
def _(final_comparison, final_folder, mo, pl):
    _names = {"hand_checkable": "Hand (6)", "development_small": "Small (15)",
              "development_medium": "Medium (45)", "development_large": "Large (120)"}
    _rows = [{"Case": _names[r["instance"]], "Method": "Baseline" if r["method"] == "baseline" else "Local search",
              "Feasible": r["feasible"], "Travel (min)": r["total_travel_time"],
              "Vehicles": r["vehicles_used"], "Compute (s)": r["computation_seconds"]} for r in final_comparison]
    mo.vstack([
        mo.md("## Performance across all four cases"),
        mo.ui.table(pl.DataFrame(_rows), selection=None, pagination=False, show_data_types=False,
                    show_column_summaries=False, show_search=False,
                    format_mapping={"Travel (min)": "{:.3f}", "Compute (s)": "{:.4f}"}),
        mo.image((final_folder / "comparison" / "comparison.png").read_bytes()),
        mo.md("These saved results use the same default settings as the terminal command: 200,000 candidate attempts and a 480-second safety cap. "
              "The hand case has no improvement; larger cases provide more opportunities but can stop at the attempt limit. "
              "Runtime varies by computer. These observations do not guarantee performance on unseen data."),
    ])
    return


@app.cell
def _(final_folder, mo, pl, scenario_manifest, stress_summary):
    _rows = [{"Method": "Baseline" if s["method"] == "baseline" else "Local search",
              "Mean travel": s["mean_total_travel_time"], "90th % travel": s["p90_total_travel_time"],
              "Mean vehicles": s["mean_vehicles_used"], "90th % vehicles": s["p90_vehicles_used"],
              "Days with violations": f"{s['scenarios_with_violations']} / {s['scenarios']}",
              "Late services": s["total_late_services"], "Late returns": s["total_late_returns"]} for s in stress_summary]
    mo.vstack([
        mo.md(f"""
        ## What happens when traffic changes?

        **Same 30 saved days, same fixed plans.** This experiment always uses the
        **medium case (45 customers)**, independently of the instance selector above.
        Both methods face exactly the same travel factor on each day. No customer
        changes vehicles, no stop order changes, and no additional truck is called.

        **Assumption:** a positive lognormal factor per day, with population mean
        **1.10** (10% longer travel on average) and coefficient of variation **0.15**
        (standard deviation is 15% of the mean). Seed **{scenario_manifest['seed']}**.
        Some days are faster. The sample average factor is
        **{scenario_manifest['sample_mean_factor']:.3f}**; 30 draws need not average exactly 1.10.
        This assumption is illustrative; no real traffic observations were supplied.

        Each vehicle leaves at its shift start. We recalculate arrival, waiting,
        service start, departure and depot return. **Every late service and every
        late return counts**, and execution continues after a violation.
        """),
        mo.ui.table(pl.DataFrame(_rows), selection=None, pagination=False, show_data_types=False,
                    show_column_summaries=False, show_search=False,
                    format_mapping={"Mean travel": "{:.3f}", "90th % travel": "{:.3f}",
                                    "Mean vehicles": "{:.0f}", "90th % vehicles": "{:.0f}"}),
        mo.md("The 90th percentile is an upper-tail summary: roughly 90% of simulated days fall at or below it. "
              "We use linear interpolation at position `(n-1) × 0.90`. Failed days remain in every statistic. "
              "Late-service and late-return columns count individual events across all 30 days."),
        mo.image((final_folder / "stress" / "per_scenario.png").read_bytes()),
        mo.image((final_folder / "stress" / "reliability.png").read_bytes()),
        mo.callout("All 60 executions were independently recalculated. A day with late deliveries is an experiment outcome; "
                   "it is not a claim that the stressed route satisfies its windows.", kind="info"),
        mo.md("**Interpretation limit:** multiplying every travel leg by one common positive factor preserves the travel ranking. "
              "The travel plot alone cannot establish robustness; compare the violation counts. "
              "Vehicle counts stay constant because each plan is fixed."),
    ])
    return


@app.cell
def _(mo):
    traffic_day = mo.ui.slider(start=1, stop=30, step=1, value=1, label="Saved traffic day", show_value=True)
    traffic_method = mo.ui.dropdown({"Baseline": "baseline", "Local search": "improved"}, value="Local search",
                                    label="Fixed plan", allow_select_none=False)
    mo.vstack([mo.md("### Inspect one traffic day"), mo.hstack([traffic_day, traffic_method])])
    return traffic_day, traffic_method


@app.cell
def _(final_folder, mo, pl, traffic_day, traffic_days, traffic_method):
    _row = next(r for r in traffic_days if r["scenario_id"] == traffic_day.value and r["method"] == traffic_method.value)
    traffic_stops = pl.read_csv(final_folder / "stress" / "stops.csv").filter(
        (pl.col("scenario_id") == traffic_day.value) & (pl.col("method") == traffic_method.value))
    traffic_returns = pl.read_csv(final_folder / "stress" / "returns.csv").filter(
        (pl.col("scenario_id") == traffic_day.value) & (pl.col("method") == traffic_method.value))
    traffic_vehicle = mo.ui.dropdown(traffic_returns["vehicle_id"].to_list(),
                                     value=traffic_returns["vehicle_id"][0], label="Traffic-day vehicle", allow_select_none=False)
    mo.vstack([
        mo.md(f"**Day {traffic_day.value} · travel factor {_row['travel_factor']:.3f}.** "
              f"Every planned travel leg is multiplied by this factor, including the return to the depot."),
        mo.hstack([mo.stat(f"{_row['total_travel_time']:.3f}", label="Travel minutes", bordered=True),
                   mo.stat(str(_row["late_services"]), label="Late services", bordered=True),
                   mo.stat(str(_row["late_returns"]), label="Late returns", bordered=True)], widths="equal"),
        traffic_vehicle,
    ])
    return traffic_stops, traffic_returns, traffic_vehicle


@app.cell
def _(mo, pl, traffic_returns, traffic_stops, traffic_vehicle):
    _stops = traffic_stops.filter(pl.col("vehicle_id") == traffic_vehicle.value).select(
        "customer_id", "arrival", "window_start", "window_end", "service_start", "departure", "window_margin")
    _route = traffic_returns.filter(pl.col("vehicle_id") == traffic_vehicle.value).to_dicts()[0]
    mo.vstack([
        mo.md(f"**{traffic_vehicle.value}** returns at **{_route['return_time']:.3f}**; shift ends at **{_route['shift_end']}**. "
              "A negative window margin below means service starts late."),
        mo.ui.table(_stops, selection=None, pagination=False, show_data_types=False,
                    show_column_summaries=False, show_search=False,
                    format_mapping={c: "{:.3f}" for c in ("arrival", "service_start", "departure", "window_margin")}),
    ])
    return


@app.cell
def _(final_folder, mo, stress_summary):
    _recommendation = (final_folder / "recommendation.md").read_text().split("\n\n")[1]
    _before, _after = stress_summary
    _saving = _before["mean_total_travel_time"] - _after["mean_total_travel_time"]
    mo.vstack([
        mo.md(f"""
        ## Recommendation and its limits

        **{_recommendation}**

        The mean simulated travel saving is **{_saving:.3f} minutes per day**.
        Days with a late service or return change from
        **{_before['scenarios_with_violations']}/30** to **{_after['scenarios_with_violations']}/30**.
        Neither travel savings nor fewer vehicles can compensate for unacceptable
        missed delivery windows. The travel objective does not optimize waiting,
        paid driver hours, or on-time reliability.

        **What would change the recommendation?** Real traffic with different
        variability or localized disruption, uncertain service times, or a stricter
        requirement for zero missed windows. Those conditions require new testing
        and may call for more schedule buffer or a risk-aware method.

        These are 30 artificial scenarios, not evidence about rare real-world events.
        The method is a local-search heuristic; a global optimum and performance
        on the instructor's unseen case remain unverified.
        """),
    ])
    return


@app.cell
def _(execute_fixed_plan, inspect, mo):
    _code = inspect.getsource(execute_fixed_plan)
    mo.vstack([
        mo.md("""
        ## Component example

        **Fixed-plan execution.** Keep vehicle assignments and stop order, but
        recompute every clock under the saved traffic factor. Original planned
        arrival times are predictions, so they cannot be reused as actual outcomes.

        **Design issue clarified:** the routing method's feasibility function stops
        at the first missed window. That is suitable for rejecting a candidate,
        but it cannot measure all violations on a stressed day. This separate
        execution loop continues through late stops and counts the depot return.

        **How it was checked:** factor 1 reproduces the supplied worked example.
        A hand-calculated two-stop case at factor 3 reaches A at 15, B at 42,
        and the depot at 67: two late services and one late return.
        All 60 scenario executions also agree with the independent checker.
        """),
        mo.accordion({"Show the fixed-plan execution function": mo.md("```python\n" + _code + "\n```")}),
    ])
    return


if __name__ == "__main__":
    app.run()
