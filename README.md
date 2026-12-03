This application helps a delivery dispatcher decide which vehicle serves each customer and in what order the vehicle visits them. The dispatcher can run it on a new folder of operating data, inspect the proposed routes, and compare the required nearest-feasible-neighbor rule with a researched route-improvement method. Deterministic planning follows the option brief without additional business assumptions. The added traffic experiment assumes one shared lognormal travel factor per day, with mean 1.10 and coefficient of variation 0.15; these assumptions are illustrative because observed traffic data were not supplied.

# OM 522 — delivery routing final project

## Start here

Open a terminal in this project folder. Pixi installs the locked environment; no AI account or paid service is needed to run or grade the project.

```sh
pixi install --locked
pixi run test
pixi run reproduce
pixi run demo
pixi run present
```

`present` opens the explanatory Marimo app. To inspect or edit its code, use `pixi run app` instead. Stop the Marimo server with Control-C in its terminal.

The demonstration creates fresh copies of two supplied cases in `results/demo/`, runs the baseline and independent checker on the hand case, verifies the worked example, and compares both methods on the small case. No source data are changed. The Marimo app opens on the medium case and includes all four-case comparisons, traffic results, a day-by-day route inspection, and the recommendation.

## Commands

Run the researched method with default settings:

```sh
pixi run solve data/development_small results/my-run
```

Run the exact rule to beat:

```sh
pixi run solve data/hand_checkable results/hand-baseline --method baseline
```

Independently check an already exported decision:

```sh
pixi run check data/hand_checkable results/hand-baseline/decision.json
```

Regenerate all submitted deterministic comparisons and the notebook's figures:

```sh
pixi run reproduce
```

This one command first saves all 30 traffic scenarios, then regenerates the four-case comparisons, both fixed medium-plan executions on all scenarios, independent cross-checks, search-budget evidence, three plots, the recommendation, and the executed notebook. The final snapshot is `results/final.html` (generated locally and excluded from Git because it embeds the results). `pixi run export` regenerates only that notebook snapshot. The locked environment and submitted results also support Linux and Windows; machine-specific absolute paths are not required.

Run only the traffic experiment on an arbitrary valid input folder:

```sh
pixi run stress data/development_medium results/traffic-only
```

Run the full evidence pipeline without exporting the notebook:

```sh
pixi run experiment
```

Run only the small comparison:

```sh
pixi run compare data results/small-comparison --profiles development_small
```

Check notebook structure with `pixi run notebook-check`. The exported `results/final.html` is a snapshot of the default medium-case notebook. Use the live Marimo app to change instances and rerun methods. The traffic results always refer to the medium case, independently of that selector.

## Inputs and outputs

The published column contract is encoded in `routing/data.py` and matches the supplied `schema.json` files. Polars reads CSV fields as strings before explicit type conversion, preserving identifiers and enforcing integer columns. Required fields are not filled or silently replaced. The loader checks required files and columns, types and nulls, identifier references, and positive service durations. It also checks the supplied structural conventions (one depot, unique identifiers, complete ordered travel pairs, valid interval ordering, and nonnegative demands/travel/capacities). It never relies on schema row counts or row order.

Pass **any input folder** with the published four CSV files; no code edit is required. `instance.json` and `schema.json` are retained as supplied documentation and are not needed at runtime. Coordinates support display only. Directed travel-table entries determine every travel leg; symmetry is not assumed by the code.

A successful run writes:

- `decision.json`: used vehicles, ordered visits, arrivals, service starts, and return times, with full precision.
- `summary.json`: status, independently checked measures, runtime definition, search settings and stop reason.
- `checker.json`: independently reconstructed measures, stop details and violations.
- `stops.csv` and `routes.csv`: readable stop and vehicle tables.
- `search_history.json`: every accepted improvement and its travel saving.

Travel minutes include the return to the depot and exclude waiting and service. Vehicles used counts nonempty routes. Computation time measures construction plus improvement; total elapsed time is also saved. Comparisons save the computer information in `run_information.json`.

Malformed input prints an error naming the file and column, produces no `decision.json`, and exits nonzero. Valid input on which the method finds no feasible plan prints `no feasible decision found`, produces no `decision.json`, and exits zero. A failed search is not generally proof that the instance is infeasible; the supplied edge case does have an oversized customer that proves infeasibility. Reusing an output directory removes the project's previous generated decision before starting, avoiding stale success files. Use a distinct output directory for each method/instance.

## Method 1: exact nearest feasible neighbor

**Representation:** a dictionary mapping each vehicle identifier to an ordered list of customer identifiers. Unused vehicles have empty internal lists and are omitted from the exported decision.

1. Take vehicles in identifier order and start each at its shift start.
2. Among unserved customers, keep those that fit capacity, can start service by the window end, and allow return by shift end after service.
3. Choose the minimum `(travel_time, customer_id)` pair, visit it, and update load, location and clock.
4. If none qualifies, return and continue with the next vehicle.
5. Stop after all customers are assigned or all vehicles have been considered.

