# ml-partner-report — section by section

What goes in each part of the page, in order. The workflow, output location
and when to use the skill are in `../SKILL.md`; the skeleton is
`template.html`; the charts come from `../scripts/svg_charts.py`.

## Page order

1. Header: title, subtitle, team · date · privacy line (what left the partner's
   infrastructure: aggregates only).
2. Sticky `nav`: Resumen · Cómo leerlo · Cómo trabajamos · one link per
   question · Equidad · Qué sigue.
3. `#resumen`: one `.tj` card per question (who enters, the question, precision
   at the cut as «N de cada 100», base rate «al azar», simple list if any) and
   three cautions (predicts who, not who can be changed; what «al azar» already
   includes; where the outcome is not observed for everyone).
4. `#leer` — **Cómo leer este informe** (below).
5. `#metodo` — **Cómo trabajamos**, with `#elegir` **Cómo se elige el modelo**
   and `#leerinfo` **Cómo leer «qué información usa» y «dónde se equivoca»**
   (below).
6. One `<section id="Qn">` per question (below).
7. `#equidad`, then `#sigue` (in progress · decisions · what we need from the
   partner).

## Cómo leer este informe

A `<dl class="glos">`. Every term gets the definition and one example from this
partner's data. Fixed terms, in this order:

| term | content |
|---|---|
| Cohorte | Who the question is asked about, on one date. |
| **Etiqueta** | What counts as «sí» and «no», in what window, and when it becomes known. The model learns from it and is graded against it. Rows whose outcome was never observed have no label: they are not «no». |
| Tasa base, o «al azar» | Share of the labeled cohort with «sí». What a random pick gets. |
| Señalados | Top X % of the list on each date. Say it is a working cut the partner can change. |
| Precisión | Of the flagged, the share that was «sí». |
| Cobertura | Of all «sí», the share inside the flagged. |
| Lift | Precision ÷ base rate. |
| Decil | The list cut in ten equal parts; bars should fall like stairs. |
| **Curva de Rayid** (`id="leer-rayid"`) | Text below. |
| Algoritmo y modelo | Method + configuration vs. that method trained on the partner's data. |
| Contra qué se compara el modelo | Random pick · simple list (one field already at hand) · what the partner does today. |
| Fuga | A field written after the fact being predicted. |

Curva de Rayid, fixed text (adapt the example only):

> Muestra la lista completa, no solo el corte. En el eje horizontal, qué parte
> de la cohorte se señala, de arriba hacia abajo de la lista; en el vertical,
> dos líneas. La azul es la **precisión**: de los señalados, cuántos aciertan.
> La naranja es la **cobertura**: de todos los casos, cuántos quedan dentro de
> la lista. La línea gris es la tasa base. Al alargar la lista, la cobertura
> sube y la precisión baja hacia la tasa base: la curva dice cuánto se gana y
> cuánto se pierde con cada tamaño de lista, y por eso sirve para fijar el
> corte cuando se sepa cuántas personas se pueden atender. Si la azul empieza
> cerca de la gris, el modelo no ordena mejor que el azar.

## Cómo trabajamos

`<ol class="pasos">`, six steps:

1. Fix the question with five answers (cadence, who enters, what comes out,
   what is measured and in what window, what it is for).
2. Order the data on a per-entity timeline; every fact carries the date the
   partner learned it (`knowledge_date`). Give the event count.
3. Check for leakage before training (cut history at several dates, recompute,
   nothing may change).
4. **Fix the label** and check it: base rate by period, share without a label,
   whether the unlabeled differ from the labeled (new step).
5. Train several algorithms and test them as they would be used (rolling
   temporal splits; a random list as the floor). Say the grid is small if it is.
6. Choose a model (postmodelling) and propose how to use it and measure it
   (pilot).

Then a `table.n`: model · test period · test size · base rate · features ·
models trained.

### Cómo se elige el modelo (`#elegir`)

Three parts:

- **Filtro 1 · La competencia entre algoritmos.** Many test dates, one score per
  date: precision at the working cut, and why not a global score (limited
  resources). Four rules table (*regla · qué premia · cómo se calcula*):
  promedio; promedio con más peso a lo reciente; promedio penalizado por la
  varianza; veces entre los mejores. Rules give finalists, not a winner (top two
  per rule). A tie still matters: same precision, different people.
- **Filtro 2 · La revisión de los finalistas.** Six checks table (*prueba · qué
  pregunta · qué sería mala señal*): deciles; contra una lista simple;
  estabilidad; sin un grupo de variables; errores; coincidencia entre
  algoritmos. Add a seventh row: **Curva de Rayid** · *¿El orden sirve en
  cualquier tamaño de lista o solo en el corte?* · *Precisión que cae a la tasa
  base poco después del corte, o curvas de finalistas que se cruzan dentro del
  rango que el socio puede atender.* Note any finalist that failed a check.
- **La condición de equidad.** A separate condition, not a check: what is
  reviewed (precision and coverage per group), what is required (ratio 0.8–1.25
  against the reference group), how it decides between finalists.

