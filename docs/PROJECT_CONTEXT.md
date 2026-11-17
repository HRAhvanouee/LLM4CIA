# LLM4CIA project context

This repository explores engineering Change Impact Analysis (CIA) with a
semantic Knowledge Graph (KG) and cooperating LLM agents. The intended setting
is the Factory-X engineering toolchain, with formalized changes in the Asset
Administration Shell (AAS) and an engineering model in AutomationML (AML).

## Sources and how to use them

- [Complete paper in Markdown](LLM4CIA_PAPER.md): detailed, searchable source
  text, tables, algorithm, references, and figures.
- [Original paper](../LLM4CIA.pdf): *Agentic LLM-Driven Engineering Change Impact
  Analysis across Engineering Toolchains Using Semantic Knowledge Graphs*.
  It has 11 physical PDF pages, including a highlights sheet and a final figures
  sheet. Page references below refer to physical PDF pages.
- [Initial code review](CODE_REVIEW.md): implementation issues and review limits.
- [Manuscript revision guide](PAPER_REVISION_PLAN.md): section/page-specific
  changes and proposed English text, with evaluation-dependent claims kept
  separate from implemented method descriptions.

Context recorded on 2026-10-27 from the local paper and repository baseline
`1c575e5`. Treat the paper as design intent and the current source as evidence
of implemented behavior. Update these notes when either source changes.

Source PDF SHA256:
`41bc826513ad2576deb9df4bdacb06fca041db669ad25397f74eba9a998932ed`.

## Purpose and research questions

Engineering changes can propagate across connected components, disciplines,
and tools. The framework aims to identify affected artifacts and explicit
dependency paths before validated changes are executed, while retaining
traceability to engineering data.

The paper asks how agentic LLMs support engineering experts in KG-driven CIA
and how a KG semantic backbone improves the effectiveness of that analysis
(PDF pages 2-3).

## Data and semantics

The paper defines a unified graph (PDF pages 6-7):

`KG = KG_AML union KG_AAS union KG_links`

- `KG_AML`: AML engineering structure mapped to OWL/RDF with `aml2owl` and RML.
- `KG_AAS`: formalized engineering changes mapped with `py-aas-rdf`, following
  the AAS 3.0 RDF representation.
- `KG_links`: explicit correspondences connecting the two representations.

The graph is stored in GraphDB and queried with SPARQL. AML semantics include
instantiated `InternalElement` objects, reusable `SystemUnitClass` types,
attributes, interfaces, hierarchy, constraints, and links between interfaces.
An interface and the engineering object that owns it are distinct resources.

`Ontology.py` supplies three prompt contexts:

- `AML_ONTOLOGY_CONTEXT`: AML classes, properties, paths, and query examples.
- `EC_ONTOLOGY_CONTEXT`: the `DeterministicEngineeringChange` AAS submodel.
  Records specify `DELETE`, `PATCH`, `PUT`, or `POST`, a target `AMLElement`,
  current/changed technical data, and optional affected relations. These details
  come from the code's ontology context.
- `KG_LINKS_ONTOLOGY_CONTEXT`: `ex:refersToAMLElement` and `ex:matchMethod`
  connect AAS-side resources to AML resources. A similar label alone is not a
  verified dependency, and an AAS-side resource is not necessarily a Submodel.

Preserve the distinction between identifiers, literal values, resource URIs,
types, instances, and explicit cross-model correspondences.

## Agent responsibilities and workflow

The paper's Figure 1 and Algorithm 1 describe three roles (PDF pages 6-8):

1. **Orchestration agent, A_O:** preserve the request and change context,
   determine information needs, delegate queries and analysis, and control the
   evidence loop.
2. **Query generation agent, A_Q:** generate schema-aware SPARQL, validate and
   repair it, and retrieve evidence from the KG.
3. **Impact analysis agent, A_CIA:** analyze the request and retrieved evidence,
   identify direct/indirect effects, and request specific missing information.

The intended loop is request -> initial KG retrieval -> impact analysis ->
additional retrieval if needed -> refined analysis -> completeness and
consistency check -> result. New evidence must be considered by the analysis
before it is presented as supporting the final result.

The code expresses conservative evidence statuses as `CONFIRMED`, `SUPPORTED`,
`DERIVED`, and `NOT_ESTABLISHED`, with per-asset evidence references. These are
application conventions; their enforcement needs the fixes identified in the
initial review.

## Current implementation

The application was refactored on `codex/project-context-review` after fetching
the Turtle fixtures at baseline `12938ca`. `LLM4CIAN.py` is a thin launcher and
compatibility function. The `llm4cia` package now separates:

- immutable environment settings and a provider registry for KI:connect/OpenAI;
- SPARQL validation and GraphDB/local Turtle readers;
- deterministic AAS record selection, reference resolution and typed state deltas;
- scoped agents, typed evidence validation and bounded orchestration;
- presentation, Flask routes, templates, and browser assets.

`CIAService` controls request-local state. A_O resolves unnumbered scope/plans
retrieval and checks final consistency. A_Q generates queries that Python
validates/executes/repairs; A_CIA analyzes evidence and may inspect dependencies.
Every requested change must appear in validated per-record coverage. Evidence
must be analyzed before the returned result can cite it as part of that run.

- Read-only graph tools return source rows with `Qn:Rn` references.
- Routes include `/`, `/analyze`, `/health`, `/graphdb-status`, and
  `/model-status`, plus `/providers` and `/changes`. Direct startup binds to
  `127.0.0.1:1992` without debug mode or automatic browser windows.
- Default GraphDB endpoint: `http://localhost:7200/repositories/test`.
- `GRAPH_FILES` selects the union of local Turtle sources instead of GraphDB.
- Local source loading/deterministic queries use RDFLib; generated SPARQL runs
  through Oxigraph on the same snapshot in a terminable process with a deadline.
