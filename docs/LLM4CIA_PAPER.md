# Agentic LLM-Driven Engineering Change Impact Analysis across Engineering Toolchains Using Semantic Knowledge Graphs

> **Source and transcription status:** Complete reading copy of the repository's [source PDF](../LLM4CIA.pdf), transcribed into Markdown. Source locators below refer to **physical PDF pages 1-11**, including the highlights cover; the article's printed page numbering is inconsistent and ends at “Page 10 of 9.” Line wrapping, discretionary line-break hyphens, and extraction spacing have been normalized. The original wording, claims, model identifiers, reference numbering, tables, equation, algorithm, and figure captions are retained. Editorial notes are explicitly labeled. The source is an unfinished manuscript: its highlight items and sections 3.3, 3.4, 5.4, 5.5, 6, 7, and 8 contain placeholders or little/no substantive text. No missing methods or results have been supplied. This document records the paper's content rather than confirming its claims against the implementation.

## Highlights

*Source: [physical page 1](../LLM4CIA.pdf#page=1).*

**Agentic LLM-Driven Engineering Change Impact Analysis across Engineering Toolchains Using Semantic Knowledge Graphs**

Hesam Rezaee Ahvanouee, Sina Namaki Araghi, Marcel Auer, Mohammad Hossein Rimaz, Mike Barth, Alexander Fay

- Research highlights item 1
- Research highlights item 2
- Research highlights item 3

*Editorial note: These three generic highlight items are placeholders in the source.*

## Authors and article information

*Source: [physical page 2](../LLM4CIA.pdf#page=2).*

**Hesam Rezaee Ahvanouee**<sup>a,*</sup>, **Sina Namaki Araghi**<sup>b</sup>, **Marcel Auer**<sup>c</sup>, **Mohammad Hossein Rimaz**<sup>d</sup>, **Mike Barth**<sup>c</sup> and **Alexander Fay**<sup>a</sup>

- **a:** Chair of Automation, Ruhr-University Bochum, Bochum, Germany
- **b:** Production Engineering Laboratory, Tarbes University of Technology, Tarbes, France
- **c:** Chair for Interconnected and Secure Automation Technology, Karlsruhe Institute of Technology (KIT), Karlsruhe, Germany
- **d:** metaphacts GmbH (Part of Digital Science), Walldorf, Germany

**Keywords:** Change Impact Analysis; Agentic LLM; Engineering Change Propagation; Knowledge Graph; Industry 4.0.

**Funding note (source wording):** “This document is the results of the research project funded by the National Science Foundation.”

**Corresponding author:** Hesam Rezaee Ahvanouee, [Hesam.RezaeeAhvanouee@rub.de](mailto:Hesam.RezaeeAhvanouee@rub.de).

**ORCID(s) listed in the source:**

- H.R. Ahvanouee: `0000-0002-4371-5394`
- S.N. Araghi: `0000-0002-9075-1419`
- M. Auer: `0009-0008-9629-9807`
- M. Barth: `0000-0003-2337-063X`
- A. Fay: `0000-0002-1922-654X`

**Publication status displayed in the source:** Preprint submitted to Elsevier.

## Abstract

*Source: [physical page 2](../LLM4CIA.pdf#page=2).*

Engineering changes (ECs) are inevitable in modern product development within the Industry 4.0 paradigm, where modifications propagate across interconnected engineering disciplines throughout an integrated engineering toolchain. Managing this change propagation is challenging due to complex semantic dependencies and the effort required for manual impact assessment and change implementation. This paper presents an engineering change propagation approach that combines a semantic Knowledge Graph (KG) with agentic Large Language Models (LLMs) to automate engineering change management. The KG provides explicit semantic relationships for accurate dependency tracing, change propagation analysis, and context-aware impact assessment. Building on this semantic foundation, the developed agentic LLM-based framework performs automatic change impact analysis by identifying affected engineering artifacts. Beyond impact prediction, the proposed approach enables the automatic application of validated changes, establishing a closed-loop engineering change workflow within an integrated engineering toolchain. The integration of KGs and agentic LLMs enables semantic reasoning over engineering dependencies, reduces manual effort, and supports automated change propagation across heterogeneous engineering environments. The proposed approach is validated through the Factory-X project.

## 1. Introduction

*Source: [physical pages 2-3](../LLM4CIA.pdf#page=2).*

In collaborative engineering toolchains and manufacturing environments, identifying and selecting appropriate engineering components based on project requirements requires effective collaboration among suppliers, industry partners, and users. Such collaboration is essential for reducing development and manufacturing time and costs [1]. However, collaborative engineering activities may lead to Engineering Changes (ECs), which are defined as modifications to the form, fit, materials, dimensions, functions, or other characteristics of engineering components [2, 3]. These changes, together with the corresponding updates to engineering artifacts throughout the engineering toolchain, must be managed systematically to maintain consistency and traceability across the involved systems [1]. Consequently, Engineering Change Management (ECM) has become an important concern in engineering toolchains, particularly for controlling the costs associated with ECs and reducing the time required for their management and propagation [4, 5].

Despite its strategic importance, existing ECM processes often operate within heterogeneous IT landscapes and rely on inconsistent documentation practices. As a result, interoperability and traceability across the entire engineering change process are considerably reduced [6].

Within the overall ECM process, a major challenge is accurately identifying the consequences of ECs before they are implemented. Change Impact Analysis (CIA) is therefore a crucial step for determining affected engineering artifacts, estimating propagation paths, and supporting informed decision-making [7]. However, conventional CIA approaches predominantly rely on manually maintained traceability links, predefined dependency rules, or expert knowledge. These techniques become increasingly difficult to maintain in large-scale engineering environments characterized by heterogeneous data sources, evolving system architectures, and complex semantic relationships. As a result, impact assessment often remains labor-intensive, incomplete, and prone to inconsistencies, limiting the level of automation achievable in modern engineering toolchains [8].

To overcome the limitations of conventional CIA, particularly its dependence on manually maintained traceability links, predefined dependency rules, and expert knowledge in heterogeneous engineering environments, knowledge-based approaches exploit explicit semantic representations of engineering knowledge and relationships [9]. Functional knowledge models reduce the complexity of impact analysis by focusing on functional relationships rather than numerous component-level dependencies, thereby improving automation and reducing analysis effort [10]. Likewise, ontology- and Semantic Web-based approaches formalize semantic relationships among engineering artifacts and support automated reasoning to identify affected model elements. However, these methods still rely on manually developed ontologies, predefined reasoning rules, and domain-specific knowledge models, limiting scalability, interoperability, and the integration of heterogeneous engineering data, thereby motivating the use of Knowledge Graphs (KGs) for more comprehensive and flexible CIA [11].

More recently, Large Language Models (LLMs) have emerged as a promising complementary technology for CIA due to their ability to interpret heterogeneous natural-language information and capture complex semantic relationships [12]. Unlike conventional rule-based approaches, LLMs can analyze unstructured textual engineering descriptions and infer potential dependencies without requiring every relationship to be explicitly encoded in predefined rules [13]. Studies on LLM-based CIA have demonstrated improvements in analysis efficiency compared with manual approaches, while also reducing the effort required from engineers to identify potentially affected artifacts [14]. Furthermore, the integration of domain-specific knowledge through retrieval mechanisms can improve the quality of impact predictions by providing LLMs with relevant contextual information [15]. However, LLMs alone may produce inconsistent or insufficiently grounded results, particularly in complex engineering environments where reliable traceability and explicit domain knowledge are required [16]. This motivates combining LLMs with structured semantic representations, such as Knowledge Graphs, where the KG provides explicit and traceable engineering knowledge while the LLM provides flexible semantic interpretation and reasoning capabilities.

Motivated by this gap, this paper proposes an integrated framework that combines a semantic KG with agentic LLMs for the closed-loop ECM. The KG provides a structured and traceable representation of ECs, engineering models, and their dependencies, supporting context-aware CIA. Building on this knowledge, LLM agents interpret change requests, identify affected engineering artifacts, and assess potential change impacts before execution. The main contributions are twofold: (i) an agentic, KG-driven framework for automated CIA and context-aware reasoning, and (ii) a closed-loop workflow that integrates impact assessment with automated EC implementation across heterogeneous engineering tools in Industry 4.0 environments.

Given the proposed approach, its effectiveness must be assessed in terms of its ability to support engineering experts in CIA and to improve the efficiency and quality of CIA. To systematically evaluate the efficacy of this approach, this study addresses the following primary Research Questions (RQ):

- **RQ1:** To what extent can agentic LLMs support engineering experts in performing KG-driven CIA?
- **RQ2:** How can KG-based semantic backbone improve the effectiveness of agentic LLM-based CIA?

The remainder of this paper is structured as follows. Section 2 reviews related work and relevant technologies. Section 3 presents the proposed concept. Section 4 describes the implementation of the proposed concept. Section 5 introduces the evaluation methodology and experimental scenarios. Finally, Section 7 presents the implementation results and limitations, while Section 8 concludes the paper with a brief summary.

## 2. Related Work

*Source: [physical pages 3-5](../LLM4CIA.pdf#page=3).*

This section reviews existing research on the integration of LLMs with semantic knowledge for ECM, with particular emphasis on CIA and change propagation across integrated automation toolchains.

### 2.1. Engineering Changes in Industry 4.0

As a fundamental component of the Industry 4.0 paradigm, the Asset Administartion Shell (AAS) provides a standardized digital representation of an asset with uniform interfaces that facilitate interoperable information exchange. It connects the asset, its digital data model, and its administrative interface within a single standardized structure [17].

An initial step toward AAS-based change management is provided by the ProductChangeNotification (PCN) submodel, which is aligned with VDMA 24903. It facilitates the interoperable exchange of product change notifications between suppliers and users of industrial components. However, its primary focus is on supporting the operational and supply-chain communication of product changes rather than managing project-level changes throughout the development or modification process. Consequently, this submodel does not provide a comprehensive semantic representation of ECs within an engineering project, including the type of change, the affected components, and the relationships among them. [18, 19].

In contrast, the ModelChangeNotification (MCN) proposed in [20] focuses on changes to AAS models by communicating element-level modifications to dependent operators. Whereas PCN is designed to report product-level changes, MCN primarily addresses the evolution of AAS templates and facilitates the identification of dependent AAS instances that may be affected by such changes. Nevertheless, its scope is centered on AAS model evolution rather than on providing a comprehensive representation of ECs as project-level change records.

The aforementioned limitations of MCN and PCN in representing ECs as project-level change records highlight the need for a dedicated and semantically enriched AAS submodel capable of supporting the structured representation and management of ECs beyond simple notification mechanisms. Therefore, a specialized submodel for deterministic ECs is proposed [21]. In this model, ECs are structured into clearly defined change records, each representing the smallest indivisible, logically consistent unit of change [22].

Nevertheless, the creation of AAS-based EC representations remains largely manual, labor-intensive, and time-consuming, thereby significantly limiting their scalability and industrial applicability. To address this issues, [23] proposed an agentic LLM-based framework for the automatic generation of AAS-based formalized ECs from unstructured textual engineering feedback. The proposed framework decomposes unstructured engineering feedback into atomic modification intents, semantically interprets and formalizes these intents as formalized AAS engineering change records, and automatically propagates the resulting changes to engineering models in AutomationML (AML) format through agent-based orchestration. By automating the transformation of natural language (NL) feedback into machine-interpretable engineering change representations, the approach significantly reduces the effort required for manual AAS model creation and enables engineering change management for previously unsupported unstructured EC information.

### 2.2. Change Impact Analysis

Modern engineering systems are characterized by tightly coupled requirements, components, and processes, making Change Impact Analysis (CIA) indispensable for identifying and assessing the consequences of design modifications across the system lifecycle [7]. Classic CIA techniques primarily rely on dependency analysis, traceability models, graph-based representations, information retrieval, and expert knowledge to estimate the consequences of ECs [24]. These approaches provide structured mechanisms for identifying direct dependencies and supporting decision-making; however, they often struggle to capture implicit semantic relationships, require extensive manual maintenance of traceability links, and exhibit limited scalability when applied to large, heterogeneous engineering systems [8].

A growing body of research has focused on integrating LLMs into CIA to overcome these limitations [14]. Recent studies demonstrate that LLMs significantly improve the interpretation of engineering documents by reasoning over NL descriptions and identifying indirect or semantic dependencies that conventional rule-based approaches frequently overlook [15]. Furthermore, Retrieval-Augmented Generation (RAG) has emerged as an effective mechanism for enriching LLMs with domain-specific knowledge, thereby reducing hallucinations and improving the accuracy and explainability of impact predictions [14, 15].

Furthermore, Ontology-based approaches have also been explored to improve CIA by explicitly modeling semantic relationships among engineering artifacts, including requirements, functions, behaviors, structures, and interfaces [9]. Through Semantic Web technologies and rule-based reasoning, these methods enable automated inference of change propagation paths and improve the consistency and traceability of ECs across interconnected system models [11]. However, their effectiveness largely depends on manually constructed ontologies and predefined reasoning rules, which limits scalability and adaptability in dynamic engineering environments.

### 2.3. KG-based Representation of AAS & AML

KG provides a suitable foundation for integrating heterogeneous engineering information by explicitly representing entities, their relationships, and associated semantics. This representation facilitates semantic querying, knowledge integration, and automated reasoning across interconnected data sources. The mentioned capabilities of KG and the complexity of the AAS metamodel have led to ongoing discussions about the most appropriate approach for representing it in KG. Bader et al. [25] introduced a standardized one-to-one mapping that faithfully reproduces the AAS structure as an RDF graph. However, some researchers have criticized this representation for being excessively nested and generic, which can complicate efficient querying. In contrast, Rimaz et al. [26] maintain that the official standardized mapping remains effective despite its structural complexity. They developed the first open-source tool for directly transforming standard AAS serializations, including JSON and XML, into the official RDF representation. Their findings indicate that, although the one-to-one mapping introduces substantial levels of indirection, this complexity does not hinder effective rule-based reasoning.

The challenges associated with representing the information in RDF are not unique to AAS and similar issues have been investigated for AML. Although AML captures complex relationships among engineering entities, its XML-based serialization primarily follows a hierarchical structure, limiting semantic querying, validation, and integration with heterogeneous data sources. Consequently, several studies have investigated the transformation of AML into ontology-based KGs using RDF and OWL [27-30]. Existing approaches have largely focused on data integration, while the potential of AML knowledge graphs for semantic querying, reasoning, and logical validation remains comparatively underexplored. Westermann et al. [31] addressed this gap by developing an updated AML ontology together with an open-source RML-based transformation tool.

### 2.4. Collaborative Engineering in Factory-X

Manufacturing-X is a cross-industry initiative that aims to establish an AAS-based data ecosystem to enhance the interoperability, security, and sovereignty of industrial data exchange [32]. To realize this vision across different industrial sectors, several Manufacturing-X use cases, such as Catena-X[^1], Chem-X[^2], and Factory-X[^3], are developing AAS-based ecosystems and supporting toolchains. Among these initiatives, Factory-X focuses on the automation industry and aims to facilitate collaborative engineering workflows for the development of automation solutions involving multiple stakeholders [1].

Within a Factory-X-oriented ecosystem, the solution-finding process consists of several interconnected steps, including the definition of requirements for automation projects, the automated identification of appropriate solutions that satisfy these requirements, the collaborative refinement of the identified solutions, and their subsequent virtual commissioning [33]. The AAS acts as a key enabler of interoperability throughout this process by linking the steps and enabling the consistent exchange of information across the automation toolchain [1]. Building upon the basic concept introduced in the first use case of the Factory-X project, the proposed approach in [22] extends this functionality by supporting the automated extraction of AAS-based requirements and the formalization of collaboration results using the AAS. The improved concept assumes that heterogeneous engineering artifacts within a project can be represented and semantically integrated into a unified AML model. From this integrated model, AAS-based requirements can be automatically extracted using an AAS generator [22]. Subsequently, the generated AAS-based requirements are processed by supplier-side solution-finding tools to identify suitable engineering solutions, including automation components and their corresponding AAS-based representations. These solutions are then introduced into the collaborative engineering phase, where they undergo further refinement and validation [22]. The collaborative phase involves the joint refinement and evaluation of engineering solutions by multiple stakeholders and vendors, supported by platform interfaces and PLM-related information. This process yields a validated engineering solution as well as structured engineering feedback represented through the *FormalizedEngineeringChange* submodel [21]. During iterative refinement, changes to component properties, parameter values, or functional relationships may occur. Such modifications can constitute ECs that affect the automation project. The corresponding AAS-based feedback is therefore transferred back to the AML-centered engineering environment, where the identified changes are either applied to the relevant engineering models through rule-based EC propagation mechanisms [21], or automatically derived from textual engineering feedback as formalized EC records and propagated to the corresponding AML models [23].

### 2.5. Research Gap and Motivation

Existing approaches address different aspects of ECM, including AAS-based change representation and execution, KG-based semantic reasoning, and LLM-based interpretation of engineering information. However, the review of existing approaches reveals the issues that remain insufficiently addressed. Despite significant progress, existing approaches primarily emphasize impact identification and assessment while treating analysis and change execution as separate processes. Although LLM-based methods enhance semantic reasoning and KG-based approaches provide structured domain knowledge, each paradigm has inherent limitations when used independently. Consequently, an integrated framework that combines the reasoning capabilities of agentic LLMs with the structured knowledge of KGs to support both reliable impact analysis and automated change propagation remains largely unexplored. This work addresses this gap by integrating KG-assisted CIA with AAS-based engineering change propagation, enabling a continuous workflow from change interpretation and impact assessment to validated execution within heterogeneous Industry 4.0 engineering environments, as summarized in Table 1.

**Table 1. Positioning of related work and the gaps addressed by the proposed framework.**

*Source: [physical page 5](../LLM4CIA.pdf#page=5).*

| Refs. | Focus | Limitation / Gap | Our Contribution |
| --- | --- | --- | --- |
| [9, 11] | Ontology- and Knowledge Graph-based change impact analysis | Supports semantic reasoning and automated inference, but depends heavily on manually constructed ontologies and reasoning rules. | Integrates agentic LLMs with KGs to achieve adaptive reasoning, NL interaction, automated impact analysis, and change propagation within Industry 4.0. |
| [14, 15] | LLM-based change impact analysis | Improves semantic interpretation of engineering documents, but lacks structured engineering knowledge and integration with engineering change execution workflows. | Combines agentic LLM reasoning with structured KG to support reliable impact analysis while directly enabling automated engineering change execution. |
| [21, 22] | AAS-based ECs representation and change propagation management | Provides formalized ECs representations within the AAS ecosystem, but focuses on execution without CIA before implementation. | Integrates semantic CIA into the AAS-based engineering change lifecycle, enabling impact assessment before automated execution. |
| [23] | Agentic LLM-based generation of AAS-based Ecs from textual engineering feedback | Automates extraction and formalization of ECs and their propagation to engineering models, but does not evaluate the potential consequences of changes prior to execution. | Extends the agentic workflow with KG-assisted impact reasoning, allowing engineering changes to be analyzed, validated, and propagated within a unified framework. |

## 3. The Developed Approach

*Source: [physical pages 5-8](../LLM4CIA.pdf#page=5).*

The driving idea of this work is to move beyond the automatic execution of AAS-based ECs without prior impact analysis. Instead, an agentic LLM-based approach is proposed to support the generation of appropriate KG-based representations of ECs and the engineering model, the interpretation of textual impact-analysis requests, the analysis of EC propagation across the engineering model, and the automated execution of validated ECs.

The developed framework employs natural language processing (NLP) to interpret textual CIA requests and subsequently generate the corresponding SPARQL queries for retrieving the required information from KG-based representations of ECs and the engineering model. The retrieved information is then used to identify and analyze the potential impact and propagation of proposed changes across the engineering model. Based on this analysis, validated ECs can be executed on the engineering model, thereby establishing a workflow that integrates NL interaction, KG-based reasoning, impact analysis, validation, and automated change execution.

To realize this automated workflow, an agentic multi-stage LLM pipeline is employed as the underlying architectural framework. In this paradigm, multiple interacting LLM-based agents collaboratively perform specialized tasks to achieve predefined objectives. A key advantage of such agentic systems is their ability to decompose complex tasks into smaller, manageable sub-tasks, each of which can be assigned to an agent with a specific functional role [34]. Moreover, the behavior of individual agents can be guided through task-specific prompts, enabling each agent to assume a well-defined role and responsibility within the overall engineering workflow.

The designed agentic LLM-based system serves two primary purposes within the Factory-X project. Building upon the aforementioned multi-agent workflow, the system first provides a KG-based representation of the results obtained from the collaborative solution-finding phase, together with the engineering model. To this end, formalized AAS-based ECs and AML-based engineering model representations are automatically transformed into a unified KG representation, providing consistent access to, retrieval of, and analysis of heterogeneous engineering information within a common semantic representation. Second, prior to the execution of the ECs, the LLM-based agent system automatically analyzes the potential impact of the formalized ECs on the engineering model. By identifying the model elements and dependencies that may be affected by a planned EC, the system supports the validation of the proposed changes before they are applied to the engineering model.

![Figure 1. System components diagram showing LLM4ECM, the LLM4CIA orchestration, query-generation and impact-analysis agents, AAS/AML RDF conversion, GraphDB, metamodels, and the engineering toolchain.](paper-assets/figure-1-system-components.png)

**Figure 1:** System Components Diagram for Agentic LLM-based Change Impact Analysis Framework. *Source: [physical page 6](../LLM4CIA.pdf#page=6).*

Fig. 1 illustrates the functionality of the proposed agentic LLM-based framework for analyzing the impact of ECs, entitled *LLM4CIA*, integrated into the workflow of the first use case of the Factory-X project and *LLM4ECM*. In accordance with the proposed multi-agent architecture, *LLM4ECM* provides a user interface (UI) through which users can specify NL-based engineering modifications [23]. Following the collaborative solution-finding phase and the decision on the required ECs in the AML-based engineering model, the change-propagation process is initiated through the UI. The corresponding textual change description is provided as input to the *LLM4ECM* framework, which subsequently generates formalized ECs represented using the AAS model. The generated AAS-based formalized ECs, together with the AML-based engineering model, serve as the primary inputs to the proposed *LLM4CIA* framework. Within this framework, these inputs are processed by two LLM-based agents organized into a workflow and coordinated by an orchestration LLM agent. The roles and interactions of these agents are described as follows.

### 3.1. KG-based Representation of Data

The first stage of the proposed *LLM4CIA* framework is the transformation of the input engineering artifacts into machine-queryable KG representations. The framework considers two complementary sources of information: (i) the AAS-based representation of the ECs and (ii) the AML-based engineering model. The objective of this transformation is to represent both sources as RDF-based graph structures that can subsequently be queried by the LLM agents for CIA process.

The AML-based engineering model is transformed into an OWL/RDF representation using the open-source tool *aml2owl*[^4]. The transformation employs the RDF Mapping Language (RML) to map AML elements to OWL/RDF triples automatically. The mapping represents relevant AML concepts, including InternalElement, Attribute, RoleClass, SystemUnitClass, InterfaceClass, ExternalInterface, and InternalLink, as corresponding OWL classes, individuals, and relationships. The resulting representation preserves the relevant semantic relationships and is subsequently used as the KG representation of the AML-based engineering model.

In parallel, the AAS-based EC representation is transformed into RDF using the open-source *py-aas-rdf*[^5] tool. This transformation follows the official RDF representation of the AAS and is compliant with AAS (version 3.0). The tool implements a strict one-to-one mapping between the AAS metamodel and its RDF representation, covering AAS entities such as Submodels, SubmodelElements, Properties, and References. The generated RDF representation preserves the structural information of the original AAS model and supports round-trip conversion between AAS/JSON and AAS/RDF. Consequently, the resulting RDF graph provides a machine-readable representation of the EC that can be queried using SPARQL without applying semantic lifting or external ontology alignment. The resulting representations are subsequently combined into a unified KG. Formally, the KG used by the LLM4CIA framework can be defined as

$$
KG = KG_{AML} \cup KG_{AAS} \cup KG_{links} \tag{1}
$$

where $KG_{AML}$ denotes the RDF representation of the AML-based engineering model, $KG_{AAS}$ denotes the RDF representation of the AAS-based ECs, and $KG_{links}$ denotes the set of RDF statements establishing the relevant correspondences between entities in the two representations. Consequently, the unified KG provides both the structural and semantic information of the engineering model and the formalized ECs within a common queryable representation.

Once generated, the resulting KG representations are stored in a triplestore, thereby providing a unified data layer for subsequent data extraction and analysis. This centralization enables the information contained in the AML-based engineering model and the AAS-based EC representation to be accessed through SPARQL queries in a consistent manner. In particular, the SPARQL endpoint is accessed by the LLM4CIA framework through a REST API and is subsequently used for CIA process.

### 3.2. Orchestration Agent

The orchestration agent acts as the central coordination component of the proposed LLM4CIA framework. Its role is to manage the interaction between the user interface, the query generation agent, and the change impact analysis agent. Rather than performing the query generation or impact analysis itself, orchestration agent decomposes the CIA task into the required processing steps, constructs the corresponding agent contexts, transfers intermediate results between the agents, and controls the iterative execution of the workflow. The overall agentic workflow is formalized in Algorithm 1.

**Algorithm 1. Agentic Orchestration of the CIA Process**

*Source: [physical page 7](../LLM4CIA.pdf#page=7). Mathematical subscripts are represented with underscores in the transcription below.*

```text
Require: NL-based CIA request R
Require: Formalized engineering changes EC
Require: Unified knowledge graph KG
Require: AAS, AML, and RDF metamodels M
Require: Orchestration Agent A_O
Require: Query Generation Agent A_Q
Require: Impact Analysis Agent A_CIA
Ensure: CIA result I

 1: Receive R through the LLM4CIA user interface
 2: Initialize the CIA task context C with R, EC, and M
 3: A_O determines the information required for the requested CIA
 4: A_O constructs the query-generation context C_Q
 5: A_Q generates an initial set of SPARQL queries Q
 6: for all q in Q do
 7:     A_O validates q against the KG schema
 8:     if q is valid then
 9:         Execute q against KG
10:         Add the result D_q to the retrieved data set D_KG
11:     else
12:         A_O requests a corrected query from A_Q
13:         Repeat validation and execution for the corrected query
14:     end if
15: end for
16: Construct the impact-analysis context C_CIA <- (R, EC, D_KG, M)
17: A_O invokes A_CIA with C_CIA
18: A_CIA analyzes the retrieved engineering information
19: A_CIA generates an initial impact analysis result I
20: while A_CIA requires additional information do
21:     A_CIA identifies the missing information required for the analysis
22:     A_O transfers the information requirement to A_Q
23:     A_Q generates an additional SPARQL query q
24:     A_O validates q against the KG schema
25:     if q is valid then
26:         Execute q against KG
27:         Add the result D_q to D_KG
28:     else
29:         A_O requests a corrected query from A_Q
30:     end if
31:     Update C_CIA with the newly retrieved information
32:     A_O invokes A_CIA with the updated C_CIA
33:     A_CIA refines I
34: end while
35: A_O verifies the completeness and consistency of I
36: Return I to the LLM4CIA user interface
```

The process is initiated when a user submits a NL-based CIA request through the LLM4CIA user interface. The orchestration agent initializes the CIA task context using the CIA request, the corresponding formalized EC, and the AAS, AML, and RDF metamodels. Based on the requested analysis, orchestration agent determines the information required from the unified KG and constructs the context for the query generation agent. The orchestration agent subsequently invokes query generation agent to generate the SPARQL queries required to retrieve the relevant engineering information. The generated queries are validated and executed against the KG, and their results are collected in the retrieved data set $D_{KG}$. The retrieved information is then combined with the original CIA request and the formalized EC to construct the context for change impact analysis agent.

The orchestration agent also controls the iterative interaction between query generation agent and change impact analysis agent. If the change impact analysis agent determines that the available information is insufficient to complete the analysis, the corresponding information requirement is transferred back to query generation agent through orchestration agent. The query generation Agent then generates an additional SPARQL query, whose result is incorporated into the CIA context. This process is repeated until the change impact analysis agent determines that the available information is sufficient for the requested analysis. Consequently, orchestration agent provides the control layer of the proposed architecture, while the specialized agents perform query generation and impact analysis, respectively. This separation of responsibilities enables the overall CIA process to be decomposed into distinct and traceable processing steps.

### 3.3. Query Generation Agent

*Editorial note: The source contains this heading only; no section text is provided ([physical page 8](../LLM4CIA.pdf#page=8)).*

### 3.4. Change Impact Analysis Agent

*Editorial note: The source contains this heading only; no section text is provided ([physical page 8](../LLM4CIA.pdf#page=8)).*

## 4. Implementation of Proposed Concept

*Source: [physical page 8](../LLM4CIA.pdf#page=8); Figure 2 appears on [physical page 9](../LLM4CIA.pdf#page=9).*

To implement the LLM4CIA framework, as depicted in Fig. 2, and to evaluate its performance and overall viability, several open-source software components and state-of-the-art LLMs were employed. The primary objective is to assess how effectively different state-of-the-art LLMs can support engineering experts in performing KG-driven CIA.

Graphwise GraphDB[^6] (version 11.4) is employed as the triplestore for representing ECs and engineering model in a KG-based form. GraphDB provides API-based access to the stored data and enables the derivation of new semantic facts from existing knowledge through SPARQL queries. Furthermore, LangChain[^7] (version 1.2.17) was integrated with GraphDB to facilitate the development of LLM-powered applications through composable chains, tool integration, structured prompt orchestration, and agent-based workflows.

To evaluate the performance of LLM4CIA framework with different model architectures, four frontier LLMs were benchmarked: *GPT-5.5*, *GPT-OSS-120B*, *Qwen3-27B*, and *Mistral Small 4*. Their exact model identifiers, parameters, and licensing information are summarized in Table 2. All inference experiments were conducted with the temperature parameter set to 0 to account for the stochastic nature of LLM generation. By establishing a comparative baseline and evaluating the resulting outputs, we can gain insights into how effectively the proposed approach is realized in practice and how well the impact analysis mechanism performs under different model configurations.

**Table 2. LLMs Evaluated in Developed LLM4CIA Framework**

*Source: [physical page 8](../LLM4CIA.pdf#page=8). Model identifiers are copied as printed, including capitalization.*

| Model | Exact Model ID | Parameters | License |
| --- | --- | --- | --- |
| GPT-5.5 | `gpt-5.5-2026-04-24` | N/A | Proprietary |
| GPT-OSS-120B | `openai-gpt-oss-120b` | 116.8B | Apache License 2.0 |
| Qwen3-27B | `qwen-qwen3-8-27b` | 27B | Apache License 2.0 |
| Mistral Small 4 | `Mistral-small-4-119b-2603` | 119B | Apache License 2.0 |

![Figure 2. The LLM4CIA user interface, including model selection, GraphDB and model status, a natural-language user request, generated SPARQL, and change impact analysis.](paper-assets/figure-2-user-interface.png)

**Figure 2:** The Developed User Interface of *LLM4CIA* for Agentic LLM-driven Change Impact Analysis Framework. *Source: [physical page 9](../LLM4CIA.pdf#page=9).*

## 5. Evaluation

*Source: [physical pages 8-9](../LLM4CIA.pdf#page=8); Figures 3-4 appear on [physical page 11](../LLM4CIA.pdf#page=11).*

This section presents the methodology adopted to evaluate the proposed CIA approach against predefined research questions and evaluation objectives, using expert-validated ground-truth data. It describes the industrial VERA case study, the engineering change scenarios considered, the evaluation design, and the metrics used to assess the approach in terms of effectiveness, correctness, and engineering effort.

### 5.1. Industrial Case Study: VERA Pilot Plant

To evaluate the proposed framework in an industrial plant, the VERA chemical pilot plant is considered as a case study, as illustrated in Fig. 3. The VERA plant[^8] (German: **Ver**fahrenstechnische Pilot**a**nlage) comprises 8 tanks, 70 sensors, and 80 actuators interconnected through a complex piping network, as shown in Fig. 4. The AML model of the VERA plant is used as the underlying representation for performing the impact analysis of changes. The AML model contains 259 *InternalElements*, together with their associated attributes and relationships. This structured representation captures the relevant components and interconnections of the plant and therefore provides a suitable basis for defining and analyzing different change scenarios. This case study thus allows the proposed approach to be assessed across multiple change scenarios in a realistic industrial system configuration

![Figure 3. Photograph of the VERA pilot plant.](paper-assets/figure-3-vera-plant.png)

**Figure 3:** The Plant VERA [21]. *Source: [physical page 11](../LLM4CIA.pdf#page=11).*

![Figure 4. The piping and instrumentation diagram of the VERA plant.](paper-assets/figure-4-vera-pid.png)

**Figure 4:** The P&ID diagram of Plant VERA [21]. *Source: [physical page 11](../LLM4CIA.pdf#page=11).*

### 5.2. Evaluation Criteria and Methodology

LLM4CIA framework analyzes the impact of ECs by generation of SPARQL queries to extract data from modified componente and components connected to them, executing SPARQL queries, and analyzing the extracted data to find how modifications will be propagated in the engineering model. Accordingly, the evaluation focuses on two complementary aspects: (i) the correctness of the generated SPARQL queries and (ii) the quality of the NL-based impact analysis derived end-to-end from the retrieved data.

First, a generated SPARQL query is considered successful if it (i) conforms to the W3C SPARQL syntax and (ii) is structurally correct and sufficiently complete to retrieve the intended data from the target triplestore without requiring manual modification. To assess query-generation success, an LLM-as-a-judge approach is employed using a model that is independent of the models evaluated in the experiments, thereby reducing the risk of evaluation bias.

While query-generation success can be assessed according to these well-defined criteria, evaluating the NL-based impact analysis presents a different challenge. Since the same impact can be expressed using an unlimited number of NL-based formulations, automatic comparison against a single reference answer may fail to capture semantically correct variations in the generated text. Therefore, rather than relying on automatic text-matching metrics, we conduct a human evaluation to assess the quality and correctness of the impact-analysis results across different EC scenarios.

### 5.3. Engineering Change Scenarios

To evaluate how robust the proposed approach is under varying EC characteristics, the EC scenarios were divided among three change conditions (C1-C3), which represent parameter modifications, structural modifications, and composite modifications [23]. Together, these conditions reflect increasing levels of engineering complexity, ranging from independent simple modifications to changes involving multiple interrelated modifications. Table 3 summarizes the definition of each condition together with a representative example, the number of change scenarios in evaluation, and the associated dependency or ambiguity type.

**Table 3. The EC scenarios Used in Evaluation Process [23]**

*Source: [physical page 9](../LLM4CIA.pdf#page=9).*

| Cond. | Feedback type | Reasoning challenge | Representative example | Num. |
| --- | --- | --- | --- | --- |
| C1 | Parameter modification | Independent modifications | Update and increase the rotational speed of `PS2_Pumpe` from 100.0 rpm to 150.0 rpm. | 16 |
| C2 | Structural modification | Entity & relation updates | Add attribute *weight* with value 80.0 kg to `Tank2_T2`, and update the pressure of `Tank1_T1` to 5 kPa. | 16 |
| C3 | Composite modification | Interdependent changes | Replace `AD_V1` with a continuously controlled valve `AC_SV1` and keep its connections to `Pipe_V1`. | 16 |

### 5.4. Query Generation Evaluation

*Editorial note: The source contains this heading only; no evaluation details or results are provided ([physical page 9](../LLM4CIA.pdf#page=9)).*

### 5.5. End-to-End CIA Evaluation

LLM without KG VS Multi-agent + KG VS Single-agent + KG

*Editorial note: The preceding comparison line is the entire source section; no completed evaluation is provided ([physical page 9](../LLM4CIA.pdf#page=9)).*

## 6. Evaluation Results

*Source: [physical page 9](../LLM4CIA.pdf#page=9).*

This section presents the results of the presented evaluation scenarios.

*Editorial note: The source contains only the preceding sentence; there are no reported result values, result tables, or completed analysis in this section.*

## 7. Discussion & Limitations

*Editorial note: The source contains this heading only; no section text is provided ([physical page 9](../LLM4CIA.pdf#page=9)).*

## 8. Conclusion

*Editorial note: The source contains this heading only; no section text is provided ([physical page 9](../LLM4CIA.pdf#page=9)).*

## References

*Source: [physical pages 9-10](../LLM4CIA.pdf#page=9). Reference metadata and identifiers are transcribed from the PDF and have not been independently corrected or verified.*

[1] H. R. Ahvanouee, J. Hoos, B. Sautter, M. Kiele-Dunsche, D. Arnold, K. Heidrich, J. Bleibdrey, J. Schmelter, H. Haag, A. Fay, Asset Administration Shells for Integrated Toolchains and Collaborative Automation Engineering: Insights from the Factory-X Project, in: 2025 IEEE 8th International Conference on Industrial Cyber-Physical Systems (ICPS), IEEE, 2025, pp. 1-6. doi: [10.1109/ICPS65515.2025.11087834](https://doi.org/10.1109/ICPS65515.2025.11087834).

[2] G. Huang, K.-L. Mak, Current practices of engineering change management in UK manufacturing industries, International Journal of Operations & Production Management 19 (1) (1999) 21-37. doi: [10.1108/01443579910244205](https://doi.org/10.1108/01443579910244205).

[3] I. C. Wright, A review of research into engineering change management: implications for product design, Design Studies 18 (1) (1997) 33-42. doi: [10.1016/S0142-694X(96)00029-4](https://doi.org/10.1016/S0142-694X(96)00029-4).

[4] U. Lindemann, R. Kleedörfer, M. Gerst, The development department and engineering change management, in: Designers: the key to successful product development, Springer, 1998, pp. 169-182. doi: [10.1007/978-1-4471-1268-6_16](https://doi.org/10.1007/978-1-4471-1268-6_16).

[5] T. Jarratt, C. M. Eckert, N. H. Caldwell, P. J. Clarkson, Engineering Change: an Overview and Perspective on the Literature, Research in engineering design 22 (2) (2011) 103-124. doi: [10.1007/s00163-010-0097-y](https://doi.org/10.1007/s00163-010-0097-y).

[6] M. A. Mediavilla, M. Lagnese, A. Pomp, T. Meisen, Asset Administration Shell-based Engineering Change Management Process: Challenges and Ways Forward, Procedia CIRP 120 (2023) 1010-1015. doi: [10.1016/j.procir.2023.09.116](https://doi.org/10.1016/j.procir.2023.09.116).

[7] P. Rovegård, L. Angelis, C. Wohlin, An empirical study on views of importance of change impact analysis issues, IEEE transactions on Software Engineering 34 (4) (2008) 516-530. doi: [10.1109/TSE.2008.32](https://doi.org/10.1109/TSE.2008.32).

[8] J. L. de La Vara, M. Borg, K. Wnuk, L. Moonen, An industrial survey of safety evidence change impact analysis practice, IEEE Transactions on Software Engineering 42 (12) (2016) 1095-1117. doi: [10.1109/TSE.2016.2553032](https://doi.org/10.1109/TSE.2016.2553032).

[9] H. Wang, V. Thomson, C. Tang, Change propagation analysis for system modeling using Semantic Web technology, Advanced Engineering Informatics 35 (2018) 17-29. doi: [10.1016/j.aei.2017.11.004](https://doi.org/10.1016/j.aei.2017.11.004).

[10] H. Sun, M. Zhang, X. Zhang, X. Meng, A decision-making method for engineering change of commercial aircraft based on dynamic multi-layer knowledge graph, in: 2025 6th International Conference on Intelligent Computing and Human-Computer Interaction (ICHCI), IEEE, 2025, pp. 223-227. doi: [10.1109/ICHCI67614.2025.11291720](https://doi.org/10.1109/ICHCI67614.2025.11291720).

[11] H. Wang, V. Thomson, X. Zhang, Automation of change propagation analysis using functional analysis and a knowledge perspective, International Journal of Product Lifecycle Management 12 (2) (2019) 107-130. doi: [10.1504/IJPLM.2019.107004](https://doi.org/10.1504/IJPLM.2019.107004).

[12] Y. Zhang, Z. Ba, J. Mao, G. Li, Quantifying the impact of digital technology on enterprise processes using llm-based causal claim networks, Journal of Informetrics 19 (3) (2025) 101713. doi: [10.1016/j.joi.2025.101713](https://doi.org/10.1016/j.joi.2025.101713).

[13] Z. Huang, J. Ai, J. Liu, Software model generation and simulation for change impact analysis with llm, in: 2025 25th International Conference on Software Quality, Reliability, and Security Companion (QRS-C), IEEE, 2025, pp. 530-539. doi: [10.1109/QRS-C65679.2025.00071](https://doi.org/10.1109/QRS-C65679.2025.00071).

[14] A. El Asad, M. Hahn, Y. Zhai, H.-C. Reuss, Advancing Automotive Production: An LLM-based Impact Analysis for Software Updates, Procedia CIRP 134 (2025) 127-132. doi: [10.1016/j.procir.2025.02.134](https://doi.org/10.1016/j.procir.2025.02.134).

[15] D. S. Rusdianto, H. Fabroyir, U. L. Yuhana, Innovative approaches to impact analysis of requirement changes using llm in software projects, in: 2024 IEEE International Symposium on Consumer Technology (ISCT), IEEE, 2024, pp. 604-610. doi: [10.1109/ISCT62336.2024.10791169](https://doi.org/10.1109/ISCT62336.2024.10791169).

[16] H. R. Ahvanouee, M. H. Rimaz, S. Namaki Araghi, A. Fay, Generative AI-Driven Analysis within the AAS-based Data Ecosystem, in: IECON 2026-52th Annual Conference of the IEEE Industrial Electronics Society, IEEE, 2026, pp. 1-8.

[17] IDTA, Specification of the Asset Administration Shell-Part 1: Metamodel (01001-3) (2023). URL: [IDTA-01001-3-0 Specification Asset Administration Shell Part 1 Metamodel](https://industrialdigitaltwin.org/wp-content/uploads/2023/06/IDTA-01001-3-0_SpecificationAssetAdministrationShell_Part1_Metamodel.pdf).

[18] IDTA, Product Change Notifications for Industrial product types and items in manufacturing Submodel (02036) (2025). URL: [IDTA 02036 Submodel Product Change Notifications](https://industrialdigitaltwin.org/wp-content/uploads/2026/04/IDTA_02036_Submodel_ProductChangeNotifications.pdf).

[19] H. R. Ahvanouee, J. Kalhoff, O. Graeser, T. Larsen-Vefring, M. Freund, A. Nuebling, J. Heidrich, L. Schelenz, S. Schork, J. Bleibdrey, et al., Factory-X: AAS-Based Provision of Software Updates and Product Changes Across the Product Lifecycle, in: AUTOMATION 2026, Innovation trifft Anwendung, VDE, 2026, pp. 208-216.

[20] M. Auer, M. Dorn, H. R. Ahvanouee, M. Riester, A. Fay, M. Barth, A Framework for Type-Instance Conformance in Evolving Asset Administration Shell Hierarchies, in: AUTOMATION 2026, Innovation trifft Anwendung, VDE, 2026, pp. 386-395.

[21] H. R. Ahvanouee, M. Auer, M. Barth, A. Fay, AAS-based Interoperable and Collaborative Toolchain Framework for Automation Engineering, IEEE Journal of Emerging and Selected Topics in Industrial Electronics (2026). doi: [10.1109/JESTIE.2026.3709130](https://doi.org/10.1109/JESTIE.2026.3709130).

[22] H. R. Ahvanouee, A. Fay, Towards a Standardized and Dynamic Toolchain in Automation Engineering, in: 2025 IEEE 4th Industrial Electronics Society Annual On-Line Conference (ONCON), IEEE, 2025, pp. 1-6. doi: [10.1109/ONCON68412.2025.11383889](https://doi.org/10.1109/ONCON68412.2025.11383889).

[23] H. R. Ahvanouee, J. Zhang, M. Auer, G. Manca, A. Wortmann, M. Barth, A. Fay, Agentic Large Language Models for Integrating Engineering Changes in Industry 4.0 Toolchains, IEEE Journal of Emerging and Selected Topics in Industrial Electronics (2026).

[24] M. Kretsou, E.-M. Arvanitou, A. Ampatzoglou, I. Deligiannis, V. C. Gerogiannis, Change impact analysis: A systematic mapping study, Journal of systems and software 174 (2021) 110892. doi: [10.1016/j.jss.2020.110892](https://doi.org/10.1016/j.jss.2020.110892).

[25] S. R. Bader, M. Maleshkova, The Semantic Asset Administration Shell, in: M. Acosta, P. Cudré-Mauroux, M. Maleshkova, T. Pellegrini, H. Sack, Y. Sure-Vetter (Eds.), Semantic Systems. The Power of AI and Knowledge Graphs, Springer International Publishing, Cham, 2019, pp. 159-174. doi: [10.1007/978-3-030-33220-4_12](https://doi.org/10.1007/978-3-030-33220-4_12).

[26] M. H. Rimaz, C. Plociennik, L. Kunz, M. Ruskowski, Am i in good shape? flexible way to validate asset administration shell data entry via shapes constraint language, in: 2023 IEEE 28th International Conference on Emerging Technologies and Factory Automation (ETFA), IEEE, 2023, pp. 1-6. doi: [10.1109/ETFA54631.2023.10275629](https://doi.org/10.1109/ETFA54631.2023.10275629).

[27] E. M. N. Gonçalves, A. Freitas, S. Botelho, An AutomationML based ontology for sensor fusion in industrial plants, Sensors 19 (6) (2019) 1311. doi: [10.3390/s19061311](https://doi.org/10.3390/s19061311).

[28] I. Grangel-González, L. Halilaj, M.-E. Vidal, O. Rana, S. Lohmann, S. Auer, A. W. Müller, Knowledge graphs for semantically integrating cyber-physical systems, in: International Conference on Database and Expert Systems Applications, Springer, 2018, pp. 184-199. doi: [10.1007/978-3-319-98809-2_12](https://doi.org/10.1007/978-3-319-98809-2_12).

[29] L. Abele, C. Legat, S. Grimm, A. W. Müller, Ontology-based validation of plant models, in: 2013 11th IEEE International Conference on Industrial Informatics (INDIN), IEEE, 2013, pp. 236-241. doi: [10.1109/INDIN.2013.6622888](https://doi.org/10.1109/INDIN.2013.6622888).

[30] O. Kovalenko, I. Grangel-González, M. Sabou, A. Lüder, S. Biffl, S. Auer, M.-E. Vidal, Automationml ontology: modeling cyber-physical systems for industry 4.0, IOS Press Journal 1 (2018) 1-5.

[31] T. Westermann, M. Ramonat, J. Hujer, F. Gehlhoff, A. Fay, Automatic Mapping of AutomationML Files to Ontologies for Graph Queries and Validation, IEEE Open Journal of the Industrial Electronics Society (2026). doi: [10.1109/OJIES.2026.3672995](https://doi.org/10.1109/OJIES.2026.3672995).

[32] M. Neubauer, C. Reiff, D. Dietrich, A. Verl, Use cases for Manufacturing-X: Benefits of data spaces in industrial practice, Journal of Engineering Research (2026). doi: [10.1016/j.jer.2026.04.012](https://doi.org/10.1016/j.jer.2026.04.012).

[33] S. Schaper, F. G. Listl, T. Schenk, S. Grimm, A. Ast, A. Verl, Automatic Behavior Simulation Model Generation for Virtual Commissioning of Machine Tools Through Engineering Data Integration, in: 2025 IEEE 30th International Conference on Emerging Technologies and Factory Automation (ETFA), IEEE, 2025, pp. 1-8. doi: [10.1109/ETFA65518.2025.11205741](https://doi.org/10.1109/ETFA65518.2025.11205741).

[34] Y. Xia, Z. Xiao, N. Jazdi, M. Weyrich, Generation of Asset Administration Shell with Large Language Model Agents: Toward Semantic Interoperability in Digital Twins in the Context of Industry 4.0, IEEE Access 12 (2024) 84863-84877. doi: [10.1109/ACCESS.2024.3415470](https://doi.org/10.1109/ACCESS.2024.3415470).

## Source footnotes

*Original numbered URL footnotes; their numbers are preserved.*

[^1]: Catena-X: [https://catena-x.net](https://catena-x.net). Source: physical page 4.
[^2]: Chem-X: [https://chem-x.de](https://chem-x.de). Source: physical page 4.
[^3]: Factory-X: [https://factory-x.org](https://factory-x.org). Source: physical page 4.
[^4]: aml2owl: [https://github.com/hsu-aut/aml2owl](https://github.com/hsu-aut/aml2owl). Source: physical page 6.
[^5]: py-aas-rdf: [https://github.com/mhrimaz/py-aas-rdf](https://github.com/mhrimaz/py-aas-rdf). Source: physical page 7.
[^6]: GraphDB: [https://graphwise.ai/components/graphdb](https://graphwise.ai/components/graphdb). Source: physical page 8.
[^7]: LangChain: [https://www.langchain.com](https://www.langchain.com). Source: physical page 8.
[^8]: VERA: [https://github.com/HRAhvanouee/VERA](https://github.com/HRAhvanouee/VERA). Source: physical page 8.

## Editorial source-coverage index

This index is transcription metadata, not part of the paper.

| Physical PDF page | Content represented above |
| --- | --- |
| [1](../LLM4CIA.pdf#page=1) | Highlights cover, title, authors, three placeholder highlight items |
| [2](../LLM4CIA.pdf#page=2) | Title, authors, affiliations, article information, abstract, funding/correspondence/ORCID notes, start of section 1 |
| [3](../LLM4CIA.pdf#page=3) | Remainder of section 1, research questions, section 2 introduction, section 2.1 |
| [4](../LLM4CIA.pdf#page=4) | Remainder of section 2.1, sections 2.2-2.4, footnotes 1-3 |
| [5](../LLM4CIA.pdf#page=5) | Table 1, remainder of section 2.4, section 2.5, start of section 3 |
| [6](../LLM4CIA.pdf#page=6) | Figure 1, remainder of section 3 introduction, start of section 3.1, footnote 4 |
| [7](../LLM4CIA.pdf#page=7) | Remainder of section 3.1, equation (1), section 3.2, Algorithm 1, footnote 5 |
| [8](../LLM4CIA.pdf#page=8) | Table 2, remainder of section 3.2, empty sections 3.3-3.4, section 4, sections 5-5.2, footnotes 6-8 |
| [9](../LLM4CIA.pdf#page=9) | Figure 2, Table 3, remainder of section 5.2, section 5.3, incomplete sections 5.4-8, references [1]-[2] |
| [10](../LLM4CIA.pdf#page=10) | References [3]-[34] |
| [11](../LLM4CIA.pdf#page=11) | Figures 3-4 and captions |
