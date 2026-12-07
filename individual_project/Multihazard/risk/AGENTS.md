# Agent 4 entry point

The active county-year CMCC hail model uses `hail_loss.py` and the same strict
baseline full-county crop value scope as annual drought. Its signed effect and
gain fields remain separate from its nonnegative hail_damage_fraction. Append
one labeled annual hail row per crop to final results, not a repeated county
loss on each MESH band. Preserve original exposure/detail records.

Exception for the separate county-year drought model: use `drought_loss.py`
to multiply a complete county-year yield-loss fraction by the BASELINE value
of the entire same county/crop/year. Never use drought-exposed value, weekly
acreage or another affected share. Missing modeled fractions or baseline values
leave dollars blank. Normal numerical postprocessing creates an annual sidecar;
do not copy the annual fraction into weekly exposure rows.

Normal exposed-value and intensity-value reports automatically produce separate
numerical vulnerability/loss, validation and final results. This is authorized
deterministic postprocessing; the earlier stop-before-Agent-5 rule does not
prohibit it. Preserve exposed value when responses are missing. Apply only a
compatible `crop_value_loss_fraction` to the same fully valued population.
Do not acquire or generate vulnerability values. See ../RUNBOOK.md.

Read and follow `agent.md` in this folder and `../RUNBOOK.md`.
The default is Exposed Crop Value from Agent 2 exposure. Use the official USDA
Quick Stats API for county-portion yields and state marketing-year prices.
Use labeled same-year state and national fallbacks where the configuration allows.
When the API key is unavailable, use the public USDA website and official
releases. Follow agent.md to verify and save public records before valuation.
Use explicit new handoffs for the selected run. Vulnerability valuation is an
explicit alternative, not the default. Never combine old and new run results.
Missing benchmarks leave
dollars unavailable while retaining acreage. Run this stage only; stop before Agent 5.
Default to compatible grain benchmarks for crops with grain and forage or
silage series. Leave the benchmark unknown if no compatible grain data are
available. Ask the user when the crop product is still ambiguous after applying
that rule.
Use the price when matching USDA price records agree numerically. Note any
metadata differences and retain all matching records in the audit.
The final CSVs omit exactly zero exposed acres unless the selected config sets
`include_zero_exposure` to true. Preserve unknown acreage and complete audit handoffs.
