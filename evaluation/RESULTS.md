# Scenario evaluation results

## Outcome

The frozen final cohort produced **3 complete bounded analyses, 1 incomplete
inference result, and 4 stops before inference**. This does not establish full
generality or engineering impact accuracy. The implementation, prompts,
runtime configuration, inputs and scoring rubric remained fixed through the
final cohort. This report describes that evaluated revision.

See the detailed [Persian report](REPORT_FA.md) and
[per-request costs](request-costs.json). The project archive retains the raw
final outcomes, independent grounding review and freeze record with their
original workstation-specific provenance.

## Dataset and method

The upstream snapshot is `fa8ed4612449c770a93780c3cac40a5fd742dc34`.
The versioned [manifest](scenarios.json) assigns
40 development cases and eight final cases, grouped before scenario inference.
The eight were EC14, EC19, EC28, EC32, EC34, EC39, EC44 and EC47.

All workbook descriptions were used as original requests: the 40 development
strings exactly match the spreadsheet; the final eight were read only after
freezing. The [workbook review](workbook-review.json) found one visible sheet,
actual data A1:D49, and four columns: Scenario, Textual Description, AAS File Name,
Expert. It contains input descriptions and attribution, without expected impacts,
hidden instructions or scoring answers. Record selection uses explicit source
indices; this is not a measured natural-language scope-selection benchmark.

Each case loads one AAS snapshot with the frozen AML and link sources. The
original EC fixture is not mixed with the replacement snapshot. Inference uses
`gpt-6-sol`, unchanged default reasoning, no result cache or retries, four actual
model calls maximum per case, 8,000 output tokens per request, and a 500,000
message-character guard. Input counting and the persistent monetary ledger
cover actual SDK/tool follow-up requests before dispatch.

## Offline and development findings

| Check | Result |
| --- | --- |
| Development source/selection compatibility | 40/40 readable; 57 record occurrences; exact explicit numbered selection and reversed selection in all 40 |
| Authoritative development source review | 10 confirmed-conflict cases; 16 warning cases; 23 with neither detected; sets overlap |
| Stable full preflight | 23 ready, 10 source-conflict stops, 7 source/adapter-incomplete stops; zero model calls |
| Prepared retrieval profile | 21 eligible cases, 105/105 queries successful, exact codec round trips, no truncated packets |
| Context guard | Default 300K fits 18/21 initially; benchmark 500K fits all 21 without omitting evidence |
| Final offline regression | 649 passed in 160.37 seconds; 94% combined branch-aware core coverage |
| Post-fix live development gate | 8/8 complete, exact coverage and valid citations, 16 requests; independent grounding review clear |

The first three live development probes returned incomplete results because a
HTTP/URN-only guard rejected actual local source record IRIs. Their six requests
and costs remain included. The contextual fix trusts only exact repository-selected
record identities and catalog members; arbitrary file assets and tool permissions
remain rejected. Synthetic full-service numbered and unnumbered regressions cover
this behavior. There was no case-specific URI rewrite or answer injection.

Other generic changes support native AAS 3.0 predicates, typed change-record
shape rather than a fixed submodel display name, rooted blank-node naming with
explicit ordering, optional prior states for POST, and reversible URN/encoded-IRI
namespace compaction. EC01 evidence decreased from 279,406 to 184,826 characters
while retaining all 566 rows exactly in the paired offline [comparison](context-size-comparison.json). This is a character measurement, not a
measured dollar-saving percentage.

The compatibility discovery sweep spanned development revisions; affected cases
were rechecked. The [offline summary](offline-results.json) retains report
fingerprints and execution distinctions. Local branch metadata has been
removed from this summary.

## Final cohort, once only

Frozen identity:
`5f84f1a6660e5f9c008097469dad3733ffa0c43b59c4a0176c2f9a6abfa00c87`.
The archived freeze record contains the runtime, source hashes, rubric hash and
development clearance. The final checks verified the 25 implementation source
hashes, runtime, manifest and source review. One canonical attempt registry consumed
all eight cases; output-directory or freeze changes cannot reset that cohort.

