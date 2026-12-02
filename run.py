import argparse
import subprocess
import contextlib
import csv
import ctypes
import datetime as dt
import json
import platform
import random
import sys
from pathlib import Path

from expression import Program
from ollama_client import Ollama, parse_json_object, parse_response
from report import METRICS, create_report
from tasks import FAMILIES, heldout, public_cases
from telemetry import Meter

AGENT_SCHEMA = {
    'type': 'object',
    'properties': {
        'action': {'type': 'string', 'enum': ['eval_expression', 'submit_answer']},
        'expression': {'type': 'string'},
        'answer': {'type': 'integer'},
    },
    'required': ['action'],
    'additionalProperties': False,
}


def save_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@contextlib.contextmanager
def _keep_system_awake():
    """Prevent Windows idle sleep during active hardware energy measurements."""
    if platform.system() == 'Windows':
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        except Exception:
            pass
    try:
        yield
    finally:
        if platform.system() == 'Windows':
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            except Exception:
                pass


def _system_snapshot():
    snap = {}
    try:
        import psutil
        snap['cpu_count_physical'] = psutil.cpu_count(logical=False)
        snap['cpu_count_logical'] = psutil.cpu_count(logical=True)
        vm = psutil.virtual_memory()
        snap['ram_total_gb'] = round(vm.total / (1024**3), 2)
        snap['ram_available_gb'] = round(vm.available / (1024**3), 2)
        snap['cpu_percent_1s'] = psutil.cpu_percent(interval=1.0)
        bat = psutil.sensors_battery()
        if bat is not None:
            snap['power_plugged'] = bat.power_plugged
            snap['battery_percent'] = bat.percent
    except Exception as exc:
        snap['psutil_unavailable'] = str(exc)
    return snap


def _build_gen_prompt(fields, rule, validation_examples, feedback):
    return (
        'Write ONE valid Python expression returning an integer for a list of dicts called rows.\n'
        'Allowed syntax: sum(value for r in rows if condition), integer constants, r["field"], '
        '==, !=, <, <=, >, >=, and, or, not, +, -, *, parentheses ().\n'
        'Rules of syntax:\n'
        '- To SUM a field (e.g. price), use: sum(r["price"] for r in rows if condition)\n'
        '- To COUNT matching rows, use: sum(1 for r in rows if condition)\n'
        '- Always balance parentheses and wrap compound "and" clauses inside "or" with parentheses, e.g. (a or b or (c and d)).\n'
        'No imports, no assignments, no extra braces. Return JSON with key expression.\n'
        f'Available fields: {fields}\n'
        f'Task rule: {rule}\n'
        'Validation examples: ' + json.dumps(validation_examples[:6], separators=(',', ':'))
        + ('\n' + feedback if feedback else '')
    )


