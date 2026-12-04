# Modo `claro` — español claro (UNE-ISO 24495-1 + Lenguaje Ciudadano)

Guía del modo `claro` de la skill `spanish`: el lector **ejecuta** el texto. Es
la contraparte hispana de `ste100`. Dos pasadas:

1. **Mecánica** — `~/.claude/skills/spanish/scripts/check-claro.py`: longitud de oración, pasiva
   perifrástica y refleja, gerundios, nominalizaciones, formulismos, futuro de
   subjuntivo, siglas, párrafos, legibilidad INFLESZ
2. **Criterio** — el modelo aplica lo que un regex no ve: si el término
   técnico es indispensable, si la simplificación pierde precisión jurídica,
   si el orden de la información sirve al lector

## Por qué no existe un "STE en español"

ASD-STE100 es **inglés y solamente inglés**. El estándar depende de un
diccionario cerrado de ~900 palabras aprobadas y de reglas atadas a la
morfología inglesa (formas verbales, *noun clusters*, el "-ing"). No hay
edición española ni transposición oficial, y no la habrá: gran parte del
mecanismo no sobrevive al cambio de lengua.

Lo que sí existe, y cubre la misma necesidad, es la familia del **lenguaje
claro**:

| Norma / guía | Ámbito | Qué aporta |
|---|---|---|
| **UNE-ISO 24495-1:2024** (ISO 24495-1:2023) | Internacional, cualquier lengua | Los 4 principios rectores. Primera norma internacional de lenguaje claro (ISO, junio 2023; adopción UNE, febrero 2024) |
| **Manual de Lenguaje Ciudadano**, SFP | México, Administración Pública Federal | Guía operativa mexicana. México fue el primer país latinoamericano con iniciativa de lenguaje claro (5 oct 2004) |
| **UNE 153101:2018 EX** — Lectura Fácil | España | Lectores con dificultades de comprensión lectora. **Exige validación con lectores reales** |

**Distinción que importa:** *lenguaje claro* se escribe para el público general
y sigue ISO 24495-1. *Lectura fácil* se escribe para personas con dificultades
de comprensión, sigue UNE 153101 y **no se puede certificar sin validación con
lectores reales**. Este modo hace lenguaje claro. Puede *orientar* hacia
lectura fácil, pero no puede declarar conformidad con UNE 153101 — eso requiere
un proceso humano que ninguna herramienta sustituye.

## Los 4 principios (UNE-ISO 24495-1)

Un documento está en lenguaje claro cuando el lector destinatario:

1. **Obtiene lo que necesita** — pertinencia
2. **Encuentra fácilmente lo que necesita** — localización
3. **Comprende fácilmente lo que encuentra** — comprensión
4. **Usa fácilmente esa información** — utilidad

Los cuatro se evalúan **desde el lector destinatario**, no desde el emisor. Un
texto gramaticalmente impecable que el ciudadano no puede usar falla la norma.

## Cuándo aplica

Cuando el lector tiene que **ejecutar** lo que lee: oficios, dictámenes,
resoluciones, sentencias, circulares, manuales y procedimientos —incluidos los
que se entregan a un socio, porque quien los sigue es su personal—,
formularios, avisos e instrucciones al ciudadano, y todo documento que fije un
plazo, una obligación o un trámite. La tabla que lo decide frente a `natural`,
el ámbito de archivos y los casos que quedan fuera de ambos modos están en
`../../SKILL.md` y `../precedencia.md`.

## Variables

- `TARGET`: ruta o glob con extensión permitida, o texto pegado (obligatorio)
- `NIVEL`: `ciudadano` (default, máx. 25 palabras/oración) | `tecnico`
  (máx. 30) | `facil` (orientación a lectura fácil, máx. 15)
- `DRY_RUN`: solo reporta. Default en archivos existentes.

## Flujo

### Fase 1 — Auditar

```bash
python3 ~/.claude/skills/spanish/scripts/check-claro.py TARGET
python3 ~/.claude/skills/spanish/scripts/check-claro.py --json TARGET
python3 ~/.claude/skills/spanish/scripts/check-claro.py --nivel facil TARGET
python3 ~/.claude/skills/spanish/scripts/check-claro.py --solo-legibilidad TARGET
pbpaste | python3 ~/.claude/skills/spanish/scripts/check-claro.py -
python3 ~/.claude/skills/spanish/scripts/check-claro.py --notes DECK.org   # solo #+begin_notes
```

Solo biblioteca estándar. Salta bloques de código, `#+begin_src`, tablas,
LaTeX y URLs. Código de salida `1` si hay algún ERROR.

### Fase 2 — Leer los hallazgos con criterio

- `pasiva-refleja` es el hallazgo más frecuente en prosa administrativa y casi
  siempre es correcto corregirlo — pero *"se prohíbe fumar"* es impersonal
  legítimo, no un agente escondido.
- `nominalizacion` casi siempre mejora al deshacerse. Excepción: cuando el
  sustantivo es el término técnico del dominio (*"la resolución"* como acto
  jurídico, no como acción de resolver).
- `termino-tecnico` no es un defecto: es una obligación de glosario. El término
  se queda **y se define la primera vez**.

### Fase 3 — Reescribir

