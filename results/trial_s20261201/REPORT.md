# Experimental results

Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.

Measured idle package baseline: pre=7.463 W, post=4.953 W, mean=6.208 W.

Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.

| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | direct | 4/24 | 53.320 | 3741 | 680.919 | 349.893 | 170.230 | 13.330 |
| all | agent | 21/24 | 182.735 | 15167 | 2318.706 | 1184.237 | 110.415 | 8.702 |
| all | reuse | 18/24 | 21.885 | 1222 | 272.325 | 136.457 | 15.129 | 1.216 |
| all | regen | 24/24 | 46.990 | 2942 | 572.023 | 280.294 | 23.834 | 1.958 |
| all | hybrid | 22/24 | 71.380 | 5636 | 900.092 | 456.948 | 40.913 | 3.245 |
| base | direct | 3/18 | 38.346 | 2725 | 493.277 | 255.214 | 164.426 | 12.782 |
| base | agent | 16/18 | 128.049 | 10754 | 1622.455 | 827.492 | 101.403 | 8.003 |
| base | reuse | 18/18 | 21.884 | 1222 | 272.318 | 136.455 | 15.129 | 1.216 |
| base | regen | 18/18 | 21.884 | 1222 | 272.318 | 136.456 | 15.129 | 1.216 |
| base | hybrid | 18/18 | 21.884 | 1222 | 272.316 | 136.452 | 15.129 | 1.216 |
| changed | direct | 1/6 | 14.974 | 1016 | 187.642 | 94.680 | 187.642 | 14.974 |
| changed | agent | 5/6 | 54.686 | 4413 | 696.251 | 356.746 | 139.250 | 10.937 |
| changed | reuse | 0/6 | 0.001 | 0 | 0.007 | 0.002 | N/A | N/A |
| changed | regen | 6/6 | 25.106 | 1720 | 299.705 | 143.838 | 49.951 | 4.184 |
| changed | hybrid | 4/6 | 49.495 | 4414 | 627.776 | 320.496 | 156.944 | 12.374 |

## Stable-task break-even prefixes

First observed prefix (`n >= 3` stable tasks) where the software policy achieves `>= 90%` accuracy, has at least as many correct answers as the baseline, and has strictly lower cumulative cost. `Sustained` indicates whether that advantage holds through the end of the observed horizon.

| Family | Policy | Baseline | Wall s (`n`, sust.) | Tokens (`n`, sust.) | PKG gross J (`n`, sust.) | PKG net J (`n`, sust.) |
|---|---|---|---:|---:|---:|---:|
| invoice | reuse | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | regen | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | hybrid | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| invoice | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | reuse | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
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
