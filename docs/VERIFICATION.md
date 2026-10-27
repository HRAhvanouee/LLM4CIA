# Verification record — 2026-10-27

Branch: `codex/project-context-review`; source fixtures fetched at `12938ca`.
The user-facing flow is: select OpenAI / `gpt-6-sol` and requested change
numbers in the browser → Flask `/analyze` → ordered AAS selection and the
local Turtle union → scoped agent/query/evidence loop → validated result in
the browser. Tests below distinguish software correctness from engineering
answer quality.

## Offline regression suite

```powershell
.venv\Scripts\python.exe -m pytest --basetemp=tmp/pytest-final-native --cov=llm4cia --cov-report=term-missing
node --check llm4cia/static/app.js
.venv\Scripts\python.exe -m pip check
git diff --check
```

Result: **429 passed in 50.72 seconds; 93% branch-aware combined coverage**
(1,770 statements, 714 branches). Static ontology/prompt constants are excluded
from coverage; their important query examples have executable regression tests.
JavaScript syntax, dependency consistency and diff whitespace checks passed.
Offline tests use no provider credentials or live model calls.

The suite covers configuration and env precedence, provider/model switching,
Responses transport, bounded retries, SPARQL parsing/repair/scope, native worker
serialization and timeouts, GraphDB adapter contracts, real and varied synthetic
RDF, ordered AAS keys, typed state deltas, empty/nonempty relation lists,
English/Persian selection, constrained all-record requests, exact per-record
coverage, typed citations, concurrent evidence registration, iteration budgets,
partial outcomes, HTTP validation and the real-fixture mocked-agent full flow.

## Data and local execution

`AML.ttl`, `EC.ttl`, and `KG_links.ttl` load as **58,912 triples**, including
260 typed AML InternalElements. No local GraphDB server was running during
the live smoke test. The remote adapter is covered with HTTP-contract tests;
this is not a live GraphDB integration claim.

RDFLib loads the sources and runs deterministic source queries. Model-generated
queries run through Oxigraph in a separate, terminable process over the same
serialized RDF snapshot. Three generated queries in the final live run returned
14, 2 and 6 rows; graph execution including worker setup took 0.686, 0.651 and
0.657 seconds. Earlier correct RDFLib joins could exceed the configured 15-second
deadline. These diagnostic timings establish the observed bottleneck and its
removal for those queries; they are not a general performance benchmark.

## OpenAI and credential checks

The configured default provider is OpenAI and the selected model is exactly
`gpt-6-sol`. Its project model listing succeeded and a real Responses API
function-call probe succeeded (64 total tokens). KI:connect retains its own
model list and compatible transport; no live KI:connect inference was performed.

The new key is named `LLM4CIA` and was delivered securely into the ignored
`.env.local`, with the picker-selected 30-day lifetime. Both provider keys are
loaded from env configuration; browser responses contain no keys. The old
KI:connect credential remains in prior Git history and needs external rotation.
Removing it from current source does not revoke it.

## Live browser smoke

The final run uses actual OpenAI inference, the real local graph and the actual
browser UI. It requests changes 1 and 3, asking for targets, changed values,
direct effects, explicit indirect paths and honest unknown physical effects.
The first selected record is PATCH (`State` 20.0 → 30.0); the third is DELETE
with a different target. Results and final UI verification are recorded below.

- HTTP 200; `analysis_status=complete`; one analysis round; 23 evidence packets;
  807 visible evidence rows; **142.62 seconds** total. This is one observed run.
- The exact selected URI set equals the two analyzed records; no extra change
  record was substituted. A_O's final consistency check passed, with no validator
  errors or early stop reasons.
- All 40 distinct row references in the result exist. Every affected-asset
  citation binds that asset's actual URI; no evidence packet was truncated.
- The result identifies both direct mutation targets and explicitly distinguishes
  four indirect graph relationships from established physical consequences.
  Their physical effects remain `NOT_ESTABLISHED`, and overall physical impact
  is `UNKNOWN`. Here “complete” means the bounded requested graph analysis
  completed; it does not mean physical outcomes have been proved.
- The browser shows OpenAI / `gpt-6-sol`, online local graph, exact selected
  changes and the completed result. Raw graph evidence is expandable after the
  analysis, and the row count uses typed packet metadata. The final presentation
  check replayed the captured real response once through a temporary local test
  server, avoiding a second paid inference call. That replay is not an additional
  model test and is not part of production behavior.

