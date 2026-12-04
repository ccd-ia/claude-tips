---
name: diagram
description: >
  Generate standalone SVG diagram files with the project's dark/light
  templates: architecture diagrams, flow charts, data pipelines, state
  machines, radial dependency maps, system overviews, comparison and sequence
  diagrams, including visuals for READMEs, slides and docs. Routes by diagram
  shape (graphviz/mermaid/plantuml layout, hand-authored radial hubs and
  matrices), so no tool name is needed. Triggers on "draw a diagram", "create
  a diagram", "architecture diagram", "flow chart", "state machine", "system
  diagram", "visualize this", "make a visual", "SVG diagram", "diagram for the
  README", "diagram for slides", "show how the components connect", "visual
  overview". Not for matplotlib/plotly charts, PDF generation, or
  PowerPoint/beamer slides; use the `mermaid` or `d2` skills only when the
  user wants that tool's source as the deliverable.
user-invocable: true
effort: medium
---

# Diagram Generation Workflow

## Overview

Generate consistent, styled SVG diagrams using the project's dark/light templates. Diagrams follow GitHub's visual language with animations, glow effects, and a curated color palette. All output is standalone `.svg` files -- never inline SVG in markdown.

## Layout first, style second (START HERE)

**If the diagram is nodes and relationships, a layout engine places it — you do not.**

Hand-placed coordinates work fine for a straight chain and fail on anything with
a curve, a back-edge, or an annotation: the arrow ends in empty space, attached
to nothing, and the source looks perfectly reasonable. Declaring `a -> b` and
letting `dot` compute where the edge meets each shape removes that entire class
of error — there is no coordinate left to get wrong.

So the pipeline is two steps, not one:

```
1. LAYOUT   dot / mmdc computes geometry from a declared graph  →  plain .svg
2. STYLE    apply the template palette, defs, and any annotation  →  house .svg
3. VERIFY   render to PNG and LOOK at it (see the gate below)
```

| Diagram shape | Step 1 |
|---|---|
| Flow, pipeline, architecture, dependency, ER, state | `dot` (`rankdir=LR` for pipelines) |
| Sequence, gantt | `mmdc` |
| UML class / component / deployment | `plantuml` |
| **Radial hub, comparison matrix, poster-like composition** | **hand-authored — no engine gives you this layout** |

Keep the `.dot` / `.mmd` source beside the `.svg` and commit both: the next
revision becomes a one-line edit to a text file that diffs in git, instead of
hunting for coordinates in generated markup.

Recipes — back-edges, self-loops, clusters, ports, rank alignment, and how to
restyle engine output into the house look — are in
`references/layout-engines.md`. Read it before authoring anything with an edge
in it.

**The one rule that survives whichever path you take**: an arrow must terminate
on a declared shape. If you are typing an arrowhead's x/y by hand, the diagram
belongs in step 1.

## Theme Selection

Choose the template based on context:

| Theme | Use when | Template path |
|-------|----------|---------------|
| **Dark** (default) | READMEs, slides with dark background, terminal docs | `~/.config/diagram-templates/diagram-dark.svg` |
| **Light** | Documents, slides with light background, print | `~/.config/diagram-templates/diagram-light.svg` |

If the intended context is unclear, ask the user. Default to dark.

## Color Palette

### Dark Theme

| Role | Hex | Usage |
|------|-----|-------|
| Background | `#0d1117` | Canvas and node fill |
| Blue | `#58a6ff` | Primary nodes, input stages |
| Green | `#3fb950` | Success states, output stages |
| Purple | `#bc8cff` | Processing stages, intermediate states |
| Cyan | `#79c0ff` | Secondary connections, cache/data |
| Red | `#f85149` | Error paths, reset transitions |
| Amber | `#d29922` | Transition labels, warnings |
| Text | `#8b949e` | Section headers, annotations, legends |

### Light Theme

| Role | Hex | Usage |
|------|-----|-------|
| Background | `#ffffff` | Canvas and node fill |
| Blue | `#0969da` | Primary nodes, input stages |
| Green | `#1a7f37` | Success states, output stages |
| Purple | `#8957e5` | Processing stages, intermediate states |
| Cyan | `#0598bc` | Secondary connections, cache/data |
| Red | `#da3633` | Error paths, reset transitions |
| Amber | `#9e6a03` | Transition labels, warnings |
| Text | `#656d76` | Section headers, annotations, legends |

## Diagram Types

### Flow Diagram
Rectangular nodes connected by directional arrows with optional animated data packets.

**Use for**: Pipelines, ETL flows, CI/CD, data processing chains, sequential workflows.

**Pattern**: Horizontal or vertical chain of `rect` nodes (rx="12") connected by `line` or `path` elements with arrow markers. Add `circle` elements with `offset-path` animation for data packets.

