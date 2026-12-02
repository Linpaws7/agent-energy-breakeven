import json

METHODS = ('direct', 'agent', 'reuse', 'regen', 'hybrid')
SOFTWARE_METHODS = ('reuse', 'regen', 'hybrid')
BASELINE_METHODS = ('direct', 'agent')
METRICS = (
    'seconds',
    'input_tokens',
    'output_tokens',
    'pkg_j',
    'pkg_net_j',
    'pp0_j',
    'pp1_j',
    'dram_j',
    'nvml_gpu_j',
)


def add(values):
    return sum(values) if all(v is not None for v in values) else None


def aggregate(rows, setup_costs):
    """Aggregate execution rows plus allocated one-time setup costs."""
    d = {key: add([r.get(key) for r in rows] + [s.get(key) for s in setup_costs]) for key in METRICS}
    correct = sum(r['correct'] for r in rows)
    n = len(rows)
    d.update(n=n, correct=correct, accuracy=correct / n if n else None)
    d['tokens'] = add([d['input_tokens'], d['output_tokens']])
    for metric in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j', 'pp0_j', 'nvml_gpu_j'):
        d[f'{metric}_per_success'] = d[metric] / correct if (correct and d.get(metric) is not None) else None
    return d


def _group_setup_costs(setup, method, group):
    """Return counterfactual setup cost items charged to a policy in a given evaluation group."""
    if method in ('direct', 'agent'):
        return []
    costs = []
    if group in ('all', 'base') and setup.get('base'):
        costs.extend(setup['base'].values())
    if method == 'regen' and group in ('all', 'changed') and setup.get('changed'):
        costs.extend(setup['changed'].values())
    return costs


def _find_crossing(base_rows, sw_rows, sw_setup, base_setup, threshold, metric):
    """Find first n >= 3 where sw meets accuracy bar, matches/beats baseline accuracy, and costs strictly less."""
    first_n = None
    first_both_thresh = None
    sustained_from = None
    n_max = len(base_rows)

    def ok_at(n, require_baseline_thresh=False):
        a = aggregate(base_rows[:n], base_setup)
        b = aggregate(sw_rows[:n], sw_setup)
        if b['accuracy'] is None or b['accuracy'] < threshold or b['correct'] < a['correct']:
            return False
        if require_baseline_thresh and (a['accuracy'] is None or a['accuracy'] < threshold):
            return False
        return a.get(metric) is not None and b.get(metric) is not None and b[metric] < a[metric]

    for n in range(3, n_max + 1):
        if first_n is None and ok_at(n, require_baseline_thresh=False):
            first_n = n
            sustained_from = all(ok_at(m, require_baseline_thresh=False) for m in range(n, n_max + 1))
        if first_both_thresh is None and ok_at(n, require_baseline_thresh=True):
            first_both_thresh = n
    return {
        'first_prefix': first_n,
        'sustained': sustained_from,
        'first_prefix_both_threshold': first_both_thresh,
    }


def prefix_crossings(rows, setup, threshold):
    """Compute per-family stable-task break-even prefixes against direct and agent baselines."""
    families = list(setup.get('base', {}))
    result = []
    for family in families:
        cost_base = setup['base'][family]
        by_method = {
            m: sorted(
                [r for r in rows if r['family'] == family and r['method'] == m and r['version'] == 'base'],
                key=lambda r: r['index'],
            )
            for m in METHODS
        }
        for baseline in BASELINE_METHODS:
            if not by_method[baseline]:
                continue
            for method in SOFTWARE_METHODS:
                if not by_method[method]:
                    continue
                entry = {'family': family, 'method': method, 'baseline': baseline}
                for metric in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j'):
                    c = _find_crossing(by_method[baseline], by_method[method], [cost_base], [], threshold, metric)
                    entry[f'{metric}_first_prefix'] = c['first_prefix']
                    entry[f'{metric}_sustained'] = c['sustained']
                    entry[f'{metric}_both_threshold'] = c['first_prefix_both_threshold']
                result.append(entry)
    return result


def drift_regen_vs_hybrid(rows, setup, threshold):
    """Compare incremental changed-rule cost of regen (setup_changed + local) vs hybrid (fallback per task)."""
    if not setup.get('changed'):
        return []
    out = []
    for family, cost_changed in setup['changed'].items():
        hyb = sorted(
            [r for r in rows if r['family'] == family and r['method'] == 'hybrid' and r['version'] == 'changed'],
            key=lambda r: r['index'],
        )
        reg = sorted(
            [r for r in rows if r['family'] == family and r['method'] == 'regen' and r['version'] == 'changed'],
            key=lambda r: r['index'],
        )
        if not hyb or not reg:
            continue
        item = {'family': family, 'n_changed': len(reg)}
        a_all = aggregate(hyb, [])
        b_all = aggregate(reg, [cost_changed])
        item['hybrid_accuracy'] = a_all['accuracy']
        item['regen_accuracy'] = b_all['accuracy']
        for metric in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j'):
            first_m = None
            for n in range(1, len(reg) + 1):
                a = aggregate(hyb[:n], [])
                b = aggregate(reg[:n], [cost_changed])
                if b['accuracy'] >= threshold and b['correct'] >= a['correct'] and a.get(metric) is not None and b.get(metric) is not None and b[metric] < a[metric]:
                    first_m = n
                    break
            item[f'{metric}_first_changed_prefix'] = first_m
        out.append(item)
    return out


