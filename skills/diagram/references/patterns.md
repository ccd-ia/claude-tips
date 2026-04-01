# Reusable SVG Diagram Patterns

Snippet library for building diagrams from the project templates. All snippets use placeholder color variables -- substitute from the dark or light palette as needed.

**Palette placeholders used below:**

| Placeholder | Dark | Light |
|-------------|------|-------|
| `BG` | `#0d1117` | `#ffffff` |
| `BLUE` | `#58a6ff` | `#0969da` |
| `GREEN` | `#3fb950` | `#1a7f37` |
| `PURPLE` | `#bc8cff` | `#8957e5` |
| `CYAN` | `#79c0ff` | `#0598bc` |
| `RED` | `#f85149` | `#da3633` |
| `AMBER` | `#d29922` | `#9e6a03` |
| `TEXT` | `#8b949e` | `#656d76` |

---

## Defs Block (copy into every diagram)

```xml
<defs>
  <filter id="dropShadow" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="2" dy="3" stdDeviation="4" flood-color="#000000" flood-opacity="0.5"/>
  </filter>
  <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="3.5" result="blur"/>
    <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="glowSubtle" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="3" result="blur"/>
    <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>

  <linearGradient id="gradBluePurple" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" stop-color="BLUE"/>
    <stop offset="100%" stop-color="PURPLE"/>
  </linearGradient>
  <linearGradient id="gradGreenCyan" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" stop-color="GREEN"/>
    <stop offset="100%" stop-color="CYAN"/>
  </linearGradient>
  <linearGradient id="gradAmberRed" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="AMBER"/>
    <stop offset="100%" stop-color="RED"/>
  </linearGradient>

  <marker id="arrowBlue" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
    <polygon points="0 0, 10 3.5, 0 7" fill="BLUE"/>
  </marker>
  <marker id="arrowGreen" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
    <polygon points="0 0, 10 3.5, 0 7" fill="GREEN"/>
  </marker>
  <marker id="arrowPurple" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
    <polygon points="0 0, 10 3.5, 0 7" fill="PURPLE"/>
  </marker>
  <marker id="arrowCyan" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
    <polygon points="0 0, 10 3.5, 0 7" fill="CYAN"/>
  </marker>
</defs>
```

## Style Block (copy into every diagram)

```xml
<style>
  @keyframes fadeIn {
    from { opacity: 0; transform: translateY(8px); }
    to   { opacity: 1; transform: translateY(0); }
  }
  @keyframes pulse {
    0%, 100% { opacity: 0.6; }
    50%      { opacity: 1; }
  }

  .fade1 { animation: fadeIn 0.6s ease-out 0.1s both; }
  .fade2 { animation: fadeIn 0.6s ease-out 0.3s both; }
  .fade3 { animation: fadeIn 0.6s ease-out 0.5s both; }
  .fade4 { animation: fadeIn 0.6s ease-out 0.7s both; }
  .fade5 { animation: fadeIn 0.6s ease-out 0.9s both; }
  .pulse-anim { animation: pulse 2.5s ease-in-out infinite; }

  text { font-family: system-ui, -apple-system, sans-serif; }
</style>
```

---

## Nodes

### Rectangular Node

Standard node for flow diagrams and architecture diagrams.

```xml
<g class="fade1" filter="url(#dropShadow)">
  <rect x="X" y="Y" width="W" height="H" rx="12" fill="BG" stroke="BLUE" stroke-width="2"/>
  <text x="CX" y="CY" fill="BLUE" font-size="15" font-weight="600" text-anchor="middle">Label</text>
</g>
```

- `X`, `Y`: top-left corner
- `W`, `H`: typical sizes are `140x70` (compact) or `160x70` (wide)
- `CX`, `CY`: center of the rect (`X + W/2`, `Y + H/2 + 5` for vertical text centering)

### Gradient-Border Node

Node with a gradient stroke for emphasis (processing stages, active states).

```xml
<g class="fade2" filter="url(#dropShadow)">
  <rect x="X" y="Y" width="160" height="70" rx="12" fill="BG" stroke="url(#gradBluePurple)" stroke-width="2"/>
  <text x="CX" y="CY" fill="PURPLE" font-size="15" font-weight="600" text-anchor="middle">Process</text>
</g>
```

