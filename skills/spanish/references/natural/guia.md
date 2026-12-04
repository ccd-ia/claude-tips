# Modo `natural` — español que no suene traducido

Prosa institucional en español que no suene traducida del inglés.

El inglés de presentaciones y memos construye el énfasis con dispositivos de superficie: anteposición, fragmentación, contraste binario. El español formal lo construye con orden de palabras y subordinación dentro de periodos más largos. Trasladar los dispositivos ingleses al español produce un texto que se lee como traducción automática aunque cada palabra sea correcta.

Guía del modo `natural` de la skill `spanish`: el lector **evalúa** el texto.
Cuándo aplica este modo y no `claro`, el ámbito de archivos y el orden con la
pasada de ortografía están en `../../SKILL.md` y en `../precedencia.md`. Aquí
van solo el procedimiento y las reglas del modo.

## Procedimiento de revisión

Dos pasadas, como el modo `claro`: primero la mecánica, después el criterio.
**No recorrer las listas a ojo.** Buscar a mano las ~29 reglas en un documento
largo obliga a varias pasadas y aun así se escapan casos; el script las
encuentra todas de una vez y deja la atención libre para lo que sí exige
juicio.

### Fase 1 — Auditar

```bash
python3 ~/.claude/skills/spanish/scripts/check-natural.py ARCHIVO
python3 ~/.claude/skills/spanish/scripts/check-natural.py --json ARCHIVO
pbpaste | python3 ~/.claude/skills/spanish/scripts/check-natural.py -
python3 ~/.claude/skills/spanish/scripts/check-natural.py --notes DECK.org   # solo #+begin_notes
```

Solo biblioteca estándar. Salta bloques de código, vallas, preámbulo de LaTeX y
etiquetas HTML; entiende los encabezados de org, markdown y LaTeX. Código de
salida `1` si hay algún ERROR, `2` si el archivo está fuera de ámbito, `3` si
`--notes` no encontró notas.

Cubre: hendidas, «Basado en», antítesis correctiva, «no solo… sino también»,
«Esto» anafórico, pasiva con *ser* + agente, adverbio antepuesto, adjetivos de
relleno, verbos de habilitación, muletillas, falsos amigos y cadenas de
nominalizaciones. En los títulos —los encabezados y también el título del
documento (`#+title`, `#+subtitle`, `title` del front matter)—, después de
quitar la numeración «2.» o «2.1»: gerundio, Title Case, dos puntos de titular,
pregunta retórica con signos o sin ellos («Qué contiene el paquete», «Por qué
importa»), relativo sin antecedente, enumeración de tres o más elementos (WARN)
y artículo inicial (INFO). Los encabezados de tarea de org (TODO, WORKING…) no
son títulos y se revisan como prosa.

### Fase 2 — Leer con criterio lo que el regex no ve

El script **no** decide, y por eso no lo intenta: la parcelación, el tricolon
forzado de la prosa, el cierre epigramático, los posesivos sobrantes y el sujeto
explícito redundante se juzgan leyendo. Tampoco distingue un nombre propio de
varias palabras de un Title Case: por eso ese caso sale como WARN y no como
ERROR. La enumeración en un título sale como WARN por la misma razón: «Tierra,
agua y aire» puede ser el tema exacto. El artículo inicial sale como INFO:
«La promesa de MEIO» es español correcto, y en informes y notas técnicas el
sintagma sin artículo suele titular mejor, pero eso se decide leyendo.

Leer el texto completo antes de tocar nada, para fijar registro y audiencia.

### Fase 3 — Reescribir

La corrección casi nunca es sustituir una palabra: suele exigir refundir la
oración con el énfasis en el orden de palabras. Verificar que el resultado no
haya perdido información ni ganado adornos.

### Fase 4 — Reauditar hasta converger

**Volver a correr el script sobre el texto reescrito.** Una refundición
introduce calcos nuevos —al unir dos periodos aparece un «Esto» anafórico, al
comprimir una lista aparece un tricolon—, así que la primera pasada nunca es la
última. Iterar hasta que no queden ERROR.

Este es el paso que convierte "varias pasadas hasta que parezca bien" en un
bucle con criterio de parada. Sin él, "terminado" es una sensación.

### Fase 5 — Entregar

Entregar el texto corregido y decir **cuántos hallazgos quedaron y por qué**.
Un WARN puede sobrevivir a propósito —un nombre propio que parecía Title Case,
un «clave» que sí distingue—; lo que no puede es desaparecer sin mención. Si el
usuario pidió explicación, añadir una lista breve de los cambios
estructurales; no comentar cada coma.

## 1. Sintaxis

