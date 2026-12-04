# Estructura del documento

El principio 2 de UNE-ISO 24495-1 (*localizable*) es de estructura, no de
redacción. Un texto con oraciones perfectas y orden invertido sigue fallando.

## Orden de la información

**Regla:** primero lo que el lector necesita para actuar; al final el
fundamento.

El orden administrativo tradicional es el inverso —vistos, resultandos,
considerandos, resuelve— y está pensado para el emisor y para el control de
legalidad, no para el destinatario. Cuando la forma jurídica obliga a
conservarlo, se antepone un **resumen de una página** con:

1. Qué se resolvió, en una oración
2. Qué debe hacer el lector
3. Para cuándo
4. Qué pasa si no lo hace
5. A dónde acudir con dudas

Plantilla para un oficio o comunicación:

```
Asunto: [lo que el lector debe hacer, no la clasificación interna]

[Institución] le informa que [hecho, una oración].

Qué debe hacer usted
  1. …
  2. …

Plazo
  Hasta el [fecha]. Si no [acción] antes de esa fecha, [consecuencia].

Dónde consultar
  [contacto, sitio, horario]

Fundamento legal
  [artículos]
```

Comparar con la apertura típica —*"Con fundamento en lo dispuesto por los
artículos 14, 16 y 17 de la Ley…"*— que gasta el primer párrafo, el único que
mucha gente lee, en algo que el lector no necesita para actuar.

## Párrafo

- Una idea por párrafo.
- Máximo **5 oraciones** (el linter avisa a partir de 6).
- Primera oración = idea principal. El lector que solo lee las primeras
  oraciones debe quedarse con el documento entero.
- Un párrafo de más de media página no se lee: se hojea.

## Oración

| Nivel | Máximo por oración |
|---|---|
| `tecnico` | 30 palabras |
| `ciudadano` *(default)* | 25 palabras |
| `facil` | 15 palabras, una idea |

Orden natural: **sujeto - verbo - complemento**. El complemento antepuesto
largo —*"En cumplimiento de lo ordenado en el punto tercero del acuerdo de
fecha 12 de marzo, esta autoridad notifica…"*— obliga a sostener la frase en
memoria hasta el verbo.

Cuando una oración pasa del límite, casi siempre contiene dos o tres oraciones.
Separarlas es mejor que buscar sinónimos cortos.

## Encabezados

- **Informativos, no etiquetas**: "Cómo presentar la solicitud" en vez de
  "Procedimiento"; "Qué pasa si no paga" en vez de "Consecuencias".
- En forma de pregunta cuando el lector llega con una pregunta.
- Un nivel de profundidad por cada nivel real de contenido; tres niveles ya
  son muchos para un documento ciudadano.

## Listas

Vertical siempre que haya 3 o más elementos, condiciones o pasos.

```org
Para solicitar la constancia usted necesita:

- Identificación oficial vigente
- Comprobante de domicilio de los últimos 3 meses
- El formato FC-02 lleno
```

En vez de: *"Para solicitar la constancia usted necesita identificación
oficial vigente, comprobante de domicilio de los últimos tres meses, así como
el formato FC-02 debidamente requisitado."*

Reglas: elementos gramaticalmente paralelos (todos sustantivos, o todos
imperativos); numerada si el orden importa; sin punto y coma al final de cada
elemento.

## Tablas

Para condiciones cruzadas ("si… entonces…"), plazos, montos, requisitos por
tipo de trámite. Una tabla de dos columnas *Si usted… / Entonces…* sustituye
párrafos enteros de subordinación condicional.

En org-mode, con las convenciones de la casa (`#+attr_latex:`, `#+caption:`,
`#+name:` — ver el CLAUDE.md global).

## Formularios

- Etiquetas en el lenguaje del que llena, no del que procesa.
- Instrucción **antes** del campo, no en nota al pie.
- Decir por qué se pide cada dato cuando no es obvio.
- No pedir lo que la institución ya tiene.

## Siglas y términos técnicos

- Definir en la **primera** aparición: *"la Comisión Federal de Competencia
  Económica (COFECE)"*.
- Si el documento tiene más de ~5 siglas, glosario al inicio.
- El término técnico necesario se queda y se explica una vez. No se sustituye
  por una paráfrasis vaga: eso pierde precisión sin ganar claridad.
- Una cosa, un nombre. No alternar *"el solicitante"* / *"el peticionario"* /
  *"el interesado"* para el mismo sujeto — es la misma disciplina que la Regla
  9.4 de STE.

## Tratamiento

- **Usted** para el lector. **Nosotros** para la institución.
- *"Le informamos que su solicitud fue aprobada"* en vez de *"se hace de su
  conocimiento que la solicitud de mérito ha sido aprobada"*.
- La impersonalidad total —sin emisor ni destinatario gramatical— es lo que
  hace que un documento no parezca dirigido a nadie.

## Antes de entregar

- [ ] ¿El lector sabe en 30 segundos qué debe hacer?
- [ ] ¿El plazo y la consecuencia están visibles?
- [ ] ¿Hay a quién preguntar?
- [ ] ¿Las siglas están definidas?
- [ ] ¿INFLESZ ≥ 55 (≥ 65 para lectura fácil)?
- [ ] ¿Pasó `check-claro.py` sin errores?
- [ ] ¿Pasó el modo `ortografia` después de reescribir?
- [ ] ¿Se documentó lo que no se simplificó y por qué?
