# Agent 1 entry point

`hail_frequency.py` is the local-only source-readiness helper for the user's
CMCC county-year hail model. Validate annual report hashes, NCEI county FIPS,
unique EVENT_ID, local seasonal dates and MAGNITUDE inches. It makes no requests
and does not replace the existing point-based report/MESH date discovery.

Read and follow `agent.md` in this folder before running preparation.
Use the repository venv and the sequential handoff steps in `../RUNBOOK.md`.
Run this stage only. Prepare the crop inventory and the gNATSGO overlay in the
same run folder from the configured source inputs and AOI.
Source readiness, depth conversion and local-report/MESH matching belong here.
Report soil database matches separately from blank ratings in matched records.
Return exact handoff paths and unresolved issues; do not start Agent 2.
Report hail event dates in UTC alongside their expected radar timestamps.
Surface any `human_decisions` entries from the terminal or handoff and ask the
user which option to take before treating incomplete coverage as accepted.
