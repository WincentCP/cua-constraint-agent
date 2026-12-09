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