def run_benchmark(args, client, meter, out):
    cases = heldout(args.seed, args.stable, args.changed)
    save_json(out / 'cases.json', cases)
    rows = []
    programs = {'base': {}, 'changed': {}}
    setup = {'base': {}, 'changed': {}}
    trace = (out / 'events.jsonl').open('w', encoding='utf-8')
    all_events = []

    def log(event):
        all_events.append(event)
        trace.write(json.dumps(event, ensure_ascii=False) + '\n')
        trace.flush()

    def _event_base(stage, family, version, case_id, prompt, raw, err, seconds, energy, extra=None):
        ev = {
            'stage': stage,
            'family': family,
            'version': version,
            'case_id': case_id,
            'prompt': prompt,
            'response': raw,
            'error': err,
            'seconds': seconds,
            'input_tokens': raw.get('prompt_eval_count') if isinstance(raw, dict) else None,
            'output_tokens': raw.get('eval_count') if isinstance(raw, dict) else None,
            'load_seconds': raw.get('load_duration', 0) / 1e9 if isinstance(raw, dict) and raw.get('load_duration') is not None else None,
            'prompt_eval_seconds': raw.get('prompt_eval_duration', 0) / 1e9 if isinstance(raw, dict) and raw.get('prompt_eval_duration') is not None else None,
            'eval_seconds': raw.get('eval_duration', 0) / 1e9 if isinstance(raw, dict) and raw.get('eval_duration') is not None else None,
        }
        for k in METRICS:
            if k not in ev:
                ev[k] = energy.get(k)
        if extra:
            ev.update(extra)
        log(ev)
        return ev

    def call_value(prompt, field, kind, stage, family, version=None, case_id=None):
        raw = None

        def invoke():
            nonlocal raw
            raw = client.generate(prompt, field, 'integer' if kind is int else 'string')
            return parse_response(raw, field, kind)

        value, err, seconds, energy = meter.measure(invoke)
        ev = _event_base(stage, family, version, case_id, prompt, raw, err, seconds, energy)
        return value, ev

    def call_schema(prompt, schema, stage, family, version=None, case_id=None, num_predict=256):
        raw = None

        def invoke():
            nonlocal raw
            raw = client.generate_schema(prompt, schema, num_predict=num_predict)
            return parse_json_object(raw)

        value, err, seconds, energy = meter.measure(invoke)
        ev = _event_base(stage, family, version, case_id, prompt, raw, err, seconds, energy)
        return value, ev

    def local_exec(fn, stage, family, version=None, case_id=None, batched=False):
        if batched:
            val, err, seconds, energy, batch_info = meter.measure_batched(fn)
            extra = {'batch': batch_info}
        else:
            val, err, seconds, energy = meter.measure(fn)
            extra = {'batch': None}
        ev = _event_base(
            stage, family, version, case_id, None, None, err, seconds, energy,
            extra={'input_tokens': 0, 'output_tokens': 0, **extra},
        )
        return val, ev

    def run_agent_task(case, stage_prefix='agent'):
        fam, ver, cid, case_rows = case['family'], case['version'], case['case_id'], case['rows']
        fields = list(case_rows[0]) if case_rows else []
        history = []
        used_events = []
        tool_calls = 0
        tool_errors = 0
        max_steps = getattr(args, 'agent_max_steps', 4)

        for step in range(1, max_steps + 1):
            prompt = (
                'You are a tool-using data agent. Solve the task using tools before submitting.\n'
                'Tools:\n'
                '1) {"action":"eval_expression","expression":"<python expr>"} -> executes a restricted Python expression on variable rows.\n'
                '   Syntax: sum(r["field"] for r in rows if cond) to sum, sum(1 for r in rows if cond) to count. Wrap compound and inside or with ().\n'
                '2) {"action":"submit_answer","answer":<int>} -> submits final integer answer after observing tool result.\n'
                f'Fields: {fields}\nRule: {FAMILIES[fam][ver]}\nRows: {json.dumps(case_rows, separators=(",", ":"))}\n'
                + ('History:\n' + '\n'.join(history) if history else 'Choose your next tool call as JSON.')
            )
            obj, ev = call_schema(prompt, AGENT_SCHEMA, f'{stage_prefix}_llm', fam, ver, cid)
            used_events.append(ev)
            if obj is None:
                tool_errors += 1
                history.append(f'Step {step}: invalid JSON tool response ({ev["error"]}).')
                continue

            act = obj.get('action')
            if act == 'eval_expression':
                tool_calls += 1
                expr = obj.get('expression', '')
                val, tev = local_exec(
                    lambda e=expr: Program(e).run(case_rows),
                    f'{stage_prefix}_tool', fam, ver, cid, batched=False,
                )
                used_events.append(tev)
                if tev['error'] is None:
                    history.append(f'Step {step}: eval_expression({expr!r}) -> result={val}')
                else:
                    tool_errors += 1
                    history.append(f'Step {step}: eval_expression({expr!r}) -> ERROR: {tev["error"]}. Fix the expression.')
            elif act == 'submit_answer' and type(obj.get('answer')) is int:
                return obj['answer'], used_events, {
                    'steps': step,
                    'tool_calls': tool_calls,
                    'tool_errors': tool_errors,
                    'error': None,
                }
            else:
                tool_errors += 1
                history.append(f'Step {step}: invalid action payload {obj}.')

        return None, used_events, {
            'steps': max_steps,
            'tool_calls': tool_calls,
            'tool_errors': tool_errors,
            'error': f'Agent did not submit_answer within {max_steps} steps',
        }

    def totals(items):
        out_totals = {}
        for key in METRICS:
            vals = [e.get(key) for e in items]
            out_totals[key] = sum(vals) if all(isinstance(v, (int, float)) for v in vals) else None
        return out_totals

    def synthesize_family(family, version):
        print(f'Generating reusable expression: {family} ({version})', flush=True)
        validation = public_cases(family, version)
        family_events, prog, feedback = [], None, ''
        fields = list(validation[1]['rows'][0])
        for _attempt in range(args.attempts):
            prompt = _build_gen_prompt(fields, FAMILIES[family][version], validation, feedback)
            source, event = call_value(prompt, 'expression', str, f'generation_{version}', family, version)
            family_events.append(event)
            if source is None:
                feedback = 'Previous response was invalid: ' + str(event['error'])
                continue

            def validate():
                candidate = Program(source)
                for ex in validation:
                    actual = candidate.run(ex['rows'])
                    if actual != ex['expected']:
                        raise ValueError(
                            f'Mismatch on rows={ex["rows"]}: expected {ex["expected"]}, got {actual}. Produce a corrected DIFFERENT expression.'
                        )
                return candidate

            candidate, event = local_exec(validate, f'validation_{version}', family, version, batched=True)
            family_events.append(event)
            if candidate is not None:
                prog = candidate
                break
            feedback = f'Previous expression FAILED: {source}\nReason: {event["error"]}'

        programs[version][family] = prog
        setup[version][family] = {
            **totals(family_events),
            'expression': prog.source if prog else None,
            'accepted': prog is not None,
            'attempts': sum(e['stage'] == f'generation_{version}' for e in family_events),
            'validation_cases': len(validation),
        }
        save_json(out / 'setup.json', setup)

    idle_info = {}
    try:

        _, warm = call_value('Return the integer 1 as JSON with key answer.', 'answer', int, 'warmup', 'none')
        if warm['response'] is None:
            raise RuntimeError('Ollama warm-up failed: ' + str(warm['error']))
        try:
            save_json(out / 'ollama_ps.json', client.request('/api/ps'))
        except Exception as exc:
            save_json(out / 'ollama_ps.json', {'error': str(exc)})

        if meter.rapl is not None or meter.handle is not None:
            idle_before = meter.measure_idle(seconds=getattr(args, 'idle_seconds', 4.0))
            meter.idle_pkg_w = idle_before['power_w'].get('pkg_w')
            idle_info['before'] = idle_before

        for family in FAMILIES:
            synthesize_family(family, 'base')
        if args.changed > 0:
            for family in FAMILIES:
                synthesize_family(family, 'changed')

        rng = random.Random(args.seed + 42)
        hybrid_fallback = getattr(args, 'hybrid_fallback', 'agent')
        methods_list = ['direct', 'agent', 'reuse', 'regen', 'hybrid']

        for count, case in enumerate(cases, 1):
            family, version, case_id = case['family'], case['version'], case['case_id']
            direct_prompt = (
                'Apply the following rule exactly to the input records. Return only a JSON object with integer key answer. '
                f'Rule: {FAMILIES[family][version]}\nRows: {json.dumps(case["rows"], separators=(",", ":"))}'
            )
            methods = list(methods_list)
            rng.shuffle(methods)
            print(f'Case {count}/{len(cases)}: {case_id} ({version})', flush=True)

            for method in methods:
                used = []
                steps = 1
                tool_calls = 0
                tool_errors = 0
                program_error = None
                fallback_error = None
                final_error = None

                if method == 'direct':
                    route = 'llm'
                    answer, ev = call_value(direct_prompt, 'answer', int, 'direct', family, version, case_id)
                    used.append(ev)
                    final_error = ev['error']
                elif method == 'agent':
                    route = 'agent_tools'
                    answer, used, info = run_agent_task(case, stage_prefix='agent')
                    steps = info['steps']
                    tool_calls = info['tool_calls']
                    tool_errors = info['tool_errors']
                    final_error = info['error']
                elif method == 'reuse':
                    prog = programs['base'].get(family)
                    if prog is not None:
                        route = 'program_base'
                        answer, ev = local_exec(lambda p=prog: p.run(case['rows']), 'reuse', family, version, case_id, batched=True)
                    else:
                        route = 'unavailable'
                        answer, ev = local_exec(
                            lambda: (_ for _ in ()).throw(ValueError('No validated base program')),
                            'reuse', family, version, case_id, batched=False,
                        )
                    used.append(ev)
                    final_error = ev['error']
                elif method == 'regen':
                    prog = programs[version].get(family)
                    if prog is not None:
                        route = f'program_{version}'
                        answer, ev = local_exec(lambda p=prog: p.run(case['rows']), 'regen', family, version, case_id, batched=True)
                    else:
                        route = 'unavailable'
                        answer, ev = local_exec(
                            lambda v=version: (_ for _ in ()).throw(ValueError(f'No validated {v} program')),
                            'regen', family, version, case_id, batched=False,
                        )
                    used.append(ev)
                    final_error = ev['error']
                else:
                    prog = programs['base'].get(family)
                    if version == 'base' and prog is not None:
                        def verified_run(p=prog):
                            val = p.run(case['rows'])
                            if val < 0:
                                raise ValueError(f'Verification invariant failed: negative aggregate {val}')
                            return val

                        route = 'program'
                        answer, ev = local_exec(verified_run, 'hybrid', family, version, case_id, batched=True)
                        used.append(ev)
                        program_error = ev['error']
                        if program_error is not None:
                            route = 'program_then_' + hybrid_fallback
                            if hybrid_fallback == 'agent':
                                answer, fb_evs, fb_info = run_agent_task(case, stage_prefix='hybrid_fallback')
                                used.extend(fb_evs)
                                steps = 1 + fb_info['steps']
                                tool_calls = fb_info['tool_calls']
                                tool_errors = fb_info['tool_errors']
                                fallback_error = fb_info['error']
                            else:
                                answer, fb_ev = call_value(direct_prompt, 'answer', int, 'hybrid_fallback', family, version, case_id)
                                used.append(fb_ev)
                                steps = 2
                                fallback_error = fb_ev['error']
                            final_error = fallback_error or program_error
                    else:
                        route = 'llm_drift' if version != 'base' else 'llm_no_program'
                        if hybrid_fallback == 'agent':
                            answer, used, info = run_agent_task(case, stage_prefix='hybrid_fallback')
                            steps = info['steps']
                            tool_calls = info['tool_calls']
                            tool_errors = info['tool_errors']
                            fallback_error = info['error']
                        else:
                            answer, ev = call_value(direct_prompt, 'answer', int, 'hybrid_fallback', family, version, case_id)
                            used.append(ev)
                            fallback_error = ev['error']
                        final_error = fallback_error

                rows.append({
                    'case_id': case_id,
                    'family': family,
                    'version': version,
                    'index': case['index'],
                    'method': method,
                    'route': route,
                    'steps': steps,
                    'tool_calls': tool_calls,
                    'tool_errors': tool_errors,
                    'expected': case['expected'],
                    'answer': answer,
                    'correct': int(type(answer) is int and answer == case['expected']),
                    'program_error': program_error,
                    'fallback_error': fallback_error,
                    'error': final_error,
                    **totals(used),
                })
            write_csv(out / 'results.csv', rows)

        if meter.rapl is not None or meter.handle is not None:
            idle_after = meter.measure_idle(seconds=getattr(args, 'idle_seconds', 4.0))
            idle_info['after'] = idle_after
            w_b = idle_info['before']['power_w'].get('pkg_w')
            w_a = idle_after['power_w'].get('pkg_w')
            if w_b is not None and w_a is not None:
                idle_mean = 0.5 * (w_b + w_a)
            else:
                idle_mean = w_b if w_b is not None else w_a
            idle_info['mean_pkg_w'] = idle_mean
            if idle_mean is not None:

                for r in rows:
                    if r.get('pkg_j') is not None and r.get('seconds') is not None:
                        r['pkg_net_j'] = r['pkg_j'] - idle_mean * r['seconds']
                for ver_setup in setup.values():
                    for s in ver_setup.values():
                        if s.get('pkg_j') is not None and s.get('seconds') is not None:
                            s['pkg_net_j'] = s['pkg_j'] - idle_mean * s['seconds']
                save_json(out / 'setup.json', setup)
                write_csv(out / 'results.csv', rows)

        create_report(out, rows, setup, args.threshold, args.stable, args.changed, idle_info=idle_info)
    finally:
        trace.close()
    return rows, setup, idle_info


