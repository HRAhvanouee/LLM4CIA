# LLM4CIA architecture benchmark

**Prepared evidence**, **Find evidence** and **Discover target** use the same 10 original LLM4CIA development cases in separate experiments. The **Setup rehearsal** uses six synthetic cases to check the measurement and report workflow. The repository includes the benchmark, source inputs, tests and the [web report interface](report/index.html). Measured result exports are shared separately.

Generate the project fixtures and offline exports using the commands under [Reproduce](#reproduce), then open the web report in a browser. An offline view shows verified source counts and the planned runs. Model scores appear once measured data is available.

## Research questions

1. How does access to additional RDF evidence change the completeness of a topology screen for each workflow?
2. With the same authorized facts, how do one-shot, single-agent and multi-agent workflows compare on coverage, evidence validity, latency and provider usage?

## Experimental design

The main experiment crosses three workflows with two evidence conditions on each of 10 original development cases, producing 60 matched cells. Each case supplies its original change request, deterministically resolved target and facts from the selected AAS change records. The model receives no reference endpoints. The eight reserved original cases do not enter this benchmark. The cases were selected by source quality and diversity before the measured project run.

One benchmark run is one test case evaluated with one workflow and one graph setting. The workflows use one, two and three model requests per run respectively, so the 60-run plan uses 120 model requests when all cells complete. The free token counts used to enforce the budget are accounted for separately.

The cohort is **EC01, EC03, EC04, EC05, EC08, EC27, EC30, EC43, EC45 and EC48**. It covers four parameter, four structural and two composite scenarios, with 11 selected AAS records spanning PATCH, POST, PUT and DELETE. Source checks found 30 one-hop and 50 two-hop endpoints across seven connected targets. The other three targets have an empty neighborhood in the frozen source. AAS facts alone establish zero AML paths for the 80 endpoints. The AML evidence establishes all 80. The report shows these deterministic source counts separately from model scores.

| Workflow | Inference sequence | Requests per completed cell |
| --- | --- | --- |
| Direct LLM | One structured answer using the full authorized fact set | 1 |
| Single agent | The solver selects focus assets, the bounded lookup returns incident facts, and the same solver answers | 2 |
| Multi-agent | A coordinator plans, a retrieval specialist selects focus assets for the same lookup, and an impact specialist answers | 3 |

- **Local only** supplies the request, target and AAS change facts. The lookup searches those same local facts. Both arms share the target normalization performed in offline source preparation.
- **Local + KG** adds the case's projected and traceable AutomationML connections to the local facts. RDFLib reads the scoped graph and resolves the selected asset lookup. The same full set of authorized facts is available across the three workflows within each evidence condition.

The model is `gpt-6-sol` with low reasoning effort and a cap of 1,400 output tokens per request. All three workflows have the same rules, answer schema, resolved target and evidence permissions. The single- and multi-agent workflows receive their intermediate outputs as extra context. The call counts and specialized prompts are part of the workflow treatment. Case blocks rotate the order of the six cells. The benchmark models the three project roles in a controlled setting. The production `CIAService` uses a separate path with SPARQL generation, source adapters, additional retrieval and consistency validation.

The graph contrast evaluates **access to additional dependency evidence**. The condition changes the information available to every workflow. A follow-up experiment with equivalent facts in both a flat representation and an RDF representation would be needed to estimate an effect of representation alone. The benchmark sends all authorized facts to the final solver, so it also leaves open how architectures compare when retrieval must select a small subset of a large production graph.

## Project reference and scoring

An AutomationML `InternalLink` joins two typed interfaces. The projected `connected_to` fact connects their distinct typed asset owners and preserves the source interfaces and link IDs. A direct endpoint is one link away. An indirect endpoint has a shortest path of exactly two links. The source graph is the pre-change snapshot. This reference is a reproducible connectivity screen. Establishing physical or causal impact, direction of propagation or topology after a change requires additional evidence.

- **Exact match** requires the correct target and equality of the entire typed endpoint set. A matching empty set earns exact match. Declared completion and evidence validity are reported separately.
- **Precision, recall and F1** compare `(asset, kind)` pairs. The site displays means over scored cases. An exact empty-vs-empty set receives F1 of 1. Missing endpoints lower recall even when the model correctly declares insufficient evidence.
- **Evidence validity** requires the cited visible row IDs to establish the reported shortest path. The score is the share of proved claims. Cases with zero claims have no evidence rate.
- **Status** preserves the model's `complete` or `insufficient_evidence` declaration, plus the runner's scored, error, budget-blocked or pending execution outcome. Paired effect summaries use only cases scored under both conditions and display the denominator.
- **Latency** measures elapsed wall time per cell, including provider calls, exact input-token count requests, local evidence lookup and scoring. Local workload may affect latency. **Requests** counts inference calls. Token totals use provider usage. The cost figure is a conservative estimate using the maximum applicable input rate and a 10% processing margin. See the [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-6-sol#pricing).

The development set belongs to one engineering model. The matched observations describe these cases and one run per cell. Expert assessment of engineering consequences and generalization to other plants require fresh independent annotations and cases. The original scenario workbook supplies the request and category, and this benchmark derives topology references from source links.

## Find evidence experiment

The second experiment repeats the six settings on the exact same frozen cases and topology references. Every run starts with the change request, resolved target and local AAS facts. In the **With graph** settings, the model receives AML connections only through its lookup requests. The same case-scoped RDF store serves all three workflows. An exact asset identifier and a one- or two-hop radius select edges. Each page returns up to eight rows and a continuation offset. Each run has at most three graph lookups. The source scope uses the same case-specific AML rows approved for the prepared-evidence experiment.

| Workflow | With graph | Without graph |
| --- | --- | --- |
| Direct LLM | One model call plans a batch of lookups before any rows are returned. A second call answers from the returned rows. | One direct answer |
| Single agent | One role uses feedback to select up to three lookups or stop, then answers. | Local evidence preparation and answer |
| Multi-agent | A coordinator plans, a retrieval specialist has the same feedback and lookup budget, and an analyst answers. | Plan, local evidence check, and answer |

The final answers use the same topology, exact-match and citation scoring as Prepared evidence. **Evidence retrieval coverage** measures the share of reference endpoints supported by paths in the unique graph rows actually returned. Its mean uses the seven cases with one or more reference endpoints. Without graph, the positive endpoints have zero retrieval coverage. Graph lookup counts and the returned row IDs are saved beside every result. The run budget permits up to 170 model calls across the 60 cells, with free token-count calls accounted for separately.

The largest case scope has 19 approved graph rows. One batch of three two-hop pages can cover a case, so the benchmark measures these workflows on bounded neighborhoods. Larger graphs and tasks with unknown targets would test different retrieval challenges. The two experiments share final scoring, while their graph evidence delivery and model call sequences differ.

## Discover target experiment

The third experiment uses the same 10 cases and references. It withholds the normalized target field and masks the literal target identifier in the original request and retained AAS facts. The technical values and descriptive text remain available, along with unordered identifier fragments from the author's request as search clues. With graph, the model can search names and identifiers across every typed asset and traverse explicit links in the full frozen AML graph. The catalog contains 260 assets and 226 distinct asset pairs. Each search returns up to six named candidates and each neighbor page up to eight link rows. A workflow may make five tool actions per run, including both searches and link pages. Reference targets and endpoints are used for local scoring.

The graph-enabled Direct LLM makes one fixed plan containing a search and up to four prechosen candidate-rank link pages, then answers in a second model call. The two agent workflows can adapt their searches and link lookups to the returned results. The multi-agent workflow also includes planning by a separate role. The graph-free runs retain the one-, two- and three-call schedules. The entire plan permits up to 210 inference calls.

**Target accuracy** compares the final canonical identifier with the frozen target. **Target found by search** records whether the reference identifier appeared among the returned candidates. Evidence coverage and topology F1 retain their definitions from Find evidence. Every recorded search or link lookup is scoped to its own run. The tool provides bounded search results from the full catalog, including candidates outside the earlier case-specific graph views.

## Synthetic pilot

The pilot uses six authored fixtures across the same six configurations, for 36 cells. It exercises directed `depends_on` facts with an explicit two-hop propagation rule, including a true zero-impact case, cycles, alternative proofs and distractor relations. Local facts have complete proofs for 5 of 16 reference impacts. The full fact set supports all 16. The pilot and project benchmark answer different questions and are shown independently.

## Reproduce

Run these offline commands from the repository root, with the project dependencies installed:

```text
python -m benchmark.project_cases
python -m benchmark.runner --dataset project --export-offline
python -m benchmark.runner --dataset retrieval --export-offline
python -m benchmark.runner --dataset discovery --export-offline
python -m benchmark.runner --dataset pilot --export-offline
python -m pytest -q -k benchmark
```

`benchmark.project_cases` regenerates `benchmark/project_cases.json` and `benchmark/project_sources.json` from the bundled AutomationML graph, AAS inputs and frozen source review. Pass `--check` to verify a generated copy. Keep the generated fixtures local because provenance can include checkout paths. The runner validates the selected fixture and prints the freeze identity. `--export-offline` generates the local report's JSON and JavaScript data while preserving any measured exports already present. To serve the report locally, run `python -m http.server 8000 --bind 127.0.0.1 --directory benchmark` and open `/report/`.

`--live` explicitly enables paid requests. It requires a configured OpenAI key and the persistent local evaluation ledger for the study. The default shared cap is USD 10 and includes prior requests in that ledger. Set `--budget-cap-usd` to a different whole-dollar total when authorized for the study. Every request must pass exact input counting and have its maximum cost reserved before dispatch. The results JSON records the freeze hash, runtime versions, scores, usage, effective cap and outcomes. A local journal allows remaining cells to run under the same frozen configuration. Keep provider keys, ledgers, journals and results exports separate from the code repository.

Live retrieval and discovery require a measured Prepared evidence report for the same fixture. Discovery can supply bounded results from the full AML catalog in its graph-enabled calls. `--condition no_graph` and `--condition kg` can execute the two conditions in separate phases under the same frozen identity. The export shows completed and pending cells together. Timings from separately scheduled phases are descriptive wall times.
