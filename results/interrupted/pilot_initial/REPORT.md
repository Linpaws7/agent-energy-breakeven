# Experimental results

Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.

Measured idle package baseline: pre=6.178 W, post=10.952 W, mean=8.565 W.

Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.

| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | direct | 2/18 | 48.591 | 2830 | 638.983 | 222.814 | 319.492 | 24.295 |
| all | agent | 14/18 | 692.346 | 11580 | 2532.888 | -3396.919 | 180.921 | 49.453 |
| all | reuse | 12/18 | 26.009 | 1222 | 337.018 | 114.252 | 28.085 | 2.167 |
| all | regen | 18/18 | 57.942 | 2942 | N/A | N/A | N/A | 3.219 |
| all | hybrid | 16/18 | 91.784 | 5612 | 1160.820 | 374.710 | 72.551 | 5.736 |
| base | direct | 2/12 | 31.864 | 1825 | 421.658 | 148.752 | 210.829 | 15.932 |
| base | agent | 10/12 | 147.916 | 7178 | 1527.044 | 260.170 | 152.704 | 14.792 |
| base | reuse | 12/12 | 26.008 | 1222 | 337.008 | 114.252 | 28.084 | 2.167 |
| base | regen | 12/12 | 26.008 | 1222 | 337.008 | 114.251 | 28.084 | 2.167 |
| base | hybrid | 12/12 | 26.008 | 1222 | 337.008 | 114.251 | 28.084 | 2.167 |
| changed | direct | 0/6 | 16.727 | 1005 | 217.325 | 74.062 | N/A | N/A |
| changed | agent | 4/6 | 544.430 | 4402 | 1005.844 | -3657.089 | 251.461 | 136.107 |
| changed | reuse | 0/6 | 0.001 | 0 | 0.010 | -0.000 | N/A | N/A |
| changed | regen | 6/6 | 31.934 | 1720 | N/A | N/A | N/A | 5.322 |
| changed | hybrid | 4/6 | 65.775 | 4390 | 823.812 | 260.459 | 205.953 | 16.444 |

## Stable-task break-even prefixes

First observed prefix (`n >= 3` stable tasks) where the software policy achieves `>= 90%` accuracy, has at least as many correct answers as the baseline, and has strictly lower cumulative cost. `Sustained` indicates whether that advantage holds through the end of the observed horizon.

| Family | Policy | Baseline | Wall s (`n`, sust.) | Tokens (`n`, sust.) | PKG gross J (`n`, sust.) | PKG net J (`n`, sust.) |
|---|---|---|---:|---:|---:|---:|
| invoice | reuse | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | regen | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | hybrid | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| invoice | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | N/A |
| invoice | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | N/A |
| invoice | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | N/A |
| eligibility | reuse | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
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
| invoice | 2 | 1.000 | 1.000 | 2 | N/A |
| eligibility | 2 | 1.000 | 1.000 | 1 | 1 |
| validation | 2 | 0.000 | 1.000 | 1 | 1 |

## Limitations

Single local model (`qwen3:1.7b`), bounded synthetic tabular tasks, known rule versions, restricted expression language, warm model, and Windows RAPL package counters (excluding DRAM, display, storage, and wall-plug power). Results are descriptive for this scope and hardware.
