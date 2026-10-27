# راهنمای اصلاح مقالهٔ LLM4CIA و متن‌های پیشنهادی

تاریخ بررسی: ۲۰۲۶-۱۰-۲۷ — شاخهٔ پیاده‌سازی: `codex/project-context-review`

این فایل راهنمای ویرایش است؛ [PDF اصلی](../LLM4CIA.pdf) و [رونویسی وفادار مقاله](LLM4CIA_PAPER.md) را تغییر نمی‌دهد. شمارهٔ صفحه‌ها، شمارهٔ **فیزیکی PDF** است. عنوان بخش و عبارت راهنما، محل ویرایش را مستقل از تغییر شمارهٔ خطوط مشخص می‌کنند. توضیحات فارسی خطاب به نویسندگان است؛ متن‌های انگلیسی داخل نقل‌قول برای استفاده در مقاله پیشنهاد شده‌اند.

## ۱. تصمیم کلی و حدود استفاده

**ایدهٔ اصلی مقاله نیاز به جایگزینی ندارد؛ خود مقاله به اصلاح محتوایی نیاز دارد.** رفع اشکال کد به‌تنهایی ادعاهای فعلی دربارهٔ اجرای خودکار تغییرات، کیفیت تحلیل، کاهش کار دستی یا ارزیابی صنعتی را اثبات نمی‌کند. روش KG همراه با عامل‌های تخصصی حفظ می‌شود، اما دامنه، الگوریتم، پیاده‌سازی و وضعیت ارزیابی باید با نسخه‌ای که واقعاً گزارش می‌شود هماهنگ شوند.

این پیشنهادها برای مقاله‌ای است که **نسخهٔ اصلاح‌شدهٔ پیاده‌سازی فعلی** را توصیف می‌کند. اگر آزمایش‌های نسخهٔ قبلی واقعاً انجام شده‌اند، پیکربندی و نتایج مستند همان نسخه باید جدا نگه داشته شوند؛ نمی‌توان مدل، الگوریتم یا بک‌اند جدید را به نتایج قدیمی نسبت داد. نبود گزارش آزمایش در مدارک بررسی‌شده، اثبات انجام‌نشدن آزمایش در خارج از این مخزن نیست.

سه وضعیت در این راهنما استفاده می‌شود:

- **اصلاح لازم:** مغایرت دامنه یا توصیف روش؛ متن جایگزین بر رفتار فعلی کد تکیه دارد.
- **تکمیل روش:** توضیحی که در مقاله خالی یا ناکافی است؛ نتیجهٔ تجربی محسوب نمی‌شود.
- **نیازمند مدرک/ارزیابی:** فقط با رکورد آزمایش، دادهٔ مرجع یا تأیید نویسندگان قابل نهایی‌سازی است. متن پیشنهادی این قسمت‌ها عمداً به صورت پروتکل یا یادداشت پیش‌نویس نوشته شده است.

در این فایل هیچ دقت، برتری مدل، درصد صرفه‌جویی، زمان اجرا یا نتیجهٔ صنعتی جدیدی پیشنهاد نشده است. تست‌های نرم‌افزاری و اجرای آزمایشی توسعه، جایگزین ارزیابی مهندسی مقاله نیستند.

## ۲. نقشهٔ تغییرات

| محل دقیق در مقاله | صفحهٔ PDF | اقدام |
| --- | --- | --- |
| Highlights | ۱ | جایگزینی سه مورد placeholder با ویژگی‌های روش، بدون ادعای نتیجه |
| Abstract | ۲ | حذف ادعای اجرای خودکار، کاهش کار و اعتبارسنجی اثبات‌نشده؛ محدودکردن دامنه به CIA مشورتی |
| §1، بند آغازشونده با `Motivated by this gap` و بند راهنمای مقاله | ۲–۳ | اصلاح مشارکت‌ها و ترتیب بخش‌ها؛ حفظ پرسش‌های پژوهش |
| §2.5 و ستون `Our Contribution` در Table 1 | ۵ | تفکیک تحلیل از اجرای خارجی؛ تعدیل ادعاهای contribution |
| §3، بندهای اول و دوم و بند `The designed agentic LLM-based system serves two primary purposes` | ۵–۶ | مشخص‌کردن ورودی آمادهٔ RDF و مرز پیاده‌سازی |
| Figure 1 و توضیح بلافاصله پس از آن | ۶ | جداسازی معماری هدف، مبدل‌های بالادست و اجرای پایین‌دست از CIA موجود |
| §3.1، پس از Equation (1) و بند پایانی اتصال به گراف | ۶–۷ | افزودن قرارداد ترتیب AAS، مرجع هدف، وضعیت‌ها، نوع/واحد و حدود استنتاج |
| §3.2، Algorithm 1 و دو بند پس از آن | ۷–۸ | جایگزینی حلقهٔ باز با کنترل محدود، بازیابی استاندارد و اعتبارسنجی شواهد |
| §§3.3–3.4، بخش‌های خالی | ۸ | تکمیل نقش عامل پرس‌وجو و عامل تحلیل |
| §4، Table 2 و Figure 2 | ۸–۹ | ثبت نسخه و پیکربندی واقعی؛ جداسازی تنظیم فعلی از مدل‌های آزمایش قدیمی |
| §5 و §5.1 | ۸ | بیان وضعیت پروتکل، تثبیت نسخهٔ داده و بررسی شمارش اجزا |
| §5.2 | ۸–۹ | تفکیک صحت اجرا، کفایت معنایی و داوری مهندسی |
| §5.3 و Table 3 | ۹ | تفکیک سناریوهای برنامه‌ریزی‌شده از سناریوهای واقعاً اجراشده |
| §§5.4–5.5 | ۹ | تکمیل پروتکل ارزیابی پرس‌وجو، تحلیل و کنترل هزینه |
| §6 | ۹ | حفظ جای خالی صادقانه برای نتایج تا وجود دادهٔ آزمایش |
| §§7–8 | ۹ | افزودن محدودیت‌ها و نتیجه‌گیری صرفاً روش‌شناختی |
| Funding، ارجاع‌ها، برچسب‌ها و شمارهٔ صفحات | ۲، ۹–۱۱ | تأیید نویسندگان و ویرایش نهایی بدون ساختن منبع یا اطلاعات مالی |

## ۳. Highlights

**محل:** صفحهٔ ۱؛ سه bullet با عبارت `Research highlights item`.

**اقدام — تکمیل روش:** هر سه مورد جایگزین شوند. این‌ها ویژگی روش هستند، نه گزارش بهبود اندازه‌گیری‌شده.

