# Graph Report - LLM4CIA  (2026-10-27)

## Corpus Check
- 58 files · ~96,876 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 9 file(s) not represented in the graph (top: (none) 3, .ttl 3, .example 1)

## Summary
- 939 nodes · 2315 edges · 35 communities (23 shown, 12 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 246 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `12938ca8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- CIAService
- test_web.py
- Implementation diagnosis and paper alignment
- test_agents.py
- RDFLibGraphClient
- agents.py
- EvidenceStore
- query.py
- graph.py
- test_service.py
- ModelProviderRegistry
- Agentic LLM-Driven Engineering Change Impact Analysis across Engineering Toolchains Using Semantic Knowledge Graphs
- ChangeScopeResolver
- app.js
- راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی
- LLM4CIA project context
- llm4cia
- test_usage.py
- test_prompts.py
- create_app
- Settings
- config.py
- test_ontology.py
- test_schema.py
- schema.py
- Response

## God Nodes (most connected - your core abstractions)
1. `RDFLibGraphClient` - 68 edges
2. `EvidenceStore` - 59 edges
3. `Settings` - 44 edges
4. `AASChangeRepository` - 42 edges
5. `team()` - 42 edges
6. `AgentTeam` - 35 edges
7. `CIAService` - 35 edges
8. `Graph` - 35 edges
9. `ModelProviderRegistry` - 34 edges
10. `make_service()` - 30 edges

## Surprising Connections (you probably didn't know these)
- `Current implementation` --references--> `CIAService`  [INFERRED]
  docs/PROJECT_CONTEXT.md → llm4cia/service.py
- `Alignment with Algorithm 1` --references--> `EvidenceStore`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/evidence.py
- `Alignment with Algorithm 1` --references--> `GraphDBClient`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/graph.py
- `Alignment with Algorithm 1` --references--> `QueryProcessor`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/query.py
- `Alignment with Algorithm 1` --references--> `ChangeScopeResolver`  [INFERRED]
  docs/IMPLEMENTATION_ALIGNMENT.md → llm4cia/scope.py

## Import Cycles
- None detected.

## Communities (35 total, 12 thin omitted)

### Community 0 - "CIAService"
Cohesion: 0.05
Nodes (24): analysis_version(), AnalysisCache, request_key(), ImpactPresenter, ChangeSelectionError, ChangeSelector, CIAService, _task_key() (+16 more)

### Community 1 - "test_web.py"
Cohesion: 0.08
Nodes (12): collaborators(), FakeGraph, FakeRegistry, FakeService, test_analyze_forwards_selected_provider_model_and_change_records(), test_analyze_requires_json_object(), test_changes_catalog_excludes_verbose_facts_and_needs_no_model(), test_early_budget_exhaustion_is_explicit_and_sanitized() (+4 more)

### Community 2 - "Implementation diagnosis and paper alignment"
Cohesion: 0.05
Nodes (37): Additional ontology examples to correct, Coverage compared with the paper, Findings, Initial LLM4CIA code review, Validation and limits, Cost-controlled implementation variant, Diagnosed causes of poor answers, Generic behavior and source-data limits (+29 more)

### Community 3 - "test_agents.py"
Cohesion: 0.08
Nodes (43): correction_impact(), Graph, ScriptedAgent, team(), test_actual_langchain_tool_followup_cannot_bypass_model_call_budget(), test_actual_local_schema_tool_followup_is_covered_by_same_call_budget(), test_adopted_correction_has_explicit_summary_and_next_review_resets_candidate(), test_agent_fallback_budget_stops_before_another_injected_agent_invocation() (+35 more)

### Community 4 - "RDFLibGraphClient"
Cohesion: 0.09
Nodes (34): Alignment with Algorithm 1, AASChangeRepository, ChangeSelectionError, _integer(), _iri(), _rows(), _state_differences(), _state_values() (+26 more)

### Community 5 - "agents.py"
Cohesion: 0.06
Nodes (23): _agent_factory(), AgentError, AgentTeam, _contains_result_slice(), _error_kind(), normalize_content(), parse_agent_json(), QuotaExceededError (+15 more)

### Community 6 - "EvidenceStore"
Cohesion: 0.07
Nodes (43): EvidenceContextCodec, EvidenceError, EvidenceStore, ImpactValidator, _result_rows(), assert_exact_rows(), legacy_context(), original_visible_rows() (+35 more)

### Community 7 - "query.py"
Cohesion: 0.07
Nodes (21): _constant_expression(), _definitions(), _expression_reads(), _local_anchors(), _mask_non_code(), _node_names(), QueryProcessor, QueryValidationError (+13 more)

### Community 8 - "graph.py"
Cohesion: 0.06
Nodes (25): _check_result(), GraphClient, GraphDBClient, GraphQueryError, GraphTimeoutError, _safe_endpoint(), run_query(), client() (+17 more)

### Community 9 - "test_service.py"
Cohesion: 0.09
Nodes (43): QueryGenerationError, complete(), incomplete(), make_service(), factory(), record(), Repository, Team (+35 more)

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
Cohesion: 0.08
Nodes (26): Table 2 و مشخصات بازتولید آزمایش, تطبیق با شمارهٔ گام‌های الگوریتم فعلی, راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی, متن پیشنهادی جایگزین کل Algorithm 1, ۱. تصمیم کلی و حدود استفاده, ۱۰. §3.3 — Query Generation Agent, ۱۱. §3.4 — Change Impact Analysis Agent, ۱۲. §4، Table 2 و Figure 2 — Implementation (+18 more)

### Community 23 - "test_usage.py"
Cohesion: 0.07
Nodes (27): invoke(), AgentBudgetExceededError, _count(), _first(), _mapping(), message_characters(), _message_usage(), ModelUsageCallback (+19 more)

### Community 25 - "test_prompts.py"
Cohesion: 0.15
Nodes (8): test_analysis_and_existing_review_share_edge_and_severity_interpretation_contract(), test_attribute_prompt_example_retains_lexical_value_type_unit_and_nested_attribute(), test_connectivity_prompt_example_follows_both_link_directions_and_typed_owners(), test_prompt_budget_keeps_full_reference_context_out_of_each_model_call(), test_prompt_examples_pass_the_production_query_guards(), test_readable_typed_bindings_and_uncertainty_contract_survive_prompt_reduction(), test_shared_parent_regression_distinguishes_one_edge_from_a_real_two_edge_path(), test_short_connectivity_example_agrees_with_raw_fixture_adjacency()

### Community 26 - "create_app"
Cohesion: 0.13
Nodes (12): _change_indices(), create_app(), analyze(), changes(), error(), health(), index(), providers() (+4 more)

### Community 27 - "Settings"
Cohesion: 0.14
Nodes (22): _boolean(), ConfigurationError, _http_url(), Settings, _timeout(), main(), settings(), test_cost_limits_load_without_switching_the_requested_model() (+14 more)

### Community 28 - "config.py"
Cohesion: 0.15
Nodes (4): _integer(), _provider(), ProviderSettings, test_provider_url_normalization_and_immutable_model_tuple()

### Community 29 - "test_ontology.py"
Cohesion: 0.18
Nodes (13): aml_example(), ec_example(), real_graph(), test_anchored_connectivity_examples_match_actual_link_ownership(), test_anchored_nested_attribute_example_distinguishes_attribute_containment(), test_complete_subtree_example_includes_root_and_descendants(), test_ec_current_state_example_reads_properties_after_reference_resolution(), test_ec_numbering_example_uses_explicit_aas_index() (+5 more)

### Community 30 - "test_schema.py"
Cohesion: 0.23
Nodes (7): lookup_schema(), test_every_reference_passage_remains_available_through_a_named_topic(), test_named_lookup_returns_complete_source_sections_within_reply_budget(), test_rare_classification_paths_and_file_reference_semantics_are_accessible(), test_retrieved_numeric_example_rejects_ambiguous_or_untyped_values_and_retains_units(), test_schema_lookup_has_no_graph_evidence_or_inference_side_effects(), test_unknown_or_invalid_input_returns_safe_catalog_without_echoing_input()

### Community 31 - "schema.py"
Cohesion: 0.24
Nodes (6): _between(), _catalog(), _headings(), SchemaTopic, _topics(), test_oversized_topic_requests_refinement_instead_of_cutting_a_query()

## Knowledge Gaps
- **82 isolated node(s):** `uiConfig`, `evidenceQueries`, `llm4cia`, `graphify`, `📄 Overview` (+77 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 297 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **12 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Alignment with Algorithm 1` connect `RDFLibGraphClient` to `CIAService`, `Implementation diagnosis and paper alignment`, `agents.py`, `EvidenceStore`, `query.py`, `graph.py`, `ChangeScopeResolver`?**
  _High betweenness centrality (0.136) - this node is a cross-community bridge._
- **Why does `Implementation diagnosis and paper alignment` connect `Implementation diagnosis and paper alignment` to `RDFLibGraphClient`?**
  _High betweenness centrality (0.124) - this node is a cross-community bridge._
- **Why does `CIAService` connect `CIAService` to `Implementation diagnosis and paper alignment`, `RDFLibGraphClient`, `agents.py`, `EvidenceStore`, `graph.py`, `test_service.py`, `ModelProviderRegistry`, `ChangeScopeResolver`, `create_app`, `Settings`, `config.py`?**
  _High betweenness centrality (0.122) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `RDFLibGraphClient` (e.g. with `Alignment with Algorithm 1` and `QueryProcessor`) actually correct?**
  _`RDFLibGraphClient` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Are the 15 inferred relationships involving `EvidenceStore` (e.g. with `Alignment with Algorithm 1` and `AgentTeam`) actually correct?**
  _`EvidenceStore` has 15 INFERRED edges - model-reasoned connections that need verification._
- **Are the 27 inferred relationships involving `Settings` (e.g. with `ModelProviderRegistry` and `CIAService`) actually correct?**
  _`Settings` has 27 INFERRED edges - model-reasoned connections that need verification._
- **Are the 8 inferred relationships involving `AASChangeRepository` (e.g. with `Alignment with Algorithm 1` and `GraphClient`) actually correct?**
  _`AASChangeRepository` has 8 INFERRED edges - model-reasoned connections that need verification._