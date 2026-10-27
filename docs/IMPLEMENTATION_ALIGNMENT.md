# Implementation diagnosis and paper alignment

The observed software defects can be corrected without replacing the paper's
central method of KG retrieval, specialized LLM agents, and iterative CIA.
The manuscript still needs its implementation description, scope, and evaluation
sections updated before its broader claims can be supported. Regression tests
establish software behavior; they do not establish scientific accuracy of LLM
engineering judgments.

## Diagnosed causes of poor answers

| Cause | Evidence in the previous implementation | Correction |
| --- | --- | --- |
| Requested changes were left to model interpretation | The original request was forwarded without deterministic record selection or a coverage check. RDF membership order does not identify change numbers. | Resolve one-based numbers against explicit `aas:index`, freeze the selected URI set, require per-record coverage, and reject absent or ambiguous numbering. Informational and unnumbered requests have a separate validated scope-resolution step. |
| AAS target representation was described incorrectly | The old ontology example treated `AMLElement/aas:value` as a direct AML target. In the supplied graph it is a Reference resource with ordered `aas:key`, `aas:keyType`, `aas:index`, and key values. | Resolve actual reference keys, match existing typed AML resources, and record the matching method. URI-fragment identity matching is explicit provenance, not inferred semantic equivalence. |
| Query handling could corrupt valid retrieval | SPARQL prologues were discarded; the active nested helper bypassed the top-level repair helper. Specialist validation could execute a query before the application executed it again. | Preserve custom namespaces and BASE, parse/validate read-only queries, execute once per attempt, and repair against the actual error with bounded attempts. |
| Legal UNION queries could still lose neighbors or evaluate expensive late joins | Live generated queries bound a target outside UNION, then used it in a branch FILTER/BIND; other queries joined the fixed target only after enumerating broad branches. | Validate branch-local expression scope and require local constant anchors for the local engine, returning a precise repair instruction before execution. Real graph regressions demonstrate the missing-neighbor error and its correction. |
| Evidence references were trusted as strings | A nonexistent `Q999:R999` could remain `CONFIRMED`. RDF term types and exact cited rows were not enforced. | Keep typed source rows, validate citation existence and asset URI membership, and downgrade unsupported claims. Dependencies retrieved during analysis enter the same evidence store. |
| The final result could omit newly fetched evidence | On the final iteration, additional data was retrieved without another analysis pass. Stagnation used only the number of missing items. | Reserve an analysis pass for every retrieval; report budget exhaustion; compare missing-task signatures rather than only their count. |
| Source-data omissions could appear complete | Truncation, incomplete reference paths, and missing technical states were not handled consistently. | Preserve complete returned evidence in bounded partitions, retain explicit uncertainty, compare typed states through structural paths, and distinguish blocking gaps from optional missing data. |
| AML retrieval assumptions did not match the serialized graph | InstanceHierarchy membership is flattened, `hasPart` also nests attributes, and numeric attribute literals can carry a separate declared datatype rather than an RDF numeric datatype. | Distinguish typed element hierarchy from attribute hierarchy, filter true roots by parent relationships, and compare numeric lexical values only with a recognized numeric declaration while retaining units. |
| Local joins could dominate latency and lacked an enforceable deadline | Valid generated RDFLib joins could exceed 15 seconds or run for minutes after the model call finished. | Execute generated queries with Oxigraph against the identical RDF snapshot in a terminable worker. Keep the deadline, explicit partial outcomes and query diagnostics. Captured valid queries ran in 0.000-0.022 seconds after a 0.262-second native snapshot load, excluding process startup; these are diagnostic timings, not a benchmark. |
| The orchestration agent did not perform the stated planning role | The LLM object named orchestrator had no delegation tools and was used for final prose only. | A_O now resolves scope/plans retrieval and checks final consistency; Python enforces the bounded execution and evidence rules. |