**متن پیشنهادی:**

> - Knowledge-graph-assisted agents support advisory engineering change impact analysis.
> - Explicit change selection and typed evidence connect analysis claims to source records.
> - Bounded retrieval and review expose unresolved evidence and analysis limitations.

## ۴. Abstract

**محل:** صفحهٔ ۲؛ کل Abstract، به‌ویژه عبارت‌های `automatic application of validated changes`، `closed-loop`، `reduces manual effort` و `validated through the Factory-X project`.

**اقدام — اصلاح لازم:** Abstract کامل جایگزین شود. Factory-X زمینهٔ کاربرد است؛ این نسبت به‌تنهایی نتیجهٔ اعتبارسنجی نیست. کد فعلی تغییرات را در ابزارهای مهندسی اجرا نمی‌کند.

**متن پیشنهادی:**

> Engineering changes in interconnected engineering toolchains require analysis of dependencies across heterogeneous artifacts. This paper presents a knowledge-graph-assisted, agentic approach to advisory engineering change impact analysis. The approach combines RDF representations of AutomationML engineering information, Asset Administration Shell change records, and explicit cross-model links. Requested changes are resolved to a defined record scope before retrieval and analysis. A controller coordinates standard graph retrieval, specialized LLM roles, bounded evidence refinement, and final consistency review. Analysis claims are linked to retrieved source evidence, while unresolved references, missing information, and unestablished physical consequences remain explicit. The implemented prototype returns analysis results and does not apply changes to external engineering tools. The Factory-X engineering context and the VERA pilot plant motivate the application setting and proposed evaluation protocol. Comparative effectiveness, efficiency, and engineering effort remain to be established through documented, expert-validated evaluation.

**شرط استفاده:** اگر نویسندگان نتایج واقعی و قابل استناد دارند، فقط پس از تکمیل §6 می‌توان جملهٔ آخر را با جمع‌بندی همان نتایج جایگزین کرد.

## ۵. §1 — Introduction

**محل:** صفحات ۲–۳؛ بند آغازشونده با `Motivated by this gap` که contribution دوم را اجرای خودکار معرفی می‌کند.

**اقدام — اصلاح لازم:** فقط همان بند جایگزین شود؛ مرور مسئله و پرسش‌های RQ1 و RQ2 قابل حفظ‌اند. پاسخ مثبت به اثربخشی KG یا عامل‌ها پیشاپیش در متن فرض نشود.

**متن پیشنهادی برای بند contribution:**

> Motivated by this gap, this work develops an evidence-oriented framework for advisory, KG-driven engineering change impact analysis. Its contributions are: (i) a scope-preserving workflow that connects selected AAS change records to typed engineering information and explicit dependencies in an AML-derived graph; and (ii) an agentic analysis procedure with bounded retrieval, source-linked claims, and explicit handling of missing evidence. The framework is intended to support engineering assessment before change execution. Integration with external change execution belongs to the broader engineering workflow and is outside the implemented scope of the CIA prototype. The research questions concern the effectiveness of the approach and require comparative evaluation rather than being answered by the architecture alone.

**محل دوم:** آخر §1؛ بند معرفی ترتیب بخش‌ها. متن فعلی محل نتایج را با شمارهٔ بخش واقعی هماهنگ نمی‌کند.

**متن پیشنهادی:**

> Section 2 reviews related work. Section 3 describes the proposed method, and Section 4 describes its implementation. Section 5 specifies the evaluation protocol. Section 6 is reserved for documented evaluation results, Section 7 discusses limitations, and Section 8 concludes the paper.

**یادداشت ویرایش:** پس از درج نتایج واقعی، `is reserved for documented evaluation results` به `reports the evaluation results` تغییر کند.

## ۶. §2.5 و Table 1 — Research Gap and Motivation

**محل:** صفحهٔ ۵؛ انتهای §2.5، عبارت `enabling a continuous workflow ... validated execution`.

**اقدام — اصلاح لازم:** بند جمع‌بندی contribution جایگزین شود. بازنویسی ادعاهای مربوط به کار دیگران بدون بررسی منابع آن‌ها لازم یا مجاز نیست؛ ستون‌های مربوط به منابع فعلاً حفظ و توسط نویسندگان تأیید شوند.

**متن پیشنهادی برای بند پایانی:**

> The remaining gap addressed here is the connection between structured engineering information, formalized change records, and traceable agentic impact assessment. This work combines AAS/AML-based graph information with specialized retrieval and analysis roles to support assessment before change execution. The implemented contribution concerns evidence acquisition, selected-change coverage, and the interpretation and review of analysis claims. Automatic application and validation of changes in external engineering tools are integration objectives rather than demonstrated capabilities of the present prototype. Table 1 positions this assessment contribution relative to the reviewed work.

**Table 1:** فقط سلول‌های ستون `Our Contribution` با متن‌های زیر جایگزین شوند:

| ردیف منابع در جدول اصلی | متن پیشنهادی برای `Our Contribution` |
| --- | --- |
| [9, 11] | Integrates specialized LLM roles with explicit graph retrieval to support natural-language, evidence-linked impact assessment. |
| [14, 15] | Connects agentic analysis to typed engineering records and source-level provenance checks; the effectiveness of the resulting analysis requires evaluation. |
| [21, 22] | Adds graph-assisted assessment of formalized engineering changes before any separate execution stage. |
| [23] | Supports evidence-based CIA within a broader AAS-based engineering workflow; downstream change execution remains outside the implemented CIA boundary. |

## ۷. §3 و Figure 1 — مرز روش و پیاده‌سازی

**محل:** صفحات ۵–۶؛ دو بند اول §3 و بند آغازشونده با `The designed agentic LLM-based system serves two primary purposes`.

**اقدام — اصلاح لازم:** دو بند اول با دو بند زیر جایگزین شوند. بند عمومی دربارهٔ مزیت تقسیم نقش‌های عامل‌ها، در صورت حفظ استناد فعلی، می‌تواند بماند.

**متن پیشنهادی:**

> The proposed approach analyzes formalized engineering changes against a semantic engineering graph before changes are applied. Its inputs are a natural-language request, AAS change records, and RDF engineering data with explicit cross-model links. The output is an advisory impact assessment with source evidence, selected-change coverage, and stated limitations. The CIA prototype does not modify the engineering graph or execute changes in external tools.
>
> The workflow first determines the requested change scope and resolves the available target references and technical states. For resolved targets, standard queries retrieve initial engineering evidence; specialized agents address semantic information needs, query generation when required, impact interpretation, and final review. The controller validates and executes graph queries, retains their results, and limits iterative refinement. Graph connectivity is treated as evidence of represented relationships, not as sufficient proof of a physical consequence.

