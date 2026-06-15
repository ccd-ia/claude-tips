---
name: metodologia
description: >
  Write a metodologia_TOPIC.org document that explains WHY and HOW an approach
  works — the theoretical, algorithmic, and architectural reasoning behind a
  design decision, OR model, ML pipeline, or data infrastructure choice. This
  is a pedagogical/communicative document aimed at the user, partners, and
  coworkers — not a formalization, not a notebook, not a PRD. Use this skill
  whenever the user asks to (1) document the methodology behind an algorithm,
  model, or design decision, (2) explain a technical approach so the team and
  the partner understand it, (3) write a "metodologia" document, (4) produce a
  document that bridges formalization and team understanding, (5) create a
  reference document that explains the theory, rationale, data sources, and
  assumptions behind a component of the system, (6) compare and justify a
  design choice against alternatives. Triggers on "metodologia", "document the
  methodology", "explain why we chose this approach", "write up the algorithm",
  "document the theory behind", "explain this to the partner", "how does this
  work document", "describe the approach for the team", "justify this design
  decision", "explain the method we are using", "write the methodology for",
  "the partner needs to understand how X works", "document how we built",
  "write up the classification approach", "explain the optimization to the
  team". Do NOT use when the user wants a mathematical formalization ready
  for implementation (use or-formalization or ml-formalization), a
  computational notebook with executable code (use org-notebook), a literature
  review (use lit-review or zotero-research), implementation code (use
  or-implement or ml-implement), a product requirements document (use
  write-a-prd), or a domain model before data arrives (use pg-domain-model).
effort: medium
---

# Metodologia Document Workflow

Write a `docs/metodologia_TOPIC.org` file that explains the theoretical
foundations, algorithmic procedure, data sources, and design rationale behind
a system component. The audience is mixed: the user, their partner, and
coworkers who need to understand WHY this approach was chosen and HOW it
works — not just WHAT was implemented.

## When to Use This vs Adjacent Skills

| Situation | Use this skill? | Use instead |
|---|---|---|
| "Document the methodology behind our safety stock model" | **YES** | — |
| "Explain the classification algorithm to the partner" | **YES** | — |
| "Write up how the network graph is constructed" | **YES** | — |
| "Justify choosing GS over stochastic programming" | **YES** | — |
| "Compare our approach against alternatives for the team" | **YES** | — |
| "Formalize the objective function and constraints" | NO | `or-formalization` |
| "Define the ML problem: entity, label, cohort" | NO | `ml-formalization` |
| "Create a notebook that runs the optimization" | NO | `org-notebook` |
| "Review the literature on multi-echelon inventory" | NO | `lit-review` / `zotero-research` |
| "Implement the DP algorithm in Python" | NO | `or-implement` |
| "Model the domain before data arrives" | NO | `pg-domain-model` |
| "Write a PRD for the dashboard" | NO | `write-a-prd` |

**Key distinction**: a metodologia document explains an approach to humans for
understanding and alignment. A formalization produces a machine-ready spec. A
notebook produces executable analysis. A metodologia is the bridge.

## Integration with Other Skills

| Skill | Integration |
|---|---|
| `or-formalization` | A metodologia can REFERENCE a formalization for the full math spec; the metodologia explains the intuition and design choices the formalization doesn't cover |
| `ml-formalization` | Same pattern: metodologia explains why this ML problem was defined this way; formalization has the implementation-ready entity/label/cohort spec |
| `zotero-research` | Invoke during Step 2 to find academic papers grounding the methodology; extract citations and annotations |
| `lit-review` | If the user needs a full literature review first, suggest `lit-review` before writing the metodologia |
| `or-implement` / `ml-implement` | After the metodologia, suggest implementation if code doesn't exist yet |
| `org-export` | The metodologia exports to PDF for sharing with partners via `/org-export` |
| `org-fix` | Run `/org-fix` on the generated file to validate org conventions |
| `dialectical-or` | For objective functions, apply the political-content analysis tradition |
| `diagram` | If the metodologia needs a system diagram, invoke `/diagram` for SVG |

## Step 0: Detect Context

Before writing, gather three pieces of context.

### Language detection

Scan existing metodologia files or the project CLAUDE.md:

1. If `docs/metodologia_*.org` files exist, match their `#+LANGUAGE:`
2. Else if the project CLAUDE.md specifies a language, use that
3. Default to Spanish (`es`) if the project domain is Latin American, English (`en`) otherwise

### Document type classification

Classify into one of three types based on the topic:

| Type | Content profile | Math depth | Section emphasis |
|---|---|---|---|
| **TYPE 1: Core methodology** | OR/ML model with mathematical formulation | Heavy (LaTeX equations, DP recurrences, LP/MILP) | Formulacion Matematica, Algoritmo, Supuestos |
| **TYPE 2: Supporting methodology** | Algorithm, heuristic, classification, ETL logic | Medium (pseudocode, formulas, thresholds) | Algoritmo/Procedimiento, Datos, Resultados |
| **TYPE 3: Infrastructure methodology** | Architecture, data pipeline, graph/network construction | Light (diagrams, schemas, mappings) | Definicion Operativa, Datos, Visualizacion |

