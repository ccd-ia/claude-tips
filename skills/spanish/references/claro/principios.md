# Principios y normas

Marco normativo del lenguaje claro en español, con lo que se puede y lo que
**no** se puede afirmar sobre conformidad.

## UNE-ISO 24495-1:2024 — Lenguaje claro. Parte 1: Principios rectores y directrices

ISO publicó **ISO 24495-1:2023** en junio de 2023: la primera norma
internacional de lenguaje claro. UNE la adoptó en español en febrero de 2024
como **UNE-ISO 24495-1:2024**. Es independiente de la lengua: fija principios,
no una lista de palabras.

Definición operativa: un texto está en lenguaje claro cuando **el lector
destinatario** puede obtener, encontrar, comprender y usar la información.
Los cuatro principios:

### 1. Pertinente — los lectores obtienen lo que necesitan

- Identificar al lector destinatario **antes** de escribir. "El público" no es
  un destinatario.
- Incluir lo que ese lector necesita para decidir o actuar; excluir lo demás.
- Decir explícitamente qué debe hacer el lector, cuándo y con qué consecuencia.

Falla típica: el oficio que explica el fundamento legal en tres párrafos y
nunca dice qué tiene que hacer el ciudadano ni para cuándo.

### 2. Localizable — encuentran fácilmente lo que necesitan

- Lo importante primero. La conclusión antes que el razonamiento.
- Encabezados informativos ("Cómo presentar la solicitud"), no etiquetas
  ("Procedimiento").
- Listas, tablas y espacio en blanco. Un muro de texto oculta la información
  aunque la contenga.

### 3. Comprensible — comprenden fácilmente lo que encuentran

- Palabras comunes; el término técnico solo cuando es necesario, y definido.
- Oraciones cortas, una idea por oración.
- Voz activa, agente explícito.
- Orden natural: sujeto, verbo, complemento.

### 4. Utilizable — usan fácilmente esa información

- El documento sirve para hacer algo: llenar, presentar, cumplir, decidir.
- Se prueba con lectores reales cuando el riesgo lo justifica.

**Lo que se puede afirmar:** "redactado siguiendo los principios de
UNE-ISO 24495-1". **Lo que no:** "certificado conforme a UNE-ISO 24495-1" —
no hay certificación emitida por esta skill ni por ninguna herramienta
automática.

---

## Manual de Lenguaje Ciudadano — SFP, México (2004)

México fue el primer país latinoamericano en lanzar una iniciativa de lenguaje
claro: **Lenguaje Ciudadano**, el 5 de octubre de 2004, impulsada por la
Secretaría de la Función Pública con apoyo de la Oficina de la Presidencia para
la Innovación Gubernamental. El manual —*Un manual para quien escribe en la
Administración Pública Federal*— es la guía operativa mexicana.

Su tesis, y conviene citarla porque corrige un malentendido frecuente: el
lenguaje ciudadano **no es** una fórmula de redacción ni "escribir para que
todos entiendan". Es formular mensajes claros y concretos para que **el
ciudadano al que van dirigidos** obtenga la información que necesita.

Recomendaciones operativas del manual que este stack adopta:

- **Dirigirse al lector.** Tratar de *usted*; usar *nosotros* para la
  institución. El texto sin destinatario gramatical es el que nadie siente
  dirigido a sí.
- **Verbo pleno, no perífrasis.** *Notificar*, no *realizar la notificación*.
- **Fórmulas fuera.** *"El que suscribe"*, *"por medio del presente"*,
  *"tengo a bien"*, *"sírvase"* no aportan información.
- **Estructura visible.** Encabezados, listas, un asunto que diga el asunto.
- **Fundamento legal al final o en nota**, no como apertura. El ciudadano
  necesita primero saber qué le toca hacer.

Han seguido manuales derivados en la propia APF, en el SNT y en órganos
estatales; todos comparten el mismo núcleo.

---

## UNE 153101:2018 EX — Lectura Fácil

España fue el primer país con norma técnica de lectura fácil.
**UNE 153101:2018 EX** la define como un método que reúne pautas y
recomendaciones sobre redacción, diseño y maquetación del documento **y
validación de la comprensibilidad**, para hacer la información accesible a
personas con dificultades de comprensión lectora.

**Diferencia con lenguaje claro — no son sinónimos:**

| | Lenguaje claro | Lectura fácil |
|---|---|---|
| Lector | Público general | Personas con dificultades de comprensión lectora |
| Norma | UNE-ISO 24495-1 (internacional) | UNE 153101 (española) |
| Validación | Recomendable | **Obligatoria, con lectores reales** |
| Oración | ≤ 25 palabras | ≤ 15 palabras, una idea |
| Maquetación | Recomendaciones | Requisitos (tipografía, interlineado, imágenes de apoyo) |

`--nivel facil` en el linter aplica los umbrales lingüísticos de lectura fácil
(oración ≤15, léxico, una idea por oración). **No produce un documento
conforme a UNE 153101**: falta la validación con lectores reales y los
requisitos de maquetación, y ninguna herramienta los sustituye. Cuando el
usuario pida "lectura fácil" de verdad, hay que decirlo.

---

## Español jurídico y administrativo: por qué es un caso aparte

El burocratés español no es solo prosa mala. Tiene mecanismos propios que el
inglés no tiene y que un linter genérico no ve:

- **Pasiva refleja** — *"se procederá a la notificación"*. Esconde al agente
  sin usar la pasiva perifrástica. Es el vicio dominante y el más invisible
  para quien lo escribe.
- **Gerundio de posterioridad** (mal llamado "gerundio del BOE") —
  *"…, resultando que…"*, *"…, estableciéndose que…"*. Incorrecto cuando la
  acción del gerundio es posterior a la del verbo principal.
- **Futuro de subjuntivo** — *hubiere*, *presentare*, *resultare*. Muerto en
  el español moderno salvo en textos jurídicos y refranes. En un documento
  ciudadano es ruido puro.
- **"El mismo" como pronombre** — *"se recibió la solicitud y se dio trámite a
  la misma"*. La RAE lo desaconseja: repetir el sustantivo o usar un
  pronombre real.
- **Nominalización en cadena** — *"la realización de la verificación del
  cumplimiento de la obligación"*.
- **Latinismos y arcaísmos** — *otrosí*, *ut supra*, *a la brevedad*.

`sustituciones.md` los cataloga con su alternativa; el script los
detecta.

---

## Precisión jurídica: la regla que manda

Algunas fórmulas tienen **efecto jurídico literal** — plazos, apercibimientos,
fundamentos, la denominación exacta de un acto. Cambiarlas puede cambiar lo que
el documento hace.

Protocolo:

1. Simplificar todo lo que es envoltura.
2. Marcar —no reescribir— lo que parece tener efecto literal.
3. Cuando la única forma clara sería más larga, usar la más larga.
4. Declarar al final qué se dejó intacto y por qué.

Un documento claro que dice algo distinto del original no es una mejora: es un
defecto nuevo, y más caro.