- `ChatOpenAI` uses the selected provider's separate base URL, key and model.
- The requested OpenAI default is `gpt-6-sol`, using Responses API tool calling;
  KI:connect retains its compatible Chat Completions transport and own models.
- `.env` < `.env.local` < process environment controls settings; real keys are
  excluded from version control. Provider/model switching is available in the UI.
- Cost controls preserve the same model: lossless named typed evidence rows with
  abbreviated URI namespaces, short
  role prompts and on-demand local schema access; standard initial paths for
  resolved targets avoid query/planning inference. A_O/A_Q remain available for
  scope, missing facts, fallback retrieval and final consistency review.
- Complete reviewed results are reused only for the same graph contents,
  request/selection and analysis configuration. Request-local callbacks record
  actual model usage and enforce call, output and message-character budgets.
- Selected context exposes operation-specific state requirements and distinguishes
  blocking gaps from optional warnings. DELETE has no replacement value; missing
  prior values are essential only when required by the user's actual question.

See [implementation diagnosis and paper alignment](IMPLEMENTATION_ALIGNMENT.md)
for the root causes, remediation, and required manuscript updates. The original
review remains a historical baseline, rather than a list of current open bugs.

The repository does not currently include the AML/AAS conversion pipeline
or an adapter that applies engineering changes
to external models or tools. Its observable application scope is CIA and
presentation of results. Do not claim that the broader closed-loop execution
described by the paper is complete here.

On 2026-11-17, the local working branch was fast-forwarded to upstream main
`fa8ed4612449c770a93780c3cac40a5fd742dc34`. This added
`RDF-based EC Senarios/EC01.ttl` through `EC48.ttl` and `Applied_ECs.xlsx`.
`evaluation/scenarios.json` now freezes their hashes and a 40/8 development/final
split. See `evaluation/PROTOCOL.md` and the holdout instructions in `AGENTS.md`.
The workbook supplies input descriptions, categories and author attribution,
without expert expected impact answers. Development EC01 is an AAS-only snapshot,
so the new scenario inputs must be combined with a frozen AML model and validated
reference handling; they are not self-contained AML/AAS/link unions. The new
scenario vocabulary differs from the original three-record EC fixture.

The local reader now interprets the native AAS 3.0 class-specific predicates
and explicit typed change-record shape. It preserves source predicates and
literal values; local blank-node naming uses reproducible rooted paths and
explicit indices, leaving ambiguous branches unresolved. Required-state
validation distinguishes an optional prior state for POST from required PATCH
or PUT prior/new states. Reversible namespace compaction also handles URNs and
percent-encoded source-IRI namespaces without decoding source identities.

`scripts/evaluate_scenarios.py` provides separate offline preflight and explicit
live stages. It freezes input/configuration/code/runtime identities, requires a
complete development source review, and protects the final cohort against
reruns or changes between final cases. Live evaluation uses one persistent
USD 10 budget ledger with an exact free input-token count and a reservation
before every actual inference request. Unknown usage stops further execution.
These are evaluation controls; they do not supply missing expert impact labels.

The 2026-11-17 evaluation is recorded in `evaluation/RESULTS.md` and the Persian
`evaluation/REPORT_FA.md`. After the generic source/identity fixes, 649 offline
tests passed with 94% combined branch-aware core coverage. Eight selected
development cases returned complete, citation-valid bounded analyses. The
unchanged final cohort returned three complete analyses, one incomplete result
with a target contradiction and call-budget stop, and four preflight stops.
Not every stop was bad data: new-entity POST and multi-key state references
remain adapter coverage limitations. All 48 inputs were checked offline, but
only 12 distinct inputs reached live inference. The final eight are now consumed;
do not use them as fresh unseen tests after further tuning. Actual recorded
provider usage was 33 inference requests, with a conservative total cost bound
of USD 6.548223 rather than an invoice or a measured accuracy result.

## Evaluation described by the paper

PDF pages 8-9 describe the VERA chemical pilot plant: 8 tanks, 70 sensors,
80 actuators, and an AML model with 259 `InternalElement` objects.

There are three scenario conditions with 16 cases each (48 total): parameter
modification, structural modification, and composite/interdependent changes.
The methodology distinguishes SPARQL correctness from the quality of the
natural-language impact analysis, proposing an independent LLM judge for
queries and human evaluation for analysis.

The implementation section reports GraphDB 11.4, LangChain 1.2.17, and
temperature 0 for its experiments. Table 2 lists GPT-5.5, GPT-OSS-120B,
Qwen3-27B, and Mistral Small 4. These are statements in the supplied paper,
not verified measurements or dependency pins for this checkout.

The supplied PDF is a draft: sections 3.3 and 3.4 are empty; sections 5.4 and
5.5 are unfinished; sections 6-8 do not provide substantive results,
discussion, or conclusions. Do not invent accuracy, speed, or effort-reduction
numbers or treat the described evaluation as demonstrated results.

## Graphify

Graphify is installed for this repository through `.codex/` and `AGENTS.md`.
The initial `graphify-out/graph.json` indexes Python code with local AST
extraction. It does not index the paper or this Markdown context. Use the
Markdown sources directly for research/design questions.

Useful commands from the repository root:

```powershell
graphify query "run_llm4cia build_agent_team execute_graphdb_query"
graphify explain "run_llm4cia"
graphify update .
graphify hook status
```

For a clean code-only rebuild without an external model call:

```powershell
graphify extract . --code-only --no-cluster --max-workers 1
graphify cluster-only . --no-label
```

Git hooks refresh code structure after commits and checkouts. Changes to the
paper or research notes require updating the Markdown context separately.
