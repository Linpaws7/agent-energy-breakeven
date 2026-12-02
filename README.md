# Agent energy break-even

A small independent experiment comparing repeated local LLM inference with generated Python expression reuse when task rules stay fixed or change. Motivated by Aalborg University's advertised PhD project 2026/1289; not affiliated with the university.

## Results

Qwen3-1.7B (CPU inference), Intel Core i7-1255U, three seeds, 72 held-out inputs and 360 policy evaluations.

| Policy | Correct / 72 | Mean package J per success |
|---|---:|---:|
| Direct inference | 14 | 141.07 |
| Tool-using agent | 63 | 101.12 |
| Static reuse | 54 | 14.03 |
| Version-aware regeneration | 72 | 22.21 |
| Hybrid fallback | 68 | 35.07 |

Under stable rules, reuse was cheaper than the agent at the first evaluated prefix (three tasks per family). With announced rule changes, static reuse failed all 18 drift cases, while version-aware regeneration passed all 18. Energy is Intel RAPL package energy, not whole-system electricity use. These results are specific to this model, machine and synthetic tasks.

![Policy comparison](results/trials_summary/trials_policy_comparison.png)

![Cumulative package energy](results/trials_summary/trials_cumulative_energy.png)

## Run locally

View the existing results and graphs without running Ollama:

```sh
python -m pip install -r requirements.txt
python view_results.py
```

Add `--show` to either live benchmark or aggregation command to display its graphs after completion.

Python 3.10+ and a running [Ollama](https://ollama.com/) server are required for live runs.

```sh
python -m pip install -r requirements.txt
ollama pull qwen3:1.7b
python -m unittest discover -s tests -v
python run.py --model qwen3:1.7b --seed 20261201 --stable 6 --changed 2 --attempts 2 --out results/my_trial1
python aggregate_trials.py results/trial_s20261201 results/trial_s20261202 results/trial_s20261203 --out results/my_summary
```

Repeat the live command with seeds 20261202 and 20261203 and separate output directories to reproduce the trial design. Energy readings depend on supported hardware. Optional NVIDIA board metering requires `requirements-gpu.txt` and `--gpu-index 0`.

## Files

- [Protocol](PROTOCOL.md): task generation, measurement and accounting.
- [Technical report](TECHNICAL_REPORT.md): findings and limitations.
- [Results](results/README.md): raw data, summaries and excluded runs.

AI tools assisted software development and documentation. The reported experimental results are from local runs.
