const architectures = new Map([
  ['direct', 'Direct LLM'],
  ['single', 'Single agent'],
  ['multi', 'Multi-agent'],
]);
const conditions = new Map([['no_graph', 'Without'], ['kg', 'With']]);
const isPilot = new URLSearchParams(window.location.search).get('study') === 'pilot';
const isDiscovery = !isPilot;
const expectedDataset = isPilot ? 'pilot' : 'discovery';
const scoreName = isPilot ? 'Impact F1' : 'Compromise between different metrics';
const itemName = isPilot ? 'asset–impact pair' : 'target–asset–distance result';
const scopeName = isPilot ? 'impact' : 'endpoint';
const metrics = {
  f1: {name: scoreName, description: `${scoreName} balances precision and recall for the expected set of ${itemName}s. An empty answer earns full credit when its reference set is empty.`},
  target_correct: {name: 'target accuracy', description: 'Target accuracy measures whether the final answer gives the exact canonical asset identifier or the complete set of identifiers for a multi-target case. Only cases with a verified target reference contribute.'},
  exact_match: {name: 'exact-match rate', description: `Exact match requires the correct target or target set and the complete set of ${itemName}s.`},
  precision: {name: `${scopeName} precision`, description: `Precision measures the share of predicted ${itemName}s in the reference set.`},
  recall: {name: `${scopeName} recall`, description: `Recall measures the share of reference ${itemName}s recovered.`},
  evidence_valid_rate: {name: 'evidence validity', description: `Evidence validity measures whether predicted ${scopeName}s cite visible facts that establish the claimed path. Cases without predictions have no proof rate.`},
  retrieval_recall: {name: 'evidence retrieval coverage', description: 'Evidence retrieval coverage is the share of reference endpoints whose paths can be established from the graph rows the model retrieved. The mean includes scored cases with one or more reference endpoints. Without graph access, coverage is zero on these cases.'},
};
const loadData = new Promise((resolve, reject) => {
  const script = document.createElement('script');
  script.src = isPilot ? 'pilot-data.js' : 'data.js';
  script.onload = resolve;
  script.onerror = reject;
  document.head.append(script);
});
await loadData.catch(() => null);
const source = isPilot ? window.CIA_BENCHMARK_PILOT : window.CIA_BENCHMARK_DISCOVERY;
const dataAvailable = validDataset(source, expectedDataset);
const study = dataAvailable ? source.study || {} : {};
const cases = dataAvailable ? source.cases : [];
const runs = dataAvailable ? source.runs : [];
const aggregates = dataAvailable ? source.aggregates : [];
const caseCount = Number.isInteger(study.case_count) ? study.case_count : (isPilot ? 6 : 10);
const plannedRuns = caseCount * architectures.size * conditions.size;
const runKey = (caseId, architecture, condition) => JSON.stringify([caseId, architecture, condition]);
const runByConfiguration = new Map(runs.map(run => [runKey(run.case_id, run.architecture, run.condition), run]));
const missing = '—';

const byId = id => document.getElementById(id);
const percentage = new Intl.NumberFormat('en', {style: 'percent', maximumFractionDigits: 1});
const seconds = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
const integer = new Intl.NumberFormat('en');
const formatRate = rate => Number.isFinite(rate) ? percentage.format(rate) : missing;
const formatSeconds = value => Number.isFinite(value) ? `${seconds.format(value)} s` : missing;
const formatInteger = value => Number.isFinite(value) ? integer.format(value) : missing;
const formatToolCounts = (searches, lookups) => Number.isFinite(searches) || Number.isFinite(lookups)
  ? `${formatInteger(searches)} / ${formatInteger(lookups)}` : missing;