| Case | Observed result | Actual model requests | Interpretation |
| --- | --- | ---: | --- |
| EC14 | Incomplete after inference | 4 | Requested/state pipe conflicts with the explicit UUID target; the call limit also prevented final consistency review |
| EC19 | Stopped in preflight | 0 | New-entity POST has a valid new state and planned references; requiring an existing mutation target is an adapter coverage limitation, not inherently bad input |
| EC28 | Complete bounded analysis | 2 | Exact scope and grounded citations; physical effects remain unmeasured |
| EC32 | Stopped in preflight | 0 | New-entity target requirement plus two mismatched planned-relation identifiers |
| EC34 | Stopped in preflight | 0 | Current reader cannot establish the required state comparison; attribute-versus-element deletion scope is also ambiguous |
| EC39 | Complete bounded analysis | 2 | Exact scope and grounded citations; physical effects remain unmeasured |
| EC44 | Stopped in preflight | 0 | Required state reference omits a trailing space present in the source identifier; exact resolution fails |
| EC47 | Complete bounded analysis | 3 | Exact scope and grounded citations; physical effects remain unmeasured |

The independent [raw-input review](holdout-source-review.json) did not inspect
model results. The independent output review found all narrative references and
asset bindings valid in the four produced outputs, no serious unsupported physics
or execution claims, and explicit incompleteness for EC14. Neither review creates
expert impact answer labels. These are not eight successful engineering cases.

## Whole-set accounting

| Mutually exclusive observed category | Cases |
| --- | ---: |
| Complete, grounded live analyses: 8 development + 3 final | 11 |
| Offline-ready development inputs not selected for paid inference | 15 |
| Known development input conflicts blocked before inference | 10 |
| Source/adapter preflight stops: 7 development + 4 final | 11 |
| Incomplete after actual inference: EC14 | 1 |
| Total | 48 |

Only 12 distinct inputs reached the model. There were 15 inference attempts,
including the three repeated development probes, producing 33 actual provider
requests. Readiness is not correctness; preflight incompleteness is not always
invalid source data. For example, development EC35 has actual state data behind
an unsupported multi-key reference path, while EC33 contains ambiguous duplicate
metadata values. See [genericity review](genericity-review.json).

## Actual usage and conservative cost estimate

| Stage | Requests | Input tokens | Output tokens | Conservative USD bound |
| --- | ---: | ---: | ---: | ---: |
| Initial incomplete development probes | 6 | 364,080 | 13,604 | 1.150864000 |
| Eight post-fix development cases | 16 | 1,083,609 | 24,133 | 3.245387750 |
| Final cohort, including incomplete inference | 11 | 713,659 | 17,219 | 2.151971250 |
| Total | 33 | 2,161,348 | 54,956 | 6.548223000 |

There were also **33 free input-token counting requests**, for 66 OpenAI HTTP
requests in total. Local graph queries, mocked tests and internal review work
are not additional requests billed to this project's inference key.

The conservative mean per paid request is USD **0.198431**, minimum **0.0103565**,
maximum **0.350702**. A scenario commonly uses two requests, so a request price
must not be confused with a whole analysis price. All 33 usage records settled;
no uncertain reservations remain. The unused authorized balance is USD
**3.451777** and will not be spent on retuning the final cohort.

These are published-rate token-cost upper bounds, not invoices: every input
is conservatively priced at the applicable cache-write rate, output includes
reasoning, and a 10% regional margin is added. Pricing was checked on 2026-11-17
against the [official model pricing](https://developers.openai.com/api/docs/models/gpt-6-sol).
OpenAI documents the full request/token counter in its
[token-counting guide](https://developers.openai.com/api/docs/guides/token-counting)
and its [free-counter explanation](https://help.openai.com/en/articles/4936856-understanding-and-counting-tokens).
Cache and reasoning detail counts are subsets, not additional input/output.

## Generality and next evaluation

The reviewed production changes have no scenario-number, dataset-file,
plant-instance-name or instance-UUID dispatch. They use actual RDF types,
indices, key paths and trusted identities. Synthetic tests exercise unknown
submodel names, non-contiguous indices, reordered input, malformed references
and untrusted identity attempts. This supports structural independence from
case IDs; it does not establish complete operational or cross-plant generality.

Remaining limits include new-entity POST handling, multi-key state paths,
property-versus-element scope, the initial two-link retrieval horizon and the
four-call experiment budget. Engineering impact accuracy needs independent
expert reference annotations. The repository still does not apply engineering
changes to external tools.

The final eight are now consumed. Any subsequent code/prompt changes informed
by their outcomes require fresh independent final cases for another unbiased
evaluation. Future development can use the 40 development inputs to expand
operation/reference support and correct versioned input inconsistencies.