### Cómo leer «qué información usa» y «dónde se equivoca» (`#leerinfo`)

Give three cautions, each with an example from this partner:
not causes or levers; not a sum of effects (the same field points both ways
depending on what accompanies it, so no per-feature weights); feature groups
are redundant (a group whose removal changes nothing may still matter; drops do
not add up). Close with *Para qué sí sirve* (leakage, what data the model needs,
how small it can be) and *Qué no contesta* (what to do to change an outcome:
only a randomized pilot answers that).

## One section per question

`<h2>Qn · ¿Pregunta?<small>Para la decisión que apoya</small></h2>`, then:

### La pregunta

`table.form` with the five answers. «¿Qué se mide?» stays one line and links to
`#Qn-etiqueta`.

### La cohorte

Two figures in `.dos`: volume per test period (`bars(..., fmt=num)`) and one
profile cut (segment or channel). A `table.n` by segment with its share and its
rate, and a paragraph on what moves the rate.

### La etiqueta (new, `id="Qn-etiqueta"`)

1. `table.form`, five rows: *Cuenta como «sí»* · *Cuenta como «no»* (list the
   edge cases: cancellations, deleted records) · *Plazo* · *Cuándo se conoce*
   (date the outcome becomes known relative to the decision; a model cannot be
   graded before then) · *Quién queda sin etiqueta* (rows with no observed
   outcome, how many, and how they are treated: excluded from training and
   from the metrics, or counted as «no»).
2. Figure: `label_stack(periods)` with `legend(...)`, one bar per test period,
   positive / negative / unlabeled as shares of the cohort, base rate printed
   over each bar (none over a period with no labeled rows yet).
3. `table.n` per temporal split: training rows · base rate · test rows · base
   rate · unlabeled. A base rate that drifts between training and test is a
   finding; say it.
4. A `.caja.ojo` when the unlabeled are not like the labeled (e.g. those
   without a follow-up measurement entered worse): the metrics speak only for
   the labeled.

Data: cohort rows left-joined to the label table at each `as_of_date`; the
label definition comes from the experiment config's `label_config`, quoted in
plain words, never as SQL.

### Resultado

1. `.dos`: deciles (`bars`, `ref=("todos: X %", base_rate)`) and «Los algoritmos
   que compitieron» (`hbars`; `AZUL` chosen, `AZUL_CLARO` rest, `GRIS` random).
2. **Curva de Rayid** (new), full width, for the chosen model on its latest
   test date:

   ```bash
   triage model curve <model_id> --points 100 --json > curve.json
   python3 ~/.claude/skills/ml-partner-report/scripts/svg_charts.py rayid curve.json --cut 0.10 > rayid.svg
   ```

   Legend: precisión `AZUL`, cobertura `NARANJA`, tasa base `GRIS`. The marker
   sits at the working cut. Caption: model, test date, population. After it,
   one or two bullets read off the curve: precision and coverage at the cut,
   at what list size precision falls to twice the base rate, what doubling the
   list buys. When a simple list exists, draw its curve too, or say why not.
   With `--subset NAME` the same chart ranks inside a subset; use it in
   *dónde se equivoca* when a segment is not ordered.
3. «Todos los algoritmos que corrimos, periodo por periodo» (`lines`, chosen
   model `width=3.2`, random `dash="5 4"`) and the four-rules table with ★ and
   finalists, plus the sentence saying whether the rules agree.
4. When the partner works with fixed daily capacity: a table of the list at
   fixed sizes (precision · lift · coverage · coverage of a random list of the
   same size). It is the Rayid curve read at operational points; keep both.

### Qué información usa para ordenar, y dónde se equivoca

The `.meta` line linking to `#leerinfo`; the ablation figure (`hbars`, `NARANJA`
where removing the group moves the metric by two points or more); «Quiénes son
los señalados» (`table.n`, flagged vs rest, a few fields chosen in advance);
bullets: *Dónde se equivoca*, *Lo que esto no dice*, leakage status. Equity for
the question, or why it could not be run. Close with `.caja.gris`: *Qué
proponemos* (use + pilot) and *Pendiente de <socio>*.

## Charts (`../scripts/svg_charts.py`)

| function | used for |
|---|---|
| `bars(points, fmt=, ref=)` | volume and rate per period; deciles |
| `hbars(items, colors=)` | algorithms that competed; ablation by feature group |
| `lines(series, xlabels)` | all algorithms per test period |
| `label_stack(periods)` | La etiqueta: positive / negative / unlabeled per period |
| `rayid(curve, cut=)` | Curva de Rayid from `triage model curve --json` |
| `legend(items)` | the `.ley` row above a chart |

Rates are 0–1 fractions everywhere (that is what `triage model curve` prints);
`pct()` formats them.

## Rules

- Every number has its denominator in the sentence or the caption («de cada 100
  señalados», «177,708 clics de prueba»).
- Headline each figure with what it shows («La lista ordena: de 50 % a 5 %»),
  not with its type.
- No feature weights or «each point raises the risk by…».
- If a chart cannot be drawn (no labels yet, no simple list), keep the heading
  and say why in one line; do not drop the part silently.