const usedInference = run => run?.inference_attempted ?? run?.requests > 0;
const hasEndpointScore = run => Number.isFinite(run?.score?.f1);
const completedInference = run => usedInference(run) && ['scored', 'unscored'].includes(run?.outcome);
const scopeLabels = new Map([
  ['single_target', 'Single verified target'], ['multi_target', 'Multiple verified targets'],
  ['incomplete', 'Incomplete source'], ['conflicting', 'Conflicting source'],
  ['unresolved', 'Reference unavailable'],
]);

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

function runPage(parameters = {}) {
  const query = new URLSearchParams(parameters);
  if (isPilot) query.set('study', 'pilot');
  return query.size ? `runs/?${query}` : 'runs/';
}

function fillDatasetCopy() {
  byId('runs-link').href = runPage();
  if (isPilot) {
    document.title = 'Synthetic pilot | LLM4CIA';
    byId('title').textContent = 'Synthetic pilot';
    byId('study-kicker').textContent = 'Evaluation rehearsal';
    byId('study-subtitle').textContent = 'Six made-up cases check the measurement workflow across the same six configurations.';
    byId('design-evidence').textContent = 'The graph condition provides scoped synthetic dependency relationships for each benchmark case.';
    byId('f1-option').textContent = scoreName;
    byId('aggregate-f1').textContent = scoreName;
    byId('aggregate-status').textContent = 'Scored / planned';
    byId('precision-option').textContent = 'Impact precision';
    byId('recall-option').textContent = 'Impact recall';
    byId('project-return').hidden = false;
    byId('pilot-note').hidden = true;
    return;
  }
  byId('design-evidence').textContent = 'Both settings mask known target identifiers in the request and retained AAS facts. Models receive descriptive text, technical values, and unordered identifier fragments. With graph access, models can search the full typed AutomationML catalog and follow links around candidates.';
  byId('direct-approach').textContent = 'One fixed search and lookup plan';
  byId('single-approach').textContent = 'One role with up to five tool actions';
  byId('multi-approach').textContent = 'Three roles with up to five tool actions';
  byId('request-plan-verb').textContent = 'allows up to';
  byId('source-availability').textContent = 'Endpoints with a provable path in the source snapshots';
  for (const id of ['retrieval-metric', 'target-metric']) {
    const option = byId(id);
    option.hidden = false;
    option.disabled = false;
  }
  byId('metric').value = 'target_correct';
  for (const id of ['aggregate-lookups', 'aggregate-coverage', 'aggregate-target']) byId(id).hidden = false;
  byId('aggregate-lookups').textContent = 'Searches / link lookups';
  const catalog = study.configuration?.graph_catalog;
  if (Number.isInteger(catalog?.assets) && Number.isInteger(catalog?.links)) {
    const summary = byId('graph-catalog');
    summary.textContent = `The graph catalog contains ${formatInteger(catalog.assets)} typed assets and ${formatInteger(catalog.links)} links.`;
    if (catalog.source_sha256) summary.title = `Source SHA-256 ${catalog.source_sha256}`;
    summary.hidden = false;
  }
  if (study.fixture_count > 1) {
    const scope = byId('cohort-scope');
    const cohorts = source?.sourceAudit?.cohorts;
    const singleTarget = (cohorts?.discovery || 0) + (cohorts?.['discovery-extension'] || 0);
    const supplement = cohorts?.['discovery-all'];
    scope.textContent = supplement
      ? `The report pools ${singleTarget} earlier single-target cases with ${supplement} additional scenarios. The supplement supports target sets and includes source-limited scenarios. Each metric uses cases with a verified reference for that outcome.`
      : 'The report combines measured project cohorts tested with the same model and graph catalog.';
    scope.hidden = false;
  }
}