There is no randomness. This is the required rule, not a global optimizer. `routing/methods.py:nearest_feasible_neighbor` implements it. The hand-case test compares route order, every reported time and every supplied reference measure.

## Method 2: deterministic feasible local search

**Published source:** Olli Bräysy and Michel Gendreau (2005), *Vehicle Routing Problem with Time Windows, Part I: Route Construction and Local Search Algorithms*, Transportation Science 39(1), 104–118. DOI: [10.1287/trsc.1030.0056](https://doi.org/10.1287/trsc.1030.0056). The route-improvement discussion covers relocate and exchange neighborhoods. This project implements its own simple adaptation, not the complete collection of algorithms in the survey.

**Representation and construction:** start with Method 1's feasible plan. Method 2 includes that construction in its measured computation time.

**Improvement:** enumerate relocation candidates in sorted vehicle order, customer position order, destination vehicle order, and insertion-position order. A relocation can move a customer within one route or to another vehicle, including an unused vehicle. Accept the first feasible reduction in total travel and restart relocation. If a complete relocation pass finds no improvement, enumerate cross-vehicle customer exchanges in sorted vehicle/position order. Accept the first feasible reduction and restart relocation. All affected routes have their full timing and load recalculated before acceptance.

**Acceptance:** travel must decrease by more than `1e-9` minutes. Feasibility uses the instructor's `1e-8` endpoint tolerance. Vehicle count is reported separately, not combined into a made-up monetary objective. All saved times retain full precision.

**Stopping:** stop after a full unsuccessful pass through both neighborhoods, 200,000 candidate move evaluations, or a 480-second safety cap measured from command start. The cap leaves room within the instructor's ten-minute command limit for checking and export; it is not the intended stopping mechanism. The default evaluation count and enumeration order make reruns reproducible unless the safety cap is reached. There is no randomness or seed. Overrides are `--max-evaluations` and `--time-limit`.

**Change after the prototype:** the search logic and published-method adaptation are unchanged. The default budget increased from 30,000 to 200,000 because both larger development cases still stopped at the earlier limit. `results/search_budget/comparison.csv` records the evidence: medium travel improves from 1167.546 to 1095.472 minutes, and large travel from 3200.921 to 2987.722. The medium search completes a full unsuccessful pass after 52,906 attempts; the large search still reaches the new cap. This development-data decision does not establish held-out performance.

**Why it may help:** nearest neighbor commits to locally attractive assignments. Moving or exchanging customers can revise those choices while preserving all constraints. Keeping only feasible improvements prevents deterioration from the starting baseline.

**Limitations:** the search cannot cross a temporary worsening or infeasible state, so it can get trapped. An evaluation-limit stop is not evidence of local optimality. The starting construction may fail on other valid instances even when a feasible plan exists. No global optimality or held-out improvement is claimed. Many published VRPTW studies prioritize vehicles first; this adaptation follows the brief's travel-first measure.

## Independent checker

`routing/checker.py` reloads the input files and exported decision and reconstructs every route. It does **not** import either constructor or the method-side route evaluator. It independently checks coverage, duplicates, capacity, vehicle reuse, service windows and shift returns, recalculates travel/waiting/service, and checks the reported times. A better travel number cannot compensate for an infeasible plan.

## Validation evidence

`pixi run test` runs the three required tests plus checks for fractional integers, missing values and files, unknown references, zero service times, row order, renamed identifiers, search limits, determinism, corrupted decisions, capacity, late windows/returns, and service-start boundary semantics.

Verified final results (travel minutes):

| Instance | Customers | Baseline travel | Improved travel | Baseline vehicles | Improved vehicles |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hand-checkable | 6 | 352.417 | 352.417 | 2 | 2 |
| Small | 15 | 620.581 | 491.661 | 5 | 5 |
| Medium | 45 | 1683.397 | 1095.472 | 11 | 8 |
| Large | 120 | 3523.223 | 2987.722 | 25 | 21 |

Every exported comparison decision passes the checker. The large case reaches the 200,000-candidate limit. Runtime measurements and stop reasons are in `results/comparison/`; runtime varies by machine. On this Mac, the medium search took about 0.2 seconds and the large search about 0.7 seconds in the recorded run; the loading, checking and export totals are saved separately. The small-case travel reduction is 128.920 minutes, approximately 20.8%. Waiting increases there from 845.804 to 1037.629 minutes, an operational tradeoff worth explaining. The hand case does not improve. These observations do not establish unseen-instance performance.

## Traffic experiment: fixed medium plans

`routing/stress.py` generates **30 scenarios with seed 522**. A scenario is one positive lognormal congestion factor shared by all directed travel entries, including the depot return. Days are independent. The population mean is **1.10** and the coefficient of variation (standard deviation divided by mean) is **0.15**. Internally, log-standard-deviation is `sqrt(log(1 + 0.15**2))`, and log-mean is `log(1.10) - log_std**2 / 2`. Some factors are below one. The realized sample mean is reported separately; 30 draws need not average exactly 1.10.

These are modeling assumptions, not a traffic forecast fitted to observations. A common factor represents congestion affecting the whole delivery area on the same day. It does not model localized or time-dependent traffic. Service times, demands, capacities, windows and shifts remain unchanged.

The generator saves `results/stress/scenarios/manifest.json`, `factors.csv`, and all 30 individual `scenario_###.json` files **before either method runs in the reproduction pipeline**. Each scenario plus the hashed original travel table fully specifies its travel times. The manifest stores every factor and file hash, the seed, distribution parameters, and input CSV hashes. Execution reloads the saved files and rejects changed files or a different input. No factors are regenerated during execution.

Both methods construct their nominal medium-case plan once. Their customer assignments, visit order, vehicle count, and departure at shift start are then fixed for all scenarios. The simulator recomputes each travel leg, arrival, early waiting, service start, completion, and return. It continues after a missed window, counting each late service and each late return separately. It does not call a constructor, drop a customer, add a vehicle, or reuse the original predicted timestamps.

Every execution is independently cross-checked by creating a varied travel table and passing the recomputed executed decision to the independent checker. The simulator and checker must agree on travel, waiting, vehicle count, and all violations. A stressed day can violate constraints; that is a measured outcome, not an assertion of feasibility. All **60 executions** agree with the independent calculation. Nominal decisions must pass before execution is allowed.

| Measure | Baseline | Local search |
| --- | ---: | ---: |
| Mean travel, minutes | 1905.405 | 1239.944 |
| 90th percentile travel, minutes | 2151.519 | 1400.103 |
| Mean vehicles used | 11 | 8 |
| 90th percentile vehicles used | 11 | 8 |
| Days with at least one violation | 14 / 30 | 5 / 30 |
| Late services across all days | 17 | 5 |
| Late returns across all days | 15 | 0 |

The mean includes **all days**, even days with violations. Percentiles sort the 30 observations and linearly interpolate at index `(n-1)*0.90` (between the 27th and 28th ordered values, counting from one). Vehicle counts are constant within each fixed plan. One shared positive factor mathematically preserves the travel ranking, so the travel plot alone does not demonstrate robustness. The violation counts supply the timing-risk evidence.

Outputs in `results/stress/` include per-scenario JSON/CSV, summary JSON/CSV, detailed stop and return CSVs, all 60 executed decisions with violation descriptions, and two plots. Input and plan hashes document which fixed plans were evaluated. `results/comparison/comparison.png` plots all four deterministic cases. The program and `pixi run reproduce` regenerate these artifacts; they are not hand-entered results.

## Recommendation

Prefer local search under the tested assumptions, conditional on an operational review of timing risk. On the medium case it saves **587.925 travel minutes (34.9%)** and uses **three fewer vehicles**. Across the same traffic scenarios, the mean saving is **665.461 minutes per simulated day**, and days with violations fall from 14 to 5. The five failed days still include missed delivery windows, so this is not a claim that the plan is safe for an operation requiring zero late services.

The accepted tradeoff is a heuristic that optimizes travel rather than reliability, waiting or paid driver hours, and a fixed plan that still has timing risk under the assumed variability. Change the recommendation if real travel or service variability differs materially, localized disruptions matter, or the operation's tolerance for lateness is stricter. More buffer or a risk-aware planning method would then need new testing. Thirty artificial scenarios provide limited evidence about rare disruptions. Full generated reasoning appears in `results/recommendation.md`.

## Development review

`docs/REVIEW_LOG.md` records implementation issues, corrections, and validation evidence. `docs/type_validation_evidence.txt` demonstrates the input-type correction.

## Tests

`pixi run test` runs **21 tests**: the original 13 plus checks for scenario reproducibility and modification detection, no replanning, scenarios saved before solving, fixed vehicle counts, inclusion of failed days, percentile calculation, a factor-one worked-example comparison, and a hand-calculated late route including its depot return. Tests use temporary copies and do not edit supplied data. `results/validation.txt` records the final test run.

The method-side evaluator stops at the first missed window; the execution simulator continues to count all late services and the return. `docs/REVIEW_LOG.md` documents this distinction and the hand calculation used to check it.

## Attribution and tools

- Input data, the worked example, option brief and project requirements: OM 522 instructor-provided materials, October 14, 2026 release. Original data package files are retained under `data/`; source hashes appear in `docs/data_provenance.json`.
- Research: Bräysy and Gendreau (2005), cited above.
- Course concepts: nearest-neighbor construction, local improvement, explicit data structures and independent evaluation. No algorithm code was copied from in-class notebooks.
- OpenAI Codex drafted and revised the code, tests and explanatory material with local execution. Python, Polars, Marimo, Matplotlib, Pixi and Git support implementation and reproducibility. The student remains responsible for reviewing and understanding the submitted work.