### Pill-Shaped State Node

For state machine diagrams. Large rx creates pill shape.

```xml
<g class="fade3" filter="url(#dropShadow)">
  <rect x="X" y="Y" width="130" height="55" rx="27" fill="BG" stroke="GREEN" stroke-width="2"/>
  <text x="CX" y="CY" fill="GREEN" font-size="14" font-weight="600" text-anchor="middle">State</text>
</g>
```

### Circle Node (Hub Satellite)

For radial hub diagrams.

```xml
<g class="fade4" filter="url(#dropShadow)">
  <circle cx="CX" cy="CY" r="32" fill="BG" stroke="BLUE" stroke-width="2"/>
  <text x="CX" y="CY+5" fill="BLUE" font-size="12" font-weight="500" text-anchor="middle">Label</text>
</g>
```

### Hub Center Node

Larger circle with gradient border for the center of a radial diagram.

```xml
<g class="fade3" filter="url(#dropShadow)">
  <circle cx="CX" cy="CY" r="42" fill="BG" stroke="url(#gradBluePurple)" stroke-width="2.5"/>
  <text x="CX" y="CY+5" fill="BLUE" font-size="14" font-weight="700" text-anchor="middle">Core</text>
</g>
```

### Container Box

Large rectangle grouping multiple nodes (architecture layers).

```xml
<g class="fade1">
  <rect x="X" y="Y" width="W" height="H" rx="12" fill="none" stroke="TEXT" stroke-width="1" stroke-dasharray="6 3" opacity="0.4"/>
  <text x="X+10" y="Y+18" fill="TEXT" font-size="12" font-weight="600" opacity="0.7">Layer Name</text>
</g>
```

---

## Connections

### Straight Arrow

Horizontal or vertical connection between nodes.

```xml
<line x1="X1" y1="Y1" x2="X2" y2="Y2" stroke="BLUE" stroke-width="2"
      marker-end="url(#arrowBlue)" filter="url(#glowSubtle)" class="fade2"/>
```

- `X1,Y1`: start point (edge of source node)
- `X2,Y2`: end point (edge of target node, minus marker width)

### Curved Transition

For state machine transitions. Use cubic bezier control points.

```xml
<g class="fade4">
  <path d="M X1 Y1 C CX1 CY1 CX2 CY2 X2 Y2" fill="none" stroke="AMBER" stroke-width="2"
        marker-end="url(#arrowCyan)"/>
  <text x="LX" y="LY" fill="AMBER" font-size="11" font-style="italic">transition()</text>
</g>
```

### Dashed Loop-Back

For return/reset transitions in state machines.

```xml
<path d="M X1 Y1 C CX1 CY1 CX2 CY2 X2 Y2" fill="none" stroke="RED" stroke-width="2"
      stroke-dasharray="6 3" marker-end="url(#arrowCyan)"/>
```

### Hub Spoke Line

Simple line from hub center to satellite (draw before nodes for correct layering).

```xml
<line x1="HUB_CX" y1="HUB_CY" x2="SAT_CX" y2="SAT_CY" stroke="BLUE" stroke-width="2"/>
```

Wrap all hub spokes in a single group with the glow filter:

```xml
<g class="fade3" filter="url(#glowSubtle)">
  <line x1="HUB_CX" y1="HUB_CY" x2="SAT1_CX" y2="SAT1_CY" stroke="BLUE" stroke-width="2"/>
  <line x1="HUB_CX" y1="HUB_CY" x2="SAT2_CX" y2="SAT2_CY" stroke="GREEN" stroke-width="2"/>
  <!-- ... more spokes ... -->
</g>
```

---

## Animated Elements

### Data Packet

Animated circle traveling along a connection path.