See the [audited compact response](verification-assets/live-summary.json) for
the actual answer, retrieval diagnostics, fixture hashes and citation audit;
the [browser screenshot](verification-assets/live-ui.png) records final display.
The full local response is retained in ignored `tmp/browser-live-analysis.json`.

The final text/code/generated-graph credential scan checked 153 files and found
no configured provider keys. Local Markdown links passed. Graphify was refreshed
with local extraction, without a labeling model call.

## Interpretation limits

No expert-validated expected impacts were supplied. Passing regression tests,
valid citations and a successful live smoke do **not** establish physical-impact
accuracy or prove that all relevant engineering dependencies are represented.
Explicit connectivity can be established while physical effects remain
`NOT_ESTABLISHED`. Missing essential evidence must remain visibly incomplete.
The source graph includes datatype/unit metadata, but labels and correspondences
alone do not justify a physical transfer function or unit conversion.

See [diagnosis and manuscript changes](IMPLEMENTATION_ALIGNMENT.md). The core
KG/agent approach can remain; the manuscript still needs implementation,
termination/uncertainty and evaluation revisions before its claims are supported.

## Cost observations before optimization (historical baseline)

The preceding live run was correctness-oriented and was not cost-optimized.
All three agent roles use the selected `gpt-6-sol` model. There were six top-level
agent invocations (planning, three query-generation calls, analysis, final
review); tool-driven analysis can contain additional provider requests.

Measured offline from source and the saved run, system prompts contain 45,033
characters (A_O), 44,110 (A_Q) and 45,453 (A_CIA). The evidence context contains
393,698 characters, across 23 packets, including 16 deterministic source-fact
packets. The full evidence context is sent to both analysis and final review;
tool round trips can carry its history again. These are character counts,
not token counts or billed usage. The original live logger did not preserve
provider usage, so an exact dollar total cannot be inferred from these logs.

An offline representation experiment retained all typed RDF terms and row
references, interning repeated terms and column headers: 91,599 characters
instead of 393,698 (76.7% fewer characters). At that point it had not been
integrated into production prompts; no token-cost or quality reduction is
claimed from that character-only measurement. The 16 source packets account
for 734 of 807 rows and most of the verbose context.

Priorities for a separate cost pass: collect actual usage per model call;
compact typed evidence while retaining local raw facts and citations; replace
long examples with concise role-specific schema; use deterministic retrieval
templates for recognized graph paths; reuse identical requests only when graph,
selected records, prompt/version and model settings match; bound output/reasoning
and retries; optionally route query/planning to a cheaper model while retaining
`gpt-6-sol` for CIA. Quality must be checked on the same fixed cases before
accepting savings. No further paid call was made for this cost investigation.

