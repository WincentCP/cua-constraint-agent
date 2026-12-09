# CDEA Constraint Agent

Paired BrowserGym execution workflow for Baseline and CDEA.

- Main Study: 32 official tasks, four large-model checkpoints, 128 matched pairs and 256 planned episodes.
- Small-Model Study: the same task roster, four small-model checkpoints, 128 matched pairs and 256 planned episodes.

Both runners share the same execution engine, policy implementation, pinned
OpenApps revision and controller settings. Each run records the controller
commit, shared settings hash and shared-source hashes.

## Layout

- Main Study runtime: `output/main_study/<main-id>/`
- Small-Model Study runtime: `output/small_model_study/<study-id>/`
- Pilot runtime: `output/pilot/<pilot-id>/`
- Model preflight: `output/preflight/main_models/`
- Shared execution: `scripts/browsergym/experiment_engine.py`
- Shared policy: `scripts/browsergym/shared_policy.py`
- Analysis notebook: `notebooks/main_analysis.ipynb`

## Validation

```powershell
python -m compileall -q scripts/browsergym scripts/analysis tests
python -m unittest discover -s tests -v
python scripts/browsergym/main.py --dry-run
python scripts/browsergym/small_study.py --dry-run
python scripts/analysis/package_observation.py --help
```

Use the same clean controller commit for both studies. The PowerShell wrappers
pin `CDEA_CONTROLLER_COMMIT` and reject a different checkout.

After both runs are complete, create the observation archive:

```powershell
uv run python scripts/analysis/package_observation.py `
  --main-dir output/main_study/<main-id> `
  --small-dir output/small_model_study/<study-id> `
  --output CDEA_Observation_Package.zip
```

The package builder rejects missing episode records, pair reports, snapshots,
model digests, server artifacts or mismatched controller provenance. Runtime
outputs are generated locally and are not committed to the repository.