These are concrete implementation and prompt/data-contract problems. Their
existence does not show that GPT-5.5 is unsuitable. The previous system did not
provide a controlled baseline from which to attribute poor answers to model
capacity. Keep model/provider settings fixed when measuring the effect of these
corrections; compare models only after the data and algorithm contracts pass.

## Generic behavior and source-data limits

The application contains no special-case component names, sample record counts,
or target UUIDs. Synthetic tests vary list size, indices, ordering, operations,
references, and selection. Missing indices, duplicate indices, multiple lists,
unknown targets, malformed ordered keys, and unsupported anonymous traversal
are explicit uncertainty or validation failures.

State comparisons use AAS containment and `idShort`/indexed-list paths, preserving
RDF term types. A PATCH property missing from the changed-state representation
is not automatically interpreted as a deletion. No unit conversion or physical
dependency is inferred from an arbitrary label or numeric value.

The three checked-in Turtle files can be queried as a local union, without a
running GraphDB server. RDFLib loads the source files and handles short,
deterministic source queries; generated queries run through Oxigraph in an
isolated process against the same read-only snapshot. This optional local path
is distinct from experiments using the GraphDB adapter. The current union
contains 58,912 triples and 260 typed
AML InternalElements; the paper describes 259 elements. Reconcile the dataset
version and counting rule before reporting evaluation counts. In those fixtures,
change 1 is a PATCH with the technical
property `State` changing from `20.0` to `30.0`; change 3 is a DELETE with a
different target. The DELETE's current-state reference has no resolved technical
property leaves in the available graph. This is retained as an informational
gap, because its target and explicit dependencies can still be examined for a
DELETE. The same gap can be essential for a PATCH comparison.

An asset's presence in a cited row is a necessary provenance check, not proof
that the claimed physical impact follows from that row. Physical propagation
still requires adequate graph semantics and engineering validation. When the
graph lacks that evidence, an incomplete or explicitly uncertain answer is the
correct outcome.

All three supplied change records have explicitly empty `AMLRelationsList`
collections. Empty record-level relation lists do not imply disconnected AML
assets. Generic nonempty `RelationshipElement` endpoints (`aas:first` and
`aas:second`) and their Reference keys are traversed and tested separately.

## Alignment with Algorithm 1

| Paper responsibility | Current implementation |
| --- | --- |
| Preserve R, EC and metamodel context, steps 1-4 | `ChangeSelector`, `ChangeScopeResolver`, `AASChangeRepository`, role prompts and immutable per-request selected context |
| Generate, validate, execute and repair Q, steps 5-15 | `AgentTeam.retrieve`, `QueryProcessor`, `GraphDBClient` or `RDFLibGraphClient` |
| Construct the evidence-backed CIA context, steps 16-19 | `EvidenceStore`, typed source facts and `AgentTeam.analyze` |
| Retrieve missing information and refine I, steps 20-34 | `CIAService` with bounded rounds, task repetition controls and explicit stop reasons |
| Verify completeness and consistency, steps 35-36 | Citation/schema/scope checks plus A_O final review; incomplete results remain visibly incomplete in the UI |

## Cost-controlled implementation variant

The cost pass retains `gpt-6-sol` for all inference. Selected source facts are
represented as reversible named typed rows with shortened URI namespaces; full raw results remain available for
auditing. Both analysis and final consistency review still receive all recorded
evidence. Compact role prompts preserve scope, reference, datatype/unit,
operation and uncertainty contracts. The query role can retrieve complete named
sections from the original ontology as local documentation; those sections do
not create evidence citations.

For uniquely resolved change targets, Python now performs standard initial
retrieval of target facts, technical attributes, typed hierarchy and explicit
interface/link paths. A_O/A_Q remain responsible for semantic scope, unusual
information requests, failed standard retrievals and missing-evidence refinement;
A_O still performs final consistency review. This optimization must be described
as a control-flow variant, rather than claiming every initial query was generated
by an LLM. `STANDARD_RETRIEVAL=false` preserves agent-planned initial retrieval.