**متن پیشنهادی به‌جای بند `two primary purposes`:**

> Within the Factory-X application setting, the broader architecture connects engineering-model preparation, AAS-based change formalization, CIA, and potential downstream change execution. This paper's implemented CIA component consumes RDF inputs prepared upstream. AML/AAS conversion utilities and external change execution are separate integration stages; their inclusion in the architecture does not mean that the present CIA implementation runs those stages.

**Figure 1، صفحهٔ ۶ — تغییر لازم در خود شکل:** اکنون مبدل‌های `AAS2RDF` و `AML2RDF` داخل مرز LLM4CIA دیده می‌شوند. مرز «implemented CIA prototype» باید دسترسی به گراف، کنترلر، نقش‌های عامل‌ها و خروجی تحلیل را دربرگیرد؛ مبدل‌ها، `LLM4ECM`، `Updated AML Model` و ابزارهای خارجی با مرز/راهنمای مجزای «external integration» مشخص شوند. همهٔ پیکان‌های موجود از قبل خط‌چین‌اند؛ برای تفاوت جدید حتماً legend صریح اضافه شود، نه اتکا به همان خط‌چین قبلی. کنترلر Python از نقش LLM یعنی `A_O` جدا و مسیر initial retrieval استاندارد نیز نمایش داده شود. این راهنما خودِ شکل را بازطراحی نکرده است.

**کپشن پیشنهادی Figure 1:**

> Figure 1. Intended integration architecture and implemented CIA boundary. The CIA prototype comprises graph access, deterministic control, standard retrieval, and specialized LLM roles. Upstream RDF conversion and downstream engineering change execution are external integration stages. Their depiction does not indicate implemented automatic change execution by the CIA prototype.

**متن پیشنهادی برای بند توضیح زیر شکل:**

> Figure 1 separates the broader engineering workflow from the implemented CIA component. A Python controller manages execution and evidence contracts, while the orchestration LLM supports semantic planning and final consistency review. The query and impact-analysis roles operate within this controlled workflow. Prepared AAS/AML RDF data enter through the graph interface, and the result is an advisory analysis. Any later use by an external change-management system requires a separate execution and validation mechanism.

## ۸. §3.1 — KG-based Representation of Data

**محل:** صفحات ۶–۷؛ توصیف `aml2owl` و `py-aas-rdf`، سپس بند بعد از Equation (1).

**اقدام — اصلاح لازم و تکمیل روش:** Equation (1)، یعنی `KG = KG_AML ∪ KG_AAS ∪ KG_links`، حفظ شود. توضیح مبدل‌ها به‌عنوان آماده‌سازی بالادست بیان شود؛ ادعای اجرای این مبدل‌ها در کد فعلی حذف شود. این متن پس از معرفی اجتماع گراف‌ها اضافه شود:

> The CIA prototype consumes RDF representations prepared upstream. The AML and AAS conversion procedures describe graph preparation, while the supplied RDF snapshot is the input to the implemented analysis. Cross-model links record correspondences and their matching provenance; a matching label or identifier fragment does not by itself establish physical equivalence or causality.
>
> Numbered change requests are mapped to explicit AAS list indices, using one-based user numbering derived from the stored index. RDF serialization order is not used as change order. Missing, duplicate, or ambiguous indices require explicit resolution. Once selected, the exact change-record URI set is retained throughout analysis and checked again in the output. Requests without numbered changes use a separate scope-resolution step; informational requests need not select a formalized change record.
>
> The AMLElement reference is resolved through the ReferenceElement's Reference and its ordered keys, including key type, index, and value. A reference to an enclosing submodel is distinguished from a fragment identifying an AML target. Resolution records the matching method and does not substitute a similarly named component for an unresolved target.
>
> State comparison follows AAS containment and structural paths, preserving RDF term types, datatypes, language tags, and available units. PATCH and PUT require their operation-specific current and changed state representations; POST requires the creation representation, and DELETE has no replacement state. An omitted PATCH property is not interpreted as a deletion. Missing prior technical values become blocking when the requested conclusion requires them, rather than automatically blocking every DELETE dependency assessment.
>
> AML containment, instantiated elements, reusable classes, attributes, owned interfaces, and interface links are interpreted as distinct structures. Shared containment does not imply a dependency between siblings. An explicit interface connection does not alone determine flow direction or physical propagation. Numeric lexical values are interpreted with their declared datatype and unit context; no unit conversion or semantic mapping is inferred solely from matching labels.

**محل دوم:** آخر §3.1؛ بند ذخیره و دسترسی SPARQL.

**متن پیشنهادی:**

> A graph-access adapter provides read-only SPARQL access to the selected data source. The implementation supports a remote GraphDB endpoint and a local RDF snapshot path. Each experiment must identify the chosen backend, graph contents, and any configured entailment regime. Query evaluation is distinguished from inference under explicitly configured reasoning rules.

## ۹. §3.2 و Algorithm 1 — Orchestration Agent

**محل:** صفحات ۷–۸؛ کل Algorithm 1 و دو بند پس از آن. بند اول §3.2 نیز باید تفکیک کنترلر و عامل را روشن کند.

**متن پیشنهادی برای بند آغازین:**

> Orchestration is shared between deterministic controller logic and the orchestration LLM, A_O. The controller owns record selection, execution limits, graph-query validation, evidence storage, and output-contract checks. A_O supports semantic scope resolution and information planning when needed, and reviews the final analysis for consistency with the supplied evidence. This distinction separates executable safeguards from model judgments; neither query execution nor LLM review constitutes a formal proof of engineering correctness.

### تطبیق با شمارهٔ گام‌های الگوریتم فعلی

| گام‌های اصلی | تغییر لازم |
| --- | --- |
| ۱–۲ | انتخاب قطعی بر اساس `aas:index`، تثبیت URIها، حل Reference و وضعیت‌های وابسته به عملیات |
| ۳–۵ | افزودن مسیر standard initial retrieval برای هدف حل‌شده و مسیر A_O/A_Q برای fallback یا حالت agent-planned |
| ۷–۱۳ و ۲۴–۳۰ | انتقال اعتبارسنجی/اجرا به کنترلر، اجرای یک‌بار در هر attempt و repair محدود با خطای واقعی |
| ۱۶–۱۹ | ساخت context از شواهد دارای provenance و مقادیر typed، بدون حذف پنهان ردیف‌ها |
| ۲۰–۳۴ | جایگزینی `while` نامحدود با حدود دور، فراخوانی، خروجی، پیام، تلاش و مهلت اجرا؛ کنترل تکرار درخواست اطلاعات |
| ۳۵–۳۶ | بررسی schema، پوشش دقیق تغییرها، ارجاع معتبر، review نهایی و خروجی صریح incomplete در صورت شکاف ضروری |