function fillStudySummary() {
  if (!dataAvailable) return;
  const scored = runs.filter(hasEndpointScore).length;
  const attempted = runs.filter(usedInference).length;
  const modeLabel = study.mode === 'live' ? 'Live results' : 'Waiting for online runs';
  byId('study-status').textContent = isPilot ? `${modeLabel} · ${scored}/${plannedRuns} scored`
    : `${attempted}/${plannedRuns} reached inference · ${scored} endpoint-scored`;
  byId('study-model').textContent = study.model || missing;
  const caseSetLabel = isPilot ? 'synthetic change probes' : 'LLM4CIA project scenarios';
  byId('study-probes').textContent = `${caseCount} ${caseSetLabel}`;

  const metadata = [];
  const generatedAt = new Date(study.generated_at);
  if (study.generated_at && Number.isFinite(generatedAt.valueOf())) {
    const date = new Intl.DateTimeFormat('en-GB', {dateStyle: 'medium', timeZone: 'UTC'});
    metadata.push(`Data generated ${date.format(generatedAt)} UTC`);
  }
  if (typeof study.fixture_sha256 === 'string' && study.fixture_sha256) {
    metadata.push(`${study.fixture_count > 1 ? 'Combined fixture' : 'Fixture'} SHA-256 ${study.fixture_sha256.slice(0, 12)}…`);
    byId('provenance').title = study.fixture_sha256;
  }
  byId('provenance').textContent = metadata.join(' · ') || 'Run provenance is included in the data download.';
}

function fillExecutionSummary() {
  if (isPilot || study.mode !== 'live') return;
  const inferred = runs.filter(usedInference);
  const completed = inferred.filter(completedInference).length;
  const scored = inferred.filter(hasEndpointScore).length;
  const targetOnly = inferred.filter(run => !hasEndpointScore(run) && typeof run.score?.target_correct === 'boolean').length;
  const successfulUnscored = inferred.filter(run => !hasEndpointScore(run) && typeof run.score?.target_correct !== 'boolean' && completedInference(run)).length;
  const errors = inferred.filter(run => run.outcome === 'error').length;
  const notReached = plannedRuns - inferred.length;
  const coverageLine = `${inferred.length} of ${plannedRuns} runs reached inference. ${completed} completed with an answer and ${scored} have an endpoint score`;
  const groups = [targetOnly && `${targetOnly} have a target score without an endpoint score`, successfulUnscored && `${successfulUnscored} completed with target and endpoint scores unavailable`, errors && `${errors} reported an execution error`, notReached && `${notReached} did not reach inference`].filter(Boolean);
  byId('execution-status').textContent = `${coverageLine}${groups.length ? `. ${groups.join(' · ')}` : ''}.`;
  const requestCounts = runs.map(run => run.requests).filter(Number.isFinite);
  const requestTotal = requestCounts.reduce((sum, count) => sum + count, 0);
  const incompleteRequests = requestCounts.length !== runs.length;
  byId('execution-requests').textContent = `${incompleteRequests ? 'At least ' : ''}${formatInteger(requestTotal)}`;
  const notes = byId('execution-incomplete');
  notes.textContent = 'Some run request counts are missing, so the displayed count is a minimum.';
  notes.hidden = !incompleteRequests;
  const coverage = source?.sourceAudit;
  if (Number.isInteger(coverage?.source)) {
    const allRuns = predicate => cases.filter(entry => [...architectures.keys()].every(architecture =>
      [...conditions.keys()].every(condition => predicate(runByConfiguration.get(runKey(entry.id, architecture, condition)))))).length;
    const complete = allRuns(usedInference);
    const endpoint = allRuns(hasEndpointScore);
    const count = byId('coverage-status');
    count.textContent = `${complete} of ${coverage.source} source scenarios reached inference in all six configurations. ${endpoint} have endpoint scores in all six.`;
    count.hidden = false;
  }
  byId('execution-summary').hidden = false;
}

