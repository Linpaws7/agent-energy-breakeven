# Experimental Protocol

## 1. Research Objective

This pilot investigates when repeatedly invoking a local Large Language Model (LLM) — either as a single-call solver or as a multi-step tool-using agent — becomes computationally and energetically more expensive than synthesizing, validating, and reusing deterministic Python expressions, including under explicitly announced requirement drift and observable execution/verification failures.

This is independent exploratory research.

## 2. Benchmark Tasks and Leakage Prevention

Three tabular integer-record task families are evaluated, each with a `base` rule and an explicitly announced `changed` rule:

1. `invoice`: conditional sum of `amount` (`paid == 1 and refund == 0`, changing to add `amount >= 50`).
2. `eligibility`: conditional count (`age >= 18, score >= 60, verified == 1`, changing to `age >= 21, score >= 75, verified == 1`).
3. `validation`: disjunctive/conjunctive invalidity count (`quantity < 0 or quantity > capacity or (active == 0 and quantity > 0)`, changing to also flag `active == 1 and quantity == 0`).

**Leakage controls:**
- Each family has fixed `public_cases(family, version)` (9–10 examples covering edge cases and seeded synthetic lists). Generation prompts show at most the first 6 public examples; validation checks all public examples.
- Held-out evaluation inputs (`heldout(seed, stable, changed)`) are generated from independent seeds, deduplicated against `public_cases`, and never exposed in generation prompts or routing decisions.
- Every `changed` held-out input is constrained so `oracle(family, 'base', rows) != oracle(family, 'changed', rows)`, forming a targeted drift stress test rather than an estimate of natural drift frequency.
- Correctness is exact integer agreement with an independent imperative reference function `oracle(family, version, rows)`.

## 3. Compared Execution Policies

All five policies are evaluated on the exact same held-out cases in family-blocked order (`base` cases first, then `changed` cases), with policy order seeded and shuffled per case:

| Policy | Execution Strategy | Setup Charged |
|---|---|---|
| `direct` | Single-call local LLM with structured JSON output (`{"answer": int}`), no tools. | None |
| `agent` | Bounded multi-step tool-using loop (up to 4 turns) with `eval_expression` (restricted AST sandbox) and `submit_answer`. | None |
| `reuse` | Generate and publicly validate one restricted expression per family on `base`, then freeze and reuse blindly on both `base` and `changed`. | `base` gen + val |
| `regen` | Version-aware software regeneration: reuse `base` expression on `base`; regenerate and validate a new expression once per family when `changed` arrives. | `base` + `changed` gen + val |
| `hybrid` | Execute validated `base` expression with non-negative output invariant check; fall back to `agent` (or `direct` if configured) on version mismatch (`changed`), missing program, or observable execution/verification error. | `base` gen + val |

Restricted expressions are parsed via Python `ast` and interpreted without `eval`/`exec` (`expression.py`), disallowing imports, attribute access, arbitrary calls, and nested loops, with bounded constants (`|x| <= 100,000`), row counts (`<= 1,000`), and intermediate magnitudes (`<= 10^12`).

## 4. Hardware Energy Telemetry & Accounting Scope

- **Active telemetry backend:** On Windows x86/Intel platforms, `telemetry.py` reads native hardware Intel RAPL energy counters via Windows PDH (`\Energy Meter(RAPL_Package0_PKG)\Energy`, `PP0`, `PP1`, `DRAM`, converted from picowatt-hours via `3.6e-9 J/pWh`). On systems with NVIDIA GPUs, optional `pynvml` board counters can be enabled via `--gpu-index`.
- **Counter validity:** Unsupported or zero-frozen counters (e.g., `DRAM` on the tested i7-1255U laptop) are reported as `null` (`N/A`), never fabricated as `0.0`.
- **What is measured vs. excluded:** `pkg_j` measures Intel SoC package energy (CPU cores `pp0_j` + integrated GPU `pp1_j` + uncore/L3/memory controller). It **excludes** DRAM (unsupported here), discrete GPU (absent), display, SSD/storage, motherboard VRMs, and AC/DC charger losses. **No whole-system wall-outlet energy claim is made.**
- **Idle baseline separation:** A 4-second quiet idle baseline is measured immediately after model warm-up (`idle_before`) and immediately after the run (`idle_after`). Both **gross package energy** (`pkg_j`) and **idle-adjusted incremental package energy** (`pkg_net_j = pkg_j - mean_idle_pkg_w * seconds`) are reported.
- **Batched deterministic measurement:** Single executions of `Program.run()` take ~50–200 microseconds, below RAPL counter update resolution (~0.3–1 ms). Deterministic validation and execution calls are therefore measured by running an initial correctness/error check followed by a calibrated batch of $K$ repetitions (`>= 0.25 s` window), dividing batch time and energy by $K$. Raw batch counts and totals are preserved in `events.jsonl`.
- **Sleep prevention & runtime hygiene:** On Windows, `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` prevents idle sleep during active measurement. Warm-up is logged in `events.jsonl` but excluded from all policy totals. All failed generation attempts, validation runs, tool calls, retries, and fallbacks are charged to their respective policies.

## 5. Break-Even & Cost-per-Success Definitions

- **Cost per successful task:** $\text{Cost}_{\text{total}} / N_{\text{correct}}$ across all tasks in the slice (including costs from failed tasks and setup). Undefined (`N/A`) if $N_{\text{correct}} = 0$.
- **Stable-task break-even prefix ($n^*$):** For a given family and baseline (`direct` or `agent`), the smallest prefix $n \ge 3$ of `base` tasks where the software policy achieves accuracy $\ge \text{threshold}$ (default `0.90`), achieves at least as many correct answers as the baseline, and has strictly lower cumulative cost (evaluated separately for wall seconds, tokens, `pkg_j`, and `pkg_net_j`). We explicitly report whether the advantage is **sustained** for all $m \in [n^*, N_{\text{base}}]$, and separately track whether the baseline itself met the quality threshold.
- **Post-drift comparison:** On `changed` tasks, `regen` (charging `changed` regeneration + validation once per family) is compared incrementally against `hybrid` (charging per-task fallback).