### متن پیشنهادی جایگزین کل Algorithm 1

این شبه‌کد، صورت‌بندی روش نسخهٔ اصلاح‌شده است؛ API یا شمارهٔ خطوط کد منبع نیست.

```text
Algorithm 1. Bounded, evidence-oriented engineering change impact analysis
Require: request R; formalized change records EC; read-only graph G;
         metamodel documentation M; agents A_O, A_Q, A_CIA;
         retrieval mode and execution limits B
Ensure: advisory result I, exact selected-record coverage, source evidence,
        and an explicit completion status and stop reason

1.  Resolve the requested scope S. For numbered changes, use explicit AAS
    indices; otherwise resolve intent with A_O and validate the resulting scope.
2.  Freeze the selected record URIs. Resolve ordered target-reference keys,
    operation-specific states, typed differences, and source-data warnings.
3.  If scope cannot be resolved, return an explicit unresolved-scope outcome.
4.  Create an evidence store E and request-local execution/usage accounting.
5.  If standard retrieval is enabled and targets are uniquely resolved,
    retrieve standard target, attribute, hierarchy, and interface/link evidence.
6.  For information needs not covered by that path, use A_O to plan and A_Q
    to generate read-only queries; validate them in the controller.
7.  Execute each accepted query once per attempt. Retain its text, typed
    source rows and diagnostic outcome; permit only bounded repair attempts.
8.  Before starting inference or retrieval, enforce the applicable limits B.
9.  Analyze R, S, the resolved source context and all retained evidence with
    A_CIA; validate the proposed output and record-specific coverage.
10. If essential source gaps or an exhausted retrieval/inference limit prevent
    completion, retain the partial result with an explicit reason.
11. If no additional graph facts are needed, proceed to final review. Route
    interpretation/citation defects that are repairable from existing evidence
    to review rather than initiating unrelated retrieval.
12. Otherwise derive specific missing-evidence tasks and compare their
    signatures with previous tasks; stop on configured repetition/stagnation.
13. If another retrieval and analysis pass can be attempted within the round
    limits, retrieve bounded additional evidence and return to step 9.
14. Never treat newly retrieved rows as analyzed evidence without another
    analysis pass; any interrupted analysis retains an incomplete outcome.
15. Validate output structure, exact selected-record coverage, citation
    existence, asset membership in cited rows, and unresolved source gaps.
16. If inference remains available, ask A_O to review the retained evidence
    and analysis. A correction based on the same evidence is acceptable only
    after the controller revalidates the complete output contract.
17. Return I with its evidence and diagnostics. Do not claim completion when
    essential gaps, failed final review, or exhausted limits remain unresolved.
```

**متن پیشنهادی به‌جای دو بند پس از الگوریتم:**

> The evidence loop is bounded by configured analysis rounds, repeated-task limits, model invocations, output-token limits, input-message character limits, query attempts, and per-operation deadlines. These controls are distinct: an input-character guard is not a billed-token or monetary hard cap, and per-operation deadlines do not establish a single end-to-end request deadline. A limit reached before essential analysis or review is complete produces an explicitly incomplete outcome.
>
> Standard initial retrieval is a control-flow variant for resolved targets; it does not imply that every initial query is generated by an LLM. The agent-planned path remains available for semantic planning, fallback, and missing evidence. The implementation's initial interface/link search is bounded, including paths of up to two links; this search horizon does not bound real physical effects. A result can be complete within a stated graph-analysis scope while identifying a physical consequence as not established. Failure to resolve essential evidence must not be hidden under that interpretation of completeness.

## ۱۰. §3.3 — Query Generation Agent

**محل:** صفحهٔ ۸؛ بخش فعلاً فقط عنوان دارد.

**اقدام — تکمیل روش:** متن زیر درج شود.

> The query generation agent, A_Q, translates unresolved information requirements into read-only SPARQL queries. Its context includes the request, selected change scope, and relevant schema information. Schema documentation can be retrieved locally when required; documentation informs query construction but does not constitute an observed engineering fact or create an evidence citation.
>
> Generated queries are parsed and checked by the controller before execution. The implemented checks preserve PREFIX and BASE declarations, restrict query forms to SELECT and ASK, reject update and remote dataset/service operations, and enforce supported scoping constraints. Queries that fail validation or execution may be repaired using the actual sanitized error within a fixed attempt limit. Execution success demonstrates neither semantic sufficiency nor completeness of the retrieved engineering evidence.
>
> The controller executes accepted queries and records their source results. Standard prepared queries can supply the initial evidence for resolved targets without invoking A_Q. Consequently, query-generation evaluation distinguishes model-generated queries from prepared retrieval and reports failures, repairs, and unresolved information needs separately.

## ۱۱. §3.4 — Change Impact Analysis Agent

**محل:** صفحهٔ ۸؛ بخش فعلاً فقط عنوان دارد.

**متن پیشنهادی:**

> The change impact analysis agent, A_CIA, assesses the selected changes using resolved source records, typed state differences, and retrieved engineering evidence. It distinguishes direct observations, interpretations derived from explicit dependency paths, and physical consequences that are not established by the available graph. It must cover the exact selected change set and identify any essential information that is still missing.
>
> Retrieved query rows receive stable evidence references within the request, such as Qn:Rn. Asset-level claims must refer to existing source rows containing the relevant asset URI. Dependency inspection performed during analysis contributes to the same evidence store. These checks support traceability: the existence of a citation and the presence of an asset in a row do not by themselves establish that the claimed impact follows causally from that row.
>
> The application uses the evidence labels CONFIRMED, SUPPORTED, DERIVED, and NOT_ESTABLISHED as reporting conventions. They distinguish evidential status and must not be interpreted as calibrated probabilities or guarantees of physical safety. Missing propagation semantics are reported explicitly. Additional retrieval is requested only for information needed by the stated analysis, and newly retrieved evidence must receive an analysis pass before supporting a returned conclusion.

## ۱۲. §4، Table 2 و Figure 2 — Implementation

**محل:** صفحات ۸–۹؛ کل متن §4، خصوصاً `four frontier LLMs were benchmarked`، `All inference experiments ... temperature ... 0` و ادعای استنتاج از طریق SPARQL.

