# Precedencia y ámbito de los modos de `spanish`

Documento canónico de la skill `spanish`. `SKILL.md` lleva la versión corta de
estas reglas; cuando discrepen, manda este archivo.

Hasta septiembre de 2026 los tres modos eran tres skills —`natural-spanish`,
`lenguaje-claro` y `spanish-fix`— con descripciones que competían por las mismas
peticiones, y los agentes elegían mal entre ellas. Por eso son una sola entrada
con modos.

## 1. Qué modo aplica: lo decide la tarea del lector, no su etiqueta

El criterio no es «ciudadano contra socio». Un socio recibe manuales que su
personal debe ejecutar, y un juzgado recibe argumentos que un juez debe
evaluar. La etiqueta del destinatario no predice el registro; lo que el lector
tiene que **hacer** con el texto, sí.

| El lector debe… | Modo | Criterio dominante |
|---|---|---|
| **Ejecutar** el texto: seguir un trámite, aplicar un procedimiento, llenar un formulario, cumplir un plazo, acatar una resolución | `claro` | Comprensión. Periodos ≤ 25 palabras, voz activa con agente, UNE-ISO 24495-1 |
| **Evaluar** el texto: juzgar un argumento, decidir sobre una propuesta, leer un informe o un artículo | `natural` | Registro. Periodos subordinados más largos, énfasis por orden de palabras |

Casos que se resolvían mal con el eje anterior:

| Documento | Modo | Por qué |
|---|---|---|
| Informe de avance para el socio | `natural` | El socio lo lee y opina; no ejecuta nada |
| Manual operativo para el personal del socio | `claro` | Alguien lo sigue paso a paso |
| Propuesta técnica a una dependencia | `natural` | El evaluador juzga el argumento |
| Aviso al ciudadano sobre un trámite | `claro` | El ciudadano actúa a partir de él |
| Dictamen, resolución, sentencia | `claro` | Fija obligaciones que alguien debe cumplir |
| Artículo, capítulo, memorándum interno | `natural` | Se lee como argumento |
| Presentación y sus notas del orador | `natural` | La audiencia evalúa lo que oye |
| Correo institucional con una instrucción concreta | `claro` | Contiene algo ejecutable |
| Nota de clase, `metodologia`, prosa docente | solo `ortografia` | El periodo largo y el rodeo son el instrumento |

**Nunca `claro` y `natural` sobre el mismo pasaje.** `claro` acorta el periodo
para que se entienda; `natural` lo alarga para que suene español. Aplicar ambos
produce prosa peor que aplicar uno solo.

Documento mixto —un informe con un anexo de procedimiento—: segmentar por
sección, aplicar un modo a cada una, y decir en la entrega cuál se aplicó dónde.

## 2. Primero el registro y después la ortografía

```
(natural  XOR  claro)  →  ortografia
```

`ortografia` corre **al final, sobre el texto ya reescrito**, también cuando no
aplica ningún modo de registro. No corre «junto a» los otros dos: reescribir
después de corregir tildes obliga a corregirlas otra vez sobre las oraciones
nuevas, y las correcciones de la primera pasada se pierden en la refundición.

## 3. Ámbito de archivos: lista blanca, todo lo demás se rechaza

Los tres modos operan sobre **prosa en documentos**, y sobre nada más.

**Permitido** — `.org`, `.md`, `.markdown`, `.tex`, `.txt`, `.html`, `.htm`,
`.docx`, `.pptx`, y el texto que el usuario pegue, seleccione o pase como
argumento (no tiene extensión y siempre se admite).

**Prohibido, sin excepción por convención** — todo lo que no esté en la lista
anterior. En particular: `.py`, `.sql`, `.sh`, `.el`, `.scm`, `.json`,
`.jsonl`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.csv`, `.tsv`, `.log`,
`.ipynb`, `.lock`, `Makefile`, `justfile`, `Dockerfile`, y los archivos de
entorno o de credenciales.

Tres razones, y la tercera es la que importa:

1. **La reescritura rompe el archivo.** Cambiar comillas rectas por angulares
   dentro de una cadena de Python o de una consulta SQL cambia el
   comportamiento del programa. Añadir una tilde a una clave de JSON o al
   nombre de una columna rompe el esquema.
2. **Los hallazgos son ruido.** `check-claro.py` mide longitud de oración y
   pasiva refleja; sobre un `.sql` cuenta las palabras de una consulta y
   reporta docenas de infracciones que no significan nada.
3. **El español dentro del código no es prosa institucional.** Un comentario,
   un docstring o un mensaje de error se escriben para quien lee el código.
   Su registro correcto es el del código, no el de un informe. Si un mensaje
   de error está mal redactado, se señala en la revisión de código y se
   corrige a mano.

Cuando el objetivo sea un archivo prohibido: **no reescribir, no ejecutar los
scripts**. Decir qué archivo se rechazó y por qué, y ofrecer la alternativa:
que el usuario pegue el fragmento, que sí se puede revisar sin tocar el archivo.

Un archivo permitido puede contener bloques de código (`#+begin_src`, vallas
de triple acento grave, `<pre>`). Esos bloques se saltan; se revisa la prosa
que los rodea. Los bloques `#+begin_notes` también se saltan en una pasada
normal; `--notes` hace lo contrario y revisa solo esos bloques (§4).

`.docx` y `.pptx` son binarios: los scripts no los leen. Sobre ellos la
revisión la hace el modelo sobre el texto que extraen las skills `docx` y
`pptx`, pasado por stdin.

