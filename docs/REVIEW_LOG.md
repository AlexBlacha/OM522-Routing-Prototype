# Actual issues found during development

These entries document observations during implementation, the resulting corrections, and the evidence used to validate them.

## Input types: decimal conversion accepted fractional demand

The initial exploratory audit converted every numeric CSV field with `float(...)`. That reads a value such as `7.5` successfully even for a published integer column. It therefore did not enforce the input contract.

The project loader now reads text through Polars and explicitly validates string, integer and general-number fields. The fractional-demand regression test changes a copied case, expects an error naming `customers.csv` and `demand`, and ensures the invalid value cannot be silently accepted. The original input data are never edited.

**Evidence:** `tests/test_routing.py:test_fractional_integer_is_rejected`; the rejection is also demonstrated in `docs/type_validation_evidence.txt`.

## Marimo cells: underscore-prefixed names are local

The first notebook imported the helper as `_convert` and referred to it in another cell. Notebook structure checking passed, but an executed HTML export failed with:

> Name `_convert` is not defined. Names prefixed with an underscore are local to the cell that defines them.

The import was changed to `from routing.data import _convert as validate_value`, and the dependent cell now uses the public alias. The notebook was executed again after the correction. This demonstrates why structural checks alone do not establish that a notebook runs.

**Evidence:** the corrected import and component cell in the prototype notebook at commit `0461429`; successful executed export and browser interaction after repair. The final notebook also uses public names when sharing values between cells.

## Output handling: stale successful decisions

During review, we identified the risk of reusing an output folder: a later unsuccessful run could leave an earlier successful `decision.json` behind. The CLI now removes only its own previous generated files before loading/solving. Tests place a stale decision in the output folder, then verify that infeasible and malformed runs leave no decision file.

**Evidence:** `test_02_edge_case_reports_no_feasible_decision_and_no_stale_file` and `test_03_missing_required_column_rejected_with_file_and_column`.

## Final execution: rejecting a route and measuring a late day are different tasks

The method-side `route_schedule` returns `None` at the first missed window. That is appropriate for rejecting an infeasible search move, but it would not measure every violation when executing a fixed plan in traffic. It also cannot reuse the original planned timestamps after travel changes. This was a design clarification for the final extension, not a claim that the original nominal evaluator was defective.

The final uses a separate `execute_fixed_plan` loop. It keeps assignments and stop order, recalculates every timestamp, waits at early arrivals, and continues after late services. It also scales and counts the depot return. A hand-calculated route with nominal legs 5, 8 and 7 minutes, service times 3 and 4, windows A=[10,12] and B=[20,25], and shift [0,40] arrives at A at 15, B at 42 and the depot at 67 under factor 3. It must count two late services plus one late return, not stop after A. At factor 1 the instructor's worked example is reproduced. Every one of the 60 saved executions is also verified using the independent checker on the varied travel table.

**Evidence:** `tests/test_stress.py:test_traffic_changes_clocks_including_depot_return_and_continues_after_lateness`, `test_factor_one_matches_the_worked_example`, and `results/stress/run_information.json`.

## Final interpretation: a shared traffic factor preserves the travel ranking

With fixed routes and one positive common multiplier, a plan with less nominal travel necessarily retains less travel in every scenario. A travel chart alone therefore cannot establish robustness. The final report explicitly states this limitation, reports individual late services and returns plus days with any violation, and includes failed days in mean and percentile calculations. The secondary measure is fixed because vehicles are not added during execution.

**Evidence:** the stress report, four-panel per-scenario plot, reliability plot, and `test_bad_day_and_constant_vehicle_statistics_are_not_filtered_out`.

## Final search budget: the prototype cap stopped useful improvement

The original 30,000-attempt budget stopped both larger development cases before completing a full neighborhood pass. The final retains the same deterministic relocate/exchange logic and increases the default to 200,000. Medium travel decreases from 1167.546 to 1095.472 and large travel from 3200.921 to 2987.722. Every compared plan passes the independent checker. The large search still reaches the new count limit, so neither global nor local optimality is claimed there.

**Evidence:** `results/search_budget/comparison.csv`; all settings, stop reasons and decisions are saved alongside it. No improvement on the unseen instructor case is asserted.
