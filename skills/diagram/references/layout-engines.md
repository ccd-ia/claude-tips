# Layout engines — let the engine place things

The failure this exists to prevent: an arrow whose endpoint was chosen by eye
lands in empty space. It happened on a real diagram — a dashed connector to an
annotation ended in an arrowhead floating between two boxes, attached to
nothing, while the straight six-box chain beside it was perfect. That is the
pattern. Simple linear geometry is easy to compute by hand; anything with a
curve, a back-edge, or a floating annotation is not.

An engine removes the whole class: you declare `a -> b`, and the layout engine
computes where the edge meets each shape's boundary. There is no coordinate for
you to get wrong.

## Availability on this machine

| Tool | Path | Use for |
|---|---|---|
| `dot` (graphviz) | `/opt/homebrew/bin/dot` | DAGs, pipelines, architecture, dependency graphs, ER |
| `mmdc` (mermaid) | `/opt/homebrew/bin/mmdc` | sequence diagrams, gantt, state machines, quick flows |
| `plantuml` | `/opt/homebrew/bin/plantuml` | UML proper — class, component, deployment |
| `rsvg-convert` | `/opt/homebrew/bin/rsvg-convert` | the render-and-look gate |
| `d2` | **not installed** (`brew install d2`) | skip unless the user installs it |

Verify before use rather than assuming — this table ages.

## Choosing the engine

| Diagram shape | Engine | Why |
|---|---|---|
| Pipeline / ETL / flow | `dot`, `rankdir=LR` | ranks fall out of the edges |
| Architecture, layered | `dot` + `subgraph cluster_*` | clusters give you the layer boxes |
| Dependency / call graph | `dot` (or `neato` if very dense) | hierarchical is what `dot` is for |
| Sequence / interaction | `mmdc` | lifelines and activation bars for free |
| State machine | `mmdc` `stateDiagram-v2`, or `dot` | self-loops and back-edges routed correctly |
| ER / schema | `dot` with `record` or HTML-like labels | ports let edges attach to a specific field |
| Radial hub | **hand-authored** | no engine gives you this layout; it's a design |
| Comparison matrix | **hand-authored** | a table, not a graph |
| Annotated callouts over a graph | engine + hand-authored overlay | see "Two-layer" below |

The rule of thumb: **if the content is nodes and relationships, an engine
should place it.** If the content is a composition — a grid, a radial fan, a
poster-like arrangement — place it yourself.

## graphviz recipes that matter

**Back-edges and same-rank arrows** — the case that broke by hand. `constraint=false`
lets an edge exist without affecting rank order:

```dot
n1 -> n23 [label="transbordo lateral", style=dashed, constraint=false];
```

**Self-loops** — for "an entity of this level can serve another of the same
level", graphviz routes the arc for you:

```dot
unidad -> unidad [label="transferencia lateral"];
```

**Aligning annotation rows** — put labels in the same rank as the node they
annotate instead of positioning them under it by eye:

```dot
{ rank=same; ooad; e2; }
```

**Clusters as layers**:

```dot
subgraph cluster_data { label="Capa de datos"; style="rounded,dashed"; raw; clean; }
```

**Ports, so an edge attaches to a specific field** rather than the whole box:

```dot
tabla [shape=record, label="<id> id|<fk> cliente_id|monto"];
tabla:fk -> clientes:id;
```

**Rich labels** — HTML-like labels give you a bold title plus a small subtitle,
which is what most node designs here need:

```dot
node [shape=box, style="rounded,filled", fillcolor="white"];
ooad [label=<<b>Almacén OOAD / UMAE</b><br/><font point-size="8">35 + 25</font>>];
```

## The two-layer pattern

Where a diagram is *mostly* a graph but carries bespoke annotation — a dashed
callout box, a legend, an echelon ruler — build it in two layers:

1. **Engine layer**: the nodes and edges, laid out by `dot`. This is where every
   arrow lives, so every arrow is correct by construction.
2. **Overlay layer**: annotations added to the engine's SVG afterwards.

The overlay is safe to hand-author *because it contains no connectors*. If an
annotation needs an arrow pointing at something, that arrow belongs in the
engine layer as a real edge to a real node — which is exactly the mistake the
`transbordo lateral` connector made by living in the overlay.

To position an overlay element against engine output, read the coordinates back
out of the SVG rather than guessing: graphviz emits each node as
`<g class="node"><title>name</title><ellipse|polygon .../><text .../></g>`, so
the node's own geometry is right there to anchor against.

## Restyling engine output to the house look

Graphviz SVG is plain and structured, which makes it straightforward to restyle:

- It emits `<g class="node">` and `<g class="edge">` with a `<title>` naming each
  one — so you can target specific nodes precisely.
- Boxes come out as `<polygon>`. For rounded corners either set
  `style="rounded"` in the dot source (preferred — the engine then reserves the
  right space) or swap the polygon for a `<rect rx="12">` in the overlay pass.
- Set colors in the dot source (`color=`, `fillcolor=`, `fontcolor=`) using the
  palette from SKILL.md. Doing it in the source beats post-processing, because
  the engine accounts for pen width when it computes spacing.
- Strip the XML prolog and `<!DOCTYPE>` if the SVG will be inlined.
- Add the template's `<defs>` (filters, gradients, markers) and `<style>` block
  to the engine's `<svg>` root, then apply `filter="url(#dropShadow)"` to node
  groups. Keep the Headless Renderer Compliance rules from SKILL.md — they apply
  to the restyled file exactly as they do to a hand-authored one.
- Set `bgcolor` in the dot source to match the theme (`#0d1117` dark, `#ffffff`
  light) rather than leaving graphviz's default white on a dark page.

Keep the `.dot` / `.mmd` source next to the `.svg` and commit both. That is the
real dividend: the next change is a one-line edit to a text file, and it diffs.

## Fonts and Spanish text

Set `fontname="Helvetica"` (or the deck's font) explicitly — graphviz's default
Times looks wrong beside the house style. Accents, `ñ`, and ordinals (`2.º`)
pass through correctly as long as the `.dot` file is UTF-8, which it will be.
Verify in the output: the rendered SVG should contain the literal string, so
`grep` for a label with an accent as a cheap check that nothing was mangled.