**اقدام — اصلاح لازم:** شرح پیاده‌سازی فعلی از شرح آزمایش تاریخی جدا شود. `GraphDB 11.4` و `LangChain 1.2.17` در متن اصلی، تنظیمات ادعاشدهٔ آزمایش‌اند؛ بدون رکورد نمی‌توان آن‌ها را با نسخه‌های نصب‌شدهٔ فعلی جایگزین یا تأیید کرد. SPARQL خواندن گراف، به‌خودی‌خود اثبات فعال‌بودن OWL entailment نیست.

**متن پیشنهادی برای شرح پیاده‌سازی اصلاح‌شده:**

> The revised prototype separates configuration and provider access, change selection and reference resolution, graph retrieval, evidence management, agent roles, orchestration, and presentation into dedicated modules. Provider credentials are supplied through environment configuration rather than embedded in source code. The implementation supports switching between OpenAI and the existing KI:connect-compatible provider configuration. The current OpenAI development default is gpt-6-sol through the Responses API; this setting identifies the development configuration and does not establish an evaluated model comparison.
>
> The graph adapter supports a remote GraphDB repository or a local union of supplied Turtle files. Local loading and short deterministic queries use RDFLib; model-generated local queries use Oxigraph against the same snapshot in a terminable worker with a query deadline. The remote and local paths are separate execution configurations. Experiments must identify the actual path and any entailment settings rather than infer reasoning behavior from the choice of triplestore.
>
> The evidence context preserves named RDF bindings, literal values, term types, datatypes, and language tags. Declared namespace abbreviations shorten repeated URI prefixes, while raw query results remain available for audit. Evidence is partitioned without silently omitting retained rows. Short role instructions and on-demand schema access are intended to avoid repeated context, but software reversibility alone does not establish that a representation preserves the model's interpretation quality.
>
> Complete, reviewed results can be reused only when the request, selected changes, graph identity, and analysis configuration match under the cache policy. Reuse is time-limited and process-local, and is disabled for remote sources without a trustworthy graph revision. Per-request callbacks record actual model invocations, including tool follow-ups and retries, and preserve provider-reported usage fields. Missing usage values remain unavailable rather than being replaced with zeros. Cached-token and reasoning-token fields are accounted for according to their relation to the reported totals, without adding subset counts twice. Invocation limits and output/message guards constrain execution; they are not a guaranteed monetary spending cap. Efficiency gains require separate measurement.

### Table 2 و مشخصات بازتولید آزمایش

**دو مسیر مجاز:** اگر log و نتایج چهار مدل اصلی موجود است، عنوان `LLMs Evaluated` فقط برای همان آزمایش‌ها و با نسخهٔ همان کد حفظ شود. اگر فعلاً برنامهٔ آزمایش است، عنوان به `Candidate Models for the Evaluation Protocol` تغییر کند و حالت planned صریح باشد. شناسه، اندازه و مجوز هر مدل باید با رکورد ارائه‌دهنده/منبع رسمی همان مدل تأیید شود؛ این فایل هیچ‌یک را حدس نمی‌زند. افزودن `gpt-6-sol` به جدول «ارزیابی‌شده‌ها» فقط به دلیل تنظیم پیش‌فرض کد مجاز نیست.

**متن پیشنهادی جایگزین بند مدل‌ها، تا پیش از ارائهٔ run record:**

> Model comparisons are specified by the evaluation protocol and are not inferred from the providers available in the prototype. Each reported run must identify the requested and returned model identifier, provider, API path, inference parameters, software revision, and graph snapshot. Parameters are reported as explicitly set or omitted according to the actual request and provider support; an omitted temperature is not reported as zero. A fixed temperature alone does not establish repeatability. Results from different implementation revisions are reported separately unless a controlled comparison is performed.

**جدول تکمیلی پیشنهادی برای configuration manifest؛ مقادیر فعلاً تکمیل نشوند:**

| فیلد لازم برای هر مجموعهٔ آزمایش | محل دریافت مقدار واقعی |
| --- | --- |
| Run ID، زمان اجرا و scenario IDs | رکورد ذخیره‌شدهٔ اجرای آزمایش |
| commit/نسخهٔ کد و prompt/schema نسخه‌بندی‌شده | checkout واقعاً اجراشده و هش فایل‌ها |
| provider، API، requested model و returned model | تنظیم درخواست و پاسخ واقعی؛ بدون کلید محرمانه |
| temperature/reasoning و سایر پارامترها، اعم از set/omitted | payload واقعی؛ پیش‌فرض حدس زده نشود |
| فایل‌ها، هش snapshot و سیاست entailment | ورودی منجمد آزمایش و تنظیم backend |
| backend، نسخهٔ وابستگی‌ها و محیط اجرا | manifest/lockfile و محیط همان اجرا |
| حدود دور، فراخوانی، خروجی، پیام، query/timeout و retrieval mode | تنظیمات مؤثر همان اجرا |
| سیاست context و cache؛ cold/warm | تنظیمات و وضعیت واقعی هر اجرا |
| usage، latency، stop reason و وضعیت نهایی | log اندازه‌گیری‌شده؛ unavailable متمایز از صفر |

**Figure 2، صفحهٔ ۹:** تصویر موجود، رابط قبلی را نشان می‌دهد. در صورت گزارش پیاده‌سازی جدید، تصویر از همان نسخهٔ گزارش‌شده گرفته شود و مدل/ارائه‌دهنده، تغییرهای انتخاب‌شده، ارجاع‌ها و وضعیت کامل/ناقص با متن سازگار باشند. تصویر نمایشی، شاهد درستی تحلیل یا کاهش هزینه نیست. گرفتن تصویر جدید و انتشار سایت جزو این راهنمای ویرایش انجام نشده است.

**کپشن پیشنهادی:**

> Figure 2. User interface of the reported LLM4CIA prototype configuration. The interface presents the analysis request, model configuration, retrieved evidence, and analysis status. The screenshot illustrates the interaction workflow and does not establish analysis accuracy or comparative performance.

## ۱۳. §5 و §5.1 — وضعیت ارزیابی و دادهٔ VERA

**محل:** صفحهٔ ۸؛ بند اول §5، عبارت `using expert-validated ground-truth data`؛ سپس بند توصیف VERA در §5.1.

**اقدام — نیازمند مدرک/ارزیابی:** وجود دادهٔ برچسب‌خورده و اجرای ارزیابی در مدارک موجود احراز نشده است. تا زمان ارائهٔ این مدارک، بند آغازین §5 به پروتکل تبدیل شود.

**متن پیشنهادی برای آغاز §5:**