def _fmt(x):
    if x is None:
        return 'N/A'
    if isinstance(x, bool):
        return 'yes' if x else 'no'
    if isinstance(x, float):
        return f'{x:.3f}'
    return str(x)


def create_report(out, rows, setup, threshold, stable, changed, idle_info=None):
    summary = {}
    for group in ('all', 'base', 'changed'):
        summary[group] = {}
        for method in METHODS:
            selected = [r for r in rows if r['method'] == method and (group == 'all' or group == r['version'])]
            if not selected:
                continue
            summary[group][method] = aggregate(selected, _group_setup_costs(setup, method, group))

    crossings = prefix_crossings(rows, setup, threshold)
    drift_cmp = drift_regen_vs_hybrid(rows, setup, threshold)
    (out / 'summary.json').write_text(
        json.dumps({'groups': summary, 'crossings': crossings, 'drift_regen_vs_hybrid': drift_cmp}, indent=2) + '\n',
        encoding='utf-8',
    )

    report = [
        '# Experimental results',
        '',
        'Results from this run only. Package energy (`pkg_j`) comes from Windows EMI/PDH Intel RAPL counters (`PKG = CPU cores + iGPU + uncore`); `pkg_net_j` subtracts mean measured pre/post idle package power (`pkg_w * seconds`). Neither metric includes DRAM (if unsupported), display, storage, motherboard VRMs, or AC/DC losses, so no whole-system AC energy savings are claimed.',
        '',
    ]
    if idle_info and idle_info.get('mean_pkg_w') is not None:
        report.append(
            f'Measured idle package baseline: pre={_fmt(idle_info.get("before", {}).get("power_w", {}).get("pkg_w"))} W, '
            f'post={_fmt(idle_info.get("after", {}).get("power_w", {}).get("pkg_w"))} W, '
            f'mean={_fmt(idle_info.get("mean_pkg_w"))} W.'
        )
        report.append('')

    report += [
        'Setup costs (all generation attempts and public validation) are charged once per family to `reuse`/`hybrid` (`base` setup) and to `regen` (`base` setup in `base`/`all`, `changed` setup in `changed`/`all`). Warm-up is logged but excluded across all policies.',
        '',
        '| Condition | Policy | Correct / total | Wall s | Tokens | PKG J (gross) | PKG J (net) | PKG J / success | Wall s / success |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for group, methods in summary.items():
        for method, x in methods.items():
            report.append(
                f'| {group} | {method} | {x["correct"]}/{x["n"]} | {_fmt(x["seconds"])} | {_fmt(x["tokens"])} | '
                f'{_fmt(x["pkg_j"])} | {_fmt(x["pkg_net_j"])} | {_fmt(x["pkg_j_per_success"])} | {_fmt(x["seconds_per_success"])} |'
            )

    report += [
        '',
        '## Stable-task break-even prefixes',
        '',
        f'First observed prefix (`n >= 3` stable tasks) where the software policy achieves `>= {threshold:.0%}` accuracy, has at least as many correct answers as the baseline, and has strictly lower cumulative cost. `Sustained` indicates whether that advantage holds through the end of the observed horizon.',
        '',
        '| Family | Policy | Baseline | Wall s (`n`, sust.) | Tokens (`n`, sust.) | PKG gross J (`n`, sust.) | PKG net J (`n`, sust.) |',
        '|---|---|---|---:|---:|---:|---:|',
    ]
    for x in crossings:
        cells = []
        for m in ('seconds', 'tokens', 'pkg_j', 'pkg_net_j'):
            n_val = x[f'{m}_first_prefix']
            sust = x[f'{m}_sustained']
            cells.append('N/A' if n_val is None else f'{n_val} ({_fmt(sust)})')
        report.append(f'| {x["family"]} | {x["method"]} | {x["baseline"]} | ' + ' | '.join(cells) + ' |')

    if drift_cmp:
        report += [
            '',
            '## Changed-rule comparison: `regen` vs `hybrid`',
            '',
            'Incremental post-drift comparison (`changed` tasks only, charging `changed` regeneration+validation once per family to `regen`).',
            '',
            '| Family | Changed tasks | Hybrid acc | Regen acc | Wall s break-even | PKG gross J break-even |',
            '|---|---:|---:|---:|---:|---:|',
        ]
        for d in drift_cmp:
            report.append(
                f'| {d["family"]} | {d["n_changed"]} | {_fmt(d["hybrid_accuracy"])} | {_fmt(d["regen_accuracy"])} | '
                f'{_fmt(d["seconds_first_changed_prefix"])} | {_fmt(d["pkg_j_first_changed_prefix"])} |'
            )

    report += [
        '',
        '## Limitations',
        '',
        'Single local model (`qwen3:1.7b`), bounded synthetic tabular tasks, known rule versions, restricted expression language, warm model, and Windows RAPL package counters (excluding DRAM, display, storage, and wall-plug power). Results are descriptive for this scope and hardware.',
    ]
    (out / 'REPORT.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    _save_plots(out, rows, setup, summary)


def _cumulative_series(rows, setup, method, metric):
    selected = [r for r in rows if r['method'] == method]
    if not selected:
        return [], []
    costs, indices = [], []
    for n in range(1, len(selected) + 1):
        prefix = selected[:n]
        s_costs = []
        if method in ('reuse', 'regen', 'hybrid') and setup.get('base'):
            for fam in dict.fromkeys(r['family'] for r in prefix):
                if fam in setup['base']:
                    s_costs.append(setup['base'][fam])
        if method == 'regen' and setup.get('changed'):
            for fam in dict.fromkeys(r['family'] for r in prefix if r['version'] == 'changed'):
                if fam in setup['changed']:
                    s_costs.append(setup['changed'][fam])
        val = aggregate(prefix, s_costs).get(metric)
        costs.append(val)
        indices.append(n)
    return indices, costs


def _save_plots(out, rows, setup, summary):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        return


    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    for method in METHODS:
        idx, vals = _cumulative_series(rows, setup, method, 'seconds')
        if idx and all(v is not None for v in vals):
            ax.plot(idx, vals, label=method, marker='.', linewidth=1.6)
    ax.set(
        xlabel='Tasks processed (family-blocked order)',
        ylabel='Cumulative wall seconds',
        title='Cumulative Execution Time (including one-time setup)',
    )
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / 'cumulative_time.png', dpi=160)
    plt.close(fig)


    if any(r.get('pkg_j') is not None for r in rows):
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        for method in METHODS:
            idx, vals = _cumulative_series(rows, setup, method, 'pkg_j')
            if idx and all(v is not None for v in vals):
                ax.plot(idx, vals, label=method, marker='.', linewidth=1.6)
        ax.set(
            xlabel='Tasks processed (family-blocked order)',
            ylabel='Cumulative Intel RAPL PKG energy (J)',
            title='Cumulative CPU+iGPU+Uncore Package Energy (including setup)',
        )
        ax.grid(alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / 'cumulative_energy.png', dpi=160)
        plt.close(fig)


    groups = [g for g in ('base', 'changed') if summary.get(g)]
    active_methods = [m for m in METHODS if any(m in summary[g] for g in groups)]
    if groups and active_methods:
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        width = 0.8 / len(active_methods)
        for i, method in enumerate(active_methods):
            offset = (i - (len(active_methods) - 1) / 2) * width
            heights = [summary[g][method]['accuracy'] if method in summary[g] else 0.0 for g in groups]
            ax.bar([j + offset for j in range(len(groups))], heights, width, label=method)
        ax.set_xticks(range(len(groups)), groups)
        ax.set_ylim(0, 1.08)
        ax.set_ylabel('Observed fraction correct')
        ax.set_title('Held-out Correctness under Stable and Changed Rules')
        ax.grid(axis='y', alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / 'correctness.png', dpi=160)
        plt.close(fig)


    all_sum = summary.get('all', {})
    if all_sum and any(v.get('pkg_j_per_success') is not None for v in all_sum.values()):
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        names = [m for m in METHODS if m in all_sum]
        gross = [all_sum[m].get('pkg_j_per_success') or 0.0 for m in names]
        net = [all_sum[m].get('pkg_net_j_per_success') or 0.0 for m in names]
        x_pos = list(range(len(names)))
        w = 0.36
        ax.bar([p - w / 2 for p in x_pos], gross, w, label='Gross PKG J / success')
        ax.bar([p + w / 2 for p in x_pos], net, w, label='Idle-adjusted PKG J / success')
        ax.set_xticks(x_pos, names)
        ax.set_ylabel('Joules per correct task')
        ax.set_title('Package Energy per Successful Task (All Cases, Setup Included)')
        ax.grid(axis='y', alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / 'energy_per_success.png', dpi=160)
        plt.close(fig)
