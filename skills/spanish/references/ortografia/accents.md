# Accent rules (missing tildes)

Word-boundary regex patterns. The check-typography.py script loads this table.

## Auto-fix (unambiguous)

| Pattern | Replacement | Notes |
|---|---|---|
| `\bmas\b` | `más` | Skip when followed by `que` — "más que" vs "mas que" is ambiguous |
| `\btambien\b` | `también` | Always correct |
| `\bdespues\b` | `después` | Always correct |
| `\basi\b` | `así` | Always correct (adverb of manner) |
| `\bdia\b` | `día` | Plural `dias` → `días` also |
| `\bdias\b` | `días` | |
| `\binformacion\b` | `información` | |
| `\bsegun\b` | `según` | |
| `\btraves\b` | `través` | Usually in phrase "a través de" |
| `\bultimo\b` | `último` | |
| `\bultima\b` | `última` | |
| `\bpublico\b` | `público` | As noun/adjective (avoid confusion with verb `publicó`) |
| `\brapido\b` | `rápido` | |
| `\bfacil\b` | `fácil` | |
| `\bdificil\b` | `difícil` | |
| `\btermino\b` | `término` | As noun (not verb `terminó`) |
| `\bmetodo\b` | `método` | |
| `\bteoria\b` | `teoría` | |
| `\banalisis\b` | `análisis` | |
| `\bpractica\b` | `práctica` | As noun/adjective |
| `\bmatematica\b` | `matemática` | |
| `\bmatematicas\b` | `matemáticas` | |

## Report only (context-dependent, no auto-fix)

| Pattern | Suggestion | Why ambiguous |
|---|---|---|
| `\besta\b` | `está` | "esta" = demonstrative (this), "está" = verb (is) |
| `\beste\b` | `éste` | Pronoun vs demonstrative (RAE no longer requires tilde, but older texts use it) |
| `\bse\b` | `sé` | "se" = reflexive, "sé" = verb "saber" 1st person |
| `\bsi\b` | `sí` | "si" = conditional, "sí" = affirmation |
| `\bmi\b` | `mí` | "mi" = possessive, "mí" = pronoun |
| `\btu\b` | `tú` | "tu" = possessive, "tú" = pronoun |
| `\bte\b` | `té` | "te" = pronoun, "té" = tea |
| `\bde\b` | `dé` | "de" = preposition, "dé" = verb "dar" |
| `\bel\b` | `él` | "el" = article, "él" = pronoun |
| `\bsolo\b` | `sólo` | "solo" = alone, "sólo" = only (RAE optional since 2010) |

## Interrogatives (only accent in questions/exclamations)

Report only — the script can't reliably detect if a word is in a question context.

| Pattern | When to accent |
|---|---|
| `\bque\b` | `qué` in questions/exclamations |
| `\bcomo\b` | `cómo` in questions/exclamations |
| `\bcual\b` | `cuál` in questions/exclamations |
| `\bcuales\b` | `cuáles` in questions/exclamations |
| `\bdonde\b` | `dónde` in questions/exclamations |
| `\bcuando\b` | `cuándo` in questions/exclamations |
| `\bquien\b` | `quién` in questions/exclamations |
| `\bquienes\b` | `quiénes` in questions/exclamations |
| `\bcuanto\b` | `cuánto` in questions/exclamations |
| `\bporque\b` | `por qué` in questions, `porqué` as noun |

## Ñ corrections (unambiguous auto-fix)

| Pattern | Replacement |
|---|---|
| `\bano\b` (word alone, skip in anatomy context) | `año` |
| `\banos\b` | `años` |
| `\bdiseno\b` | `diseño` |
| `\bdisenos\b` | `diseños` |
| `\bensenanza\b` | `enseñanza` |
| `\bespanol\b` | `español` |
| `\bespanola\b` | `española` |
| `\bsenal\b` | `señal` |
| `\bsenales\b` | `señales` |
| `\bcompania\b` | `compañía` |
| `\bcompanero\b` | `compañero` |
| `\bcompanera\b` | `compañera` |
| `\bmontana\b` | `montaña` |
| `\bmanana\b` | `mañana` |
| `\bnino\b` | `niño` |
| `\bnina\b` | `niña` |
| `\bpequeno\b` | `pequeño` |
| `\bpequena\b` | `pequeña` |
| `\bsueno\b` | `sueño` |