> This section specifies the protocol for evaluating retrieval correctness and end-to-end engineering change impact analysis against the research questions. Completion of the evaluation requires versioned scenarios, expert reference annotations, recorded configurations and model runs, and documented outcomes. The protocol distinguishes software regression verification from the correctness of engineering judgments and from measured engineering effort.

**§5.1 — اختلاف نسخهٔ داده:** مقاله تعداد مشخصی برای InternalElementها بیان می‌کند که با شمارش snapshot فعلی مخزن همسان نیست. عدد مقاله به عدد محیط فعلی تغییر داده نشود، مگر پس از تعیین فایل/نسخه، دامنهٔ شمارش، query شمارش، حذف تکرار و وضعیت inference. تعداد مخزن توسعه، خودبه‌خود آماری برای آزمایش مقاله نیست. تعداد مخزن در این راهنما به‌عنوان نتیجهٔ تازه وارد متن مقاله نشده است.

**متن پیشنهادی جایگزین بند §5.1، بدون واردکردن عدد تأییدنشده:**

> The VERA chemical pilot plant provides the application setting for the proposed evaluation, as illustrated in Figures 3 and 4. Its AML representation supplies the engineering components, attributes, and relationships against which formalized changes are assessed. The evaluation uses a frozen RDF snapshot comprising the engineering model, AAS change records, and explicit cross-model links. The dataset manifest must identify the source versions, graph scope, file hashes, counting queries, and entailment policy. Dataset counts are reported only for that documented snapshot. The availability of graph structure does not imply that all physical dependencies required by a change scenario are represented.

**Figures 3–4:** تغییر علمی جدیدی لازم نیست، مگر آنکه نسخهٔ مدل با تصویر/P&ID متفاوت باشد. ارجاع فعلی، مجوز استفاده و تطابق داده با تصویر توسط نویسندگان تأیید شود؛ ویژگی فیزیکی جدیدی از تصویر استخراج و به نتایج اضافه نشود.

## ۱۴. §5.2 — Evaluation Criteria and Methodology

**محل:** صفحات ۸–۹؛ کل §5.2، خصوصاً معادل‌گرفتن query success با کفایت و ادعای کاهش bias به صرف مستقل‌بودن LLM judge.

**اقدام — تکمیل پروتکل:** بندهای فعلی با متن زیر جایگزین شوند. شاخص‌ها تعریف می‌شوند؛ برای آن‌ها هیچ مقدار یا نتیجه‌ای ارائه نمی‌شود.

**متن پیشنهادی:**

> Evaluation separates three questions: whether the requested change scope is preserved, whether retrieval returns the intended engineering evidence, and whether the resulting interpretation is justified. Reference annotations are prepared from the fixed scenario and graph snapshot by engineering experts. They identify the selected records, relevant assets and paths, operation-specific information requirements, and consequences that cannot be established from the available data. The annotation instructions, reviewer roles, disagreement-resolution procedure, and treatment of genuinely ambiguous cases must be documented before scoring.
>
> Retrieval is assessed using query validity, execution outcomes, and semantic comparison with reference evidence. Syntactic validity and successful execution are necessary but insufficient: target selection, relation direction, type restrictions, structural paths, datatypes, and units must also match the information requirement. Empty results are distinguished from retrieval failures and from incorrectly scoped queries. Scope preservation requires coverage of exactly the requested records; omission and unintended inclusion are recorded separately.
>
> End-to-end assessment measures affected-asset and dependency-path precision and recall against expert annotations, unsupported claims, citation validity, and correct handling of unavailable information. Asset/path metrics apply to annotated sets rather than to a single preferred wording. Citation scoring distinguishes source-row existence and asset membership from whether the cited evidence actually supports the interpretation. Cases where the available graph does not establish a physical consequence are scored for appropriate uncertainty rather than rewarded for confident speculation. Completeness is assessed relative to the declared task and available evidence.
>
> Human review evaluates engineering interpretations using a predefined rubric. An LLM judge, if used, is supplementary and must be identified by model, prompt, and version. Using a different judge model does not eliminate evaluation bias or establish ground truth. Blinded review where feasible, expert adjudication, and documented disagreements are used to assess the reliability of judgments. Repeated runs characterize output variation; incomplete and failed runs remain in the reported outcomes.
>
> Efficiency assessment records end-to-end latency, actual model invocations, provider-reported input and output usage, cache-related usage, and stopping conditions. Missing usage data are reported as unavailable. Cost claims require the applicable provider prices and billing categories for the measured runs; fewer prompt characters alone do not establish monetary savings. Claims about reduced engineering effort require a separately measured human-work baseline with a defined task and comparable review requirements.

## ۱۵. §5.3 و Table 3 — Engineering Change Scenarios

**محل:** صفحهٔ ۹؛ بند §5.3 و عنوان/ستون `Num.` در Table 3.

**اقدام — نیازمند مدرک/ارزیابی:** سه دستهٔ C1 تا C3 و مثال‌های اصلی قابل حفظ‌اند. تعدادهای موجود، بدون scenario manifest و run record، به‌عنوان تعداد آزمایش تکمیل‌شده گزارش نشوند. داشتن فایل‌های TTL، به‌تنهایی تحقق کل طرح Table 3 را ثابت نمی‌کند.

**متن پیشنهادی جایگزین بند:**

> The planned scenario design distinguishes parameter modifications (C1), structural modifications (C2), and composite or interdependent modifications (C3), following the categories used in the application context [23]. Table 3 provides representative scenario descriptions, not experimental outcomes. Each evaluated case requires a versioned change input, target graph snapshot, requested selection, expert reference annotation, and run record. Planned case counts and completed evaluated cases are reported separately. Category membership and reasoning difficulty are checked against the actual operations and dependencies of each case rather than inferred solely from its label.

**عنوان پیشنهادی Table 3:**

> Table 3. Planned engineering change scenario categories and representative examples [23].

**اصلاح ستون‌ها:** `Feedback type` به `Change category` تغییر کند. اگر نویسندگان طرح تعدادهای اصلی را حفظ می‌کنند، `Num.` به `Planned cases` تغییر کند؛ تعداد اجراشده در جدول نتایج و فقط بر اساس رکورد واقعی بیاید. مثال‌های فعلی به‌عنوان مثال بمانند و پاسخ صحیح یا نتیجهٔ مدل به آن‌ها اضافه نشود. تناسب مثال C2 با عنوان structural بررسی شود، زیرا مثال فعلی ترکیبی از افزودن ویژگی و تغییر پارامتر است؛ برچسب نهایی باید بر اساس تعریف عملیاتی دسته‌ها تعیین شود.

## ۱۶. §5.4 — Query Generation Evaluation