### Architecture Diagram
Layered boxes representing services, databases, APIs, and their connections.

**Use for**: System overviews, microservice topologies, infrastructure diagrams, deployment views.

**Pattern**: Nested `rect` containers for layers (e.g., "Frontend", "Backend", "Data"). Inner nodes within each layer. Vertical connections between layers using `path` with arrow markers.

### Radial Hub
Central node with satellite nodes connected by lines radiating outward.

**Use for**: Dependency maps, component relationships, plugin architectures, feature overviews.

**Pattern**: Central `circle` with `gradBluePurple` stroke. Satellite `circle` nodes at regular angular intervals. `line` connections from center to each satellite. Optional `pulse-anim` class on satellite outlines.

### State Machine
Rounded-rectangle states connected by labeled curved transitions.

**Use for**: Workflows, lifecycles, protocol states, order/ticket status flows.

**Pattern**: `rect` nodes with large `rx` (27+) for pill shape. `path` connections with curve control points. Transition labels in italic text near arrows. Dashed `stroke-dasharray="6 3"` for loop-back transitions.

### Sequence Diagram
Vertical lifelines with horizontal message arrows between participants.

**Use for**: API interactions, protocol exchanges, request/response flows, multi-service communication.

**Pattern**: Vertical dashed `line` elements as lifelines. `rect` headers at top for participants. Horizontal `line` with arrow markers for messages. Solid arrows for synchronous calls, dashed for responses.

### Comparison / Matrix
Grid layout with icons, checkmarks, or color-coded cells.

**Use for**: Feature comparison, technology choices, capability matrices, decision tables.

**Pattern**: `rect` grid cells with consistent spacing. `text` labels in header row/column. Color-coded fill or border to indicate status. Checkmark (`&#x2713;`) and cross (`&#x2717;`) characters for boolean values.

## SVG Best Practices

Follow these conventions for all diagrams:

- **viewBox**: Always include. Calculate from content bounds, typically `0 0 900 700`. Adjust width/height to fit content without clipping.
- **`<defs>` block**: Copy filters, gradients, and markers from the chosen template. Reuse `dropShadow`, `glow`, `glowSubtle`, gradient definitions, and arrow markers.
- **Font**: `font-family: system-ui, -apple-system, sans-serif` on all `text` elements (set via CSS `text` selector).
- **Rounded corners**: `rx="12"` on rectangular nodes. `rx="27"` on state machine pill shapes.
- **Stroke width**: `2px` for node borders, `1.5px` for connection lines, `2.5px` for emphasized hub centers.
- **Text sizes**: `18px` for diagram titles, `14-15px` for node labels, `12px` for satellite/secondary labels, `11px` for transition annotations, `13px` for section headers.
- **Animations**: Include CSS `@keyframes fadeIn` with staggered classes `.fade1` through `.fade5` (0.1s to 0.9s delay). Add `packetMove` animations for data flow diagrams. Add `pulse` animation for live/active indicators. **Animation must never gate visibility — see "Headless Renderer Compliance" below.**
- **Glow effect**: Apply `filter="url(#glow)"` on animated elements and `filter="url(#glowSubtle)"` on connection lines.
- **Drop shadow**: Apply `filter="url(#dropShadow)"` on node groups.
- **Layering**: Draw connections before (behind) nodes. Wrap each node in a `<g>` with its fade class and filter.

## Headless Renderer Compliance (MANDATORY)

Diagrams must render identically in headless renderers (`rsvg-convert`, ImageMagick `convert`, librsvg-based PDF embedding) and in browsers. Headless renderers do **not** execute CSS animations; whatever the *initial* state of the element is, that's what gets rasterized. If a diagram uses `animation` to *reveal* elements (e.g. via opacity), the headless render shows nothing.

### Forbidden patterns

- `animation: fadeIn 0.6s ease-out forwards;` combined with `@keyframes fadeIn { from { opacity: 0 } to { opacity: 1 } }` — element starts at `opacity: 0` and only becomes visible after the animation runs. Headless renderers never run the animation; the element stays invisible. **This is what shipped broken in dfd-wave-1.5.svg.**
- `animation-fill-mode: both;` or `forwards;` on any rule whose `from` / `0%` keyframe has `opacity: 0`, `visibility: hidden`, `display: none`, or `transform: scale(0)`.
- Any CSS class whose visibility depends on animation completion.

### Correct pattern (animation as decoration, not visibility)

```css
/* Set static visibility on the element itself */
.fade1, .fade2, .fade3, .fade4, .fade5 { opacity: 1; }

/* Animation only adds the fade-in flourish; it doesn't gate visibility */
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(4px); }
  to   { opacity: 1; transform: translateY(0);    }
}
.fade1 { animation: fadeIn 0.6s ease-out 0.1s 1 normal none; }
.fade2 { animation: fadeIn 0.6s ease-out 0.3s 1 normal none; }
/* ... */
```

