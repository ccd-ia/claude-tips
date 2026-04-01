# Section Catalog for Metodologia Documents

This reference defines each section's purpose, depth, and type applicability.
Read this when constructing a new metodologia document to determine which
sections to include and how deep to go.

## Section Inventory

### 1. Introduccion

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Locate the methodology within the broader project. State what
this document covers, what component of the system it describes, and who
should read it.

**Structure**:
- One to three paragraphs of context
- A **Motivacion** subsection explaining the business/operational rationale
- An **Eleccion del modelo** subsection (TYPE 1, TYPE 2) documenting what was
  chosen and what was rejected

**Depth guide**:
- TYPE 1: Emphasize theoretical motivation and academic lineage. Link to
  formalization skill output if it exists.
- TYPE 2: Emphasize operational motivation — what business problem does this
  solve? Use concrete numbers from the project.
- TYPE 3: Emphasize architectural motivation — why was this data structure,
  pipeline, or graph design chosen?

**Cross-reference pattern**: Link to the "parent" metodologia document if this
is a component (e.g., link to `metodologia_meio.org` from
`metodologia_servicio_garantizado.org`).

### 2. Motivacion / Por que

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Answer "why does this component exist?" and "what fails without
it?" This section builds urgency and understanding for a non-specialist reader.

**Structure**:
- State the problem that motivates the methodology
- Quantify the impact (e.g., "~460 SKUs represent 80% of value")
- List consequences of NOT having this methodology (e.g., "ad-hoc allocation
  favors units with better administrative capacity, not greater clinical need")

**Good pattern** (from asignacion_justa.org):
> La ausencia de un mecanismo formal conduce a asignaciones ad-hoc que,
> en la practica, favorecen a las unidades con mayor capacidad de gestion
> administrativa, no necesariamente a las que presentan mayor necesidad
> clinica.

### 3. Eleccion del Modelo / Alternativas

**Applies to**: TYPE 1 (required), TYPE 2 (if applicable), TYPE 3 (rare)

**Purpose**: Document the design choice — what was selected, what alternatives
were considered, and why this approach wins for this context.

**Structure**: Numbered list of reasons, each with a bold label:

```org
Se elige GS sobre otras alternativas (programacion estocastica, echelon
stock policies) por tres razones:

1. *Estructura arborescente*: la red tiene forma de arbol, lo que permite
   resolver GS en tiempo polinomial.
2. *Parametros disponibles*: el modelo requiere solo datos ya existentes.
3. *Validacion industrial*: GS tiene uso documentado en P&G, Philips, y
   hospitales europeos.
```

**Political note**: When the choice reflects institutional or political
constraints (not just technical), state this explicitly.

### 4. Definicion Operativa

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Define the key concepts, sets, parameters, and entities. After
reading this section, the reader should know what every term means.

**TYPE 1 (formal mathematical)**:

Sets with cardinality, parameters with units, decision variables with domains.

```org
** Conjuntos

- \(\mathcal{W}\): conjunto de almacenes OOAD.
- \(\mathcal{M}_w\): conjunto de unidades medicas servidas por \(w\).

** Parametros

#+latex: \rowcolors[]{1}{}{gray!10}
#+attr_latex: :placement [H]
#+attr_latex: :environment tabular :font \small :center t :booktabs t :rmlines t :align L{0.15\textwidth}|L{0.55\textwidth}|L{0.15\textwidth}
#+caption: Parametros del modelo de asignacion
#+name: tbl:parametros
| Simbolo | Descripcion | Unidades |
|---------+-------------+----------|
| \(Q_{wk}\) | Stock disponible de clave \(k\) en almacen \(w\) | unidades |
| \(d_{mk}\) | Demanda de clave \(k\) en unidad \(m\) | unidades/periodo |
```

**TYPE 2 (semi-formal)**:

Use `#+begin_example` blocks for formulas, tables for thresholds:

```org
#+begin_example
valor_anual(s) = demanda_total(s) x precio_unitario(s)
#+end_example

| Clase | Umbral | Interpretacion |
|-------+--------+----------------|
| A     | 0-80%  | Alto valor     |
| B     | 80-95% | Valor intermedio |
| C     | 95-100%| Bajo valor     |
```

**TYPE 3 (conceptual)**:

Prose definitions with concrete examples. Use diagrams for entity
relationships:

```org
El *hinterland* de un almacen OOAD /w/ se define como el conjunto de
unidades medicas que reciben suministro desde ese punto de distribucion.
En la red hospitalaria, cada OOAD tiene entre 15 y 400 unidades medicas
asignadas.
```

### 5. Formulacion Matematica

**Applies to**: TYPE 1 (required), TYPE 2 (if applicable), TYPE 3 (skip)

**Purpose**: Present the mathematical model — objective function, constraints,
variable domains. This is the formal core of the document.

**Structure**:
1. Variables de decision (table: variable, domain, description)
2. Funcion objetivo (LaTeX equation block)
3. Restricciones (categorized: physical, logical, policy)
4. Clase del modelo (LP/MILP/NLP, complexity note)

**Notation**: Follow `or-formalization` conventions:
- Sets: calligraphic uppercase (\mathcal{N}, \mathcal{A})
- Indices: lowercase matching set (j in N, k in K)
- Parameters: lowercase with subscripts (h_j, d_{mk})
- Variables: lowercase with subscripts (a_{mk}, SS_j)

**Political note requirement**: Every objective function must include a
note stating whose interests the formulation serves:

```org
*Nota de economia politica*: La funcion objetivo minimiza el costo total
de mantenimiento. Esta formulacion privilegia la eficiencia financiera
sobre la equidad en la distribucion. Formulaciones alternativas (maximin,
proporcional) codifican nociones distintas de justicia distributiva.
```

**If a formal `or-formalization` or `ml-formalization` document already
exists**: Reference it instead of duplicating the full math. Add only the
intuitive explanation and design rationale that the formalization omits.

### 6. Algoritmo / Procedimiento

**Applies to**: TYPE 1 (required), TYPE 2 (required), TYPE 3 (optional)

**Purpose**: Describe how the methodology is computed step by step.

**TYPE 1 (mathematical algorithm)**:

Recurrence relations, complexity analysis, convergence guarantees:

```org
El algoritmo resuelve el problema mediante programacion dinamica en
recorrido post-orden del arbol:

1. Para cada nodo hoja \(j\), fijar \(S_j = 0\) (sin upstream).
2. Para cada nodo interno \(j\), calcular el NRT:
   \[
   \text{NRT}_j = S_j + T_j - SI_j
   \]
3. Calcular el stock de seguridad optimo:
   \[
   SS_j = z_\alpha \cdot \sigma_j \cdot \sqrt{\text{NRT}_j}
   \]

La complejidad total es \(O(|\mathcal{N}| \cdot B^2)\) donde \(B\) es
la cota superior del tiempo de servicio.
```

**TYPE 2 (procedural algorithm)**:

Numbered steps with decision logic, using `#+begin_example` for pseudocode:

```org
#+begin_example
1. Ordenar SKUs por valor descendente
2. Calcular contribucion acumulada: cum_pct = cumsum(valor) / total
3. Calcular cum_pct_shifted = shift(cum_pct, 1, fill=0)
4. Asignar:
   - A si cum_pct_shifted < 0.80
   - B si 0.80 <= cum_pct_shifted < 0.95
   - C en caso contrario
#+end_example
```

**TYPE 3 (data pipeline)**:

Flow diagrams (PlantUML preferred) with step-by-step description:

```org
#+begin_src plantuml :file ./ltximg/TOPIC-flow.png :exports results
!include plantuml-theme.iuml

@startuml
[Raw XLSX] --> [ETL Transformer]
[ETL Transformer] --> [Validated Parquet]
[Validated Parquet] --> [Graph Builder]
[Graph Builder] --> [Network Edges]
@enduml
#+end_src
```

Include file paths and function names for each step.

### 7. Datos Utilizados / Fuentes

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Document what data the methodology consumes, where it comes from,
and how it flows into the algorithm.

**Required table format**:

```org
#+latex: \rowcolors[]{1}{}{gray!10}
#+attr_latex: :placement [H]
#+attr_latex: :environment tabular :font \small :center t :booktabs t :rmlines t :align L{0.20\textwidth}|L{0.30\textwidth}|L{0.30\textwidth}|R{0.10\textwidth}
#+caption: Fuentes de datos
#+name: tbl:fuentes-datos
| Fuente | Archivo | Contenido | Registros |
|--------+---------+-----------+-----------|
| [name] | =[path/to/file]= | [description] | [count] |
```

**Additional elements**:
- Distinguish raw sources (`.xlsx` from partner) from processed artifacts
  (`.parquet` from ETL)
- Reference ETL code: file path, function name
- Data quality caveats (missing values, known inconsistencies)

### 8. Resultados / Metricas

**Applies to**: TYPE 2 (common), TYPE 3 (common), TYPE 1 (if empirical
results exist)

**Purpose**: Show what the methodology produces when applied to real data.

**Structure**:
- Summary metrics table (with proper org table conventions)
- Comparison with baselines or alternatives (if applicable)
- References to dashboard pages, plots, or output files

**Example** (from clasificacion_abc_xyz.org):

```org
| Clase | SKUs | % del total | % del valor |
|-------+------+-------------+-------------|
| A     | ~460 |       ~2.4% |         80% |
| B     | ~890 |       ~4.6% |         15% |
| C     | ~17,824 |      ~93% |          5% |
```

### 9. Supuestos / Limitaciones

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Explicitly state what the methodology assumes, where it breaks
down, and what it does not capture.

**Format**: Numbered list, each item with a bold label and explanation:

```org
1. *Asignacion administrativa, no optimizada*: la asignacion de unidades
   medicas a almacenes proviene del organigrama institucional, no de un
   criterio logistico.

2. *Distancia haversine vs distancia real*: se calcula distancia en linea
   recta, no por carretera. Esto subestima distancias en zonas montanosas.

3. *Demanda estacionaria*: el modelo asume que la demanda no cambia
   sistematicamente en el tiempo. Para SKUs con tendencia fuerte, los
   parametros deben recalibrarse periodicamente.
```

**Honesty is key**: Do not hide limitations. The partner and coworkers need to
know where the model breaks down so they can make informed decisions.

### 10. Referencias Cruzadas

**Applies to**: TYPE 1, TYPE 2, TYPE 3 (required for all)

**Purpose**: Link to related documents, code, and data within the project.

**Three subsections**:

#### Documentacion relacionada

Links to sibling `metodologia_*.org` files:

```org
- [[file:metodologia_meio.org][Metodologia MEIO]] — contexto general
- [[file:metodologia_b0_b1.org][Lineas Base B0/B1]] — politicas de referencia
```

#### Scripts y modulos

Table mapping code to functionality:

```org
| Modulo | Funcion | Descripcion |
|--------+---------+-------------|
| =packages/meio/src/meio/gs_model.py= | =solve_gs()= | Solver principal |
```

#### Datos

Table mapping data files to contents:

```org
| Archivo | Contenido | Generado por |
|---------+-----------+--------------|
| =out/meio/safety_stock.parquet= | SS optimo por (SKU, nodo) | =gs_model.py= |
```

### 11. Referencias Bibliograficas

**Applies to**: TYPE 1 (required), TYPE 2 (if academic basis exists),
TYPE 3 (optional)

**Purpose**: Cite the academic papers that ground the methodology.

**Format**: Full bibliographic entries as plain text, grouped by topic if
many references exist. Use author-date format:

```org
- Graves, S.C. & Willems, S.P. (2000). "Optimizing strategic safety stock
  placement in supply chains". /Manufacturing & Service Operations
  Management/, 2(1), 68-83.

- Eruguz, A.S., Sahin, E., Jemai, Z. & Dallery, Y. (2016). "A comprehensive
  survey of guaranteed-service models for multi-echelon inventory
  optimization". /International Journal of Production Economics/, 172, 110-125.
```

Use `zotero-research` skill to find papers from the user's Zotero library.
Separate into subsections by topic when there are 8+ references.
