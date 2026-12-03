# Final evidence and recommendation

Use local search as the preferred planning method, conditional on an operational review of timing risk. Neither fixed plan demonstrated reliable execution on every simulated day.

## Deterministic benefit

On the medium case, travel falls from 1683.397 to 1095.472 minutes: 587.925 minutes (34.9%). Vehicles fall from 11 to 8. Both nominal decisions pass the independent checker.

## Same 30 saved traffic days

| Method | Mean travel (min) | 90th percentile travel | Mean vehicles | 90th percentile vehicles | Days with violations | Late services | Late returns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 1905.405 | 2151.519 | 11 | 11 | 14/30 | 17 | 15 |
| Local search | 1239.944 | 1400.103 | 8 | 8 | 5/30 | 5 | 0 |

Mean simulated travel saving is 665.461 minutes per day. All days, including failed days, are included. This is an estimate under the stated distribution, not a measured real-world forecast.

## Assumptions, tradeoff and condition for changing the recommendation

Travel times share one lognormal factor per day, population mean 1.10 and coefficient of variation 0.15, with seed 522. The factors are independent across days and may be below one. No observed traffic data were supplied. Demands, service times and all decisions remain fixed. Early arrivals wait; late services continue and are counted. A late depot return is counted separately. Every execution is cross-checked independently.

Failed days change from 14/30 to 5/30. The travel objective does not optimize reliability, paid driver hours, or waiting. Fewer vehicles and shorter routes can change timing buffers. Do not adopt either plan solely because it has less travel if missed delivery windows are unacceptable.

Change the recommendation if real traffic, local congestion, service-time variability, or the organization's tolerance for missed windows differs materially from these assumptions. A dispatcher requiring zero missed windows needs additional buffers or a risk-aware planning method and a new validation before deployment.

One common positive factor mathematically preserves the travel ranking; the travel chart alone is not evidence of robustness. Violation counts provide the timing-risk comparison. Vehicle counts remain constant because routes are fixed. Thirty artificial scenarios are limited evidence, especially for rare disruptions.

## Scope and remaining limitations

The searched neighborhoods and larger evaluation budget do not establish a global optimum. The large case can still stop at the evaluation limit. The instructor's 60-customer held-out case remains unseen, and improvement there is not guaranteed. The method logic is unchanged from the prototype; the evaluation budget increased from 30,000 to 200,000 based on saved development results.