## 4. Flujo de trabajo

La regla que ordena todo lo demás: **la pasada de registro no es idempotente;
las mecánicas sí.** Reescribir dos veces el mismo párrafo da dos textos
distintos, así que el registro se aplica **una vez, mientras se redacta**.
`org-fix` y `ortografia` convergen: se pueden correr en cada ronda sin dañar
nada, y por eso van al final y se repiten hasta el cierre. Esa es la razón de
que `export-and-review` encadene `org-fix → spanish ortografia` y no llame a
ningún modo de registro.

### Al redactar desde cero

1. Decidir qué debe hacer el lector con el texto (§1) y con eso, el modo.
2. Escribir aplicando ese modo **desde el primer borrador**, no como repaso
   posterior. Corregir el registro al final obliga a rehacer el trabajo.
3. Al cerrar, `ortografia`.

### Al revisar un borrador ajeno o propio

1. Leer el texto completo antes de tocar nada, para fijar registro y audiencia.
2. Comprobar el ámbito (§3). Si el objetivo está fuera, rechazar y decirlo.
3. Un solo modo de registro, y los dos con verificador:
   - `claro` audita con `check-claro.py`; el modelo lee los hallazgos con
     criterio y reescribe. La legibilidad INFLESZ sirve de termómetro y de
     evidencia ante la contraparte.
   - `natural` audita con `check-natural.py`, que encuentra hendidas, Title
     Case, dos puntos de titular, adjetivos de relleno, verbos de habilitación y
     falsos amigos; la parcelación, el tricolon y el cierre epigramático los
     juzga el modelo leyendo.
   - En los dos: reauditar tras cada reescritura hasta que no quede ERROR.
4. `ortografia`: primero tipografía, después ortografía.
5. Si la pasada con `--fix` dejó hallazgos sin aplicar —dos correcciones sobre
   la misma línea se pisan—, correrla otra vez. Dos pasadas convergen.

### Texto suelto y notas del orador

- Un párrafo, un correo o un fragmento pegado se pasa por stdin (`-`) a los
  cuatro verificadores. El texto por stdin se toma como español: pasarlo es la
  declaración, así que nunca sale con 3.
- Una presentación en inglés con notas del orador en español se revisa con
  `--notes`: los cuatro verificadores leen solo los bloques `#+begin_notes`, con
  los números de línea del archivo, y `check-typography.py --notes --fix`
  escribe solo dentro de ellos. Sin `--notes`, esa presentación sale con 3 en
  ortografía y, con `--lang es`, las diapositivas en inglés se marcan como
  errores.

### Al preparar un entregable

```
decidir audiencia
  → natural  XOR  claro                       una vez, al redactar
  → org-fix                                   estructura (solo .org)
  → ortografia                                tipografía y ortografía
  → org-export / report-export                PDF
  → pdf-review                                QA visual
```

Las tres últimas se repiten por ronda; la primera no.

### Inglés

Mismo esqueleto. Las dos skills inglesas también auditan primero y reauditan
al final —`check-ste.py` y `check-english.py`—, pero en inglés falta la pasada
de **ortografía**, el equivalente del modo `ortografia`:

```
  → ste100  XOR  plain-english                una vez, al redactar, con su bucle
  → org-fix                                   si es .org
  → org-export → pdf-review
```

Esa ausencia es deliberada: el inglés no tiene la clase de error —tildes,
signos de apertura— que un regex repare sin riesgo, y aspell contra vocabulario
técnico da más ruido que señal. Las comillas tipográficas y las rayas ya son
territorio de `org-fix`.

`ste100` manda donde aplica: su vocabulario cerrado es una restricción, no una
preferencia. La única excepción es la pasada de evidencia de `plain-english`
—cada cifra con agente, denominador y procedencia—, que es ortogonal al
registro y vale también para un documento STE.

### Leer los códigos de salida

| Código | Qué significa | Qué hacer |
|---|---|---|
| 0 | Revisado; puede haber hallazgos | Seguir |
| 1 | `check-natural.py`/`check-claro.py`: hay algún ERROR. `check-typography.py`: no existe el archivo. `check-spelling.sh`: falta `aspell` | Reescribir, o avisar |
| 2 | Fuera de ámbito, o `--notes` sobre algo que no es un `.org` | No insistir: decir qué se rechazó y por qué |
| 3 | En ámbito, pero **no se revisó nada**: sin español declarado, o `--notes` sin bloques de notas | Nunca informar "revisado"; `--lang es` solo si el usuario afirma el idioma |

Un `3` devuelve una lista de hallazgos vacía, igual que un documento limpio.
Distinguirlos es responsabilidad de quien llama.

### Prohibiciones

- `claro` y `natural` sobre el mismo pasaje.
- `ortografia` antes de la reescritura.
- Cualquier modo sobre código, datos o configuración (§3).
- `--fix` sobre un `.tex` generado desde `.org`: la próxima exportación lo
  descarta. La corrección va en el `.org`.
- Dar por revisado un archivo cuyo script salió con 3.

## 5. Qué queda fuera de los tres modos

- Texto en inglés → `plain-english`, o `ste100` si es un procedimiento técnico.
- Encabezados y tipografía de org-mode (`#+title`, `#+attr_latex:`) → `org-fix`.
- Citas textuales de terceros: no se corrigen, ni de registro ni de ortografía.
- Texto que el usuario declaró como copia publicitaria o coloquial: solo
  `ortografia`.
- Fórmulas jurídicas con efecto literal: se señalan, no se reescriben sin
  autorización.
