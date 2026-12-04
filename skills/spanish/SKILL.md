---
name: spanish
description: >
  Toda prosa en español en una sola skill (any Spanish writing or proofreading
  task): redactar, revisar o corregir un documento, un párrafo pegado, un
  correo o las notas del orador, aunque la presentación esté en inglés. Elige
  el modo: claro si el lector debe EJECUTAR el texto (trámite, procedimiento,
  formulario, oficio, dictamen, resolución, manual operativo; UNE-ISO 24495-1,
  Lenguaje Ciudadano, INFLESZ); natural si lo EVALÚA (informe, memorándum,
  propuesta, artículo, presentación, correo institucional; quita calcos como
  hendidas, Title Case, "clave" o "permite"); ortografia siempre al final
  (tildes, signos ¿¡, comillas angulares, aspell es_MX). Triggers: "revisa el
  español", "corrige la ortografía", "lenguaje claro", "quita el burocratés",
  "esto suena a traducción", "check spanish", "fix spanish", "review these
  Spanish speaker notes", "fix this Spanish email", o antes de exportar con
  #+LANGUAGE: es. Recibe una ruta o el texto. Solo prosa: nunca .py, .sql,
  .json, .yaml, .csv, .log, notebooks ni otro archivo de código, datos o
  configuración, aunque esté en español. No para inglés (plain-english,
  ste100), estructura org (org-fix) ni traducción.
argument-hint: "[natural|claro|ortografia] <archivo | texto> [--notes]"
effort: medium
---

# spanish

Una sola entrada para la prosa en español. La skill decide el modo, corre los
verificadores, reescribe y vuelve a verificar hasta que no quedan errores; la
ortografía va siempre al final.

## Entrada

`$ARGUMENTS` admite tres piezas:

- **Modo**, opcional: `natural`, `claro` u `ortografia`. Si no viene, se decide
  con la tabla de §2 y se dice cuál se eligió y por qué.
- **Objetivo**: una ruta o el texto mismo. Un argumento que no es un archivo
  existente es texto —un párrafo, un correo, unas notas—. Sin argumento, se
  trabaja sobre lo que el usuario pegó o seleccionó en la conversación.
- `--notes`: en un `.org`, trabajar solo dentro de los bloques
  `#+begin_notes`. Es el caso de la presentación en inglés con notas del
  orador en español.

## 1. Ámbito

Solo prosa. Se admiten `.org`, `.md`, `.markdown`, `.tex`, `.txt`, `.html`,
`.htm`, texto suelto, y `.docx` o `.pptx` a través del texto que extraen las
skills `docx` y `pptx`. Todo lo demás se rechaza **aunque esté en español**:
`.py`, `.sql`, `.sh`, `.el`, `.json`, `.jsonl`, `.yaml`, `.toml`, `.csv`,
`.log`, `.ipynb`, `Makefile`, `justfile`. Una comilla angular dentro de una
cadena cambia lo que hace el programa, y una tilde en una clave rompe el
esquema. Ante un archivo prohibido no se toca nada: se dice cuál y por qué, y se
ofrece revisar el fragmento pegado. Los verificadores lo imponen por sí mismos
con la salida 2.

Un `.tex` generado desde un `.org` no se corrige: la siguiente exportación
descarta el cambio. La corrección va en el `.org`.

## 2. Modo

El modo depende de la tarea que el lector hará con el texto, porque la
etiqueta del destinatario no la predice: un socio recibe manuales que su
personal ejecuta, y un juzgado recibe argumentos que un juez evalúa.

| El lector… | Modo | Documentos típicos |
|---|---|---|
| **ejecuta** el texto | `claro` | trámite, procedimiento, formulario, oficio, dictamen, resolución, aviso, manual operativo, correo con una instrucción concreta |
| **evalúa** el texto | `natural` | informe, memorándum, propuesta, artículo, presentación y sus notas, correo institucional sin instrucciones |
| no aplica registro | solo `ortografia` | prosa docente (notas de clase, `metodologia`), texto declarado publicitario o coloquial, o una petición de solo tildes y signos |

- **Un solo modo de registro por pasaje.** `claro` acorta el periodo para que
  se entienda y `natural` lo alarga para que suene español; aplicar los dos
  empeora el texto. En un documento mixto, como un informe con un anexo de
  procedimiento, se segmenta por sección y se dice qué modo recibió cada una.
- **`ortografia` corre siempre y siempre al final**, también después de
  `claro` o de `natural`. Corregir tildes antes de reescribir obliga a
  corregirlas otra vez sobre las oraciones nuevas.
- Las citas textuales de terceros no se tocan en ningún modo. Una fórmula
  jurídica con efecto literal se señala y no se reescribe sin autorización.

Los casos límite y las razones completas están en `references/precedencia.md`.

## 3. Registro: `natural` o `claro`