function renderDesignMatrix() {
  byId('shared-tests').textContent = `${caseCount} shared tests`;
  byId('planned-runs').textContent = `${plannedRuns} benchmark runs`;
  const callsPerRun = study.configuration?.calls_per_cell || {direct: 1, single: 2, multi: 3};
  const defaultLimits = {no_graph: callsPerRun, kg: isDiscovery ? {direct: 2, single: 6, multi: 7} : callsPerRun};
  const limits = study.configuration?.max_requests_per_cell ?? defaultLimits;
  const requestLimit = (architecture, condition) => limits[condition]?.[architecture] ?? defaultLimits[condition][architecture];
  const requestsPerCase = [...conditions.keys()].reduce((total, condition) => total
    + [...architectures.keys()].reduce((sum, architecture) => sum + requestLimit(architecture, condition), 0), 0);
  byId('planned-requests').textContent = `${study.planned_requests ?? requestsPerCase * caseCount} model requests`;
  for (const [architecture, name] of architectures) {
    for (const [condition, label] of conditions) {
      const entry = aggregates.find(item => item.architecture === architecture && item.condition === condition);
      const planned = entry?.planned ?? caseCount;
      const count = `${planned} tests`;
      const progress = isPilot ? `${entry?.scored ?? 0} of ${planned} scored`
        : `${entry?.inferred ?? 0} of ${planned} reached inference · ${entry?.completed ?? 0} completed`;
      const scoreProgress = isPilot ? '' : `${entry?.scored ?? 0} endpoint-scored`;
      const metricValue = isDiscovery ? entry?.target_accuracy : entry?.mean_f1;
      const metricLabel = isDiscovery ? 'Target accuracy' : `Mean ${scoreName}`;
      const samples = entry?.sample_sizes?.[isDiscovery ? 'target_accuracy' : 'mean_f1'];
      const mean = Number.isFinite(metricValue) ? `${metricLabel} ${formatRate(metricValue)}${Number.isInteger(samples) ? ` · n = ${samples}` : ''}` : '';
      const maxRequests = requestLimit(architecture, condition);
      const requestNote = isDiscovery && !study.varying_request_limits ? `${condition === 'kg' && architecture !== 'direct' ? 'Up to ' : ''}${maxRequests} ${maxRequests === 1 ? 'request' : 'requests'} per run` : '';
      const link = byId(`matrix-${architecture}-${condition}`);
      link.replaceChildren(node('strong', count), node('span', progress));
      if (scoreProgress) link.append(node('span', scoreProgress));
      if (mean) link.append(node('span', mean, 'matrix-score'));
      if (requestNote) link.append(node('span', requestNote));
      link.setAttribute('aria-label', [`View ${name} ${label.toLowerCase()} graph`, count, progress, scoreProgress, mean, requestNote].filter(Boolean).join(', '));
      link.href = runPage({architecture, evidence: condition});
    }
  }
}