```xml
<!-- In <style>: -->
@keyframes packetMoveN {
  0%   { offset-distance: 0%; opacity: 0; }
  10%  { opacity: 1; }
  90%  { opacity: 1; }
  100% { offset-distance: 100%; opacity: 0; }
}
.packetN {
  offset-path: path("M X1 Y1 L X2 Y2");
  animation: packetMoveN 2s ease-in-out infinite;
}

<!-- In body: -->
<circle class="packetN" r="5" fill="CYAN" filter="url(#glow)"/>
```

- Replace `N` with a unique number per packet
- Set the `offset-path` to match the connection line coordinates
- Stagger multiple packets with animation delay: `animation: packetMoveN 2s ease-in-out Ds infinite;`

### Pulse Ring

Subtle pulsing outline on a satellite node indicating liveness.

```xml
<circle cx="CX" cy="CY" r="32" fill="none" stroke="BLUE" stroke-width="1" opacity="0.4" class="pulse-anim"/>
```

---

## Labels and Annotations

### Section Header

```xml
<text x="40" y="35" fill="TEXT" font-size="13" font-weight="600" letter-spacing="1.5">SECTION TITLE</text>
```

### Diagram Title

```xml
<text x="CX" y="30" fill="BLUE" font-size="18" font-weight="700" text-anchor="middle">Diagram Title</text>
```

### Annotation / Footnote

```xml
<text x="X" y="Y" fill="TEXT" font-size="11" opacity="0.6">Annotation text</text>
```

### Legend Color Swatch

```xml
<rect x="X" y="Y" width="16" height="16" rx="3" fill="BLUE"/>
<text x="X+24" y="Y+13" fill="TEXT" font-size="11" opacity="0.5">Blue - Primary</text>
```

---

## Sequence Diagram Elements

### Lifeline

```xml
<line x1="CX" y1="TOP" x2="CX" y2="BOTTOM" stroke="TEXT" stroke-width="1" stroke-dasharray="6 4" opacity="0.5"/>
```

### Participant Header

```xml
<g class="fade1" filter="url(#dropShadow)">
  <rect x="X" y="Y" width="120" height="40" rx="8" fill="BG" stroke="BLUE" stroke-width="2"/>
  <text x="CX" y="CY" fill="BLUE" font-size="13" font-weight="600" text-anchor="middle">Service</text>
</g>
```

### Synchronous Message (solid arrow)

```xml
<line x1="FROM_CX" y1="MSG_Y" x2="TO_CX" y2="MSG_Y" stroke="BLUE" stroke-width="2"
      marker-end="url(#arrowBlue)" class="fade2"/>
<text x="MID_X" y="MSG_Y-8" fill="TEXT" font-size="11" text-anchor="middle">request()</text>
```

### Response Message (dashed arrow)

```xml
<line x1="FROM_CX" y1="MSG_Y" x2="TO_CX" y2="MSG_Y" stroke="GREEN" stroke-width="1.5"
      stroke-dasharray="6 3" marker-end="url(#arrowGreen)" class="fade3"/>
<text x="MID_X" y="MSG_Y-8" fill="TEXT" font-size="11" text-anchor="middle" font-style="italic">response</text>
```

---

## Comparison / Matrix Elements

### Grid Cell

```xml
<rect x="X" y="Y" width="CELL_W" height="CELL_H" rx="6" fill="BG" stroke="TEXT" stroke-width="1" opacity="0.3"/>
<text x="CX" y="CY" fill="TEXT" font-size="12" text-anchor="middle">Value</text>
```

### Header Cell

```xml
<rect x="X" y="Y" width="CELL_W" height="CELL_H" rx="6" fill="BG" stroke="BLUE" stroke-width="2"/>
<text x="CX" y="CY" fill="BLUE" font-size="13" font-weight="600" text-anchor="middle">Header</text>
```

### Checkmark Cell (positive)

```xml
<text x="CX" y="CY" fill="GREEN" font-size="18" text-anchor="middle">&#x2713;</text>
```

### Cross Cell (negative)

```xml
<text x="CX" y="CY" fill="RED" font-size="18" text-anchor="middle">&#x2717;</text>
```

---

## Background

Always include as the first element after `<style>`.

```xml
<rect width="VIEWBOX_W" height="VIEWBOX_H" fill="BG" rx="0"/>
```
