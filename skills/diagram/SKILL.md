---
name: diagram
description: >
  Generate standalone SVG diagram files using the project's dark/light diagram
  templates (GitHub-style palette, animations, glow effects). Use this skill
  whenever the user wants a visual representation of systems, processes, or
  architectures as an SVG file — including architecture diagrams, flow charts,
  data pipeline visualizations, state machines, radial dependency maps, system
  overviews, comparison diagrams, or sequence diagrams. Also use when creating
  visuals for README files, presentation slides, or documentation. Triggers on
  "draw a diagram", "create a diagram", "architecture diagram", "flow chart",
  "state machine", "system diagram", "visualize this", "make a visual", "SVG
  diagram", "diagram for the README", "diagram for slides", "show how the
  components connect", "visual overview", or any request to create a diagram or
  visual representation of systems/processes/architectures. Do NOT trigger for
  matplotlib/plotly charts, PDF generation, PlantUML/mermaid diagrams, or
  PowerPoint/beamer slides — those have their own skills. This skill produces
  SVG FILES using the project's template palette, not code or chart libraries.
user-invocable: true
effort: medium
---

# Diagram Generation Workflow

## Overview

Generate consistent, styled SVG diagrams using the project's dark/light templates. Diagrams follow GitHub's visual language with animations, glow effects, and a curated color palette. All output is standalone `.svg` files -- never inline SVG in markdown.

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
- **Animations**: Include CSS `@keyframes fadeIn` with staggered classes `.fade1` through `.fade5` (0.1s to 0.9s delay). Add `packetMove` animations for data flow diagrams. Add `pulse` animation for live/active indicators.
- **Glow effect**: Apply `filter="url(#glow)"` on animated elements and `filter="url(#glowSubtle)"` on connection lines.
- **Drop shadow**: Apply `filter="url(#dropShadow)"` on node groups.
- **Layering**: Draw connections before (behind) nodes. Wrap each node in a `<g>` with its fade class and filter.

## Workflow

1. **Read the template**: Load the appropriate template file (`diagram-dark.svg` or `diagram-light.svg`).
2. **Extract `<defs>`**: Copy the entire `<defs>` block (filters, gradients, markers). Add any additional markers needed for the specific diagram.
3. **Extract `<style>`**: Copy the CSS animations block. Modify `offset-path` values for data packet paths specific to this diagram.
4. **Build the diagram**: Construct the SVG body using the template's patterns and palette. Reference `references/patterns.md` for reusable snippets.
5. **Set viewBox**: Calculate appropriate dimensions from the content. Add 40px padding on all sides.
6. **Save the file**: Write as `.svg` in the project. Suggest a path based on context (e.g., `docs/architecture.svg`, `assets/pipeline.svg`, `README-diagram.svg`).
7. **Provide embedding snippet**:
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
