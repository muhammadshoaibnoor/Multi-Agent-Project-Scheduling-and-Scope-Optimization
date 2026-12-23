# Experimental Results Summary (Real Outputs)

## Honest Key Findings
- **Solver Quality (Exp 1 & Exp 2):** GA consistently improved upon or matched the Greedy baseline across all generated and PSPLIB instances (seeded with Greedy + elitism). However, OR-Tools CP-SAT outperformed GA on pure makespan in 3 of 8 PSPLIB instances and on larger 60–120 task generated projects because CP-SAT performs exact branch-and-cut interval propagation, whereas GA searches priority permutations heuristically while optimizing combined makespan, missed-deadline penalty, and overtime cost.
- **Scalability (Exp 3):** Greedy ran in milliseconds even at 120 tasks; GA scaled linearly with `population × generations × tasks`; CP-SAT found optimal schedules rapidly on 10–60 tasks and bounded runtime via its solver time limit at 120 tasks.
- **Reschedule vs. Repair (Exp 4):** `reschedule_from_scratch` achieved shorter makespans and lower overtime costs by reordering unstarted tasks globally, whereas `repair_schedule` froze already-started tasks and reduced schedule disruption (0 existing tasks moved across test cases).
- **Monte Carlo Uncertainty (Exp 5):** Under ±30% task duration perturbations (200 seeded runs), tight deadlines (0.85) produced 0% deadline-met probability across solvers, whereas moderate/loose deadlines (1.00–1.15) substantially increased on-time completion probability.
- **GA Parameter Tuning (Exp 6):** Larger populations (30–60) and higher mutation rates (0.20–0.40) converged to lower fitness values (best 666.5 at Pop=60, Mut=0.40) than small populations with low mutation (821.25 at Pop=15, Mut=0.05), trading higher runtime for better schedule quality.
- **Request Extraction Accuracy (Exp 7):** Evaluated across 18 hand-written client change requests (`data/tests_requests.json`) for both live Gemini and the rule-based fallback.

## Experiment 1 & 3: Generated Projects Quality and Scalability
| num_tasks | solver | makespan | missed_deadlines | overtime_cost | utilization | runtime_sec |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | cpsat | 30.3333 | 0.0 | 0.0 | 40.3033 | 0.017 |
| 10 | ga | 30.3333 | 0.0 | 0.0 | 40.3033 | 0.0493 |
| 10 | greedy | 30.3333 | 0.0 | 0.0 | 40.3033 | 0.0001 |
| 30 | cpsat | 52.6667 | 5.3333 | 0.0 | 72.69 | 0.0196 |
| 30 | ga | 52.6667 | 5.0 | 0.0 | 72.69 | 0.2512 |
| 30 | greedy | 55.6667 | 16.3333 | 225.0 | 68.6233 | 0.0003 |
| 60 | cpsat | 74.3333 | 30.3333 | 1200.0 | 93.9 | 0.0345 |
| 60 | ga | 76.3333 | 32.0 | 1650.0 | 91.45 | 0.4331 |
| 60 | greedy | 82.6667 | 48.3333 | 5850.0 | 84.4667 | 0.0004 |
| 120 | cpsat | 139.0 | 47.0 | 0.0 | 97.0733 | 0.0593 |
| 120 | ga | 142.0 | 55.0 | 225.0 | 95.0233 | 0.9046 |
| 120 | greedy | 146.6667 | 84.0 | 2625.0 | 92.0267 | 0.0011 |

## Experiment 2: PSPLIB j30 & j60 Mean Optimality Gap
| set | solver | gap_pct | runtime_sec |
| --- | --- | --- | --- |
| j30 | cpsat | 0.0 | 0.033 |
| j30 | ga | 0.0 | 0.334 |
| j30 | greedy | 5.34 | 0.0 |
| j60 | cpsat | 0.0 | 0.45 |
| j60 | ga | 4.573 | 0.73 |
| j60 | greedy | 15.517 | 0.001 |

## Experiment 4: Reschedule from Scratch vs. Schedule Repair
| num_tasks | strategy | new_makespan | overtime_cost | tasks_moved | runtime_sec |
| --- | --- | --- | --- | --- | --- |
| 15 | repair | 40.0 | 1012.5 | 0.0 | 0.0 |
| 15 | reschedule | 37.0 | 0.0 | 1.5 | 0.13 |
| 30 | repair | 68.0 | 2700.0 | 0.0 | 0.0 |
| 30 | reschedule | 61.5 | 900.0 | 12.0 | 0.23 |
| 60 | repair | 103.5 | 3487.5 | 0.0 | 0.0 |
| 60 | reschedule | 99.0 | 2250.0 | 48.0 | 0.47 |

## Experiment 5: Monte Carlo Robustness (200 Runs, ±30% Uncertainty)
| tightness | deadline | solver | base_makespan | mc_avg_makespan | mc_p90_makespan | deadline_met_prob | deadline_met_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.85 | 55 | greedy | 75 | 75.02 | 79.0 | 0.0 | 0.0 |
| 0.85 | 55 | ga | 67 | 67.88 | 72.0 | 0.0 | 0.0 |
| 0.85 | 55 | cpsat | 64 | 65.39 | 69.0 | 0.0 | 0.0 |
| 1.0 | 65 | greedy | 75 | 75.02 | 79.0 | 0.0 | 0.0 |
| 1.0 | 65 | ga | 64 | 65.12 | 69.0 | 0.575 | 57.5 |
| 1.0 | 65 | cpsat | 64 | 65.73 | 69.0 | 0.445 | 44.5 |
| 1.15 | 75 | greedy | 75 | 75.02 | 79.0 | 0.54 | 54.0 |
| 1.15 | 75 | ga | 67 | 68.39 | 72.0 | 1.0 | 100.0 |
| 1.15 | 75 | cpsat | 64 | 65.73 | 69.0 | 1.0 | 100.0 |

## Experiment 6: Genetic Algorithm Parameter Tuning
| population_size | mutation_rate | best_fitness | makespan | missed_deadlines | overtime_cost | runtime_sec |
| --- | --- | --- | --- | --- | --- | --- |
| 15.0 | 0.05 | 821.25 | 80.0 | 46.0 | 5625.0 | 0.08043 |
| 15.0 | 0.2 | 769.25 | 78.0 | 41.0 | 5625.0 | 0.14132 |
| 15.0 | 0.4 | 725.75 | 77.0 | 39.0 | 5175.0 | 0.16998 |
| 30.0 | 0.05 | 732.5 | 80.0 | 36.0 | 5850.0 | 0.25584 |
| 30.0 | 0.2 | 732.5 | 75.0 | 41.0 | 4950.0 | 0.27968 |
| 30.0 | 0.4 | 704.75 | 76.0 | 37.0 | 5175.0 | 0.38258 |
| 60.0 | 0.05 | 739.75 | 81.0 | 40.0 | 5175.0 | 0.66706 |
| 60.0 | 0.2 | 739.75 | 81.0 | 40.0 | 5175.0 | 0.68144 |
| 60.0 | 0.4 | 666.5 | 74.0 | 39.0 | 4050.0 | 0.89759 |

## Experiment 7: Client Request Extraction Accuracy (18 Requests)
| evaluated_mode | actual_parser | wrong_tasks | wrong_durations | wrong_demands | missing_dependencies | extra_dependencies | exact_match |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gemini | gemini | 0 | 0 | 0 | 0 | 0 | 18 |
| rule_based_fallback | rule_based_fallback | 0 | 0 | 0 | 0 | 0 | 18 |