**محل:** صفحهٔ ۹؛ بخش فعلاً خالی است.

**متن پیشنهادی برای پروتکل:**

> Query-generation evaluation uses fixed information requirements with expert-checked reference evidence. It records first-attempt validity and execution outcomes separately from outcomes obtained after bounded repair. Executed result sets are checked for semantic sufficiency, including exact target scope, intended predicates and paths, returned term types, and relevant units. Equivalent query formulations are accepted when they retrieve the required evidence; string equality with one reference query is not required.
>
> Validation failures, execution errors, timeouts, empty but valid results, repair exhaustion, and semantically insufficient results are recorded as distinct outcomes. Failed cases are not removed from the denominator. Read-only and scope checks are evaluated separately from engineering relevance. Backend, graph snapshot, query limits, and inference settings are held fixed or reported as explicit experimental factors.
>
> Cases handled by prepared standard retrieval are reported as that retrieval mode and are not counted as successful LLM query generation. Model-generated and standard initial retrieval are compared under the same information requirements. A supplementary LLM judgment may assist review, but reference-result checking and expert adjudication determine semantic correctness.

## ۱۷. §5.5 — End-to-End CIA Evaluation و هزینه

**محل:** صفحهٔ ۹؛ خط فعلی `LLM without KG VS Multi-agent + KG VS Single-agent + KG` تمام محتوای این بخش است.

**اقدام — تکمیل پروتکل:** این خط با متن زیر جایگزین شود. مقایسهٔ مدل، الگوریتم، prompt و فشرده‌سازی با هم مخلوط نشوند.

**متن پیشنهادی:**

> The end-to-end protocol compares an LLM without graph retrieval, a single-agent configuration with graph retrieval, and the specialized multi-agent configuration with graph retrieval. All conditions use the same natural-language tasks, formalized changes, target model configuration, and predefined scoring rubric. The graph-enabled conditions use the same frozen graph and comparable retrieval access. The graph-free condition receives the same explicitly declared non-graph input but no retrieved graph evidence. It is not required to invent graph-row citations; provenance is scored against the sources actually available in each condition, while unsupported engineering claims are assessed consistently.
>
> Algorithm and prompt revisions are first compared with the model, source data, and selected records held fixed. Model comparisons are performed separately using the same evaluation protocol. Requested-record selection, missing or duplicate indices, unresolved references, operation-specific states, typed values and units, negative cases, and insufficient physical semantics are included in the test design. These cases evaluate generic behavior rather than success on a single named component or change selection.
>
> Standard versus agent-planned initial retrieval is treated as a separate experimental factor. Its effect is not attributed solely to adding a KG or multiple agents. Execution budgets are declared for every condition, with separate analyses where equal invocation limits would otherwise confound role overhead and information access. All outcomes, including explicit incomplete results and limit exhaustion, are retained.
>
> Context representation and cache reuse are evaluated separately from model choice. With the model fixed, context variants are assessed for affected-asset/path judgments, evidence interpretation, citation validity, uncertainty handling, actual usage, and latency. Software round-trip preservation of RDF terms is checked alongside expert assessment of the resulting interpretations. A representation is not accepted solely because it is shorter or reversible.
>
> Independent repeated-inference trials run without full-result reuse. Cold inference and warm-cache serving are reported separately; a reused answer is not counted as a new independent model judgment. The graph identity and cache configuration are recorded, and unavailable usage fields remain explicit. This design allows any measured efficiency change to be considered together with quality and provenance rather than assumed from reduced context size.

## ۱۸. §6 — Evaluation Results

**محل:** صفحهٔ ۹؛ فقط جملهٔ `This section presents the results of the presented evaluation scenarios` وجود دارد؛ جدول نتیجه یا دادهٔ تحلیلی ارائه نشده است.

**اقدام — نیازمند ارزیابی واقعی:** این بخش با نوشتن متن قابل تکمیل علمی نیست. تا زمان افزودن رکوردهای واقعی، جملهٔ فعلی با متن شفاف زیر جایگزین شود. این متن، علامت وضعیت پیش‌نویس است و جای نتایج لازم برای نسخهٔ نهایی پژوهشی را نمی‌گیرد.

**متن پیشنهادی موقت:**

> No completed comparative evaluation results are included in the present draft. Results will be reported after the protocol has been executed and the scenario set, expert annotations, configurations, and run records have been documented. The current draft therefore does not establish comparative accuracy, cost reduction, reduced engineering effort, or superiority of a model or agent configuration.

**ساختار لازم پس از آزمایش؛ تمام خانه‌ها تا آن زمان خالی بمانند:**

| جدول/گزارش لازم | فیلدهای مبتنی بر رکورد واقعی |
| --- | --- |
| جمعیت آزمایش | scenario IDs، دسته، تعداد واقعی اجراشده/ناموفق، annotation revision |
| بازیابی | retrieval mode، مدل/نسخه، وضعیت attempt اول، repair، کفایت معنایی، timeout/خطا |
| کیفیت CIA | معیار تعریف‌شده، condition، خروجی داوری، موارد unsupported و unknown، روش تجمیع |
| provenance | اعتبار ارجاع و پشتیبانی معنایی، با مخرج روشن و تفکیک شرط‌ها |
| مصرف و زمان | cold/warm، invocation و usage واقعی، latency و unavailableها |
| تغییرپذیری و خطا | تکرارهای مستقل، توزیع خروجی‌ها، incompleteها و تحلیل موردی قابل ردیابی |
| پاسخ RQ1/RQ2 | استنتاجی که مشخصاً به دادهٔ گزارش‌شده و محدودیت‌های آن وصل باشد |

هیچ سلول نامعلوم با صفر پر نشود. تعداد تست‌ها، پوشش کد، اجرای smoke، زمان یک query محلی یا کاهش کاراکتر prompt به‌عنوان دقت CIA، benchmark مدل یا صرفه‌جویی مالی وارد این بخش نشود. اگر run record قدیمی موجود است، فقط مقادیر همان اجرا و همان نسخه با منبع دقیق درج شوند.

## ۱۹. §7 — Discussion & Limitations

**محل:** صفحهٔ ۹؛ بخش فعلاً خالی است.

**متن پیشنهادی:**

