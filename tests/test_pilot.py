import json
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from aggregate_trials import aggregate_runs
from expression import ExpressionError, Program
from ollama_client import parse_response
from report import aggregate, prefix_crossings
from run import run_benchmark
from tasks import FAMILIES, generate_rows, heldout, oracle, public_cases
from telemetry import Meter


class FixtureClient:
    """Deterministic test double for software integration only, not model evidence."""

    def request(self, path):
        return {'models': []}

    def _solve_prompt(self, prompt):
        family, version = next(
            (f, v) for f, s in FAMILIES.items()
            for v in ('base', 'changed')
            if f'Rule: {s[v]}\n' in prompt or f'Task rule: {s[v]}\n' in prompt
        )
        return family, version

    def generate(self, prompt, field, kind, num_predict=512):
        if field == 'expression':
            family, version = self._solve_prompt(prompt)
            if version == 'base':
                val = FAMILIES[family]['example']
            else:
                val = {
                    'invoice': 'sum(r["amount"] for r in rows if r["paid"] == 1 and r["refund"] == 0 and r["amount"] >= 50)',
                    'eligibility': 'sum(1 for r in rows if r["age"] >= 21 and r["score"] >= 75 and r["verified"] == 1)',
                    'validation': 'sum(1 for r in rows if r["quantity"] < 0 or r["quantity"] > r["capacity"] or (r["active"] == 1 and r["quantity"] == 0) or (r["active"] == 0 and r["quantity"] > 0))',
                }[family]
        elif '\nRows: ' in prompt:
            rows = json.loads(prompt.split('\nRows: ')[1].split('\n')[0])
            family, version = self._solve_prompt(prompt)
            val = oracle(family, version, rows)
        else:
            val = 1
        return {
            'done': True,
            'done_reason': 'stop',
            'response': json.dumps({field: val}),
            'prompt_eval_count': 10,
            'eval_count': 5,
            'load_duration': 1000,
            'prompt_eval_duration': 2000,
            'eval_duration': 3000,
        }

    def generate_schema(self, prompt, schema, num_predict=256):
        family, version = self._solve_prompt(prompt)
        if 'History:\nStep 1: eval_expression' in prompt and '-> result=' in prompt:
            val_str = prompt.split('-> result=')[1].splitlines()[0].strip()
            payload = {'action': 'submit_answer', 'answer': int(val_str)}
        else:
            expr = FAMILIES[family]['example'] if version == 'base' else {
                'invoice': 'sum(r["amount"] for r in rows if r["paid"] == 1 and r["refund"] == 0 and r["amount"] >= 50)',
                'eligibility': 'sum(1 for r in rows if r["age"] >= 21 and r["score"] >= 75 and r["verified"] == 1)',
                'validation': 'sum(1 for r in rows if r["quantity"] < 0 or r["quantity"] > r["capacity"] or (r["active"] == 1 and r["quantity"] == 0) or (r["active"] == 0 and r["quantity"] > 0))',
            }[family]
            payload = {'action': 'eval_expression', 'expression': expr}
        return {
            'done': True,
            'done_reason': 'stop',
            'response': json.dumps(payload),
            'prompt_eval_count': 12,
            'eval_count': 6,
            'load_duration': 1000,
            'prompt_eval_duration': 2000,
            'eval_duration': 3000,
        }