The `animation-fill-mode` shorthand (8th argument) is `none`, so the element does not adopt the `from` state before the animation runs. In a browser the fade is visible; in a headless renderer the static `opacity: 1` wins and the element renders correctly.

### Validation gate (mandatory before declaring done)

Two checks, and the second one is the one that matters.

**1. It rendered at all.**

```bash
rsvg-convert -o /tmp/check.png path/to/diagram.svg
file /tmp/check.png        # must be a non-empty PNG with non-zero dimensions
```

The PNG must be non-empty, non-transparent, and `rsvg-convert` must write
nothing to stderr.

**2. Read the PNG back and actually look at it.**

Open `/tmp/check.png` with the `Read` tool and inspect it. This is not
ceremony — check 1 only proves the file isn't blank, and a diagram can pass it
while containing an arrowhead floating in empty space. That is exactly how a
broken connector shipped: the source read fine, the render was non-empty, and
nobody looked.

Confirm, explicitly:

- **Every arrowhead touches a shape.** Trace each arrow to both endpoints. An
  arrow that stops near a box is not attached to it.
- **No overlapping text**, no label sitting outside its node, no clipped glyph
  at the viewBox edge.
- **Labels are aligned with what they label** — annotation rows under the right
  column, legends beside the right series.
- **Accents and special characters survived** — `á é í ó ú ñ ¿ ¡ 2.º`. Cheap
  check: `grep` the SVG for a label containing an accent.
- **The diagram says what it was asked to say.** Compare against the request.

If anything fails, fix it and re-verify. **"Looks good in browser" and "the file
is 8 KB" are both non-evidence.** If the project provides `just svg-sweep` (or a
similar batch runner), prefer that over a one-off check — but it does not
replace looking at the image.

## Workflow

0. **Route**: is this a graph (nodes + relationships) or a composition (radial, matrix, poster)? Graph → engine path, steps 1a–1c. Composition → hand-authored path, steps 2–5. When in doubt it's a graph.

**Engine path (default for graphs)**

- 1a. **Declare the graph** in `.dot` / `.mmd`, using the palette below for `color=` / `fillcolor=` / `fontcolor=` and `fontname="Helvetica"`. Every relationship is an edge between two named nodes — including back-edges (`constraint=false`) and annotation arrows. See `references/layout-engines.md`.
- 1b. **Render the layout**: `dot -Tsvg graph.dot -o diagram.svg`. Save the source next to the output and commit both.
- 1c. **Apply the house style**: add the template's `<defs>` and `<style>` to the engine's `<svg>` root, apply `filter="url(#dropShadow)"` to node groups, and add any annotation overlay — which must contain **no connectors** (an annotation that needs an arrow gets a real edge in step 1a). Then continue at step 6.

**Hand-authored path (compositions only)**

2. **Read the template**: Load the appropriate template file (`diagram-dark.svg` or `diagram-light.svg`).
3. **Extract `<defs>` and `<style>`**: Copy the entire `<defs>` block (filters, gradients, markers) and the CSS animations block. Add any markers this diagram needs; modify `offset-path` values for its data packet paths.
4. **Build the diagram**: Construct the SVG body using the template's patterns and palette. Reference `references/patterns.md` for reusable snippets. Define named anchor coordinates per shape and reference those for any connector — never type an endpoint by eye.
5. **Set viewBox**: Calculate appropriate dimensions from the content. Add 40px padding on all sides.

**Both paths**

6. **Save the file**: Write as `.svg` in the project. Suggest a path based on context (e.g., `docs/architecture.svg`, `assets/pipeline.svg`, `README-diagram.svg`).
7. **Validate**: run both checks in the Validation gate above — render with `rsvg-convert`, then `Read` the PNG and inspect it against the checklist. Do not skip the second one.
8. **Provide embedding snippet**:
   ```markdown
   <p align="center"><img src="path/to/diagram.svg" width="600"/></p>
   ```

## Integration with Other Skills

- **With `/or-formalization`**: Diagram the optimization model structure -- sets as nodes, constraints as edges, objective as a highlighted central node.
- **With `/ml-formalization`**: Diagram the entity-event-label-cohort flow -- entities feed events, events are windowed into cohorts, labels attach to cohort members, features are computed per cohort.
- **With slides/presentations**: Match the slide theme. Use dark template for dark slide decks, light for light decks. Ask if unsure.
- **With README files**: Always use dark template (GitHub renders READMEs on dark background by default). Always provide the embedding snippet.

## Output Format

Always write a standalone `.svg` file. Never inline SVG directly in markdown documents -- the markup is too large and breaks readability. Provide the markdown embedding snippet as a separate code block after writing the file.