Corpus examples:
- TYPE 1: `metodologia_servicio_garantizado.org` (GS-MEIO with DP), `metodologia_asignacion_justa.org` (fair-share LP), `metodologia_transbordo_lateral.org`
- TYPE 2: `metodologia_clasificacion_abc_xyz.org` (ABC-XYZ segmentation), `metodologia_b0_b1.org` (baseline policies), `metodologia_tiempos_entrega.org`
- TYPE 3: `metodologia_grafo_red.org` (network graph), `metodologia_hinterland.org` (territory assignment), `metodologia_enriquecimiento_nodos.org`

### Cross-reference scan

Scan for sibling metodologia files to populate the Referencias Cruzadas section:

1. List all `docs/metodologia_*.org` files
2. Read the `#+TITLE:` line of each
3. Include only genuinely related files — not every sibling

## Step 1: Produce the Document

Output file: `docs/metodologia_TOPIC.org`

### Required org-mode headers

Follow the org-mode conventions from CLAUDE.md **exactly**:

```org
#+TITLE: Metodologia de [descriptive title in project language]
#+AUTHOR: Adolfo De Unanue
#+DATE: [today's date]
#+KEYWORDS: [comma-separated keywords for PDF metadata]
#+LANGUAGE: [es or en — from detection]
#+THEME: navy-gold
#+OPTIONS: toc:1 tags:nil ^:nil ':t H:4 prop:nil todo:nil email:t num:3
#+OPTIONS: eval:never-export
#+PROPERTY: header-args :eval never-export :exports results
#+SETUPFILE: ~/.config/org/babel-defaults.setup
```

### Canonical section structure

Read `references/section-catalog.md` for per-section, per-type depth guidance.

The canonical order (adapt per type — not all sections required in all types):

| # | Section | TYPE 1 | TYPE 2 | TYPE 3 |
|---|---|---|---|---|
| 1 | Introduccion | Required | Required | Required |
| 2 | Motivacion / Por que | Required | Required | Required |
| 3 | Eleccion del Modelo / Alternativas | Required | If applicable | Rare |
| 4 | Definicion Operativa | Required | Required | Required |
| 5 | Formulacion Matematica | Required | If applicable | Skip |
| 6 | Algoritmo / Procedimiento | Required | Required | Optional |
| 7 | Datos Utilizados / Fuentes | Required | Required | Required |
| 8 | Resultados / Metricas | If available | Common | Common |
| 9 | Supuestos / Limitaciones | Required | Required | Required |
| 10 | Referencias Cruzadas | Required | Required | Required |
| 11 | Referencias Bibliograficas | Required | If academic basis | Optional |

### Section-level conventions

Every section MUST use `:PROPERTIES:` with `:CUSTOM_ID:` for stable
cross-referencing:

```org
* Introduccion
:PROPERTIES:
:CUSTOM_ID: sec:introduccion
:END:
```

Use `file:` links for cross-references to sibling documents:

```org
Vease la [[file:metodologia_meio.org][Metodologia MEIO]] para el contexto general.
```

### Table conventions

Follow CLAUDE.md table conventions. Every table needs:

```org
#+latex: \rowcolors[]{1}{}{gray!10}
#+attr_latex: :placement [H]
#+attr_latex: :environment tabular :font \small :center t :booktabs t :rmlines t :align [columns]
#+caption: [descriptive caption]
#+name: tbl:[identifier]
```

### Image/diagram conventions

If including PlantUML or other diagrams:

```org
#+attr_latex: :width 0.7\textwidth :placement [H] :float nil
#+attr_org: :width 800
#+attr_html: :width 600px
#+caption: [descriptive caption]
#+name: fig:[identifier]
```

### LaTeX math conventions (TYPE 1, TYPE 2)

Use `#+begin_export latex` blocks for multi-line equations:

```org
#+begin_export latex
\begin{align}
\min \quad & \sum_{j \in \mathcal{N}} h_j \cdot SS_j \label{eq:objective} \\
\text{s.a.} \quad & SI_j \leq S_j & \forall j \in \mathcal{N} \label{eq:service}
\end{align}
#+end_export
```

For inline math, use `\( ... \)` notation.

Follow `or-formalization` notation: calligraphic sets, lowercase indices,
subscripted parameters and variables.

## Step 2: Academic Grounding

For **TYPE 1** and **TYPE 2** documents, use `zotero-research` to find
supporting literature:

1. Search the user's Zotero library for papers related to the methodology
2. Extract key citations and annotations
3. Format references as plain-text bibliographic entries (not BibTeX)

Citation format in the document body: `(Author, Year)` — e.g.,
`(Graves y Willems, 2000)`.

In the Referencias Bibliograficas section, use full entries:

