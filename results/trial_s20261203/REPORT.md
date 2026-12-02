# Experimental results

Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.

Measured idle package baseline: pre=4.000 W, post=3.188 W, mean=3.594 W.

Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.

| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | direct | 4/24 | 48.682 | 3750 | 562.008 | 387.045 | 140.502 | 12.171 |
| all | agent | 20/24 | 165.436 | 14692 | 1852.236 | 1257.662 | 92.612 | 8.272 |
| all | reuse | 18/24 | 19.486 | 1222 | 218.106 | 148.075 | 12.117 | 1.083 |
| all | regen | 24/24 | 42.745 | 2942 | 462.757 | 309.132 | 19.282 | 1.781 |
| all | hybrid | 22/24 | 60.249 | 4932 | 677.305 | 460.772 | 30.787 | 2.739 |
| base | direct | 4/18 | 36.998 | 2846 | 428.996 | 296.024 | 107.249 | 9.250 |
| base | agent | 17/18 | 122.847 | 10970 | 1382.017 | 940.506 | 81.295 | 7.226 |
| base | reuse | 18/18 | 19.485 | 1222 | 218.102 | 148.074 | 12.117 | 1.082 |
| base | regen | 18/18 | 19.485 | 1222 | 218.101 | 148.074 | 12.117 | 1.082 |
| base | hybrid | 18/18 | 19.485 | 1222 | 218.102 | 148.074 | 12.117 | 1.082 |
| changed | direct | 0/6 | 11.684 | 904 | 133.012 | 91.021 | N/A | N/A |
| changed | agent | 3/6 | 42.589 | 3722 | 470.219 | 317.156 | 156.740 | 14.196 |
| changed | reuse | 0/6 | 0.001 | 0 | 0.004 | 0.002 | N/A | N/A |
| changed | regen | 6/6 | 23.260 | 1720 | 244.655 | 161.058 | 40.776 | 3.877 |
| changed | hybrid | 4/6 | 40.764 | 3710 | 459.204 | 312.699 | 114.801 | 10.191 |

## Stable-task break-even prefixes

First observed prefix (`n >= 3` stable tasks) where the software policy achieves `>= 90%` accuracy, has at least as many correct answers as the baseline, and has strictly lower cumulative cost. `Sustained` indicates whether that advantage holds through the end of the observed horizon.

| Family | Policy | Baseline | Wall s (`n`, sust.) | Tokens (`n`, sust.) | PKG gross J (`n`, sust.) | PKG net J (`n`, sust.) |
|---|---|---|---:|---:|---:|---:|
| invoice | reuse | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | regen | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | hybrid | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | reuse | direct | 3 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| eligibility | regen | direct | 3 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| eligibility | hybrid | direct | 3 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| eligibility | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | reuse | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | regen | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | hybrid | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |

## Changed-rule comparison: `regen` vs `hybrid`

Incremental post-drift comparison (`changed` tasks only, charging `changed` regeneration+validation once per family to `regen`).

| Family | Changed tasks | Hybrid acc | Regen acc | Wall s break-even | PKG gross J break-even |
|---|---:|---:|---:|---:|---:|
| invoice | 2 | 1.000 | 1.000 | 2 | 2 |
| eligibility | 2 | 1.000 | 1.000 | 2 | 1 |
| validation | 2 | 0.000 | 1.000 | 1 | 1 |

## Limitations

Single local model (`qwen3:1.7b`), bounded synthetic tabular tasks, known rule versions, restricted expression language, warm model, and Windows RAPL package counters (excluding DRAM, display, storage, and wall-plug power). Results are descriptive for this scope and hardware.
