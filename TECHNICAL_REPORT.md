# Technical report

## Setup

Three synthetic task families (invoice aggregation, eligibility counting and record validation) were evaluated using Qwen3-1.7B (Q4_K_M, CPU inference via Ollama) on an Intel Core i7-1255U Windows laptop. Each of three seeds produced 18 stable-rule and six changed-rule cases. Five policies were compared on the same inputs: direct inference, a bounded tool-using agent, static reuse, version-aware regeneration and reuse with agent fallback. See [PROTOCOL.md](PROTOCOL.md) for the measurement boundary and validation rules.

Energy was recorded using Windows PDH Intel RAPL package counters. Short deterministic operations were measured in calibrated batches and amortized per call. Both gross energy and idle-adjusted estimates are retained. Warm-up was excluded from policy totals; generation, validation and failed attempts were included.

## Findings

| Policy | Correct / 72 | Mean package J per success (SD) |
|---|---:|---:|
| Direct | 14 | 141.07 (28.88) |
| Agent | 63 | 101.12 (8.93) |
| Reuse | 54 | 14.03 (1.66) |
| Regeneration | 72 | 22.21 (2.54) |
| Hybrid | 68 | 35.07 (5.24) |

Values are means and sample standard deviations of trial-level energy-per-success ratios, not pooled ratios. Full statistics are in [TRIALS_REPORT.md](results/trials_summary/TRIALS_REPORT.md).

- Stable rules: reuse, regeneration and hybrid answered all 54 inputs correctly. Their stable-task energy per success was approximately 14.02 J, compared with 95.25 J for the agent. All three met the break-even criteria at the first evaluated prefix of three tasks per family and maintained the advantage through the observed horizon. The minimum break-even point could be earlier.
- Changed rules: stale reuse scored 0/18, hybrid 14/18 and regeneration 18/18. Regeneration used 46.77 J per success on average, versus 120.44 J for hybrid. Some agent fallbacks failed because generated expressions had unbalanced parentheses. Regeneration met the reported post-drift break-even criteria within one to two tasks per family.
- Direct inference was weak on these arithmetic tasks. Tool use improved correctness but required more total energy and tokens. The regeneration baseline outperformed hybrid in this setting; this is not a general claim about all agent workloads.

![Cumulative energy](results/trials_summary/trials_cumulative_energy.png)

## Limitations

Only one small model and CPU inference were tested. Drift was explicitly signalled, and changed inputs were deliberately selected to expose stale rules. Results do not generalize to unsignalled drift or open-ended agent workflows. Package energy excludes DRAM, display, storage and power-conversion losses; whole-system savings were not measured. Idle power varied across trials, and batched software measurements are amortized estimates. The experiment does not establish a new general method of code reuse or a universal break-even threshold.

Two preliminary runs were excluded because of missing energy readings on failed validation and system sleep interruptions. Their logs are retained under `results/interrupted/`; see the [results inventory](results/README.md). The three completed trials were used for the aggregate.

## Related work

The ideas of amortizing LLM-generated software, comparing repeated execution costs, and measuring energy per successful goal predate this pilot. The experiment is a local replication and comparison under controlled rule changes, not a claim of fundamental novelty.

- [Compiled AI: Deterministic Code Generation for LLM-Based Workflow Automation](https://arxiv.org/abs/2604.05150) (2026).
- [Agent Behavior as Code: Efficient and Robust LLM Agents with Programmatic Specifications](https://arxiv.org/abs/2610.04824) (2026).
- [Code once, Run Green: Automated Green Code Translation in Serverless Computing](https://arxiv.org/abs/2509.22068) (2025).
- [From Words to Watts: Benchmarking the Energy Costs of Large Language Model Inference](https://arxiv.org/abs/2310.03003) (2023).
- [Energy per Successful Goal: Goal-Level Energy Accounting for Agentic AI Systems](https://arxiv.org/abs/2605.22883) (2026).
- Dauner et al., Evaluating the Influence of Measurement Frequency on Energy Readings Using Intel RAPL and NVIDIA NVML (HotCarbon 2026).