def main():
    parser = argparse.ArgumentParser(description='Compare LLM direct/agent execution with verified program reuse')
    parser.add_argument('--model', default='qwen3:1.7b')
    parser.add_argument('--seed', type=int, default=20261201)
    parser.add_argument('--stable', type=int, default=8, help='Stable held-out cases per family')
    parser.add_argument('--changed', type=int, default=2, help='Changed-rule cases per family')
    parser.add_argument('--attempts', type=int, default=2, choices=[1, 2, 3])
    parser.add_argument('--threshold', type=float, default=0.90)
    parser.add_argument('--hybrid-fallback', default='agent', choices=['agent', 'direct'])
    parser.add_argument('--agent-max-steps', type=int, default=4)
    parser.add_argument('--idle-seconds', type=float, default=4.0)
    parser.add_argument('--gpu-index', type=int, default=None, help='Optional local NVIDIA NVML device index')
    parser.add_argument('--no-rapl', action='store_true', help='Disable Windows RAPL PDH energy meter')
    parser.add_argument('--out', type=Path, default=Path('results') / 'pilot')
    parser.add_argument("--show", action="store_true", help="Display saved graphs after completion")
    args = parser.parse_args()

    if not 3 <= args.stable <= 100 or not 0 <= args.changed <= 100 or not 0 < args.threshold <= 1 or not 0 <= args.seed < 2**31:
        parser.error('Require stable 3..100, changed 0..100, threshold (0,1], seed 0..2^31-1')

    client = Ollama(args.model, args.seed)
    try:
        version = client.request('/api/version')
        model_info = client.request('/api/show', {'model': args.model})
        tags = client.request('/api/tags')
    except Exception as exc:
        sys.exit(f'Ollama/model unavailable: {exc}\nStart Ollama and run: ollama pull {args.model}')

    if args.out.exists() and any(args.out.iterdir()):
        sys.exit('Output directory already contains files. Choose a new --out path; runs are never overwritten.')
    args.out.mkdir(parents=True, exist_ok=True)

    meter = Meter(args.gpu_index, enable_rapl=not args.no_rapl)
    try:
        metadata = {
            'timestamp_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
            'model': args.model,
            'seed': args.seed,
            'stable_per_family': args.stable,
            'changed_per_family': args.changed,
            'generation_attempt_limit': args.attempts,
            'correctness_threshold': args.threshold,
            'hybrid_fallback': args.hybrid_fallback,
            'agent_max_steps': args.agent_max_steps,
            'platform': platform.system(),
            'os_release': platform.release(),
            'architecture': platform.machine(),
            'processor': platform.processor(),
            'python': platform.python_version(),
            'ollama_version': version,
            'meter': meter.info,
            'system_snapshot_before': _system_snapshot(),
            'model_details': model_info.get('details'),
            'matching_model_tags': [
                m for m in tags.get('models', [])
                if m.get('name') == args.model or m.get('model') == args.model
            ],
            'settings': {
                'temperature': 0,
                'think': False,
                'num_ctx': 4096,
                'num_predict': 512,
                'keep_alive': '30m',
            },
            'status': 'started',
        }
        save_json(args.out / 'metadata.json', metadata)
        with _keep_system_awake():
            _, _, idle_info = run_benchmark(args, client, meter, args.out)
        metadata['idle_baseline'] = idle_info
        metadata['system_snapshot_after'] = _system_snapshot()
        metadata['status'] = 'complete'
        save_json(args.out / 'metadata.json', metadata)
        print(f'Finished. Open {args.out / "REPORT.md"}', flush=True)
    finally:
        meter.close()
    if args.show:
        subprocess.run([sys.executable, str(Path(__file__).with_name("view_results.py")), str(args.out)], check=True)


if __name__ == '__main__':
    main()