> The approach is limited by the coverage and semantics of its engineering graph. Missing cross-model links, unresolved target references, incomplete technical states, and ambiguous type or unit information can prevent a justified conclusion. A structurally valid path establishes represented connectivity, but it may not establish physical propagation, direction, magnitude, or operational risk. Such consequences must remain explicit uncertainties unless supported by appropriate engineering semantics and expert validation.
>
> Scope and provenance checks address specific software failure modes without proving the correctness of an engineering judgment. A cited row may exist and mention the relevant asset while still being insufficient for the claimed interpretation. Likewise, a successful SPARQL execution does not prove that the query retrieved all necessary evidence. Final LLM review is an additional consistency check, not a formal verifier or a substitute for engineering approval.
>
> Finite retrieval horizons, query deadlines, context limits, and inference budgets constrain the analysis. Their exhaustion is reported rather than hidden, and completeness is interpreted relative to the stated task and evidence. A bounded initial dependency search must not be interpreted as the boundary of actual physical effects. Variability in LLM output and bias in automated judging remain evaluation concerns even when model settings are held fixed.
>
> Context compaction and caching introduce additional evaluation requirements. Preserving serialized source information does not guarantee preservation of model interpretation, and cache reuse cannot replace independent trials of inference quality. Efficiency conclusions require measured usage and clearly separated cold and warm conditions. Dataset versions and annotation procedures also limit reproducibility and the generalization of findings beyond the documented cases.
>
> The implemented prototype provides advisory CIA and does not apply changes to external engineering tools. Upstream conversion and downstream execution remain integration boundaries. Any future closed-loop workflow requires separately specified execution interfaces, authorization, validation, and recovery behavior. The present architecture alone does not establish industrial deployment readiness or reduced engineering effort.

## ۲۰. §8 — Conclusion

**محل:** صفحهٔ ۹؛ بخش فعلاً خالی است.

**متن پیشنهادی بدون ادعای نتیجه:**

> This work presents an evidence-oriented integration of knowledge-graph retrieval and specialized LLM roles for advisory engineering change impact analysis. The revised method preserves the selected-change scope, resolves structured source references, and uses bounded retrieval, traceable evidence, and consistency review. The prototype returns analysis results with explicit limitations; it does not execute engineering changes in external tools. Establishing comparative effectiveness, efficiency, and engineering suitability requires the documented expert-validated evaluation. Integration with external change execution remains a separate direction for future work.

## ۲۱. موارد نیازمند تأیید نویسندگان و ویرایش نهایی

| محل | تصمیم لازم؛ بدون حدس‌زدن اطلاعات |
| --- | --- |
| Funding، صفحهٔ ۲؛ عبارت `funded by the National Science Foundation` | سازمان، پروژه و شمارهٔ حمایت از سند رسمی تأیید شود. صرف وجود Factory-X اجازهٔ جایگزینی نام حامی را نمی‌دهد. تا تأیید، این بند آمادهٔ انتشار نیست. |
| Table 2 و §4 | مدل‌ها، شناسه‌ها، مجوزها، نسخه‌ها، پارامترها و انجام‌شدن benchmark با رکورد واقعی تأیید شوند. |
| Table 3، §§5–6 | corpus، برچسب‌گذاری و تعداد اجراهای کامل از برنامهٔ آزمایش تفکیک شوند. |
| Figure 1 | مرز اجراشده، کنترلر، مسیر standard retrieval و اجزای بیرونی در خود شکل اصلاح شوند؛ فقط تغییر کپشن کافی نیست. |
| Figure 2 | تصویر متعلق به نسخهٔ گزارش‌شده باشد و پاسخ نمایشی به‌عنوان نتیجهٔ علمی تلقی نشود. |
| Figures 3–4 و References | استناد و مجوزهای فعلی بررسی شوند. منبع، نویسنده، DOI یا نتیجهٔ تازه‌ای در این راهنما ساخته نشده است. |
| متن و صفحه‌آرایی | `Administartion` → `Administration`، `this issues` → `these issues`، `modified componente` → `modified components`؛ یکسان‌سازی EC/ECs و شمارهٔ واقعی صفحات. |

پیش از ارسال نسخهٔ نهایی، عبارت‌های `validated`، `accurate`، `reliable`، `benchmarked`، `closed-loop`، `automatic execution` و `reduces` در **ادعاهای مربوط به این پژوهش** دوباره جست‌وجو شوند. هرکدام باید به شواهد واقعی متصل، به هدف/پروتکل تبدیل یا حذف شود؛ نقل توصیف کارهای دیگر در Related Work بدون بررسی منبع تغییر نکند.

## ۲۲. مبنای پیشنهادها و مسیر پیگیری

| مدرک | نقش در این راهنما |
| --- | --- |
| [مقالهٔ اصلی](../LLM4CIA.pdf) و [متن کامل Markdown](LLM4CIA_PAPER.md) | عبارت‌های موجود، شمارهٔ بخش‌ها، شکل‌ها و وضعیت خالی/ناتمام ارزیابی |
| [هم‌خوانی پیاده‌سازی و مقاله](IMPLEMENTATION_ALIGNMENT.md) | ریشهٔ ایرادها، محدودیت داده، تغییرات الگوریتم و variant کنترل مصرف |
| [گزارش راستی‌آزمایی نرم‌افزار](VERIFICATION.md) | حدود شواهد توسعه؛ این گزارش به نتایج علمی مقاله تبدیل نشده است |
| [selection](../llm4cia/selection.py)، [scope](../llm4cia/scope.py)، [changes](../llm4cia/changes.py) | انتخاب رکورد، حل مرجع و وضعیت‌های typed |
| [query](../llm4cia/query.py)، [retrieval](../llm4cia/retrieval.py)، [graph](../llm4cia/graph.py)، [graph_worker](../llm4cia/graph_worker.py) | اعتبارسنجی پرس‌وجو، مسیر بازیابی استاندارد و اجرای محدود |
| [service](../llm4cia/service.py)، [agents](../llm4cia/agents.py)، [evidence](../llm4cia/evidence.py) | حلقهٔ تحلیل، مرز نقش‌ها، ارجاع‌ها، coverage و review |
| [context](../llm4cia/context.py)، [cache](../llm4cia/cache.py)، [usage](../llm4cia/usage.py)، [config](../llm4cia/config.py) | نمایش شواهد، reuse، مصرف واقعی و محدودیت‌های اجرایی |

**اولویت اجرا:** ابتدا دامنه و ادعاها در Abstract/§1/§2.5/§3 اصلاح شوند؛ سپس روش و شکل‌ها و §4 با نسخهٔ انتخاب‌شده هماهنگ شوند؛ بعد پروتکل ارزیابی تثبیت و اجرا شود. تنها پس از آن §6 و جملات نتیجه‌محور Abstract/Conclusion با نتایج واقعی تکمیل شوند. این فایل هیچ استقرار یا تغییری در مدل، کد اجرایی یا مقالهٔ مبنا انجام نمی‌دهد.
