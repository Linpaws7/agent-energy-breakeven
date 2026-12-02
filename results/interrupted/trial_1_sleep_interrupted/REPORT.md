# Experimental results

Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.

Measured idle package baseline: pre=7.980 W, post=10.558 W, mean=9.269 W.

Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.

| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | direct | 4/24 | 77.160 | 3741 | 917.333 | 202.117 | 229.333 | 19.290 |
| all | agent | 21/24 | 10794.215 | N/A | 4679.815 | -95374.624 | 222.848 | 514.010 |
| all | reuse | 18/24 | 27.389 | 1222 | 347.247 | 93.368 | 19.292 | 1.522 |
| all | regen | 24/24 | 60.624 | 2942 | 762.654 | 200.711 | 31.777 | 2.526 |
| all | hybrid | 23/24 | 106.331 | N/A | 1327.117 | 341.511 | 57.701 | 4.623 |
| base | direct | 3/18 | 45.660 | 2725 | 608.416 | 185.186 | 202.805 | 15.220 |
| base | agent | 16/18 | 177.318 | 10754 | 2237.602 | 593.997 | 139.850 | 11.082 |
| base | reuse | 18/18 | 27.388 | 1222 | 347.233 | 93.370 | 19.291 | 1.522 |
| base | regen | 18/18 | 27.388 | 1222 | 347.233 | 93.371 | 19.291 | 1.522 |
| base | hybrid | 18/18 | 27.388 | 1222 | 347.234 | 93.364 | 19.291 | 1.522 |
| changed | direct | 1/6 | 31.500 | 1016 | 308.917 | 16.931 | 308.917 | 31.500 |
| changed | agent | 5/6 | 10616.898 | N/A | 2442.213 | -95968.621 | 488.443 | 2123.380 |
| changed | reuse | 0/6 | 0.002 | 0 | 0.014 | -0.001 | N/A | N/A |
| changed | regen | 6/6 | 33.237 | 1720 | 415.421 | 107.341 | 69.237 | 5.539 |
| changed | hybrid | 5/6 | 78.942 | N/A | 979.884 | 248.146 | 195.977 | 15.788 |

## Stable-task break-even prefixes

First observed prefix (`n >= 3` stable tasks) where the software policy achieves `>= 90%` accuracy, has at least as many correct answers as the baseline, and has strictly lower cumulative cost. `Sustained` indicates whether that advantage holds through the end of the observed horizon.

| Family | Policy | Baseline | Wall s (`n`, sust.) | Tokens (`n`, sust.) | PKG gross J (`n`, sust.) | PKG net J (`n`, sust.) |
|---|---|---|---:|---:|---:|---:|
| invoice | reuse | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| invoice | regen | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| invoice | hybrid | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| invoice | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | reuse | direct | 4 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | direct | 4 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | direct | 4 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | reuse | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| validation | regen | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| validation | hybrid | direct | 4 (yes) | 3 (yes) | 4 (yes) | 3 (yes) |
| validation | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |

## Changed-rule comparison: `regen` vs `hybrid`

Incremental post-drift comparison (`changed` tasks only, charging `changed` regeneration+validation once per family to `regen`).

| Family | Changed tasks | Hybrid acc | Regen acc | Wall s break-even | PKG gross J break-even |
|---|---:|---:|---:|---:|---:|
| invoice | 2 | 1.000 | 1.000 | 2 | 2 |
| eligibility | 2 | 1.000 | 1.000 | 1 | 1 |
| validation | 2 | 0.500 | 1.000 | 1 | 1 |

## Limitations

Single local model (`qwen3:1.7b`), bounded synthetic tabular tasks, known rule versions, restricted expression language, warm model, and Windows RAPL package counters (excluding DRAM, display, storage, and wall-plug power). Results are descriptive for this scope and hardware.