The manuscript should report model-call/output/input-message budgets, result
reuse policy and usage accounting when measuring cost/latency. Cache identities
include graph contents and analysis versions; remote graphs without reliable
revision tokens are uncached. Reaching a budget cannot certify a complete impact
analysis. Two-link initial retrieval is not a statement that all engineering
effects stop after two links. Actual invocation/token counts and quality must be
evaluated together; character reductions are not dollar savings measurements.

The application returns CIA output. It does not apply changes to external
engineering models or tools. Local graph readers are read-only, and generated
SPARQL cannot use updates, SERVICE, or FROM to access arbitrary datasets.

## What should change in the manuscript

1. **Retain the core KG-plus-agent concept and evidence loop.** The identified
   defects do not require a new research concept. Document deterministic scope
   resolution, typed reference handling, bounded query repair, evidence
   validation, and explicit incomplete outcomes as implementation safeguards.
   Algorithm 1 should explicitly define query/iteration budgets, termination
   after exhausted retrieval, and the difference between missing essential
   graph evidence and an honestly unknown physical consequence. Its current
   unqualified while-loop does not specify those failure outcomes.
2. **Correct and complete implementation details.** Describe the roles actually
   executed by A_O/A_Q/A_CIA, the Python controller, provider/model configuration,
   exact dependency versions, inference parameters, graph preparation, and
   selection numbering. Distinguish the optional local RDFLib/Oxigraph path
   used in this checkout from experiments performed against GraphDB.
3. **Align the claimed scope.** Statements that this checkout automatically
   applies validated changes or completes a closed-loop toolchain need an
   implemented and evaluated execution adapter, or must identify that step as
   external/future integration.
4. **Complete sections 3.3, 3.4, 5.4, 5.5, and 6-8.** The supplied manuscript
   leaves these empty or unfinished. Report measured results rather than
   treating the proposed evaluation as completed evidence.
5. **Evaluate answer quality separately from regression tests.** Use
   expert-validated affected assets, paths, and uncertainty for the proposed
   scenarios. Measure exact requested-record coverage, executable/semantically
   correct retrieval, unsupported-claim rate, asset precision/recall, repeated-run
   variance, latency, and inference usage. Hold the model fixed for algorithm
   and prompt ablations, then compare models with the same inputs and settings.

The source transcription in `LLM4CIA_PAPER.md` is preserved as a faithful copy;
this report is the implementation assessment, not a silent rewrite of the
authors' manuscript.

## Uncertainty is a valid result

A real graph neighbor with a verified citation can have an effect marked
`NOT_ESTABLISHED` when the graph does not encode process physics or propagation
rules. That is different from a nonexistent citation or unresolved change
target. The validator now accepts this bounded conclusion without generating
unfinishable retrieval tasks, while retaining model-reported essential missing
information and source/provenance failures. Exhausting a query's repair/time
budget returns a visibly partial analysis and stops retrying that exhausted
path. It does not authorize change execution or imply physical safety.

## Validation evidence

The offline suite covers configuration/provider switching, query parsing,
GraphDB adapter behavior, real and synthetic RDF, state/reference resolution,
selection, agent retries, typed evidence, the orchestration loop, HTTP contracts,
and browser asset syntax. A mocked-agent end-to-end test uses the actual Turtle
union through the real application and checks that only the requested changes
and their targets survive scope and citation validation.

Live model and browser smoke observations are recorded after the final run in
the accompanying [verification record](VERIFICATION.md). A small smoke run is a usability and
integration check, not a statistical evaluation of engineering correctness.

## Requested OpenAI model

The selected default is `gpt-6-sol`, as requested. Its availability was verified
against the project's OpenAI model listing, and a real Responses API function
call succeeded. OpenAI uses Responses for reasoning with tools; KI:connect
retains its existing Chat Completions-compatible transport. No temperature is
silently applied to reasoning models. See the official
[GPT-6 Sol model contract](https://developers.openai.com/api/docs/models/gpt-6-sol)
and [LangChain ChatOpenAI integration](https://docs.langchain.com/oss/python/integrations/chat/openai).
