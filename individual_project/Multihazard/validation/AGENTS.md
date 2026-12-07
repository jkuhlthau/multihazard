# Agent 5 entry point

`hail_yield.py` audits the active annual CMCC hail model: raw report inventory,
unique county EVENT_ID counts, seasonal dates, inch-size boundaries, source
hashes, county square miles, coefficient /100 scaling, signed exponential yield
effect and explicit loss/gain separation. Verify full-county baseline dollars
once. The annual rows appended to final results must remain distinct from MESH
band details. Do not claim independent physical hail/crop injury verification.

Use `validation/drought_yield.py` for the separate county-year drought handoff.
Check full October-September weeks, shared all-crop denominator, category
exclusivity, D0/no-drought distinction, unknown coverage, missing fractions,
unsupported crops, source snapshots and exponential calculation. Check that
dollar loss uses baseline full-county crop value once. The 0.5 weighted D1-week
Corn check must give approximately 0.0015887366. No new coefficient research.

Use `run.py --report numerical_loss --risk-handoff <new numerical risk handoff>
--output <new audit directory>` for numerical response/loss audits. The normal
valuation postprocessor also invokes this audit before final results generation.
Check reference snapshots, exact applicability/units, fraction bounds, preservation
of all original fields, lineage hashes, missingness and loss arithmetic. Keep
INCOMPLETE when numerical or independent evidence is absent. Never fill values.

Read and follow `agent.md` in this folder and `../RUNBOOK.md`.
Select the explicit new Agent 4 handoff and its matching run ID. Verify actual
AOI geometry and upstream lineage. Configure only matching Agent 3/soil handoffs;
omit unavailable ones and report the gap rather than reusing older results.
Audit only: do not change upstream outputs or force checks to pass.
Internal recalculation is not independent GIS verification. Preserve NOT CHECKED,
unknown coverage, unvalued acres and partial-total labels. Report the audit path.
