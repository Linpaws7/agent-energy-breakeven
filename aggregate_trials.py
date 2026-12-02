import argparse
import subprocess
import sys
import json
import statistics
from pathlib import Path

from report import METHODS, _cumulative_series


def _stats(vals):
    clean = [v for v in vals if isinstance(v, (int, float))]
    if not clean:
        return None
    return {
        'n_trials': len(clean),
        'mean': statistics.mean(clean),
        'std': statistics.stdev(clean) if len(clean) > 1 else 0.0,
        'min': min(clean),
        'max': max(clean),
    }


def _fmt_stat(s, digits=3):
    if s is None:
        return 'N/A'
    if s['n_trials'] == 1:
        return f'{s["mean"]:.{digits}f}'
    return f'{s["mean"]:.{digits}f} +/- {s["std"]:.{digits}f}'


def aggregate_runs(run_dirs, out_dir):
    runs = []
    for d in run_dirs:
        p = Path(d)
        meta = json.loads((p / 'metadata.json').read_text(encoding='utf-8'))
        if meta.get('status') != 'complete':
            raise ValueError(f'Run {p} is not complete (status={meta.get("status")})')
        summary = json.loads((p / 'summary.json').read_text(encoding='utf-8'))
        setup = json.loads((p / 'setup.json').read_text(encoding='utf-8'))
        import csv
        with (p / 'results.csv').open('r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            for k in ('index', 'correct', 'steps', 'tool_calls', 'tool_errors'):
                if k in r and r[k] != '':
                    r[k] = int(r[k])
            for k in ('seconds', 'input_tokens', 'output_tokens', 'pkg_j', 'pkg_net_j', 'pp0_j', 'pp1_j', 'dram_j', 'nvml_gpu_j'):
                if k in r:
                    r[k] = float(r[k]) if r[k] != '' else None
        runs.append({'dir': str(p), 'meta': meta, 'summary': summary, 'setup': setup, 'rows': rows})

    out_dir.mkdir(parents=True, exist_ok=True)
    agg_groups = {}
    metrics = ('accuracy', 'seconds', 'tokens', 'pkg_j', 'pkg_net_j', 'pp0_j', 'pkg_j_per_success', 'pkg_net_j_per_success', 'seconds_per_success')
    for group in ('all', 'base', 'changed'):
        agg_groups[group] = {}
        for method in METHODS:
            items = [r['summary']['groups'].get(group, {}).get(method) for r in runs]
            items = [x for x in items if x is not None]
            if not items:
                continue
            agg_groups[group][method] = {m: _stats([x.get(m) for x in items]) for m in metrics}


    crossing_map = {}
    for r in runs:
        for c in r['summary'].get('crossings', []):
            key = (c['family'], c['method'], c['baseline'])
            crossing_map.setdefault(key, []).append(c)
    agg_crossings = []
    for (fam, meth, base), clist in crossing_map.items():
        entry = {'family': fam, 'method': meth, 'baseline': base, 'n_trials': len(clist)}
        for m in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j'):
            vals = [c[f'{m}_first_prefix'] for c in clist if c.get(f'{m}_first_prefix') is not None]
            sust = [c[f'{m}_sustained'] for c in clist if c.get(f'{m}_sustained') is not None]
            entry[f'{m}_observed_in'] = f'{len(vals)}/{len(clist)}'
            entry[f'{m}_first_prefix'] = _stats(vals)
            entry[f'{m}_sustained_in'] = f'{sum(bool(s) for s in sust)}/{len(clist)}'
        agg_crossings.append(entry)

    payload = {
        'n_trials': len(runs),
        'seeds': [r['meta'].get('seed') for r in runs],
        'model': runs[0]['meta'].get('model') if runs else None,
        'groups': agg_groups,
        'crossings': agg_crossings,
    }
    (out_dir / 'trials_summary.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')

    lines = [
        f'# Multi-trial summary ({len(runs)} independent seeds)',
        '',
        f'Model: `{payload["model"]}` | Seeds: {payload["seeds"]}',
        '',
        'Values shown as `mean +/- std` across trials. Energy is Intel RAPL package (`PKG = CPU cores + iGPU + uncore`); `PKG net` subtracts measured pre/post idle baseline power.',
        '',
        '| Condition | Policy | Accuracy | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for group, methods in agg_groups.items():
        for method, mstats in methods.items():
            lines.append(
                f'| {group} | {method} | {_fmt_stat(mstats["accuracy"])} | {_fmt_stat(mstats["seconds"], 2)} | '
                f'{_fmt_stat(mstats["tokens"], 1)} | {_fmt_stat(mstats["pkg_j"], 2)} | {_fmt_stat(mstats["pkg_net_j"], 2)} | '
                f'{_fmt_stat(mstats["pkg_j_per_success"], 2)} | {_fmt_stat(mstats["seconds_per_success"], 2)} |'
            )

    lines += [
        '',
        '## Break-even summary across trials (stable tasks)',
        '',
        '| Family | Policy | Baseline | Wall s (obs, mean n) | Tokens (obs, mean n) | PKG gross J (obs, mean n) | PKG net J (obs, mean n) |',
        '|---|---|---|---|---|---|---|',
    ]
    for c in agg_crossings:
        cells = []
        for m in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j'):
            obs = c[f'{m}_observed_in']
            st = _fmt_stat(c[f'{m}_first_prefix'], 2)
            cells.append(f'{obs} ({st})')
        lines.append(f'| {c["family"]} | {c["method"]} | {c["baseline"]} | ' + ' | '.join(cells) + ' |')

    (out_dir / 'TRIALS_REPORT.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    _save_trial_plots(runs, agg_groups, out_dir)
    return payload


def _save_trial_plots(runs, agg_groups, out_dir):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        return


    if all(any(row.get('pkg_j') is not None for row in r['rows']) for r in runs):
        fig, ax = plt.subplots(figsize=(9, 5))
        for method in METHODS:
            series = []
            idx_ref = None
            for r in runs:
                idx, vals = _cumulative_series(r['rows'], r['setup'], method, 'pkg_j')
                if idx and all(v is not None for v in vals):
                    idx_ref = idx
                    series.append(vals)
            if not series:
                continue
            means = [statistics.mean(s[i] for s in series) for i in range(len(idx_ref))]
            mins = [min(s[i] for s in series) for i in range(len(idx_ref))]
            maxs = [max(s[i] for s in series) for i in range(len(idx_ref))]
            line, = ax.plot(idx_ref, means, label=method, linewidth=1.8)
            ax.fill_between(idx_ref, mins, maxs, color=line.get_color(), alpha=0.15)
        ax.set(
            xlabel='Tasks processed (family-blocked order)',
            ylabel='Cumulative Intel RAPL PKG energy (J)',
            title=f'Cumulative Package Energy across {len(runs)} Trials (mean & min-max range)',
        )
        ax.grid(alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / 'trials_cumulative_energy.png', dpi=160)
        plt.close(fig)


    all_g = agg_groups.get('all', {})
    if all_g:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
        names = [m for m in METHODS if m in all_g]
        accs = [all_g[m]['accuracy']['mean'] if all_g[m]['accuracy'] else 0.0 for m in names]
        acc_errs = [all_g[m]['accuracy']['std'] if all_g[m]['accuracy'] else 0.0 for m in names]
        ax1.bar(names, accs, yerr=acc_errs, capsize=4)
        ax1.set_ylim(0, 1.1)
        ax1.set_ylabel('Accuracy (all tasks)')
        ax1.set_title('Overall Accuracy (mean +/- std)')
        ax1.grid(axis='y', alpha=0.25)

        if any(all_g[m]['pkg_j_per_success'] is not None for m in names):
            eps = [all_g[m]['pkg_j_per_success']['mean'] if all_g[m]['pkg_j_per_success'] else 0.0 for m in names]
            eps_err = [all_g[m]['pkg_j_per_success']['std'] if all_g[m]['pkg_j_per_success'] else 0.0 for m in names]
            ax2.bar(names, eps, yerr=eps_err, capsize=4)
            ax2.set_ylabel('Gross PKG Joules per correct task')
            ax2.set_title('Energy per Successful Task (mean +/- std)')
            ax2.grid(axis='y', alpha=0.25)
        fig.tight_layout()
        fig.savefig(out_dir / 'trials_policy_comparison.png', dpi=160)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description='Aggregate multiple completed benchmark trials')
    parser.add_argument('run_dirs', nargs='+', help='Completed run directories')
    parser.add_argument('--out', type=Path, required=True, help='Output directory for multi-trial summary')
    parser.add_argument("--show", action="store_true", help="Display saved graphs after completion")
    args = parser.parse_args()
    aggregate_runs(args.run_dirs, args.out)
    print(f'Aggregated {len(args.run_dirs)} runs into {args.out / "TRIALS_REPORT.md"}')
    if args.show:
        subprocess.run([sys.executable, str(Path(__file__).with_name("view_results.py")), str(args.out)], check=True)


if __name__ == '__main__':
    main()
