# Experimental results

Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.

Measured idle package baseline: pre=5.173 W, post=2.475 W, mean=3.824 W.

Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.

| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | direct | 6/24 | 52.178 | 3815 | 674.808 | 475.282 | 112.468 | 8.696 |
| all | agent | 22/24 | 174.159 | 14850 | 2207.385 | 1541.402 | 100.336 | 7.916 |
| all | reuse | 18/24 | 20.558 | 1222 | 266.931 | 188.319 | 14.830 | 1.142 |
| all | regen | 24/24 | 43.860 | 2942 | 564.408 | 396.688 | 23.517 | 1.827 |
| all | hybrid | 24/24 | 64.724 | 5150 | 804.430 | 556.927 | 33.518 | 2.697 |
| base | direct | 4/18 | 38.087 | 2798 | 498.743 | 353.098 | 124.686 | 9.522 |
| base | agent | 16/18 | 127.822 | 10910 | 1648.779 | 1159.990 | 103.049 | 7.989 |
| base | reuse | 18/18 | 20.557 | 1222 | 266.924 | 188.316 | 14.829 | 1.142 |
| base | regen | 18/18 | 20.557 | 1222 | 266.925 | 188.316 | 14.829 | 1.142 |
| base | hybrid | 18/18 | 20.556 | 1222 | 266.923 | 188.316 | 14.829 | 1.142 |
| changed | direct | 2/6 | 14.090 | 1017 | 176.065 | 122.184 | 88.033 | 7.045 |
| changed | agent | 6/6 | 46.338 | 3940 | 558.607 | 381.411 | 93.101 | 7.723 |
| changed | reuse | 0/6 | 0.001 | 0 | 0.007 | 0.003 | N/A | N/A |
| changed | regen | 6/6 | 23.303 | 1720 | 297.483 | 208.372 | 49.581 | 3.884 |
| changed | hybrid | 6/6 | 44.168 | 3928 | 537.507 | 368.611 | 89.584 | 7.361 |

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
| eligibility | reuse | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | direct | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| eligibility | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | reuse | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| validation | regen | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| validation | hybrid | direct | 4 (yes) | 3 (yes) | 4 (yes) | 4 (yes) |
| validation | reuse | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | regen | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |
| validation | hybrid | agent | 3 (yes) | 3 (yes) | 3 (yes) | 3 (yes) |

## Changed-rule comparison: `regen` vs `hybrid`

Incremental post-drift comparison (`changed` tasks only, charging `changed` regeneration+validation once per family to `regen`).

| Family | Changed tasks | Hybrid acc | Regen acc | Wall s break-even | PKG gross J break-even |
|---|---:|---:|---:|---:|---:|
| invoice | 2 | 1.000 | 1.000 | 2 | 2 |
| eligibility | 2 | 1.000 | 1.000 | 2 | 2 |
| validation | 2 | 1.000 | 1.000 | 1 | 2 |

## Limitations

Single local model (`qwen3:1.7b`), bounded synthetic tabular tasks, known rule versions, restricted expression language, warm model, and Windows RAPL package counters (excluding DRAM, display, storage, and wall-plug power). Results are descriptive for this scope and hardware.