```org
- Graves, S.C. & Willems, S.P. (2000). "Optimizing strategic safety stock
  placement in supply chains". /Manufacturing & Service Operations
  Management/, 2(1), 68-83.
```

For **TYPE 3** documents, bibliography is optional — include only if the
infrastructure approach has academic grounding.

## Step 3: Integration Points

After producing the document, suggest related actions:

- If the methodology needs a formal mathematical spec: suggest `/or-formalization`
- If the methodology describes an ML approach: suggest `/ml-formalization`
- If the methodology needs a computational notebook: suggest `/org-notebook`
- If the methodology references code that doesn't exist yet: suggest `/or-implement` or `/ml-implement`
- If the document should be validated: suggest `/org-fix`
- If the document should be exported to PDF: suggest `/org-export`

## Critical Reminders

1. **Audience is mixed.** Write for the user, their partner, and coworkers.
   Technical depth is fine, but always explain WHY before HOW. Do not assume
   the reader is an OR/ML specialist.

2. **Explicitly state design choices and rejected alternatives.** Every
   metodologia document must answer "why this approach and not another?"
   This is what distinguishes it from a textbook summary.

3. **Cross-reference sibling files.** These documents form a web of knowledge.
   Always link to related `metodologia_*.org` files, code modules, and data
   sources.

4. **Match existing conventions.** If the project already has metodologia
   files, scan them first and match their style, depth, heading structure,
   and language. Consistency within the project trumps the template.

5. **Political content in objectives.** When the methodology includes an
   objective function, state whose interests it serves, what trade-offs it
   encodes, and what alternatives exist. Follow the dialectical-OR tradition.

6. **Data provenance matters.** In the Datos Utilizados section, trace data
   to its source file, the ETL that transforms it, and the downstream
   consumers. Include file paths and function names.

7. **The document must export to PDF cleanly.** All LaTeX, tables, and
   diagrams must be export-ready. Verify that every `\begin{}` has a matching
   `\end{}`, every table has proper column alignment, and every cross-reference
   target exists.

8. **Do NOT duplicate formalizations.** If an `or-formalization` or
   `ml-formalization` document already exists for this topic, reference it
   rather than repeating the full math. The metodologia adds motivation,
   context, design choices, and audience-appropriate explanation — not a
   second copy of the formulation.

## Good Example (TYPE 1 opening)

```org
#+TITLE: Metodologia del Modelo de Servicio Garantizado (GS-MEIO)
#+AUTHOR: Adolfo De Unanue
#+DATE: 2026-03-20
#+KEYWORDS: MEIO, servicio garantizado, Graves-Willems, programacion dinamica
#+LANGUAGE: es
#+THEME: navy-gold
#+OPTIONS: toc:1 tags:nil ^:nil ':t H:4 prop:nil todo:nil email:t num:3
#+OPTIONS: eval:never-export
#+PROPERTY: header-args :eval never-export :exports results
#+SETUPFILE: ~/.config/org/babel-defaults.setup

* Introduccion
:PROPERTIES:
:CUSTOM_ID: sec:introduccion
:END:

El modelo de *Servicio Garantizado* (/Guaranteed-Service Model/, GS) de
Graves y Willems (2000) es el marco teorico seleccionado para la Fase 2
del proyecto MEIO. El modelo determina la colocacion optima de stock de
seguridad en una red multi-escalon, asumiendo que cada nodo /garantiza/
un tiempo de servicio a sus clientes downstream.

** Motivacion
:PROPERTIES:
:CUSTOM_ID: sec:motivacion
:END:

Las [[file:metodologia_b0_b1.org][lineas base B0/B1]] calculan politicas
\((s,S)\) para cada par (SKU, nodo) de forma independiente. Esto genera
*duplicacion de stock de seguridad*: cada escalon mantiene su propio buffer
contra incertidumbre sin considerar que escalones superiores ya absorben
parte de esa variabilidad.

** Eleccion del modelo
:PROPERTIES:
:CUSTOM_ID: sec:eleccion
:END:

Se elige GS sobre otras alternativas (programacion estocastica, echelon
stock policies) por tres razones:

1. La red hospitalaria tiene *estructura arborescente*, que permite resolver
   GS en tiempo polinomial mediante programacion dinamica.
2. El modelo requiere unicamente *parametros ya disponibles* del sistema.
3. GS tiene *validacion industrial extensa* (Procter & Gamble, Philips,
   redes hospitalarias europeas --- Eruguz et al., 2016).
```

## Bad Example (what NOT to produce)

```org
#+TITLE: Safety Stock Method

* Overview
The guaranteed service model optimizes safety stock.

* Math
min sum h_j * ss_j

* References
See paper by Graves.
```

Problems: missing org headers, no language detection, no `:CUSTOM_ID:`
properties, no motivation or design choice justification, no
cross-references, inline math not in LaTeX, no table/image conventions, no
data provenance, bibliography is a stub, no audience awareness.
