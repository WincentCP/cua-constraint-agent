# Shared controller for Main Study and Small-Model Study

For new runs, both study entry points use the same `experiment_engine.py`,
`shared_policy.py`, OpenApps pin, and controller settings. They reject a dirty
checkout and record its exact commit in each run manifest. Model checkpoints
remain intentionally different. The active treatment label is `CDEA`.

To pin the two Windows runs to the same code, start from the same clean
checkout and set this in the PowerShell session used for both runs:

```powershell
$env:CDEA_CONTROLLER_COMMIT = (git rev-parse HEAD).Trim()
```

If using two separate sessions or checkouts, pass the same full SHA to both.
A mismatched checkout is rejected. Use fresh run IDs and re-attest Main
readiness against the new commit; do not resume a run frozen under a different
controller. Historical archives keep their original labels, versions and
outcomes. The analysis readers accept the historic treatment label.

## Start a clean rerun

1. Update the checkout with `git pull --ff-only`, then refresh the controller
   SHA in PowerShell as shown above. Use the same SHA for both studies.
2. Use new Main and Small study IDs. Main readiness evidence must refer to
   this checkout; the controller and readiness checks are not bypassed.
3. Keep official outputs and archived results separate from
   `output/demo/`. The demo directory is ignored. If it still exists locally
   after the update, you can remove or archive that directory without touching
   `output/main/`, `output/small_study/`, `output/pilot/`, or `results/`.

## Regenerate result files

`results/` and `analysis_results/` contain generated files, not study
inputs. Use the new run archives as the source for a new dataset bundle.
The results builder and notebook create their output folders when run.
Do not copy the old reports or their provenance file into the new output
folder; keep previous reports with their original run and commit.