Antes de la primera reescritura se lee la guía del modo,
`references/natural/guia.md` o `references/claro/guia.md`. El verificador
encuentra instancias; la guía dice qué hacer con cada una.

```
auditar → leer con criterio → reescribir → reauditar → … hasta que no quede ERROR
```

| Modo | Archivo | Texto suelto | Notas del orador |
|---|---|---|---|
| `natural` | `check-natural.py ARCHIVO` | `… \| check-natural.py -` | `check-natural.py --notes DECK.org` |
| `claro` | `check-claro.py ARCHIVO` | `… \| check-claro.py -` | `check-claro.py --notes DECK.org` |

Los scripts viven en `~/.claude/skills/spanish/scripts/`; `--json` da la salida
estructurada y `check-claro.py --nivel tecnico|ciudadano|facil` cambia los
umbrales.

**Reauditar no es opcional.** Una refundición trae problemas nuevos: al unir
dos periodos aparece un «Esto» anafórico, al partir una oración de 47 palabras
quedan tres que nadie ha medido, y deshacer una nominalización suele dejar una
pasiva refleja. Se para cuando no quedan ERROR o cuando los que quedan son
deliberados, con un tope de 5 rondas; si no converge, se informa qué oscila.

Hay cosas que ningún regex ve y se juzgan leyendo: la parcelación, el tricolon
forzado, el cierre epigramático y los posesivos o sujetos redundantes en
`natural`; en `claro`, si acortar pierde una condición, un plazo o un
fundamento legal, en cuyo caso se conserva la forma larga y se dice.

## 4. Ortografía

Guía: `references/ortografia/guia.md`. Primero tipografía, después ortografía.

| Paso | Archivo | Texto suelto | Notas del orador |
|---|---|---|---|
| tipografía | `check-typography.py [--fix] ARCHIVO` | `… \| check-typography.py [--fix] -` | `check-typography.py --notes [--fix] DECK.org` |
| ortografía | `check-spelling.sh ARCHIVO` | `… \| check-spelling.sh -` | `check-spelling.sh --notes DECK.org` |

`--fix` crea un `.bak` y no está disponible para `.html` ni `.tex`. Si deja
hallazgos sin aplicar —dos correcciones sobre la misma línea se pisan— se corre
otra vez; dos pasadas convergen.

| Salida | Significado | Qué hacer |
|---|---|---|
| 0 | revisado; puede haber hallazgos | seguir |
| 1 | `natural`/`claro`: hay algún ERROR · tipografía: el archivo no existe · ortografía: falta `aspell` | reescribir, o avisar |
| 2 | fuera de ámbito, o `--notes` sobre algo que no es un `.org` | no insistir; decir qué se rechazó |
| 3 | en ámbito pero **no se revisó nada**: el archivo no declara español, o `--notes` no encontró notas | nunca informar «revisado»; `--lang es` solo si el usuario afirma el idioma |

Una salida 3 devuelve una lista vacía, igual que un documento limpio. Distinguir
una de otra es responsabilidad de quien llama.

## 5. Texto suelto y notas del orador

- **Párrafo o correo.** Se pasa por stdin (`-`) a los verificadores del modo y
  a los dos de ortografía. El texto por stdin se toma como español: pasarlo es
  la declaración. `check-typography.py --fix -` devuelve el texto corregido en
  el campo `text` del JSON. Se entrega el texto final en la conversación, listo
  para copiar.
- **Notas en español dentro de un `.org` en inglés.** `--notes` en los cuatro
  verificadores. Solo se leen las líneas dentro de `#+begin_notes`, con los
  números de línea del archivo, y `--notes --fix` escribe únicamente dentro de
  las notas, de modo que las diapositivas en inglés quedan intactas. Las notas
  de una presentación se evalúan: modo `natural`.
- **Notas de un `.pptx`.** Se extraen con la skill `pptx`, se revisan como texto
  suelto y las correcciones se devuelven nota por nota.

## 6. Entrega

1. **Modo aplicado y por qué**, en una línea que nombre la tarea del lector;
   una línea por sección si se segmentó.
2. **Convergencia**: rondas, ERROR al inicio y al final.
3. **Lo que quedó a propósito**: cada WARN que sobrevive, con su razón.
4. **Lo que se juzgó leyendo**, que ningún verificador reportó.
5. **El diff aplicado**, o el texto corregido si el objetivo era texto suelto.

Nada se da por revisado si un verificador no llegó a leerlo —salida 2, salida 3
o un fallo—; se dice tal cual.

## Fuera de esta skill

- Prosa en inglés: `plain-english` si el lector evalúa, `ste100` si ejecuta.
- Estructura, encabezados y tipografía de org-mode: `org-fix`.
- Traducción, o la calidad de una traducción.
- Un documento largo que conviene revisar en otro contexto: el agente
  `register-editor`, que aplica esta skill con su bucle completo.
