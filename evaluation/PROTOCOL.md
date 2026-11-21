# Scenario evaluation protocol

The manifest freezes the 48 upstream RDF inputs and the workbook at source
commit `fa8ed4612449c770a93780c3cac40a5fd742dc34`. Preserve the recorded SHA-256
hashes. A changed input is a new dataset version, not a silent replacement.

## Fixed split and access

`scenarios.json` assigns 40 cases to `development` and eight to `holdout`.
The holdout IDs are **EC14, EC19, EC28, EC32, EC34, EC39, EC44, EC47**.
It contains three C1, three C2 and two C3 cases. The full source has 16 cases
in each category. These assignments were made from input metadata before any
scenario model executions or observed scores.

An independent curator inspected the workbook's input descriptions to group
similar task templates within each source category. Every opaque `group_id`
stays wholly in one split. The split uses complete template groups of sizes
three, three and two for the holdout. It preserves an exact 40/8 split while
withholding those templates. Primitive operations and the plant graph remain
shared across categories, especially in composite tasks. This is a test of
new scenarios within this plant, with limited template separation, and cannot
establish generalization to another plant or all unseen engineering tasks.

Development agents may read the 40 development RDF inputs and the corresponding
`request` fields in the manifest. They must not read the eight holdout RDF
contents, workbook request cells for those rows, or holdout outputs while
tuning. Root and implementation agents received only holdout IDs, category
counts, opaque group IDs and hashes. The curator does not tune the application
or send holdout task descriptions to them. The original workbook is preserved
without modification; its presence locally is not permission to use holdout
descriptions during development.

The public manifest intentionally omits holdout requests. After the system is
frozen, an independent final evaluator can read each holdout request from
column B of `Tabellenblatt1` at its recorded `workbook_row`. Record whether a
run evaluates that original natural-language request or a fixed generic request
over all explicit AAS records. Report those protocols separately. Derive
record selection from explicit source indices and list identity, never Turtle
serialization or Python array iteration.

## Offline work before paid execution

Run all feasible parsing, source validation, deterministic record resolution,
selection coverage, state-requirement, query-bounds and evidence checks on the
development set first. Source ambiguity or missing essential data must produce
an explicit incomplete outcome; do not invent annotations or repair a scenario
silently. Preserve the raw RDF alongside any explicit, reproducible adapter.
Keep software regression pytest results separate from scenario quality scores.

The total authorized provider budget is **USD 10 for this evaluation effort**.
Offline inspection uses no provider requests. Before any paid request, establish
current pricing for the selected provider/model and reserve an enforceable
worst-case charge for that request, including output/reasoning and tool-followup
requests. Deduct actual reported usage and reconcile reservations after each
request. Stop before another request if its reservation would exceed the
remaining total. Missing usage or ambiguous pricing stops further paid runs.
Token or character counts alone are not dollar spending measurements. Maintain
the repository's chosen model unless the user requests a change.

Begin with a small representative development batch only after offline checks
pass. Repeat only cases relevant to a code or prompt change. Retain every run,
including failed, incomplete and interrupted runs, in the budget ledger. Do not
hide development costs by reporting only the final accepted request. Disable
complete-result reuse for measured inference runs; test cache behavior separately.

## Scoring and evidence

The workbook contains category, input description, RDF filename and input-author
attribution. It does **not** supply expert reference affected assets, dependency
paths, consequences, expected SPARQL results or per-case correctness labels.
Its `Expert` column is not a ground-truth impact annotation.

Freeze the scoring rubric before the final run. Report these observable checks
separately for every attempted case:

- RDF parsing and deterministic selection success, with exact selected-record
  identity and coverage.
- SPARQL validation, execution, semantic scope and source-row provenance.
- Citation existence and actual asset URI membership in cited source rows.
- Operation-specific required state, unresolved references, truncation, bounded
  execution, validation failures and explicit incomplete outcomes.
- Final review consistency, latency, actual request count, provider-reported
  input/output/reasoning/cache tokens and the reconciled spend ledger.

These checks establish observable software and evidence behavior. Engineering
impact precision/recall and consequence correctness require independent expert
reference annotations prepared from the frozen inputs and graph scope. Until
those exist, mark those metrics unavailable. Do not use the system's own output
as the answer key or report a validator pass as engineering accuracy.

## Final holdout

For the current software/evidence evaluation, open the final cohort only after
the 40 development inputs have received offline source/selection checks, the
software regressions pass, and eight diverse source-eligible development cases
return complete, exactly scoped, citation-valid reviewed analyses under the
final configuration: EC01, EC02, EC05, EC08, EC09, EC27, EC46 and EC48.
These cases cover all three source categories and PATCH, POST, PUT and DELETE,
including multiple selected records. The known source-conflict/incomplete
development cases remain explicit data-quality outcomes, without being counted
as correct engineering answers. If the gate is not met within the shared budget,
leave the final eight reserved and report the unresolved condition.

This gate checks observable software and evidence behavior. It is not a claim
that engineering impact accuracy has reached a measured threshold. The absence
of expert impact annotations remains an evaluation limitation even if the gate
and final software checks pass. Record this rubric's hash with the final freeze.

Freeze the implementation identity before opening holdout contents: code commit
and any uncommitted diff, prompts, dependency versions, provider/model, public
configuration and budgets, graph/input hashes, request protocol, selection and
rubric. Record a freeze artifact that the runner verifies. Do not change these
between holdout cases. Complete offline regression checks before final inference.

Run the eight once under that frozen configuration, within the remaining shared
USD 10 budget. Budget exhaustion, missing source evidence or unavailable ground
truth is reported explicitly; it does not become a pass. Do not inspect early
holdout outputs to tune later cases. Report all eight outcomes together.

If holdout results influence code, prompts, selection or scoring, those cases
become development data. Obtain fresh independent cases for another unbiased
final test. Even eight successful outcomes support only those eight cases and
do not establish universal or cross-plant generality.