Official guidance: [cost optimization](https://developers.openai.com/api/docs/guides/cost-optimization),
[prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching),
and [GPT-6 Sol model/pricing](https://developers.openai.com/api/docs/models/gpt-6-sol).

## Implemented cost pass

The model remains `gpt-6-sol`; no cheaper model or lower reasoning setting was
substituted. Full source ontology constants and the original paper transcription
remain unchanged.

| Offline measurement on the same captured evidence | Before | After |
| --- | ---: | ---: |
| Evidence-context characters, all 807 typed rows | 393,698 | 245,472 |
| A_O system-prompt characters | 45,033 | 8,683 |
| A_Q system-prompt characters, including local schema-tool guidance | 44,110 | 8,125 |
| A_CIA system-prompt characters | 45,453 | 8,523 |

The evidence representation is about 38% smaller in characters, with exact
round-trip equivalence of rows and citations. This is not a billed-token or
monetary reduction estimate. All 734 selected-source rows remain in the current
standard-retrieval profile. That profile executes five graph queries and zero
model calls for initial retrieval; it contains 822 total rows and a 259,854-
character model evidence context. See [offline profile](verification-assets/cost-profile.json).

The implemented controls are documented in the [README](../README.md#cost-controls):
complete-result reuse tied to graph/analysis versions, local exact-query reuse,
per-actual-model-call usage and limits, compact dependency replies and on-demand
reference schema access. Full analysis/final review retain every evidence row;
no uncited facts are dropped to save tokens.

Final offline validation: **596 tests passed in 140.00 seconds, with 94% combined
branch-aware coverage** (2,376 statements, 932 branches). In addition to the
baseline checks, tests cover codec reversibility for RDF types/datatype/language,
ASK/empty/unbound/truncated states and requirements; unchanged valid/invalid
citation decisions; actual TTL scopes 1, 2, 3, 1+3 and reversed input order;
exact known connectivity and typed State/unit evidence; cache concurrency,
expiry, mutation invalidation and zero new calls; model/output/input budget
stops before execution; and complete rare-schema access without graph side effects.

JavaScript syntax, installed dependency consistency and whitespace checks pass.
The live result below is a limited integration check. Without an expert-labelled
evaluation set, these tests cannot establish statistical equivalence of physical
impact accuracy across all engineering requests.

The live quality probe exposed a sibling/parent interpretation error and an
unsupported severity assignment; final review correctly withheld completeness.
The generic fix makes hierarchy rows carry explicit subject/predicate/object
bindings, requires supported consequence/severity criteria, and allows the
existing final review call to propose a complete corrected interpretation.
Python rechecks schema, scope, source requirements and citations before accepting
it. A malformed, out-of-scope or unsupported correction remains incomplete.
No separate repair-model call is added. Regression tests cover those accept/
reject boundaries and shared-parent graphs independently of component names.

An integer-term dictionary/column-vector prototype achieved a larger character
reduction, but live quality probes showed it could confuse literal counts and
interface/owner roles. It was rejected despite exact software round trips. The
shipped representation keeps named variables and actual typed values inline,
shortening only declared URI namespaces. Tests explicitly preserve literal zero,
interface versus owner UUIDs, datatypes/languages and collision-safe full IRIs.
This readability tradeoff is intentional; 79% is not the shipped reduction.

Validator-added citation/scope errors in an otherwise sufficient model proposal
go to the existing final review rather than generating new graph queries. The
review may reassign citations using actual rows, but strict row existence, asset
URI binding, selected scope and source-gap checks remain unchanged. Genuine
missing facts retain the retrieval loop. Per-target interface/link coverage
reports explicit zeros, avoiding repeated retrieval of already established
negative facts. Exploratory live probes included incomplete/interrupted runs;
the final-request metrics below are not the total development-session bill.

Operation-specific `state_requirements` and `blocking_warnings` are exposed to
both analysis and review. DELETE has no replacement value; optional unresolved
old properties do not prevent a bounded target-removal/path answer unless the
user explicitly needs those values. PATCH/PUT still require old/new states and
POST requires its creation state. This is the repository's existing validation
policy made explicit to the models, not a relaxation of source checks.

### Final live acceptance and cache repeat

The final browser run used the same original request, real TTL union and
`gpt-6-sol`, with default reasoning unchanged. It completed in **71.61 seconds**,
one analysis round, **two actual model calls** (analysis and final review),
22 packets and 822 evidence rows. The final reviewer reported consistent with
no issues; no correction was needed. Physical severity remains UNKNOWN and
indirect physical effects remain NOT_ESTABLISHED. The answer distinguishes
shared-parent relationships, interfaces versus owners and explicit zero links.

The audit verified exact requested-record coverage, every one of 60 distinct
cited rows, each asset citation's actual URI membership, all 734 selected-source
rows, and absence of truncated packets. Repeating the identical request through
the browser returned a byte-equivalent impact object in **0.35 seconds**, with
**zero new model calls/tokens**. Cache expiry, mutation and changed-version
invalidation have separate offline tests.

Actual provider-reported usage for the accepted fresh request: 173,650 input,
4,871 output and 178,521 total tokens. Output includes 1,121 reasoning tokens;
input includes 173,644 cache-write tokens and no cache reads. These subset
counts must not be added again. The earlier verbose baseline did not record
usage, so no exact dollar-saving percentage is claimed.

See the [audited accepted response and usage](verification-assets/cost-live-summary.json),
[fresh-run UI](verification-assets/cost-live-fresh-ui.png) and
[zero-call cache UI](verification-assets/cost-live-cache-ui.png). The full raw
fresh/cached responses remain in ignored `tmp/cost-live-fresh.json` and
`tmp/cost-live-cached.json`. The process-local cache is warm in the running
localhost app; restarting the process clears it.
