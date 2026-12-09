"""OpenApps presentation demo. Place in scripts/browsergym/demo.py.
Uses the existing engine/policy. Never writes to the official study folders.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--openapps-dir', type=Path, default=Path(r'D:\OpenApps'))
    p.add_argument('--mode', choices=['preview', 'live'], default='preview')
    p.add_argument('--task', default='mark_visit_grandma_as_done')
    p.add_argument('--task-group', choices=['all_tasks', 'longer_horizon', 'openbanking'], default='all_tasks')
    p.add_argument('--method', choices=['CDEA', 'Baseline', 'both'], default='CDEA')
    p.add_argument('--model-label', default='qwen3.5-4b')
    p.add_argument('--models-file', type=Path, help='Model registry JSON; auto-detected if omitted')
    p.add_argument('--ollama-url', default='http://127.0.0.1:11434')
    p.add_argument('--seed', type=int, default=233)
    p.add_argument('--max-steps', type=int, default=40)
    p.add_argument('--model-timeout', type=int, default=240)
    p.add_argument('--startup-seconds', type=int, default=600)
    p.add_argument('--headless', action='store_true', help='Live only: run without a visible browser')
    p.add_argument('--num-ctx', type=int, default=8192)
    return p


def registry_for(args):
    if args.models_file:
        return args.models_file.expanduser().resolve()
    matches = []
    for path in (ROOT / 'config').rglob('*.json'):
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        if isinstance(data, list) and any(
            isinstance(m, dict) and m.get('label') == args.model_label
            for m in data
        ):
            matches.append(path)
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise RuntimeError('Multiple model registries found. Use --models-file: ' + ', '.join(map(str, matches)))
    # Let the engine validate explicit registries rather than inventing an identity.
    raise RuntimeError('Model registry not auto-detected. Use --models-file with the registry JSON from your small-study config.')


def headed_builder(engine):
    """Reuse the engine builder, then change only the returned browser setting."""
    original_build = engine.build_env_args

    def build(*args, **kwargs):
        env_args, task = original_build(*args, **kwargs)
        if not hasattr(env_args, 'headless'):
            raise RuntimeError(
                f'Cannot locate headless field on {type(env_args).__name__}. '
                'Inspect the current environment arguments or use --headless for live mode.'
            )
        try:
            env_args.headless = False
        except (AttributeError, TypeError):
            from dataclasses import replace
            env_args = replace(env_args, headless=False)
        if env_args.headless is not False:
            raise RuntimeError('Browser visibility setting could not be changed.')
        print('DEMO: browser headless=False', flush=True)
        return env_args, task

    return build


def live_logger(engine):
    """Display the actual policy proposal, without modifying any ranking."""
    original_choose = engine.choose_action

    def choose(*args, **kwargs):
        action, meta = original_choose(*args, **kwargs)
        method = args[1] if len(args) > 1 else kwargs.get('method', '?')
        step = args[6] if len(args) > 6 else kwargs.get('step', '?')
        ledger = meta.get('ledger') or {}
        print(f'\n[{method} | step {step}] decision={meta.get("decision")} | ranking={meta.get("probe_opportunity")}', flush=True)
        for item in meta.get('candidate_probes') or []:
            ids = set(item.get('may_answer') or [])
            coverage = sum(ledger.get(k, {}).get('state') == 'UNKNOWN' for k in ids)
            print(f'  BID {item.get("bid")} | {item.get("target", {})} | progress={item.get("progress_score")} | UNKNOWN coverage={coverage} | cost={item.get("forward_cost")} | order={item.get("order")}', flush=True)
        print(f'  Policy proposal: {action} (before final action guards)', flush=True)
        print('  Ledger:', {k: v.get('state') for k, v in ledger.items()}, flush=True)
        return action, meta

    return choose


def preview(engine, args, root, dest):
    from browsergym.core.action.highlevel import HighLevelActionSet
    with engine.isolated_openapps(root, dest / 'server', startup_seconds=args.startup_seconds) as server:
        env_args, _task = engine.build_env_args(root, server.url, args.task, args.max_steps, args.task_group)
        actions = HighLevelActionSet(subsets=list(engine.ACTION_SUBSETS), strict=True, multiaction=False, retry_with_force=False)
        exp_dir = dest / 'browsergym'
        exp_dir.mkdir(parents=True, exist_ok=True)
        env = env_args.make_env(action_mapping=actions.to_python_code, exp_dir=exp_dir)
        try:
            obs, _ = env.reset(seed=args.seed)
            goal = obs.get('goal', '(No public goal found)')
            print('\nOFFICIAL OPENAPPS GOAL:\n' + str(goal), flush=True)
            (dest / 'goal.txt').write_text(str(goal), encoding='utf-8')
            print('\nBrowser is open. You may inspect the UI manually. This is NOT an agent run.', flush=True)
            input('Press ENTER in this terminal to close the preview... ')
        finally:
            env.close()


def live(engine, args, root, dest):
    registry = registry_for(args)
    identity = engine.model_identity(args.model_label, args.ollama_url, models_file=registry)
    # Preserve small-study context handling, but isolate all demo artifacts.
    args.study_phase = 'small_study'
    args.study_id = 'demo_' + dest.name
    args.openapps_dir = str(root)
    args.models_file = registry
    methods = ['Proposed', 'Baseline'] if args.method == 'both' else ['Proposed' if args.method == 'CDEA' else 'Baseline']
    first_hash = None
    for method in methods:
        print(f'\n=== LIVE DEMO: {method} | {args.task_group}/{args.task} ===', flush=True)
        with engine.isolated_openapps(root, dest / method / 'server', startup_seconds=args.startup_seconds) as server:
            record = engine.run_episode(root, server, method, identity, args, dest / method / 'episode', first_hash)
        print(json.dumps({k: record.get(k) for k in ('status', 'valid', 'official_success', 'official_reward', 'steps', 'end_reason', 'total_seconds', 'error')}, indent=2), flush=True)
        if not record.get('valid'):
            print('Invalid episode; no success comparison is made.', flush=True)
            return 2
        if first_hash is None:
            first_hash = record.get('initial_sha256')
            if len(methods) > 1 and not isinstance(first_hash, str):
                raise RuntimeError('Initial state hash missing; refusing paired demo.')
    return 0


def main():
    p = parser()
    args = p.parse_args()
    root = args.openapps_dir.expanduser().resolve()
    if not (root / 'launch.py').is_file():
        p.error(f'OpenApps checkout not found at {root}')
    if min(args.max_steps, args.model_timeout, args.num_ctx, args.startup_seconds) < 1:
        p.error('Budgets must be positive')
    if args.headless and args.mode == 'preview':
        p.error('--headless is only for live mode')
    os.environ.setdefault('PYTHONUTF8', '1')
    os.environ.setdefault('USER', os.environ.get('USERNAME', 'demo'))
    import experiment_engine as engine
    tag = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:6]
    dest = ROOT / 'output' / 'demo' / tag
    dest.mkdir(parents=True, exist_ok=False)
    (dest / 'DEMO_ONLY.txt').write_text('Presentation demo, not official research data.\n', encoding='utf-8')
    print(f'DEMO ONLY | output: {dest}', flush=True)
    from contextlib import nullcontext
    visibility = nullcontext() if args.headless else patch.object(engine, 'build_env_args', headed_builder(engine))
    with visibility:
        if args.mode == 'preview':
            preview(engine, args, root, dest)
            return 0
        with patch.object(engine, 'choose_action', live_logger(engine)):
            return live(engine, args, root, dest)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\nDemo stopped by user.')
        raise SystemExit(130)
