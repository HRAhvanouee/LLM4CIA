# Graph Report - LLM4CIA  (2026-11-17)

## Corpus Check
- 79 files · ~134,472 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 9 file(s) not represented in the graph (top: (none) 3, .ttl 3, .example 1)

## Summary
- 1135 nodes · 2907 edges · 57 communities (40 shown, 17 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 299 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `fa8ed461`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ChangeSelector
- test_web.py
- Verification record — 2026-10-27
- test_agents.py
- RDFLibGraphClient
- AgentTeam
- EvidenceStore
- query.py
- agents.py
- test_service.py
- ModelProviderRegistry
- Agentic LLM-Driven Engineering Change Impact Analysis across Engineering Toolchains Using Semantic Knowledge Graphs
- ChangeScopeResolver
- app.js
- راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی
- LLM4CIA project context
- test_evaluation.py
- llm4cia
- UsageTracker
- test_ontology.py
- create_app
- Settings
- Scenario evaluation results
- evaluate_scenarios.py
- test_cache.py
- config.py
- DenyAsyncTransport
- evaluation_budget.py
- factory
- BudgetTransport
- RetryPolicy
- EvaluationInputError
- test_actual_langchain_tool_followup_cannot_bypass_model_call_budget
- CIAService
- Implementation diagnosis and paper alignment
- LLM4CIA project context
- ScriptedAgent
- 🔗  Engineering Change Impact Analysis with Knowledge Graphs and Agentic LLMs
- Scenario evaluation protocol
- Initial LLM4CIA code review
- factory
- execute_live
- test_retrieval.py
- graph.py
- request_key
- ImpactPresenter
- ۹. §3.2 و Algorithm 1 — Orchestration Agent
- ObservedAgentTeam
- test_actual_local_schema_tool_followup_is_covered_by_same_call_budget

## God Nodes (most connected - your core abstractions)
1. `RDFLibGraphClient` - 83 edges
2. `EvidenceStore` - 67 edges
3. `AASChangeRepository` - 57 edges
4. `Settings` - 51 edges
5. `team()` - 45 edges
6. `AgentTeam` - 40 edges
7. `CIAService` - 39 edges
8. `ModelProviderRegistry` - 38 edges
9. `Graph` - 37 edges
10. `main()` - 36 edges

## Surprising Connections (you probably didn't know these)
- `Current implementation` --references--> `CIAService`  [INFERRED]
  docs/PROJECT_CONTEXT.md → llm4cia/service.py
- `Alignment with Algorithm 1` --references--> `AASChangeRepository`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/changes.py
- `Alignment with Algorithm 1` --references--> `EvidenceStore`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/evidence.py
- `Alignment with Algorithm 1` --references--> `GraphDBClient`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/graph.py
- `Alignment with Algorithm 1` --references--> `RDFLibGraphClient`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/graph.py

## Import Cycles
- None detected.

## Communities (57 total, 17 thin omitted)

### Community 0 - "ChangeSelector"
Cohesion: 0.28
Nodes (6): ChangeSelectionError, ChangeSelector, test_ambiguous_or_invalid_selection_requires_explicit_input(), test_explicit_selection_overrides_natural_language_without_model_guessing(), test_invalid_api_selection_rejected(), test_selection_is_generic_and_keeps_engineering_values_out_of_scope()

### Community 1 - "test_web.py"
Cohesion: 0.08
Nodes (11): collaborators(), FakeGraph, FakeRegistry, FakeService, test_analyze_forwards_selected_provider_model_and_change_records(), test_analyze_requires_json_object(), test_changes_catalog_excludes_verbose_facts_and_needs_no_model(), test_invalid_requests_do_not_reach_service() (+3 more)

### Community 2 - "Verification record — 2026-10-27"
Cohesion: 0.22
Nodes (9): Cost observations before optimization (historical baseline), Data and local execution, Final live acceptance and cache repeat, Implemented cost pass, Interpretation limits, Live browser smoke, Offline regression suite, OpenAI and credential checks (+1 more)

### Community 3 - "test_agents.py"
Cohesion: 0.09
Nodes (43): correction_impact(), Graph, team(), test_adopted_correction_has_explicit_summary_and_next_review_resets_candidate(), test_agent_fallback_budget_stops_before_another_injected_agent_invocation(), test_analysis_sees_original_scope_and_records_dependencies_during_invocation(), test_complete_returned_rows_are_partitioned_without_hiding_evidence(), test_consistency_issues_are_exposed_to_service() (+35 more)

### Community 4 - "RDFLibGraphClient"
Cohesion: 0.08
Nodes (47): key_type(), path(), predicate_name(), AASChangeRepository, ChangeSelectionError, _integer(), _iri(), _rows() (+39 more)

### Community 5 - "AgentTeam"
Cohesion: 0.13
Nodes (7): Alignment with Algorithm 1, AgentError, AgentTeam, normalize_content(), parse_agent_json(), _valid_correction_candidate(), test_structured_text_blocks_are_read_without_stringifying_images()

### Community 6 - "EvidenceStore"
Cohesion: 0.06
Nodes (52): EvidenceContextCodec, EvidenceError, EvidenceStore, ImpactValidator, is_change_identifier(), is_resource_uri(), _result_rows(), assert_exact_rows() (+44 more)

### Community 7 - "query.py"
Cohesion: 0.07
Nodes (21): _constant_expression(), _definitions(), _expression_reads(), _local_anchors(), _mask_non_code(), _node_names(), QueryProcessor, QueryValidationError (+13 more)

### Community 8 - "agents.py"
Cohesion: 0.13
Nodes (8): _agent_factory(), _catalog_source_file_uris(), _contains_result_slice(), _error_kind(), QueryGenerationError, QuotaExceededError, RateLimitError, _is_source_file_iri()

### Community 9 - "test_service.py"
Cohesion: 0.09
Nodes (41): complete(), incomplete(), make_service(), factory(), record(), Repository, Team, test_complete_cache_hit_has_zero_new_model_usage_and_preserves_answer() (+33 more)

### Community 10 - "ModelProviderRegistry"
Cohesion: 0.12
Nodes (16): _chat_model(), _http_get(), ModelProviderRegistry, ProviderError, test_bad_model_listing_is_offline_and_secrets_are_not_echoed(), test_default_selection_does_not_leak_model_between_providers(), test_factory_error_does_not_expose_constructor_secrets(), test_list_shaped_ki_model_response_is_supported() (+8 more)

### Community 11 - "Agentic LLM-Driven Engineering Change Impact Analysis across Engineering Toolchains Using Semantic Knowledge Graphs"
Cohesion: 0.07
Nodes (29): 1. Introduction, 2.1. Engineering Changes in Industry 4.0, 2.2. Change Impact Analysis, 2.3. KG-based Representation of AAS & AML, 2.4. Collaborative Engineering in Factory-X, 2.5. Research Gap and Motivation, 2. Related Work, 3.1. KG-based Representation of Data (+21 more)

### Community 12 - "ChangeScopeResolver"
Cohesion: 0.17
Nodes (13): ChangeScopeResolver, Planner, records(), test_all_phrase_requires_bounded_nouns_and_no_exclusions(), test_explicit_all_selects_entire_catalog_without_planner(), test_explicit_numbers_preserve_preselected_records_without_planner(), test_informational_mode_does_not_force_catalog_into_cia(), test_invalid_or_ambiguous_planner_results_require_explicit_selection() (+5 more)

### Community 13 - "app.js"
Cohesion: 0.18
Nodes (21): changeProvider(), checkGraphDB(), checkModel(), clearQuerySelection(), copyQuery(), evidenceQueries, generateQuery(), parseChangeIndices() (+13 more)

### Community 14 - "راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی"
Cohesion: 0.09
Nodes (23): Table 2 و مشخصات بازتولید آزمایش, راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی, ۱. تصمیم کلی و حدود استفاده, ۱۰. §3.3 — Query Generation Agent, ۱۱. §3.4 — Change Impact Analysis Agent, ۱۲. §4، Table 2 و Figure 2 — Implementation, ۱۳. §5 و §5.1 — وضعیت ارزیابی و دادهٔ VERA, ۱۴. §5.2 — Evaluation Criteria and Methodology (+15 more)

### Community 15 - "LLM4CIA project context"
Cohesion: 0.50
Nodes (3): Frozen scenario evaluation, graphify, LLM4CIA project context

### Community 17 - "test_evaluation.py"
Cohesion: 0.16
Nodes (20): digest(), main(), save_usage(), runtime_identity(), write_json(), add_synthetic_workbook(), synthetic_workspace(), test_default_preflight_is_offline_and_uses_actual_metadata_index() (+12 more)

### Community 23 - "UsageTracker"
Cohesion: 0.07
Nodes (29): invoke(), AgentBudgetExceededError, _count(), _first(), _mapping(), message_characters(), _message_usage(), ModelUsageCallback (+21 more)

### Community 25 - "test_ontology.py"
Cohesion: 0.06
Nodes (32): _between(), _catalog(), _headings(), lookup_schema(), SchemaTopic, _topics(), aml_example(), ec_example() (+24 more)

### Community 26 - "create_app"
Cohesion: 0.15
Nodes (11): _change_indices(), create_app(), analyze(), changes(), error(), health(), index(), providers() (+3 more)

### Community 27 - "Settings"
Cohesion: 0.14
Nodes (22): _boolean(), ConfigurationError, _http_url(), _integer(), Settings, _timeout(), settings(), test_cost_limits_load_without_switching_the_requested_model() (+14 more)

### Community 28 - "Scenario evaluation results"
Cohesion: 0.12
Nodes (15): آیا راه‌حل برای همین کیس‌ها تنظیم شده است؟, داده، تقسیم و استقلال آزمون, دقیقاً چند درخواست و با چه هزینه‌ای؟, طبقه‌بندی تک‌تک ۴۸ سناریو, محدودیت باقی‌مانده و نتیجهٔ قابل‌اتکا, چه چیزی تغییر کرد، چرا و با چه شاهدی؟, گزارش نهایی ارزیابی LLM4CIA, Actual usage and conservative cost estimate (+7 more)

### Community 29 - "evaluate_scenarios.py"
Cohesion: 0.12
Nodes (8): canonical(), parser(), public_configuration(), reusable_result(), run_identity(), target_neighborhood(), validate_result(), test_result_validator_checks_real_uri_binding_not_just_reference_existence()

### Community 30 - "test_cache.py"
Cohesion: 0.27
Nodes (9): AnalysisCache, result(), test_cache_ttl_expiry_and_explicit_disable(), test_cached_snapshots_are_isolated_and_lru_is_bounded(), test_changed_snapshot_during_computation_is_not_persisted(), test_concurrent_identical_requests_share_one_computation(), compute(), test_failed_computation_is_retryable() (+1 more)

### Community 31 - "config.py"
Cohesion: 0.17
Nodes (4): _provider(), ProviderSettings, main(), test_provider_url_normalization_and_immutable_model_tuple()

### Community 33 - "evaluation_budget.py"
Cohesion: 0.15
Nodes (5): BudgetLedger, cost_bound(), EvaluationBudgetError, usd(), test_budget_prices_long_prompts_and_regional_margin_conservatively()

### Community 35 - "BudgetTransport"
Cohesion: 0.20
Nodes (11): BudgetTransport, payload(), response_body(), test_actual_langchain_sdk_tool_followup_passes_guard_each_time(), handler(), test_count_failure_and_unpriced_tools_never_dispatch_inference(), test_persistent_budget_denies_before_paid_transport(), handler() (+3 more)

### Community 37 - "RetryPolicy"
Cohesion: 0.27
Nodes (9): RetryPolicy, ProviderFailure, test_budget_error_is_not_retried_or_disguised_as_provider_failure(), test_exhausted_rate_limit_has_safe_error(), action(), test_quota_failure_is_immediate_and_never_sleeps(), action(), test_rate_limit_backoff_is_bounded_and_sleep_is_injectable() (+1 more)

### Community 38 - "EvaluationInputError"
Cohesion: 0.17
Nodes (8): checked_source(), EvaluationInputError, HoldoutAttempts, load_manifest(), load_source_review(), workbook_request(), workspace_path(), exclusive_file_lock()

### Community 41 - "Implementation diagnosis and paper alignment"
Cohesion: 0.25
Nodes (8): Cost-controlled implementation variant, Diagnosed causes of poor answers, Generic behavior and source-data limits, Implementation diagnosis and paper alignment, Requested OpenAI model, Uncertainty is a valid result, Validation evidence, What should change in the manuscript

### Community 42 - "LLM4CIA project context"
Cohesion: 0.25
Nodes (8): Agent responsibilities and workflow, Current implementation, Data and semantics, Evaluation described by the paper, Graphify, LLM4CIA project context, Purpose and research questions, Sources and how to use them

### Community 44 - "🔗  Engineering Change Impact Analysis with Knowledge Graphs and Agentic LLMs"
Cohesion: 0.25
Nodes (8): 📬 Contact, Cost controls, 🔗  Engineering Change Impact Analysis with Knowledge Graphs and Agentic LLMs, Frozen scenario evaluation, 📄 Overview, Project documentation, Run locally, Tests and architecture

### Community 46 - "Scenario evaluation protocol"
Cohesion: 0.33
Nodes (5): Final holdout, Fixed split and access, Offline work before paid execution, Scenario evaluation protocol, Scoring and evidence

### Community 47 - "Initial LLM4CIA code review"
Cohesion: 0.40
Nodes (5): Additional ontology examples to correct, Coverage compared with the paper, Findings, Initial LLM4CIA code review, Validation and limits

### Community 49 - "execute_live"
Cohesion: 0.25
Nodes (3): execute_live(), RecordedAgentTeam, close_disabled_async_client()

### Community 50 - "test_retrieval.py"
Cohesion: 0.31
Nodes (5): RetrievalTask, standard_plan(), test_shared_parent_does_not_create_a_fabricated_sibling_edge(), test_standard_queries_preserve_typed_paths_units_and_exact_scope(), test_unresolved_or_unsafe_scopes_retain_agent_fallback()

### Community 51 - "graph.py"
Cohesion: 0.06
Nodes (26): _check_result(), GraphClient, GraphDBClient, GraphQueryError, GraphTimeoutError, _safe_endpoint(), _skolemize_local_aas(), run_query() (+18 more)

### Community 52 - "request_key"
Cohesion: 0.28
Nodes (4): analysis_version(), request_key(), test_graph_mutation_with_equal_triple_count_invalidates_request_key(), key()

### Community 53 - "ImpactPresenter"
Cohesion: 0.47
Nodes (3): ImpactPresenter, test_empty_successful_presentation(), test_presentation_keeps_uncertainty_and_evidence_visible()

### Community 54 - "۹. §3.2 و Algorithm 1 — Orchestration Agent"
Cohesion: 0.67
Nodes (3): تطبیق با شمارهٔ گام‌های الگوریتم فعلی, متن پیشنهادی جایگزین کل Algorithm 1, ۹. §3.2 و Algorithm 1 — Orchestration Agent

## Knowledge Gaps
- **101 isolated node(s):** `uiConfig`, `evidenceQueries`, `llm4cia`, `Frozen scenario evaluation`, `graphify` (+96 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 361 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **17 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `RDFLibGraphClient` connect `RDFLibGraphClient` to `test_agents.py`, `AgentTeam`, `EvidenceStore`, `query.py`, `test_service.py`, `test_retrieval.py`, `graph.py`, `request_key`, `test_ontology.py`, `create_app`, `evaluate_scenarios.py`, `test_cache.py`, `config.py`?**
  _High betweenness centrality (0.135) - this node is a cross-community bridge._
- **Why does `CIAService` connect `CIAService` to `ChangeSelector`, `service.py`, `AgentTeam`, `RDFLibGraphClient`, `EvidenceStore`, `agents.py`, `test_service.py`, `LLM4CIA project context`, `ModelProviderRegistry`, `ChangeScopeResolver`, `execute_live`, `graph.py`, `ImpactPresenter`, `create_app`, `Settings`, `evaluate_scenarios.py`, `test_cache.py`, `config.py`?**
  _High betweenness centrality (0.095) - this node is a cross-community bridge._
- **Why does `Alignment with Algorithm 1` connect `AgentTeam` to `ChangeSelector`, `RDFLibGraphClient`, `EvidenceStore`, `query.py`, `CIAService`, `Implementation diagnosis and paper alignment`, `ChangeScopeResolver`, `graph.py`?**
  _High betweenness centrality (0.095) - this node is a cross-community bridge._
- **Are the 31 inferred relationships involving `RDFLibGraphClient` (e.g. with `Alignment with Algorithm 1` and `QueryProcessor`) actually correct?**
  _`RDFLibGraphClient` has 31 INFERRED edges - model-reasoned connections that need verification._
- **Are the 16 inferred relationships involving `EvidenceStore` (e.g. with `Alignment with Algorithm 1` and `AgentTeam`) actually correct?**
  _`EvidenceStore` has 16 INFERRED edges - model-reasoned connections that need verification._
- **Are the 9 inferred relationships involving `AASChangeRepository` (e.g. with `Alignment with Algorithm 1` and `GraphClient`) actually correct?**
  _`AASChangeRepository` has 9 INFERRED edges - model-reasoned connections that need verification._
- **Are the 32 inferred relationships involving `Settings` (e.g. with `ModelProviderRegistry` and `CIAService`) actually correct?**
  _`Settings` has 32 INFERRED edges - model-reasoned connections that need verification._