| Calco | Corrección |
|---|---|
| Hendidas y pseudohendidas: "Lo que hicimos fue integrar los padrones" | "Integramos los padrones" |
| Relativo sin antecedente como título: "Lo que aprendimos" | Sintagma nominal: "Aprendizajes del piloto" |
| Gerundio en títulos: "Optimizando la cadena de suministro" | "Optimización de la cadena de suministro" / "Cómo optimizar…" |
| "Esto" anafórico al inicio de oración: "Esto significa que…" | Subordinar al periodo anterior, o "es decir", "de ahí que" |
| Pasiva con *ser*: "el modelo fue entrenado por el equipo" | Pasiva refleja o activa: "se entrenó el modelo" |
| Posesivo donde va artículo: "sus resultados muestran" | "los resultados muestran" |
| "Basado en los datos, concluimos…" | "Con base en los datos…" / "A partir de los datos…" |
| Parcelación: periodos rotos en fragmentos con punto, sin conectores | Un periodo subordinado; el énfasis va en el orden, no en el punto |
| Sujeto explícito redundante en cada oración | Elidir; el español marca persona en el verbo |
| Anteposición del adverbio: "Rápidamente, el equipo desplegó…" | "El equipo desplegó rápidamente…" |

## 2. Léxico

Eliminar o sustituir:

- **Adjetivos de relleno**: clave, robusto, sólido, poderoso, escalable, integral, holístico, disruptivo. Si el adjetivo no distingue, se borra.
- **Verbos de habilitación**: permite, habilita, impulsa, potencia, empodera, apalanca. Decir qué hace el sujeto, no que "permite" hacerlo.
- **Muletillas calcadas**: en términos de, a nivel de, múltiples (por *varios*), actualmente al inicio, en el contexto de, de cara a.
- **Falsos amigos y construcciones erróneas**: *hacer sentido* → tener sentido; *aplicar a* (un puesto) → postularse a; *asumir* (suponer) → suponer; *remover* (quitar) → eliminar/quitar; *reporte* → informe; *soportar* (admitir) → admitir, ser compatible con; *accesar* → acceder a; *customizar* → personalizar; *inicializar* fuera de contexto técnico.
- **Nominalización inglesa**: "la implementación de la mejora del proceso" → "mejorar el proceso".

## 3. Tipografía y formato

- **Mayúsculas**: los títulos y encabezados en español van en minúscula salvo la inicial y los nombres propios. "Resultados del piloto", no "Resultados Del Piloto".
- **Dos puntos de titular**: "El resultado: una caída del 30 %" es sintaxis de headline inglés. Escribir la oración: "El resultado fue una caída del 30 %."
- **Raya**: evitar el inciso con raya cuando bastan comas o paréntesis. Si se usa, cerrar el inciso con la raya de cierre y pegarla al texto que encierra.
- **Comillas**: preferir las angulares « » en texto formal; las inglesas " " quedan para el segundo nivel.
- **Números**: coma o punto decimal según convención del cliente, pero espacio fino antes del signo de porcentaje y de las unidades (30 %, 5 km).
- **Viñetas**: no forzar tres por diapositiva ni igualar longitudes. El número de viñetas lo dicta el contenido.
- **Negritas**: no resaltar frases enteras para dar dramatismo.

## 4. Retórica

- **Antítesis correctiva**: "no es X, sino Y", "no se trata de X, sino de Y". Afirmar Y directamente.
- **"No solo… sino también"** como conector por defecto: usar "además", "asimismo", o coordinar sin más.
- **Pregunta retórica como título**: "¿Por qué importa esto?" → sintagma nominal: "Relevancia para la operación". Vale también sin signos, que es el calco directo de "What it contains" / "How it works": "Qué contiene el paquete" → "Contenido del paquete"; "Cómo funciona el índice" → "Funcionamiento del índice". "Cómo + infinitivo" ("Cómo validar el paquete") se admite: es el título de un procedimiento.
- **Imperativos en segunda persona** (Descubre, Imagina, Piensa en…) en registro institucional: reformular en tercera o en impersonal.
- **Apertura con Y o Pero** para dar golpe: unir al periodo anterior.
- **Tricolon e isocolon** forzados: tres elementos paralelos de longitud idéntica. Variar o reducir.
- **Cierre epigramático** de diapositiva o párrafo: la última línea informa, no remata.

## Ejemplos

**Antes**
> Optimizando Nuestra Operación
>
> Lo que descubrimos fue claro. Los datos no mienten. El resultado: 30% menos de mermas.
>
> Esto no solo mejora el margen, sino que también permite escalar el modelo a múltiples regiones. Basado en estos hallazgos clave, recomendamos expandir.

**Después**
> Optimización de la operación
>
> Los datos del piloto muestran una reducción de 30 % en mermas, con la consiguiente mejora del margen y la posibilidad de extender el modelo a otras regiones. Con base en estos hallazgos, recomendamos ampliar el alcance.

## Al entregar

Devolver el texto corregido sin marcas de revisión, salvo que el usuario pida ver los cambios. Si pide verlos, listar solo las reescrituras estructurales (hendidas deshechas, títulos refundidos, periodos reunidos), no las sustituciones léxicas una por una.

Para casos dudosos y reglas de detalle, consultar `casos-limite.md`.