Regla que manda sobre todas las demás: **si acortar pierde precisión —una
condición, un plazo, una salvedad, un fundamento legal— se conserva la forma
larga y se marca el compromiso.** Un texto claro que dice algo distinto del
original es un error mucho más caro que un texto denso.

### Fase 4 — Reauditar hasta converger

**Volver a correr `check-claro.py` sobre el texto reescrito.** Partir un
periodo de 47 palabras en tres deja tres oraciones nuevas que nadie ha medido,
y deshacer una nominalización suele introducir una pasiva refleja. La primera
pasada nunca es la última: iterar hasta que no queden ERROR, o hasta que los
que queden sean deliberados (§ Fase 3: la precisión manda sobre la brevedad).

Sin este paso, "terminado" es una sensación en lugar de un criterio de parada,
y hacen falta varias rondas manuales que aun así dejan casos fuera.

### Fase 5 — Reportar

```
# Reporte de lenguaje claro

## dictamen.org

| Sev   | Línea | Regla              | Hallazgo                                  |
|-------|-------|--------------------|-------------------------------------------|
| ERROR | 12    | oracion-larga      | 47 palabras (máx. 25)                     |
| ERROR | 12    | futuro-subjuntivo  | "presentare" → "presenta"                 |
| WARN  | 18    | pasiva-refleja     | "se procederá a notificar" → "notificamos"|
| WARN  | 18    | nominalizacion     | "realizar la notificación" → "notificar"  |
| WARN  | 24    | el-mismo           | "el mismo" como pronombre → repite el nombre |
| INFO  | 31    | sigla              | "CIIT" sin definir en su primera aparición |

Errores: 2 | Advertencias: 3 | Info: 1

Legibilidad: INFLESZ 38.2 (muy difícil) | Fernández Huerta 41.7
Media de palabras por oración: 34.1 | Párrafos > 5 oraciones: 4
```

Después, la tabla antes/después y una línea final con lo que **no** se
simplificó y por qué.

## Reglas, en una página

Detalle en los archivos de este directorio. La forma comprimida:

| Hacer | Evitar |
|---|---|
| Oraciones de ≤25 palabras (≤15 en lectura fácil) | Periodos de tres líneas con cinco subordinadas |
| Sujeto - verbo - complemento | Complemento antepuesto larguísimo |
| Voz activa con agente explícito | "se procederá a", "será notificado" |
| Verbo pleno: *notificar*, *verificar*, *pagar* | "realizar la notificación", "llevar a cabo la verificación" |
| *antes de*, *porque*, *para*, *según* | "con anterioridad a", "en virtud de", "a efecto de", "de conformidad con lo dispuesto en" |
| *presenta*, *si presenta* | "presentare", "hubiere presentado" (futuro de subjuntivo) |
| Repetir el sustantivo | "el mismo", "la misma", "los mismos" como pronombre |
| Un párrafo, una idea, ≤5 oraciones | Párrafos-bloque de media página |
| Tratar de *usted*, o *nosotros* institucional | Impersonalidad total sin destinatario |
| Definir la sigla en su primera aparición | Sopa de siglas |
| Listas verticales para 3+ elementos | Enumeraciones incrustadas con punto y coma |
| *y*, *o* (elegir la correcta) | "y/o" |
| Gerundio simultáneo o modal | Gerundio de posterioridad: "…, resultando que", "…, estableciéndose" |

## Legibilidad

Dos índices, ambos calculados por el script (no son opinión, son aritmética):

**INFLESZ / Szigriszt-Pazos** (*perspicuidad*) — el estándar en español:

```
P = 206.835 − 62.3 × (sílabas / palabras) − (palabras / frases)
```

| INFLESZ | Grado | Público |
|---|---|---|
| < 40 | Muy difícil | Titulación universitaria |
| 40 – 55 | Algo difícil | Bachillerato |
| 55 – 65 | Normal | Educación secundaria |
| 65 – 80 | Bastante fácil | Educación primaria |
| > 80 | Muy fácil | Primeros cursos de primaria |

**Fernández Huerta**: `L = 206.84 − 0.60·P − 1.02·F` (P = sílabas por 100
palabras, F = frases por 100 palabras).

Objetivos: documento ciudadano **≥ 55**; lectura fácil **≥ 65**. Un dictamen
típico sin corregir cae entre 20 y 40.

Un índice no mide comprensión: mide longitud de palabra y de frase. Sirve como
termómetro y como evidencia ante la contraparte, no como certificado.

## Referencias

- `principios.md` — los 4 principios ISO, Lenguaje Ciudadano,
  lectura fácil, y qué se puede y no se puede afirmar sobre conformidad
- `sustituciones.md` — tabla burocrático → claro (tabla legible por
  máquina al final)
- `estructura.md` — orden de la información, párrafo, listas,
  encabezados, tablas, formularios
- `ejemplos.md` — transformaciones antes/después, y los casos en que
  **no** se debe reescribir

## Integración con este stack

- **org-mode y markdown**: el script lee `.org` y `.md`, y salta bloques babel y
  vallas de código. Los oficios, manuales y procedimientos son el objetivo
  natural; las notas de clase **no** lo son.
- **`report-export` / `org-export`**: pasar el verificador antes de exportar un
  entregable en español para una contraparte.
- **`metodologia`**: exenta por diseño; es prosa pedagógica.
