(() => {
  'use strict';

  const architectures = new Map([
    ['direct', 'Direct LLM'],
    ['single', 'Single agent'],
    ['multi', 'Multi-agent'],
  ]);
  const conditions = new Map([['no_graph', 'Without'], ['kg', 'With']]);
  const outcomeLabels = {
    scored: 'Scored',
    error: 'Error',
    budget_blocked: 'Budget blocked',
    not_run: 'Not run',
  };
  const selectedStudy = new URLSearchParams(window.location.search).get('study');
  const isPilot = selectedStudy === 'pilot';
  const isRetrieval = selectedStudy === 'retrieval';
  const isDiscovery = selectedStudy === 'discovery';
  const measuresRetrieval = isRetrieval || isDiscovery;
  const scoreName = isPilot ? 'Impact F1' : 'Topology F1';
  const itemName = isPilot ? 'asset–impact pair' : 'asset–distance pair';
  const scopeName = isPilot ? 'impact' : 'endpoint';
  const metrics = {
    f1: {name: scoreName, description: `${scoreName} balances precision and recall for the expected set of ${itemName}s. An empty answer earns full credit when its reference set is empty.`},
    target_correct: {name: 'target accuracy', description: 'Target accuracy is the share of scored cases where the final answer gives the exact canonical ID of the changed asset.'},
    exact_match: {name: 'exact-match rate', description: `Exact match requires the correct target and the complete set of ${itemName}s.`},
    precision: {name: `${scopeName} precision`, description: `Precision measures the share of predicted ${itemName}s in the reference set.`},
    recall: {name: `${scopeName} recall`, description: `Recall measures the share of reference ${itemName}s recovered.`},
    evidence_valid_rate: {name: 'evidence validity', description: `Evidence validity measures whether predicted ${scopeName}s cite visible facts that establish the claimed path. Cases without predictions have no proof rate.`},
    retrieval_recall: {name: 'evidence retrieval coverage', description: 'Evidence retrieval coverage is the share of reference endpoints whose paths can be established from the graph rows the model retrieved. The mean includes scored cases with one or more reference endpoints. Without graph access, coverage is zero on these cases.'},
  };
  const preparedResults = window.CIA_BENCHMARK;
  const retrievalResults = window.CIA_BENCHMARK_RETRIEVAL;
  const discoveryResults = window.CIA_BENCHMARK_DISCOVERY;
  const datasets = new Map([['project', preparedResults], ['retrieval', retrievalResults], ['discovery', discoveryResults], ['pilot', window.CIA_BENCHMARK_PILOT]]);
  const expectedDataset = datasets.has(selectedStudy) ? selectedStudy : 'project';
  const source = datasets.get(expectedDataset);
  const dataAvailable = validDataset(source, expectedDataset);
  const study = dataAvailable ? source.study || {} : {};
  const cases = dataAvailable ? source.cases : [];
  const runs = dataAvailable ? source.runs : [];
  const aggregates = dataAvailable ? source.aggregates : [];
  const caseCount = Number.isInteger(study.case_count) ? study.case_count : (isPilot ? 6 : 10);
  const plannedRuns = caseCount * architectures.size * conditions.size;
  const caseById = new Map(cases.map(entry => [entry.id, entry]));
  const runKey = (caseId, architecture, condition) => JSON.stringify([caseId, architecture, condition]);
  const runByConfiguration = new Map(runs.map(run => [runKey(run.case_id, run.architecture, run.condition), run]));
  const missing = '—';

  const byId = id => document.getElementById(id);
  const percentage = new Intl.NumberFormat('en', {style: 'percent', maximumFractionDigits: 1});
  const seconds = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
  const dollars = new Intl.NumberFormat('en', {
    style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 4,
  });
  const integer = new Intl.NumberFormat('en');
  const formatRate = rate => Number.isFinite(rate) ? percentage.format(rate) : missing;
  const formatSeconds = value => Number.isFinite(value) ? `${seconds.format(value)} s` : missing;
  const formatCost = value => Number.isFinite(value) ? dollars.format(value) : missing;
  const formatInteger = value => Number.isFinite(value) ? integer.format(value) : missing;
  const formatToolCounts = (searches, lookups) => Number.isFinite(searches) || Number.isFinite(lookups)
    ? `${formatInteger(searches)} / ${formatInteger(lookups)}` : missing;

  function validDataset(data, dataset) {
    return data?.schema_version === 1 && (data.study?.dataset ?? 'pilot') === dataset
      && Array.isArray(data.runs) && Array.isArray(data.cases) && Array.isArray(data.aggregates);
  }

  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value !== null && value !== undefined) element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  function cell(row, value, className) {
    const element = node('td', value, className);
    row.append(element);
    return element;
  }

  function rowHeader(row, value) {
    const header = node('th', value);
    header.scope = 'row';
    row.append(header);
    return header;
  }

  function graphCell(row, condition) {
    const type = condition === 'kg' ? 'graph-chip graph-on' : 'graph-chip';
    cell(row).append(node('span', conditions.get(condition) ?? missing, type));
  }

  function formatDelta(delta) {
    if (!Number.isFinite(delta)) return 'No pair';
    const rounded = Math.round(delta * 1000) / 10;
    if (rounded === 0) return '0 pp';
    return `${rounded > 0 ? '+' : '−'}${Math.abs(rounded)} pp`;
  }

  function fillDatasetCopy() {
    if (measuresRetrieval) {
      const option = byId('retrieval-metric');
      option.hidden = false;
      option.disabled = false;
      for (const id of ['aggregate-lookups', 'aggregate-coverage', 'case-lookups', 'case-coverage']) byId(id).hidden = false;
    }
    if (isDiscovery) {
      document.title = 'Discover target | LLM4CIA Architecture Benchmark';
      byId('prepared-study').removeAttribute('aria-current');
      byId('discovery-study').setAttribute('aria-current', 'page');
      byId('download-data').href = 'discovery-results.json';
      byId('title').textContent = 'Discover target';
      byId('study-subtitle').textContent = 'On the same 10 project tests, the workflows infer the changed asset from descriptive clues and recover its one- and two-hop connections.';
      byId('design-evidence').textContent = 'Both settings mask the exact canonical target identifier throughout the request and retained AAS facts. Models receive the original descriptive text, technical values, and unordered identifier fragments from the author as clues. With graph access, models can search the full typed AutomationML catalog and follow link evidence around candidates.';
      byId('direct-approach').textContent = 'One fixed search and lookup plan';
      byId('single-approach').textContent = 'One role with up to five tool actions';
      byId('multi-approach').textContent = 'Three roles with up to five tool actions';
      byId('request-plan-verb').textContent = 'allows up to';
      byId('method-direct').textContent = 'With graph access, one call plans a catalog search and up to four link lookups, choosing candidate ranks in advance. The workflow runs that plan, then requests the final answer.';
      byId('method-single').textContent = 'With graph access, one role can adapt across up to five tool actions, choosing between catalog search and link lookups before answering.';
      byId('method-multi').textContent = 'With graph access, a planner provides a plan, a retrieval specialist can adapt across the same five tool actions, and an analyzer writes the final answer.';
      byId('method-shared').textContent = 'All three approaches share the model, the masked inputs and clue fragments, and the scoring rules. The graph-enabled approaches use the same catalog.';
      byId('method-local').textContent = 'Uses the masked request, retained AAS facts, and unordered fragments of the author’s asset naming. The resolved target is withheld.';
      byId('method-graph').textContent = 'Adds access to a typed AutomationML asset catalog and bounded lookups of links between assets. The model sees results from its own tool actions.';
      byId('method-evidence-scope').textContent = 'Without graph access, the approaches use one, two, and three model requests respectively. All three experiments share the same project cases and topology reference.';
      byId('method-scores').textContent = 'Target accuracy requires the exact final canonical ID. Target found in search means that ID appeared among returned candidates. Topology F1 compares asset–distance pairs. Evidence retrieval coverage measures whether returned rows establish paths to reference endpoints.';
      byId('source-availability').textContent = 'Endpoints with a provable path in the source snapshots';
      const option = byId('target-metric');
      option.hidden = false;
      option.disabled = false;
      byId('metric').value = 'target_correct';
      for (const id of ['aggregate-lookups', 'case-lookups']) byId(id).textContent = 'Searches / link lookups';
      for (const id of ['aggregate-target', 'case-target']) byId(id).hidden = false;
      byId('case-target').textContent = 'Final target';
      const catalog = study.configuration?.graph_catalog;
      if (Number.isInteger(catalog?.assets) && Number.isInteger(catalog?.links)) {
        const summary = byId('graph-catalog');
        summary.textContent = `The graph catalog contains ${formatInteger(catalog.assets)} typed assets and ${formatInteger(catalog.links)} links.`;
        if (catalog.source_sha256) summary.title = `Source SHA-256 ${catalog.source_sha256}`;
        summary.hidden = false;
      }
      return;
    }
    if (isRetrieval) {
      document.title = 'Find evidence | LLM4CIA Architecture Benchmark';
      byId('prepared-study').removeAttribute('aria-current');
      byId('retrieval-study').setAttribute('aria-current', 'page');
      byId('download-data').href = 'retrieval-results.json';
      byId('title').textContent = 'Find evidence';
      byId('study-subtitle').textContent = 'On the same 10 project tests, models start with AAS change facts and can discover AutomationML connections through bounded graph lookups.';
      byId('design-evidence').textContent = 'Both columns start with the change request and AAS change facts. In the With graph column, models see AutomationML rows only after a lookup.';
      byId('direct-approach').textContent = 'One batch lookup with graph';
      byId('single-approach').textContent = 'One role with up to three lookups';
      byId('multi-approach').textContent = 'Three roles with up to three lookups';
      byId('request-plan-verb').textContent = 'allows up to';
      byId('method-direct').textContent = 'With graph access, the model specifies one batch lookup and receives the returned rows in a fixed final answer call.';
      byId('method-single').textContent = 'With graph access, one role can make up to three lookups, using the results of each lookup to choose the next one before answering.';
      byId('method-multi').textContent = 'With graph access, a planner provides a plan, a retrieval specialist can make up to three adaptive lookups, and an analyzer answers using the returned rows.';
      byId('method-graph').textContent = 'The model accesses scoped AutomationML RDF relationships only through lookups during the run.';
      byId('method-evidence-scope').textContent = 'Without graph access, the workflows use the same one-, two-, and three-request design as the Prepared evidence experiment. The two experiments use the same project cases and topology reference.';
      byId('metric').value = 'retrieval_recall';
      return;
    }
    if (!isPilot) return;
    byId('project-return').hidden = false;
    byId('pilot-note').hidden = true;
    byId('project-studies').hidden = true;
    byId('download-data').href = 'pilot-results.json';
    byId('title').textContent = 'Synthetic pilot';
    byId('study-kicker').textContent = 'Workflow rehearsal';
    byId('study-subtitle').textContent = 'Six made-up examples rehearse the three approaches on simple one- and two-hop dependencies. This pilot has its own set of 36 runs.';
    byId('design-evidence').textContent = 'Both columns receive the change request and local facts. The With graph column also receives made-up dependency links.';
    byId('study-probes').textContent = 'Synthetic engineering change probes';
    for (const id of ['f1-option', 'aggregate-f1', 'case-f1']) byId(id).textContent = scoreName;
    byId('precision-option').textContent = 'Impact precision';
    byId('recall-option').textContent = 'Impact recall';
    byId('case-count-label').textContent = 'Impact counts';
    byId('method-local').textContent = 'Uses the synthetic change request, resolved target, and local facts.';
    byId('method-graph').textContent = 'Adds scoped synthetic RDF relationship evidence to the same starting input.';
    byId('method-reference').textContent = 'Each probe defines a target and explicit dependencies. One-hop consumers count as direct impacts and two-hop consumers as indirect, using the shortest dependency path.';
    byId('method-scores').textContent = 'Impact F1 compares asset–impact pairs. Exact match also requires the correct change target. Evidence validity checks whether cited visible facts establish the claimed path.';
    byId('method-limits').textContent = 'The pilot covers authored parameter, structural, and composite changes. The scores apply to the explicit dependency rule in these probes. Expert assessment of engineering consequences and generalization to real plants require separate studies.';
  }

  function fillStudySummary() {
    if (!dataAvailable) return;
    const scored = runs.filter(run => run.outcome === 'scored').length;
    const modeLabel = study.mode === 'live' ? 'Live results' : 'Waiting for online runs';
    byId('study-status').textContent = `${modeLabel} · ${scored}/${plannedRuns} scored`;
    byId('study-model').textContent = study.model || missing;
    const caseSetLabel = isPilot ? 'synthetic change probes' : 'LLM4CIA development cases';
    byId('study-probes').textContent = `${caseCount} ${caseSetLabel}`;

    const metadata = [];
    const generatedAt = new Date(study.generated_at);
    if (study.generated_at && Number.isFinite(generatedAt.valueOf())) {
      const date = new Intl.DateTimeFormat('en-GB', {dateStyle: 'medium', timeZone: 'UTC'});
      metadata.push(`Data generated ${date.format(generatedAt)} UTC`);
    }
    if (typeof study.fixture_sha256 === 'string' && study.fixture_sha256) {
      metadata.push(`Fixture SHA-256 ${study.fixture_sha256.slice(0, 12)}…`);
      byId('provenance').title = study.fixture_sha256;
    }
    byId('provenance').textContent = metadata.join(' · ') || 'Run provenance is included in the data download.';
  }

  function storedCost(value) {
    return formatCost(typeof value === 'string' && value.trim() ? Number(value) : value);
  }

  function fillExecutionSummary() {
    if (isPilot || study.mode !== 'live') return;
    const scored = runs.filter(run => run.outcome === 'scored').length;
    const status = `${scored} of ${plannedRuns} runs scored.`;
    const reason = typeof study.stop_reason === 'string' ? study.stop_reason.trim() : '';
    byId('execution-status').textContent = reason
      ? `Execution stopped. ${status} ${reason}`
      : `${scored < plannedRuns ? 'Partial results. ' : ''}${status}`;

    const requestCounts = runs.map(run => run.requests).filter(Number.isFinite);
    const costs = runs.map(run => run.cost_upper_bound_usd).filter(Number.isFinite);
    const requestTotal = requestCounts.reduce((sum, count) => sum + count, 0);
    const incompleteRequests = requestCounts.length !== runs.length;
    const incompleteCost = costs.length !== runs.length;
    byId('execution-requests').textContent = `${incompleteRequests ? 'At least ' : ''}${formatInteger(requestTotal)}`;
    byId('execution-cost').textContent = incompleteCost ? 'Unavailable' : formatCost(costs.reduce((sum, cost) => sum + cost, 0));
    const budget = study.shared_budget;
    const cap = storedCost(budget?.cap_usd);
    const remaining = storedCost(budget?.remaining_usd);
    byId('execution-committed').textContent = storedCost(budget?.committed_or_reserved_usd);
    byId('execution-remaining').textContent = cap === missing || remaining === missing ? remaining : `${remaining} of ${cap}`;
    const notes = byId('execution-incomplete');
    notes.textContent = [
      incompleteRequests ? 'Some run request counts are missing, so the displayed count is a minimum.' : '',
      incompleteCost ? 'A project cost upper bound requires cost data from every run.' : '',
    ].filter(Boolean).join(' ');
    notes.hidden = notes.textContent.length === 0;
    byId('execution-summary').hidden = false;
  }

  function renderDesignMatrix() {
    byId('shared-tests').textContent = `${caseCount} shared tests`;
    byId('planned-runs').textContent = `${plannedRuns} benchmark runs`;
    const callsPerRun = study.configuration?.calls_per_cell || {direct: 1, single: 2, multi: 3};
    const graphLimits = {retrieval: {direct: 2, single: 4, multi: 5}, discovery: {direct: 2, single: 6, multi: 7}};
    const defaultLimits = {no_graph: callsPerRun, kg: graphLimits[expectedDataset] ?? callsPerRun};
    const limits = study.configuration?.max_requests_per_cell ?? defaultLimits;
    const requestLimit = (architecture, condition) => limits[condition]?.[architecture] ?? defaultLimits[condition][architecture];
    const plannedRequests = [...conditions.keys()].reduce((total, condition) => total
      + [...architectures.keys()].reduce((sum, architecture) => sum + requestLimit(architecture, condition), 0), 0) * caseCount;
    byId('planned-requests').textContent = `${plannedRequests} model requests`;
    for (const [architecture, name] of architectures) {
      for (const [condition, label] of conditions) {
        const entry = aggregates.find(item => item.architecture === architecture && item.condition === condition);
        const planned = entry?.planned ?? caseCount;
        const count = `${planned} tests`;
        const progress = `${entry?.scored ?? 0} of ${planned} scored`;
        const metricValue = isDiscovery ? entry?.target_accuracy : entry?.mean_f1;
        const metricLabel = isDiscovery ? 'Target accuracy' : `Mean ${scoreName}`;
        const mean = Number.isFinite(metricValue) ? `${metricLabel} ${formatRate(metricValue)}` : '';
        const maxRequests = requestLimit(architecture, condition);
        const requestNote = measuresRetrieval ? `${condition === 'kg' && architecture !== 'direct' ? 'Up to ' : ''}${maxRequests} ${maxRequests === 1 ? 'request' : 'requests'} per run` : '';
        const link = byId(`matrix-${architecture}-${condition}`);
        link.replaceChildren(node('strong', count), node('span', progress));
        if (mean) link.append(node('span', mean, 'matrix-score'));
        if (requestNote) link.append(node('span', requestNote));
        link.setAttribute('aria-label', [`View ${name} ${label.toLowerCase()} graph`, count, progress, mean, requestNote].filter(Boolean).join(', '));
        link.addEventListener('click', event => {
          if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
          byId('architecture-filter').value = architecture;
          byId('evidence-filter').value = condition;
          byId('outcome-filter').value = 'all';
          renderCases();
        });
      }
    }
  }

  function getMetric(run, metric) {
    if (run?.outcome !== 'scored') return null;
    if (metric === 'retrieval_recall' && !(run.retrieval?.reference_endpoints > 0)) return null;
    const value = metric === 'retrieval_recall' ? run.retrieval?.proof_recall : run.score?.[metric];
    if ((metric === 'exact_match' || metric === 'target_correct') && typeof value === 'boolean') return Number(value);
    return Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
  }

  function fillOverview() {
    const metric = isDiscovery ? 'target_correct' : 'f1';
    const matched = cases.map(info => {
      const cells = runs.filter(run => run.case_id === info.id);
      if (cells.length !== architectures.size * conditions.size || cells.some(run => getMetric(run, metric) === null)) return null;
      return [...conditions.keys()].map(condition => cells.filter(run => run.condition === condition)
        .reduce((sum, run) => sum + getMetric(run, metric), 0) / architectures.size);
    }).filter(Boolean);
    if (!matched.length) return;
    const without = matched.reduce((sum, pair) => sum + pair[0], 0) / matched.length;
    const withGraph = matched.reduce((sum, pair) => sum + pair[1], 0) / matched.length;
    const overview = byId('hero-result');
    overview.textContent = `${isDiscovery ? 'Target accuracy' : scoreName} across workflows · ${formatRate(without)} local only · ${formatRate(withGraph)} with graph · ${matched.length} matched cases`;
    overview.hidden = false;
  }

  function matchedComparison(runSets, metric) {
    const setsByCase = runSets.map(set => new Map(set.map(run => [run.case_id, run])));
    const matched = [...setsByCase[0].keys()].flatMap(caseId => {
      const scores = setsByCase.map(set => getMetric(set.get(caseId), metric));
      return scores.includes(null) ? [] : [{scores, caseId}];
    });
    const n = matched.length;
    const means = runSets.map((_, index) => n ? matched.reduce((total, entry) => total + entry.scores[index], 0) / n : null);
    const ids = matched.map(entry => entry.caseId).sort().join(', ');
    const delta = n ? means.at(-1) - means.at(-2) : null;
    return {n, means, delta, ids};
  }

  function chartTrack(value, className, name) {
    const track = node('div', null, 'chart-track');
    const plot = node('div', null, 'chart-plot');
    plot.setAttribute('aria-hidden', 'true');
    if (value === null) {
      plot.append(node('div', null, 'chart-empty'));
    } else {
      const fill = node('span', null, `chart-fill ${className}`);
      fill.style.width = percentage.format(value);
      plot.append(fill);
    }
    const label = node('span', null, value === null ? 'chart-value missing' : 'chart-value');
    const number = value === null ? 'No paired score' : formatRate(value);
    label.append(node('span', `${name}, ${number}`, 'sr-only'));
    const visibleNumber = node('span', formatRate(value));
    visibleNumber.setAttribute('aria-hidden', 'true');
    label.append(visibleNumber);
    track.append(plot, label);
    return track;
  }

  function chartRow(name, comparison, series, differenceLabel) {
    const row = node('div', null, 'chart-row');
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', name);
    const heading = node('div', null, 'chart-heading');
    const size = comparison.n === 1 ? '1 matched case' : `${comparison.n} matched cases`;
    const nLabel = node('p', size, 'chart-n');
    if (comparison.ids) nLabel.title = comparison.ids;
    heading.append(node('p', name, 'chart-name'), nLabel);
    const bars = node('div', null, 'chart-bars');
    series.forEach(({color, label}, index) => bars.append(chartTrack(comparison.means[index], color, label)));
    const rounded = comparison.n ? Math.round(comparison.delta * 1000) : 0;
    const delta = node('p', formatDelta(comparison.delta), 'delta');
    if (rounded < 0) delta.classList.add('negative');
    if (rounded === 0) delta.classList.add('neutral');
    delta.setAttribute('aria-label', `${differenceLabel}, ${formatDelta(comparison.delta).replace('pp', 'percentage points')}`);
    row.append(heading, bars, delta);
    return row;
  }

  function renderExperimentComparison() {
    const hasRetrieval = validDataset(retrievalResults, 'retrieval');
    if (isPilot || (!measuresRetrieval && !hasRetrieval)) return;
    const prepared = validDataset(preparedResults, 'project') ? preparedResults.runs : [];
    const retrieved = hasRetrieval ? retrievalResults.runs : [];
    const runSets = [prepared, retrieved];
    const series = [
      {color: 'prepared', label: 'Prepared evidence with graph'},
      {color: 'retrieval', label: 'Find evidence with graph'},
    ];
    let differenceLabel = 'Find evidence minus Prepared evidence';
    if (isDiscovery) {
      runSets.push(validDataset(discoveryResults, 'discovery') ? discoveryResults.runs : []);
      series.push({color: 'discovery', label: 'Discover target with graph'});
      differenceLabel = 'Discover target minus Find evidence';
      byId('discovery-series').hidden = false;
      byId('experiment-title').textContent = 'Topology F1 across all three experiments';
      byId('experiment-intro').textContent = 'All three bars use graph access and the same jointly scored cases for each approach.';
    }
    const chart = byId('experiment-chart');
    let hasPairs = false;
    for (const [architecture, name] of architectures) {
      const matchesArm = run => run.architecture === architecture && run.condition === 'kg';
      const comparison = matchedComparison(runSets.map(set => set.filter(matchesArm)), 'f1');
      hasPairs ||= comparison.n > 0;
      chart.append(chartRow(name, comparison, series, differenceLabel));
    }
    byId('experiment-note').textContent = hasPairs
      ? `Difference = ${differenceLabel}, in percentage points (pp).`
      : `Matched scores appear when the same case is scored with graph access in ${isDiscovery ? 'all three' : 'both'} experiments.`;
    byId('experiment-comparison').hidden = false;
  }

  function fillSourceAudit() {
    if (isPilot || !cases.length || cases.some(info => !info.source_audit)) return;
    const section = byId('source-audit');
    const tbody = byId('source-rows');
    const totals = {direct_endpoints: 0, indirect_endpoints: 0, local_provable: 0, kg_provable: 0};
    for (const info of cases) {
      const counts = info.source_audit;
      const row = node('tr');
      rowHeader(row, `${info.id} · ${info.title}`);
      cell(row, info.category);
      for (const key of ['local_rows', 'graph_rows', 'direct_endpoints', 'indirect_endpoints']) {
        cell(row, formatInteger(counts[key]), 'numeric');
      }
      for (const key of Object.keys(totals)) totals[key] += counts[key];
      tbody.append(row);
    }
    const expected = totals.direct_endpoints + totals.indirect_endpoints;
    const coverage = [
      ['Local AAS facts', 'no-graph', totals.local_provable],
      ['Local AAS + AML graph', 'kg', totals.kg_provable],
    ];
    for (const [name, style, supported] of coverage) {
      const line = node('div', null, 'source-line');
      const track = chartTrack(expected ? supported / expected : null, style, name);
      const value = track.querySelector('.chart-value');
      value.textContent = `${formatInteger(supported)} / ${formatInteger(expected)}`;
      line.append(node('span', name), track);
      byId('source-bars').append(line);
    }
    const auditNote = isDiscovery
      ? 'These counts come from source snapshots. Model retrieval coverage uses only evidence returned during a run.'
      : 'Counts come from deterministic checks of source evidence. Model scores appear in the paired comparison.';
    byId('source-note').textContent = `${formatInteger(totals.direct_endpoints)} one-hop and ${formatInteger(totals.indirect_endpoints)} two-hop endpoints. ${auditNote}`;
    byId('source-audit-title').textContent = `The ${cases.length} selected project cases`;
    section.hidden = false;
  }

  function updateFinding(rows, metric) {
    const label = byId('finding-label');
    const content = byId('finding-text');
    const scored = rows.filter(entry => entry.n > 0);
    if (scored.length === 0) {
      if (isDiscovery && runs.some(run => run.outcome === 'scored')) {
        const results = node('a', 'Quality and execution');
        results.href = '#configurations';
        label.textContent = 'Paired comparison pending';
        content.replaceChildren('A graph difference requires scores for the same case under both graph settings. See ', results, ' for scores already measured under each setting.');
        return;
      }
      label.textContent = 'Paired results unavailable';
      content.textContent = 'An architecture needs a score for the same case in both evidence conditions before a difference can be shown.';
      return;
    }
    const change = Math.max(...scored.map(row => Math.abs(Math.round(row.delta * 1000))));
    if (change === 0) {
      label.textContent = 'Equal means at shown precision';
      content.textContent = `The mean ${metrics[metric].name} is the same with and without graph evidence in each available paired comparison.`;
      return;
    }
    const leaders = scored.filter(row => Math.abs(Math.round(row.delta * 1000)) === change);
    const changes = leaders.map(row => `${row.name} ${formatDelta(row.delta)} (n = ${row.n})`);
    const comparisonNote = new Set(scored.map(row => row.ids)).size > 1
      ? ' The matched case sets differ across architectures.' : '';
    label.textContent = 'Largest observed graph difference';
    content.textContent = `For ${metrics[metric].name}, the largest absolute ${changes.length === 1 ? 'change was' : 'changes were'} ${changes.join(' and ')}.${comparisonNote}`;
  }

  function renderChart() {
    const metric = byId('metric').value;
    const chart = byId('paired-chart');
    const summaries = [];
    chart.replaceChildren();
    for (const [architecture, name] of architectures) {
      const candidates = runs.filter(run => run.architecture === architecture);
      const comparison = matchedComparison([...conditions.keys()].map(condition =>
        candidates.filter(run => run.condition === condition)), metric);
      summaries.push({...comparison, name});
      chart.append(chartRow(name, comparison, [
        {color: 'no-graph', label: 'Without graph evidence'},
        {color: 'kg', label: 'With graph evidence'},
      ], 'Graph difference'));
    }
    byId('metric-description').textContent = `${metrics[metric].description} Differences are shown in percentage points (pp).`;
    updateFinding(summaries, metric);
    const architectureResults = renderArchitectureCharts(metric);
    summarizeArchitectures(architectureResults, metric);
  }

  function renderArchitectureCharts(metric) {
    const area = byId('architecture-charts');
    const summaries = [];
    area.replaceChildren();
    for (const [condition, label] of conditions) {
      const commonCases = cases.flatMap(entry => {
        const scores = Array.from(architectures.keys(), architecture =>
          getMetric(runByConfiguration.get(runKey(entry.id, architecture, condition)), metric));
        return scores.includes(null) ? [] : [{id: entry.id, scores}];
      });
      const n = commonCases.length;
      const panel = node('div', null, 'panel architecture-panel');
      panel.append(node('h4', `${label} graph evidence`));
      const count = n === 1 ? '1 common case' : `${n} common cases`;
      const description = node('p', `${count} · mean ${metrics[metric].name}`, 'architecture-meta');
      if (n) description.title = commonCases.map(entry => entry.id).join(', ');
      panel.append(description);
      const means = new Map();
      for (const [architecture, name] of architectures) {
        const mean = n ? commonCases.reduce((total, entry) => total + entry.scores[means.size], 0) / n : null;
        means.set(architecture, mean);
        const bar = node('div', null, 'architecture-bar');
        bar.append(node('span', name), chartTrack(mean, architecture, 'Mean score'));
        panel.append(bar);
      }
      area.append(panel);
      if (n) summaries.push({condition, n, means});
    }
    return summaries;
  }

  function summarizeArchitectures(summaries, metric) {
    const finding = byId('architecture-finding');
    finding.hidden = true;
    const winners = summaries.flatMap(summary => {
      const leaders = Array.from(summary.means.entries()).sort((a, b) => b[1] - a[1]);
      if (formatRate(leaders[0][1]) === formatRate(leaders[1][1])) return [];
      return [{...summary, leader: leaders[0][0], mean: leaders[0][1]}];
    });
    if (winners.length !== 2) return;
    const [local, graph] = winners;
    const localName = architectures.get(local.leader);
    const graphName = architectures.get(graph.leader);
    const sharedLeader = local.leader === graph.leader;
    const name = metrics[metric].name;
    const aggregate = aggregates.find(entry => entry.architecture === graph.leader && entry.condition === 'kg' && entry.scored === graph.n);
    const latency = formatSeconds(aggregate?.mean_latency_seconds);
    const graphResult = `${formatRate(graph.mean)} with graph evidence${latency === missing ? '' : ` at ${latency} mean latency`}`;
    finding.textContent = sharedLeader
      ? `${graphName} led on matched cases in both evidence conditions, with mean ${name} of ${formatRate(local.mean)} without graph evidence and ${graphResult}.`
      : `${localName} led without graph evidence (${formatRate(local.mean)} mean ${name}). ${graphName} led at ${graphResult}.`;
    finding.hidden = false;
  }

  function renderAggregates() {
    const tbody = byId('configuration-rows');
    for (const [architecture, name] of architectures) {
      for (const condition of conditions.keys()) {
        const entry = aggregates.find(item => item.architecture === architecture && item.condition === condition);
        const row = node('tr');
        rowHeader(row, name);
        graphCell(row, condition);
        cell(row, entry ? `${entry.scored} / ${entry.planned}` : missing, 'numeric');
        cell(row, formatRate(entry?.mean_f1), 'numeric score-cell');
        cell(row, formatRate(entry?.exact_rate), 'numeric');
        cell(row, formatSeconds(entry?.mean_latency_seconds), 'numeric');
        cell(row, formatInteger(entry?.total_requests), 'numeric');
        cell(row, formatCost(entry?.total_cost_upper_bound_usd), 'numeric');
        if (measuresRetrieval) {
          const tools = isDiscovery ? formatToolCounts(entry?.total_search_calls, entry?.total_lookup_calls) : formatInteger(entry?.total_lookup_calls);
          cell(row, tools, 'numeric');
          cell(row, formatRate(entry?.mean_retrieval_recall), 'numeric');
        }
        if (isDiscovery) {
          const target = cell(row, formatRate(entry?.target_accuracy), 'numeric score-cell');
          if (condition === 'kg' && Number.isFinite(entry?.mean_target_discovery_rate)) {
            target.append(node('span', `Found in search ${formatRate(entry.mean_target_discovery_rate)}`, 'subline'));
          }
        }
        tbody.append(row);
      }
    }
  }

  function runDetails(run, row) {
    const outcome = Object.hasOwn(outcomeLabels, run.outcome) ? run.outcome : 'not_run';
    const column = cell(row);
    column.append(node('span', outcomeLabels[outcome], `status-text ${outcome}`));
    if (outcome === 'scored' && run.score?.status === 'insufficient_evidence') {
      column.append(node('span', 'Evidence gap reported', 'subline'));
    }
    if (run.error) {
      const details = node('details');
      details.append(node('summary', 'Details'), node('p', run.error));
      column.append(details);
    }
  }

  function renderCases() {
    const architecture = byId('architecture-filter').value;
    const evidence = byId('evidence-filter').value;
    const outcome = byId('outcome-filter').value;
    const visibleRuns = runs.filter(run => (architecture === 'all' || architecture === run.architecture)
      && (evidence === 'all' || evidence === run.condition) && (outcome === 'all' || outcome === run.outcome));
    const tbody = byId('case-rows');
    tbody.replaceChildren();
    for (const run of visibleRuns) {
      const info = caseById.get(run.case_id);
      const row = node('tr');
      const header = rowHeader(row, `${run.case_id}${info?.title ? ` · ${info.title}` : ''}`);
      if (info?.category) header.append(node('span', info.category, 'subline'));
      cell(row, architectures.get(run.architecture) ?? missing);
      graphCell(row, run.condition);
      runDetails(run, row);
      const scored = run.outcome === 'scored' ? run.score : null;
      cell(row, formatRate(scored?.f1), 'numeric score-cell');
      const impactCounts = scored ? `${formatInteger(scored.predicted_count)} / ${formatInteger(scored.expected_count)}` : missing;
      const counts = cell(row, impactCounts, 'numeric');
      if (scored) counts.append(node('span', 'predicted / expected', 'subline'));
      cell(row, formatInteger(run.requests), 'numeric');
      cell(row, formatSeconds(run.latency_seconds), 'numeric');
      if (measuresRetrieval) {
        const tools = isDiscovery ? formatToolCounts(run.retrieval?.searches, run.retrieval?.lookups) : formatInteger(run.retrieval?.lookups);
        const lookup = cell(row, tools, 'numeric');
        if (run.condition === 'kg' && Number.isFinite(run.retrieval?.unique_graph_rows)) {
          lookup.append(node('span', `${formatInteger(run.retrieval.unique_graph_rows)} distinct graph rows`, 'subline'));
        }
        const rate = getMetric(run, 'retrieval_recall');
        const coverage = cell(row, formatRate(rate), 'numeric');
        if (rate !== null && Number.isFinite(run.retrieval.covered_endpoints)) {
          coverage.append(node('span', `${formatInteger(run.retrieval.covered_endpoints)} / ${formatInteger(run.retrieval.reference_endpoints)} endpoints`, 'subline'));
        }
      }
      if (isDiscovery) {
        const target = cell(row, typeof scored?.target_correct === 'boolean' ? (scored.target_correct ? 'Correct' : 'Incorrect') : missing, 'numeric score-cell');
        if (run.condition === 'kg' && typeof run.retrieval?.target_found === 'boolean') {
          target.append(node('span', run.retrieval.target_found ? 'Found in search' : 'Absent from search results', 'subline'));
        }
      }
      tbody.append(row);
    }
    if (!visibleRuns.length) {
      const row = node('tr');
      const empty = cell(row, runs.length ? 'No runs match these filters.' : 'No case runs are available.', 'empty-table');
      empty.colSpan = 8 + (measuresRetrieval ? 2 : 0) + (isDiscovery ? 1 : 0);
      tbody.append(row);
    }
    byId('visible-cases').textContent = `${visibleRuns.length} of ${runs.length} case–configuration entries shown.`;
  }

  byId('metric').addEventListener('change', renderChart);
  for (const filter of ['architecture-filter', 'evidence-filter', 'outcome-filter']) {
    byId(filter).addEventListener('change', renderCases);
  }
  fillDatasetCopy();
  fillStudySummary();
  renderDesignMatrix();
  fillExecutionSummary();
  fillOverview();
  fillSourceAudit();
  renderChart();
  renderExperimentComparison();
  renderAggregates();
  renderCases();
})();