class PilotTests(unittest.TestCase):
    def test_independent_reference_expressions(self):
        for family, spec in FAMILIES.items():
            p = Program(spec['example'])
            rng = random.Random(118)
            for _ in range(100):
                rows = generate_rows(family, rng, rng.randrange(15))
                self.assertEqual(p.run(rows), oracle(family, 'base', rows))
            for case in public_cases(family, 'base'):
                self.assertEqual(p.run(case['rows']), case['expected'])

            base_pub = public_cases(family, 'base')
            chg_pub = public_cases(family, 'changed')
            self.assertTrue(any(b['expected'] != c['expected'] for b, c in zip(base_pub, chg_pub)))

    def test_heldout(self):
        cases = heldout(20261201)
        self.assertEqual(len(cases), 30)
        self.assertEqual(cases, heldout(20261201))
        self.assertEqual(sum(c['version'] == 'changed' for c in cases), 6)
        for c in cases:
            self.assertNotIn(c['rows'], [x['rows'] for x in public_cases(c['family'], 'base')])
            if c['version'] == 'changed':
                self.assertNotEqual(oracle(c['family'], 'base', c['rows']), c['expected'])

    def test_unsafe_rejected(self):
        bad = [
            '__import__("os")', 'rows.__class__', 'open("x")',
            'sum(r["x"] for r in rows for r in rows)', '2**10000', '[1]*10000000',
            'sum(r["x"] for r in rows if False or open("x"))', '(lambda: 1)()',
            'sum(r["x"] for r in rows if r.get("x"))',
        ]
        for s in bad:
            with self.subTest(s=s), self.assertRaises(ExpressionError):
                Program(s)

    def test_numeric_bounds(self):
        with self.assertRaises(ExpressionError):
            Program('100000*100000*100000').run([])

    def test_response_strictness(self):
        for response in ['{"answer":true}', '{"answer":"1"}', '{"answer":1,"extra":0}', 'bad']:
            with self.assertRaises(ValueError):
                parse_response({'done': True, 'response': response}, 'answer', int)

    def test_missing_measurements(self):
        a = dict(seconds=1, input_tokens=None, output_tokens=3, pkg_j=None, pkg_net_j=None, pp0_j=None, pp1_j=None, dram_j=None, nvml_gpu_j=None, correct=0)
        r = aggregate([a], [])
        self.assertIsNone(r['tokens'])
        self.assertIsNone(r['pkg_j'])
        self.assertIsNone(r['seconds_per_success'])

    def test_break_even_accounting_and_quality_gate(self):
        rows = []
        for method in ('direct', 'agent', 'reuse', 'regen', 'hybrid'):
            for index in range(1, 6):
                rows.append({
                    'family': 'invoice', 'version': 'base', 'index': index, 'method': method,
                    'correct': 0 if method == 'direct' else 1,
                    'seconds': 2.0 if method in ('direct', 'agent') else 0.1,
                    'input_tokens': 10 if method in ('direct', 'agent') else 0,
                    'output_tokens': 0, 'pkg_j': 20.0 if method in ('direct', 'agent') else 0.5,
                    'pkg_net_j': 10.0 if method in ('direct', 'agent') else 0.2,
                    'pp0_j': None, 'pp1_j': None, 'dram_j': None, 'nvml_gpu_j': None,
                })
        setup = {'base': {'invoice': {'seconds': 7.0, 'input_tokens': 35, 'output_tokens': 0, 'pkg_j': 70.0, 'pkg_net_j': 35.0, 'pp0_j': None, 'pp1_j': None, 'dram_j': None, 'nvml_gpu_j': None}}}
        result = prefix_crossings(rows, setup, 0.9)
        vs_agent = next(x for x in result if x['method'] == 'reuse' and x['baseline'] == 'agent')
        self.assertEqual(vs_agent['seconds_first_prefix'], 4)
        self.assertEqual(vs_agent['tokens_first_prefix'], 4)
        self.assertEqual(vs_agent['pkg_j_first_prefix'], 4)
        self.assertTrue(vs_agent['pkg_j_sustained'])

        vs_direct = next(x for x in result if x['method'] == 'reuse' and x['baseline'] == 'direct')
        self.assertEqual(vs_direct['pkg_j_first_prefix'], 4)
        self.assertIsNone(vs_direct['pkg_j_both_threshold'])

    def test_full_pipeline_with_fixture_and_aggregation(self):
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / 'run1'
            out1.mkdir()
            ns = SimpleNamespace(seed=20261201, stable=8, changed=2, attempts=2, threshold=0.9, hybrid_fallback='agent', agent_max_steps=4, idle_seconds=0.1)
            rows, setup, _ = run_benchmark(ns, FixtureClient(), Meter(enable_rapl=False), out1)
            self.assertEqual(len(rows), 150)
            self.assertTrue(all(s['accepted'] for s in setup['base'].values()))
            self.assertTrue(all(s['accepted'] for s in setup['changed'].values()))
            summary = json.loads((out1 / 'summary.json').read_text())['groups']
            self.assertEqual(summary['all']['direct']['correct'], 30)
            self.assertEqual(summary['all']['agent']['correct'], 30)
            self.assertEqual(summary['all']['reuse']['correct'], 24)
            self.assertEqual(summary['all']['regen']['correct'], 30)
            self.assertEqual(summary['all']['hybrid']['correct'], 30)
            self.assertTrue((out1 / 'REPORT.md').exists())
            self.assertTrue((out1 / 'results.csv').exists())

            (out1 / 'metadata.json').write_text(json.dumps({'status': 'complete', 'seed': 20261201, 'model': 'fixture'}), encoding='utf-8')
            agg = aggregate_runs([out1], Path(tmp) / 'agg')
            self.assertEqual(agg['n_trials'], 1)
            self.assertTrue((Path(tmp) / 'agg' / 'TRIALS_REPORT.md').exists())

    def test_failed_generation_and_runtime_error_fallback(self):
        class Bad(FixtureClient):
            def generate(self, prompt, field, kind, num_predict=512):
                if field == 'expression':
                    return {'done': True, 'response': '{"expression":"0"}', 'prompt_eval_count': 10, 'eval_count': 5}
                return super().generate(prompt, field, kind, num_predict)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            ns = SimpleNamespace(seed=42, stable=3, changed=0, attempts=2, threshold=0.9, hybrid_fallback='direct', agent_max_steps=4, idle_seconds=0.1)
            rows, setup, _ = run_benchmark(ns, Bad(), Meter(enable_rapl=False), out)
            self.assertTrue(all(s['attempts'] == 2 and not s['accepted'] for s in setup['base'].values()))
            self.assertTrue(all(r['route'] == 'llm_no_program' for r in rows if r['method'] == 'hybrid'))
            self.assertEqual(json.loads((out / 'summary.json').read_text())['groups']['all']['hybrid']['tokens'], 225)

    def test_hybrid_recovers_from_observable_runtime_error(self):
        class RuntimeBadExpr(FixtureClient):
            def generate(self, prompt, field, kind, num_predict=512):
                if field == 'expression' and 'paid' in prompt:

                    expr = 'sum(r["amount"] for r in rows if r["paid"] == 1 and r["refund"] == 0) if sum(1 for r in rows) <= 8 else -5'
                    return {'done': True, 'response': json.dumps({'expression': expr}), 'prompt_eval_count': 10, 'eval_count': 5}
                return super().generate(prompt, field, kind, num_predict)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            ns = SimpleNamespace(seed=20261201, stable=12, changed=0, attempts=1, threshold=0.9, hybrid_fallback='agent', agent_max_steps=4, idle_seconds=0.1)
            rows, _, _ = run_benchmark(ns, RuntimeBadExpr(), Meter(enable_rapl=False), out)
            inv_hyb = [r for r in rows if r['family'] == 'invoice' and r['method'] == 'hybrid']
            self.assertTrue(all(r['correct'] == 1 for r in inv_hyb))
            self.assertTrue(any(r['route'] == 'program_then_agent' and r['program_error'] is not None for r in inv_hyb))


if __name__ == '__main__':
    unittest.main()