function getMetric(run, metric) {
  if (!completedInference(run)) return null;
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

function fillSourceAudit() {
  if (isPilot || !cases.length) return;
  const section = byId('source-audit');
  const tbody = byId('source-rows');
  const totals = {direct_endpoints: 0, indirect_endpoints: 0, local_provable: 0, kg_provable: 0};
  let referenceCases = 0;
  for (const info of cases) {
    const counts = info.source_audit || {};
    const row = node('tr');
    rowHeader(row, `${info.id} · ${info.title}`);
    cell(row, info.category);
    cell(row, scopeLabels.get(info.reference_scope) ?? missing);
    for (const key of ['local_rows', 'graph_rows', 'direct_endpoints', 'indirect_endpoints']) {
      cell(row, formatInteger(counts[key]), 'numeric');
    }
    if (info.topology_evaluable !== false && Object.keys(totals).every(key => Number.isFinite(counts[key]))) {
      referenceCases += 1;
      for (const key of Object.keys(totals)) totals[key] += counts[key];
    }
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
    value.textContent = referenceCases ? `${formatInteger(supported)} / ${formatInteger(expected)}` : missing;
    line.append(node('span', name), track);
    byId('source-bars').append(line);
  }
  byId('source-note').textContent = `${referenceCases} of ${cases.length} cases have endpoint references for this chart. Those references contain ${formatInteger(totals.direct_endpoints)} one-hop and ${formatInteger(totals.indirect_endpoints)} two-hop endpoints. Model retrieval coverage uses evidence returned during a run.`;
  byId('source-audit-title').textContent = `Source audit for ${cases.length} project scenarios`;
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
  const chosen = byId('metric').value;
  const metric = Object.hasOwn(metrics, chosen) ? chosen : 'f1';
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
  const aggregate = aggregates.find(entry => entry.architecture === graph.leader && entry.condition === 'kg'
    && entry.inferred === graph.n && entry.sample_sizes?.mean_latency_seconds === graph.n);
  const latency = formatSeconds(aggregate?.mean_latency_seconds);
  const graphResult = `${formatRate(graph.mean)} with graph evidence${latency === missing ? '' : ` at ${latency} mean latency`}`;
  finding.textContent = sharedLeader
    ? `${graphName} led on matched cases in both evidence conditions, with mean ${name} of ${formatRate(local.mean)} without graph evidence and ${graphResult}.`
    : `${localName} led without graph evidence (${formatRate(local.mean)} mean ${name}). ${graphName} led at ${graphResult}.`;
  finding.hidden = false;
}

function metricCell(row, entry, key, format = formatRate, className = 'numeric') {
  const result = cell(row, format(entry?.[key]), className);
  const samples = entry?.sample_sizes?.[key];
  if (Number.isInteger(samples)) result.append(node('span', `n = ${samples}`, 'subline'));
  return result;
}

function renderAggregates() {
  const tbody = byId('configuration-rows');
  for (const [architecture, name] of architectures) {
    for (const condition of conditions.keys()) {
      const entry = aggregates.find(item => item.architecture === architecture && item.condition === condition);
      const row = node('tr');
      rowHeader(row, name);
      graphCell(row, condition);
      const status = cell(row, entry ? `${isPilot ? entry.scored : entry.inferred} / ${entry.planned}` : missing, 'numeric');
      if (entry && !isPilot) status.append(node('span', `${entry.completed} completed · ${entry.scored} endpoint-scored`, 'subline'));
      metricCell(row, entry, 'mean_f1', formatRate, 'numeric score-cell');
      metricCell(row, entry, 'exact_rate');
      metricCell(row, entry, 'mean_latency_seconds', formatSeconds);
      cell(row, formatInteger(entry?.total_requests), 'numeric');
      if (isDiscovery) {
        const tools = formatToolCounts(entry?.total_search_calls, entry?.total_lookup_calls);
        cell(row, tools, 'numeric');
        metricCell(row, entry, 'mean_retrieval_recall');
      }
      if (isDiscovery) {
        const target = metricCell(row, entry, 'target_accuracy', formatRate, 'numeric score-cell');
        if (condition === 'kg' && Number.isFinite(entry?.mean_target_discovery_rate)) {
          const foundSamples = entry.sample_sizes?.mean_target_discovery_rate;
          target.append(node('span', `Target set found in search ${formatRate(entry.mean_target_discovery_rate)}${Number.isInteger(foundSamples) ? ` · n = ${foundSamples}` : ''}`, 'subline'));
        }
      }
      tbody.append(row);
    }
  }
}

byId('metric').addEventListener('change', renderChart);
fillDatasetCopy();
fillStudySummary();
renderDesignMatrix();
fillExecutionSummary();
fillOverview();
fillSourceAudit();
renderChart();
renderAggregates();
const download = byId('download-data');
if (dataAvailable) {
  download.href = URL.createObjectURL(new Blob([JSON.stringify(source, null, 2) + '\n'], {type: 'application/json'}));
  download.download = `llm4cia-${isPilot ? 'synthetic-pilot' : 'change-impact-analysis'}-metrics.json`;
} else {
  download.hidden = true;
}
