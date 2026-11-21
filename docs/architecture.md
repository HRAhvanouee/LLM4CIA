# Application architecture

LLM4CIA analyzes engineering changes against a read-only RDF graph. The model
works with structured change records, observed bindings, and explicit
dependency relationships. The rendered result is a proposal for review.

## Request flow

1. The Flask application accepts a request, a provider and model selection,
   and optional change numbers and list URI.
2. The service resolves the requested change scope. AAS list numbering
   comes from explicit indices. The selected records contribute target and
   technical-state facts.
3. Standard queries retrieve direct facts and explicit relationship paths
   when targets are resolved. In other cases, a query specialist proposes
   bounded read-only SPARQL. Python validates the query before execution.
4. The impact agent analyzes the typed evidence and identifies remaining
   information gaps. The service can retrieve more evidence when another
   analysis round is available.
5. The service verifies exact record coverage and the existence and asset
   binding of cited rows. The orchestrator checks consistency. Gaps,
   truncation and budget exhaustion can produce an explicit incomplete result.

## Package boundaries

- `config.py` and `providers.py` load settings and select the provider.
- `changes.py`, `aas_vocab.py`, `selection.py` and `scope.py` resolve AAS
  records and their engineering change scope.
- `graph.py`, `graph_worker.py`, `query.py`, `retrieval.py`, `schema.py`
  and `ontology.py` manage graph access, SPARQL and vocabulary references.
- `agents.py`, `service.py` and `prompts.py` coordinate model calls and the
  bounded analysis loop.
- `context.py` and `evidence.py` encode typed bindings and check citations.
  `usage.py` and `cache.py` track provider usage and complete-result reuse.
- `presentation.py` and `web/` publish the selected result representation.
  `cli.py` starts the local web application.

RDFLib loads local Turtle graphs and executes short deterministic source
queries. Generated local SPARQL runs in an Oxigraph worker with a process
deadline. GraphDB is available for remote repositories.

## Resource limits and output

`MAX_MODEL_CALLS`, `MAX_OUTPUT_TOKENS`, and `MAX_INPUT_CHARACTERS` bound
model work. The character limit guards message volume. Use the returned
provider token usage to assess billed inference separately.

The in-memory cache reuses complete reviewed analyses for the same graph
revision, request scope, and analysis configuration. Remote graphs without
a revision token bypass the cache. `ANALYSIS_CACHE_SIZE=0` disables reuse.

Detailed evidence display is optional. The compact result skips formatting
the raw graph rows and retains the analysis and its completeness status.
The verified graph bindings and citations are used internally for review.

See the [implementation notes](IMPLEMENTATION_ALIGNMENT.md) for reasoning
about the graph model, source gaps and research limitations.
