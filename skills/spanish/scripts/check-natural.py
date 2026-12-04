#!/usr/bin/env python3
"""Detecta calcos del inglés en prosa institucional en español.

Pasada mecánica del modo `natural` de la skill `spanish`, gemela de
`check-claro.py` (modo `claro`). Encuentra lo que un regex puede ver con precisión: hendidas,
pasiva con *ser*, adjetivos de relleno, verbos de habilitación, falsos amigos,
antítesis correctiva y aperturas con conjunción; y en los títulos (encabezados
y también #+title, #+subtitle o el title del front matter), con la numeración
«2.» o «2.1» quitada antes de revisar: gerundio, Title Case, dos puntos de
titular, pregunta con o sin signos («Qué contiene…»; «Cómo + infinitivo» se
admite), enumeración de tres o más (WARN) y artículo inicial (INFO).  Los
encabezados de tarea de org (TODO, WORKING…) se revisan como prosa.

Lo que NO decide, y por eso no está aquí: si un periodo se ha parcelado, si un
tricolon de la prosa es forzado, si el cierre es epigramático, si un posesivo
sobra. Eso lo juzga el modelo leyendo el texto.

El objetivo no es corregir —esta skill no reescribe por script—, sino que el
modelo reciba la lista de instancias en lugar de tener que encontrarlas. Sin
esa lista hacen falta varias pasadas y aun así se escapan casos.

Ámbito: prosa en documentos. Ver ../references/precedencia.md §3.

Uso:
    check-natural.py ARCHIVO [ARCHIVO ...]
    check-natural.py --json ARCHIVO
    cat texto | check-natural.py -
    check-natural.py --notes presentacion.org   # solo #+begin_notes

Códigos de salida:
    0  revisado (puede haber hallazgos)
    1  hay al menos un ERROR
    2  fuera de ámbito
    3  --notes sobre un .org sin bloques de notas: no se revisó nada
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notas import solo_notas  # noqa: E402  # pyright: ignore[reportImplicitRelativeImport]

EXTENSIONES_TEXTO = frozenset(
    {".org", ".md", ".markdown", ".html", ".htm", ".tex", ".txt"}
)
EXTENSIONES_BINARIAS = frozenset({".docx", ".pptx"})


@dataclass
class Hallazgo:
    severidad: str
    linea: int
    regla: str
    mensaje: str
    extracto: str


# ---------------------------------------------------------------------------
# Ámbito y formato
# ---------------------------------------------------------------------------


def formato_de(ruta: Path) -> str:
    ext = ruta.suffix.lower()
    return {
        ".org": "org",
        ".md": "md",
        ".markdown": "md",
        ".html": "html",
        ".htm": "html",
        ".tex": "tex",
        ".txt": "txt",
    }[ext]


def motivo_de_rechazo(ruta: Path) -> str | None:
    ext = ruta.suffix.lower()
    if ext in EXTENSIONES_TEXTO:
        return None
    permitidas = " ".join(sorted(EXTENSIONES_TEXTO))
    if ext in EXTENSIONES_BINARIAS:
        return (
            f"check-natural.py: {ruta.name} es un binario y este script no lo lee.\n"
            f"  Extrae el texto con las skills `docx` / `pptx` y pásalo por stdin."
        )
    return (
        f"check-natural.py: extensión fuera de ámbito: {ruta.name} "
        f"({ext or 'sin extensión'}).\n"
        f"  Solo se revisa prosa en documentos: {permitidas}.\n"
        f"  El código, los datos y la configuración quedan fuera aunque estén\n"
        f"  en español: el registro de un comentario o un docstring es el del\n"
        f"  código, no el de un informe.\n"
        f"  Para un fragmento suelto: pbpaste | check-natural.py -"
    )


def _blanquear(m: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def desmarcar_html(texto: str) -> str:
    texto = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", _blanquear, texto)
    texto = re.sub(r"(?s)<!--.*?-->", _blanquear, texto)
    texto = re.sub(r"(?s)<h([1-6])[^>]*>", r"### ", texto)
    texto = re.sub(r"(?s)<[^>]+>", _blanquear, texto)
    return html.unescape(texto)


TEX_VERBATIM = (
    "verbatim|Verbatim|lstlisting|minted|code|tikzpicture"
    "|equation|align|gather|multline|displaymath|eqnarray"
)
TEX_OPACAS = (
    "label|ref|eqref|pageref|autoref|cref|Cref|cite|citep|citet|nocite"
    "|includegraphics|input|include|usepackage|documentclass|bibliography"
    "|bibliographystyle|addbibresource|url|href|texttt|verb|lstinline|path"
    "|hspace|vspace|setlength|definecolor|textcolor|newcommand|renewcommand"
    "|index|hypersetup|geometry|usetheme|usecolortheme|graphicspath"
)
TEX_SECCION = re.compile(
    r"\\(chapter|section|subsection|subsubsection|paragraph|frametitle"
    r"|title|subtitle|caption)\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}"
)


def desmarcar_tex(texto: str) -> str:
    """Reduce LaTeX a prosa. Los encabezados se marcan con '### ' para que las
    reglas de encabezado los vean igual que en markdown."""
    texto = re.sub(
        rf"(?s)\\begin\{{({TEX_VERBATIM})\*?\}}.*?\\end\{{\1\*?\}}", _blanquear, texto
    )
    texto = re.sub(r"(?<!\\)%[^\n]*", _blanquear, texto)
    texto = re.sub(
        r"(?s)\$\$.*?\$\$|\$[^$\n]*\$|\\\(.*?\\\)|\\\[.*?\\\]", _blanquear, texto
    )
    texto = re.sub(
        rf"\\({TEX_OPACAS})\*?\s*(\[[^\]]*\])?(\{{[^{{}}]*\}})*", _blanquear, texto
    )
    texto = TEX_SECCION.sub(lambda m: "### " + m.group(2), texto)
    for _ in range(3):
        texto = re.sub(
            r"\\[A-Za-z@]+\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}",
            lambda m: " " * (len(m.group(0)) - len(m.group(1))) + m.group(1),
            texto,
        )
    texto = re.sub(r"\\(begin|end)\{[^{}]*\}", _blanquear, texto)
    texto = re.sub(r"\\[A-Za-z@]+\*?|\\\\|\\[^A-Za-z\s]", _blanquear, texto)
    return texto


def mascara_prosa(lineas: list[str], fmt: str) -> list[bool]:
    """True donde la línea es prosa revisable."""
    mascara = [False] * len(lineas)
    en_valla = en_org = en_frontmatter = False
    for i, cruda in enumerate(lineas):
        linea = cruda.rstrip()
        limpia = linea.strip()
        if fmt == "md" and i == 0 and limpia == "---":
            en_frontmatter = True
            continue
        if en_frontmatter:
            if limpia in {"---", "..."}:
                en_frontmatter = False
            elif TITULO_DOCUMENTO["md"].match(limpia):
                mascara[i] = True
            continue
        if re.match(r"^\s*(```|~~~)", linea):
            en_valla = not en_valla
            continue
        if en_valla:
            continue
        if re.match(r"^\s*#\+begin_", linea, re.IGNORECASE):
            en_org = True
            continue
        if re.match(r"^\s*#\+end_", linea, re.IGNORECASE):
            en_org = False
            continue
        if en_org:
            continue
        if not limpia:
            continue
        # El título del documento es la línea que más se lee: se revisa aunque
        # el resto de las palabras clave #+ se salten.
        if fmt == "org" and TITULO_DOCUMENTO["org"].match(limpia):
            mascara[i] = True
            continue
        if re.match(r"^\s*(#\+|<!--|\||:[A-Z_]+:)", linea):
            continue
        if fmt == "org" and re.match(r"^\s*#\s", linea):
            continue
        mascara[i] = True
    return mascara


ENCABEZADO = {
    "org": re.compile(r"^\*+\s+(?P<t>.+?)\s*(?::[\w@:]+:)?$"),
    "md": re.compile(r"^#{1,6}\s+(?P<t>.+?)\s*#*$"),
    "tex": re.compile(r"^###\s+(?P<t>.+?)\s*$"),
    "html": re.compile(r"^###\s+(?P<t>.+?)\s*$"),
    "txt": None,
}

# El título del documento: #+title/#+subtitle en org, title/subtitle en el
# front matter de markdown.
TITULO_DOCUMENTO = {
    "org": re.compile(r"^#\+(?:title|subtitle):\s*(?P<t>.+?)\s*$", re.IGNORECASE),
    "md": re.compile(r"^(?:title|subtitle):\s*(?P<q>[\"']?)(?P<t>.+?)(?P=q)\s*$"),
}


def titulo_de(linea: str, fmt: str) -> str | None:
    pat = ENCABEZADO.get(fmt)
    if pat is None:
        return None
    limpia = linea.strip()
    m = TITULO_DOCUMENTO.get(fmt, pat).match(limpia) or pat.match(limpia)
    if not m:
        return None
    t = m.group("t").strip()
    # Un encabezado de org con palabra clave de tarea es una tarea: se revisa
    # como prosa, no como título.  Prioridad y contadores se quitan.
    if fmt == "org" and RE_TAREA_ORG.match(t):
        return None
    t = re.sub(r"^\[#[A-Z]\]\s+", "", t)
    t = re.sub(r"\s*\[\d*(?:/\d*|%)\]$", "", t)
    return t or None


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------

# Palabras funcionales: en Title Case inglés van en minúscula salvo la primera,
# así que una de ellas capitalizada a media línea es la señal más fiable.
FUNCIONALES = (
    "de|del|la|el|los|las|un|una|unos|unas|y|o|u|e|en|con|por|para|a|al"
    "|que|se|su|sus|lo|como|sobre|entre|desde|hasta|sin"
)
RE_FUNCIONAL_CAPITALIZADA = re.compile(
    rf"(?<= )(?:{'|'.join(w.capitalize() for w in FUNCIONALES.split('|'))})(?= )"
)

# «2.», «2)», «2.1», «IV.», «a)».  Un número suelto no: «5 de mayo de 2025» es
# una fecha, y la regla de los dos puntos la exime como etiqueta.
RE_NUMERACION = re.compile(
    r"^(?:\d+(?:\.\d+)+\.?|\d+[.)]|[IVXLCDM]+[.)]|[a-zA-Z][.)])\s+"
)

# Palabras en -ando/-endo que no son gerundios.
NO_GERUNDIOS = frozenset(
    "cuando aun comando mando bando contrabando estupendo tremendo horrendo "
    "dividendo sustraendo minuendo reverendo remiendo fernando armando orlando "
    "rolando".split()
)

# Palabras clave de tarea en org: un encabezado con una de ellas es una tarea,
# no un título, y no pasa por las reglas de título.
RE_TAREA_ORG = re.compile(
    r"^(?:TODO|NEXT|DONE|DEFERRED|CANCELLED|CANCELED|WORKING|WAITING|BLOCKED"
    r"|HOLD|STARTED|INPROGRESS|IN-PROGRESS|REVIEW|PROJ)\s+"
)

# Solo con tilde: «Que», «Como», «Donde» sin tilde son relativos o conjunciones.
RE_INTERROGATIVO = re.compile(
    r"^(?P<w>por\s+qué|qué|cómo|cuáles|cuál|quiénes|quién|dónde|cuándo|cuánt[oa]s?)"
    r"(?=[\s,:]|$)(?:\s+(?P<sig>\S+))?",
    re.IGNORECASE,
)
RE_INFINITIVO = re.compile(
    r"^\w+(?:ar|er|ir|ír)(?:se|lo|la|los|las|le|les|me|te|nos)?$", re.IGNORECASE
)
# «Lo» queda fuera: «Lo que…» ya es `titulo-relativo`.
RE_ARTICULO_INICIAL = re.compile(
    r"^(?:El|La|Los|Las|Un|Una|Unos|Unas)\s+(?P<sig>\S+)"
)
# «A, B y C»: tres o más elementos coordinados, sin dos puntos ni punto y coma.
RE_ENUMERACION = re.compile(r"^[^,:;]+(?:,\s*[^,:;]+)+\s+(?:y|e|o|u)\s+[^,:;]+$")

ETIQUETA_TITULO = re.compile(
    r"^(fase|anexo|cap[íi]tulo|parte|secci[óo]n|tabla|figura|cuadro|nota"
    r"|paso|etapa|m[óo]dulo|unidad|tema|lecci[óo]n|ap[ée]ndice|d[íi]a"
    r"|semana|bloque|nivel|versi[óo]n|[ivxlcdm]+|\d+[.)]?)\b",
    re.IGNORECASE,
)

ADJETIVOS_RELLENO = (
    r"clave|robusto|robusta|robustos|robustas|s[óo]lido|s[óo]lida|s[óo]lidos"
    r"|s[óo]lidas|poderoso|poderosa|poderosos|poderosas|escalable|escalables"
    r"|integral|integrales|hol[íi]stico|hol[íi]stica|hol[íi]sticos|hol[íi]sticas"
    r"|disruptivo|disruptiva|disruptivos|disruptivas"
)
VERBOS_HABILITACION = (
    r"permite|permiten|habilita|habilitan|impulsa|impulsan|potencia|potencian"
    r"|empodera|empoderan|apalanca|apalancan"
)
MULETILLAS = {
    "en términos de": "sobre / respecto a",
    "a nivel de": "en",
    "en el contexto de": "en",
    "de cara a": "para / ante",
    "en base a": "con base en / a partir de",
}
FALSOS_AMIGOS = {
    r"hacer sentido|hace sentido|tiene sentido hacer": "tener sentido",
    r"\baccesar\b": "acceder a",
    r"\bcustomizar\b|\bcustomizado\b": "personalizar",
    r"\bremover\b": "eliminar / quitar (remover es revolver)",
    r"\breporte\b|\breportes\b": "informe",
    r"\bsoporta\b|\bsoportan\b": "admite / es compatible con",
    r"\bmúltiples\b": "varios",
}

PARTICIPIO = r"\w+(?:ado|ada|ados|adas|ido|ida|idos|idas)"

REGLAS_LINEA: list[tuple[str, str, str, str]] = [
    # (regla, patrón, severidad, mensaje)
    (
        "hendida",
        r"\b[Ll]o que\b[^.;:]{0,60}?\b(?:fue|es|son|fueron|ser[áa])\b",
        "ERROR",
        "oración hendida — di el verbo directamente: «Integramos los padrones»",
    ),
    (
        "basado-en",
        r"(?:^|[.;:]\s+)[Bb]asado en\b",
        "ERROR",
        "«Basado en…» → «Con base en…» / «A partir de…»",
    ),
    (
        "antitesis-correctiva",
        r"\bno (?:es|son|se trata de)\b[^.;]{0,60}?,?\s*sino\b",
        "ERROR",
        "antítesis correctiva — afirma Y directamente, sin negar X primero",
    ),
    (
        "no-solo-sino",
        r"\bno s[óo]lo\b[^.;]{0,80}?\bsino (?:tambi[ée]n|que tambi[ée]n)\b",
        "WARN",
        "«no solo… sino también» como conector — usa «además» o coordina",
    ),
    (
        "esto-anaforico",
        r"(?:^|[.;]\s+)Esto\s+(?:significa|implica|quiere decir|permite|hace|se traduce)",
        "WARN",
        "«Esto…» anafórico al inicio — subordina al periodo anterior o usa «es decir»",
    ),
    (
        "pasiva-ser",
        rf"\b(?:fue|fueron|es|son|ser[áa]|ser[áa]n)\s+{PARTICIPIO}\s+por\b",
        "WARN",
        "pasiva con «ser» + agente — usa pasiva refleja o activa",
    ),
    (
        "adverbio-antepuesto",
        r"(?:^|[.;]\s+)\w+mente,",
        "WARN",
        "adverbio antepuesto con coma — colócalo tras el verbo",
    ),
    (
        "adjetivo-relleno",
        rf"\b(?:{ADJETIVOS_RELLENO})\b",
        "WARN",
        "adjetivo de relleno — si no distingue, se borra",
    ),
    (
        "verbo-habilitacion",
        rf"\b(?:{VERBOS_HABILITACION})\b",
        "WARN",
        "verbo de habilitación — di qué hace el sujeto, no que «permite» hacerlo",
    ),
    (
        "nominalizacion",
        r"\bla \w+ci[óo]n de (?:la|el) \w+ci[óo]n\b",
        "WARN",
        "cadena de nominalizaciones — pásalo a verbo",
    ),
    (
        "imperativo-segunda",
        r"(?:^|[.;]\s+)(?:Descubre|Descubra|Imagina|Imagine|Piensa|Piense"
        r"|Conoce|Conozca|Aprende|Aprenda|Explora|Explore)\b",
        "WARN",
        "imperativo en segunda persona — en registro institucional, impersonal",
    ),
    (
        "apertura-conjuncion",
        r"(?:^|[.;]\s+)(?:Y|Pero)\s+[a-záéíóúñ]",
        "WARN",
        "apertura con «Y»/«Pero» para dar golpe — une al periodo anterior",
    ),
    (
        "espacio-porcentaje",
        r"\d%",
        "INFO",
        "falta el espacio antes del signo de porcentaje: «30 %»",
    ),
]


def revisar_linea(n: int, texto: str) -> list[Hallazgo]:
    hallazgos: list[Hallazgo] = []
    for regla, patron, sev, mensaje in REGLAS_LINEA:
        for m in re.finditer(patron, texto):
            hallazgos.append(Hallazgo(sev, n, regla, mensaje, m.group(0).strip()[:60]))
    for frase, sugerencia in MULETILLAS.items():
        for m in re.finditer(rf"\b{re.escape(frase)}\b", texto, re.IGNORECASE):
            hallazgos.append(
                Hallazgo(
                    "WARN", n, "muletilla", f"«{frase}» → {sugerencia}", m.group(0)
                )
            )
    for patron, sugerencia in FALSOS_AMIGOS.items():
        for m in re.finditer(patron, texto, re.IGNORECASE):
            hallazgos.append(
                Hallazgo(
                    "WARN",
                    n,
                    "falso-amigo",
                    f"«{m.group(0)}» → {sugerencia}",
                    m.group(0),
                )
            )
    return hallazgos


def revisar_encabezado(n: int, titulo: str, documento: bool = False) -> list[Hallazgo]:
    hallazgos: list[Hallazgo] = []
    corte = titulo[:60]
    # «2. El panorama» empieza en «El»: sin quitar el número, la mayúscula de
    # «El» parece Title Case a media línea y el gerundio o el «Lo que» del
    # inicio quedan en la segunda palabra, donde ninguna regla los busca.
    titulo = RE_NUMERACION.sub("", titulo, count=1) or titulo

    primera = titulo.split()[0] if titulo.split() else ""
    if (
        re.match(r"^\w+(?:ando|endo|iendo)$", primera, re.IGNORECASE)
        and primera.lower() not in NO_GERUNDIOS
    ):
        hallazgos.append(
            Hallazgo(
                "ERROR",
                n,
                "gerundio-titulo",
                "gerundio en el título → sintagma nominal: «Optimización de…»",
                corte,
            )
        )

    if re.match(r"^[Ll]o que\b", titulo):
        hallazgos.append(
            Hallazgo(
                "ERROR",
                n,
                "titulo-relativo",
                "relativo sin antecedente como título → sintagma nominal",
                corte,
            )
        )

    if titulo.rstrip().endswith("?") or titulo.startswith("¿"):
        hallazgos.append(
            Hallazgo(
                "ERROR",
                n,
                "pregunta-titulo",
                "pregunta retórica como título → sintagma nominal",
                corte,
            )
        )
    elif (m := RE_INTERROGATIVO.match(titulo)) and not (
        m.group("w").lower() == "cómo" and RE_INFINITIVO.match(m.group("sig") or "")
    ):
        # La pregunta sin signos es el calco de «What it contains» / «How it
        # works». «Cómo + infinitivo» queda fuera: la guía lo propone como
        # arreglo del título con gerundio.
        hallazgos.append(
            Hallazgo(
                "ERROR",
                n,
                "titulo-interrogativo",
                "título interrogativo sin signos (calco de «What…»/«How…») → "
                "sintagma nominal: «Contenido del paquete»",
                corte,
            )
        )

    # INFO, no WARN: «La promesa de MEIO» es español correcto.  En informes y
    # notas técnicas el sintagma sin artículo suele ser mejor título, pero eso
    # se juzga leyendo, y un WARN obligaría a justificar cada uno.
    if (m := RE_ARTICULO_INICIAL.match(titulo)) and not m.group("sig")[:1].isupper():
        hallazgos.append(
            Hallazgo(
                "INFO",
                n,
                "articulo-inicial",
                "artículo al inicio del título — en informes y notas técnicas, "
                "valora el sintagma sin artículo: «Resultados del piloto»",
                corte,
            )
        )

    # Solo en títulos cortos: en uno que es una oración entera, la enumeración
    # es prosa y no el título de una sección.
    elementos = titulo.rstrip(".").count(",")
    if (
        elementos >= 1
        and len(titulo.split()) <= 10
        and RE_ENUMERACION.match(titulo.rstrip("."))
    ):
        hallazgos.append(
            Hallazgo(
                "WARN",
                n,
                "enumeracion-titulo",
                f"enumeración de {elementos + 2} en el título → nombra lo que "
                "tienen en común; si es un tricolon, varía o reduce",
                corte,
            )
        )

    # Una palabra funcional capitalizada a media línea es Title Case casi con
    # seguridad: es justo lo que un nombre propio español deja en minúscula
    # («Corredor Interoceánico *del* Istmo»).
    if RE_FUNCIONAL_CAPITALIZADA.search(titulo):
        hallazgos.append(
            Hallazgo(
                "ERROR",
                n,
                "title-case",
                "Title Case inglés — en español solo va en mayúscula la inicial "
                "y los nombres propios",
                corte,
            )
        )
    else:
        # Sin palabras funcionales no hay esa señal, así que solo se avisa:
        # un nombre propio de varias palabras se ve igual.
        palabras = titulo.split()
        capitalizadas = [p for p in palabras[1:] if p[:1].isupper() and not p.isupper()]
        if len(palabras) >= 3 and len(capitalizadas) >= 2:
            hallazgos.append(
                Hallazgo(
                    "WARN",
                    n,
                    "title-case",
                    "posible Title Case — comprueba que no sea un nombre propio; "
                    "si no lo es, deja en mayúscula solo la inicial",
                    corte,
                )
            )

    if ":" in titulo:
        izquierda = titulo.split(":", 1)[0].strip()
        derecha = titulo.split(":", 1)[1].strip()
        # «MEIO — Fase 1: interfaz»: la etiqueta va tras la raya.
        etiqueta = re.split(r"\s[—–-]{1,3}\s", izquierda)[-1].strip()
        if (
            len(izquierda.split()) >= 2
            and derecha
            and not ETIQUETA_TITULO.match(izquierda)
            and not ETIQUETA_TITULO.match(etiqueta)
        ):
            # En el título del documento, «Título: subtítulo» es una convención
            # de informes y artículos; en un encabezado es sintaxis de titular.
            hallazgos.append(
                Hallazgo(
                    "WARN" if documento else "ERROR",
                    n,
                    "dos-puntos-titular",
                    "dos puntos en el título del documento — si es «título: "
                    "subtítulo», puede quedarse; si revela, escribe la oración"
                    if documento
                    else "dos puntos de titular inglés — escribe la oración completa",
                    corte,
                )
            )

    return hallazgos


def revisar_documento(texto: str, fmt: str) -> list[Hallazgo]:
    if fmt == "html":
        texto = desmarcar_html(texto)
        fmt_mascara = "md"
    elif fmt == "tex":
        texto = desmarcar_tex(texto)
        fmt_mascara = "md"
    else:
        fmt_mascara = fmt

    lineas = texto.splitlines()
    mascara = mascara_prosa(lineas, fmt_mascara)
    fmt_encabezado = "md" if fmt in {"html", "tex"} else fmt

    hallazgos: list[Hallazgo] = []
    for i, linea in enumerate(lineas, start=1):
        if not mascara[i - 1]:
            continue
        titulo = titulo_de(linea, fmt_encabezado)
        if titulo is not None:
            patron_doc = TITULO_DOCUMENTO.get(fmt_encabezado)
            documento = bool(patron_doc and patron_doc.match(linea.strip()))
            hallazgos.extend(revisar_encabezado(i, titulo, documento))
            hallazgos.extend(revisar_linea(i, titulo))
        else:
            hallazgos.extend(revisar_linea(i, linea))

    orden = {"ERROR": 0, "WARN": 1, "INFO": 2}
    hallazgos.sort(key=lambda h: (h.linea, orden.get(h.severidad, 9), h.regla))
    return hallazgos


def reportar(etiqueta: str, hallazgos: list[Hallazgo]) -> None:
    print(f"\n## {etiqueta}\n")
    if not hallazgos:
        print(
            "Sin hallazgos mecánicos. Falta la lectura de criterio: "
            "parcelación, tricolon forzado, cierre epigramático, posesivos."
        )
        return
    print("| Sev   | Línea | Regla                | Hallazgo |")
    print("|-------|-------|----------------------|----------|")
    for h in hallazgos:
        print(f"| {h.severidad:<5} | {h.linea:<5} | {h.regla:<20} | {h.mensaje} |")
    errores = sum(1 for h in hallazgos if h.severidad == "ERROR")
    avisos = sum(1 for h in hallazgos if h.severidad == "WARN")
    infos = sum(1 for h in hallazgos if h.severidad == "INFO")
    print(f"\nErrores: {errores} | Advertencias: {avisos} | Info: {infos}")
    print(
        "\nEsta lista es el punto de partida, no el final: la parcelación, el "
        "tricolon forzado,\nel cierre epigramático y los posesivos sobrantes "
        "los juzga el modelo leyendo."
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("archivos", nargs="+", help="archivos a revisar, o - para stdin")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    ap.add_argument(
        "--notes",
        action="store_true",
        help="en un .org, revisar solo los bloques #+begin_notes",
    )
    args = ap.parse_args()

    resultados: dict[str, list[Hallazgo]] = {}
    for nombre in args.archivos:
        if nombre == "-":
            if args.notes:
                print(
                    "check-natural.py: --notes necesita un .org, no stdin",
                    file=sys.stderr,
                )
                return 2
            resultados["<stdin>"] = revisar_documento(sys.stdin.read(), "txt")
            continue
        ruta = Path(nombre)
        if not ruta.exists():
            raise SystemExit(f"check-natural.py: no existe el archivo: {ruta}")
        rechazo = motivo_de_rechazo(ruta)
        if rechazo:
            print(rechazo, file=sys.stderr)
            return 2
        texto = ruta.read_text(encoding="utf-8")
        formato = formato_de(ruta)
        if args.notes:
            if formato != "org":
                print(
                    f"check-natural.py: --notes solo aplica a .org: {ruta.name}",
                    file=sys.stderr,
                )
                return 2
            texto, bloques = solo_notas(texto)
            if bloques == 0:
                print(
                    f"check-natural.py: {ruta.name} no tiene bloques #+begin_notes — "
                    f"no se revisó nada.",
                    file=sys.stderr,
                )
                return 3
        resultados[str(ruta)] = revisar_documento(texto, formato)

    if args.json:
        print(
            json.dumps(
                {k: [asdict(h) for h in v] for k, v in resultados.items()},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("# Reporte de español natural")
        for etiqueta, hallazgos in resultados.items():
            reportar(etiqueta, hallazgos)

    return (
        1 if any(h.severidad == "ERROR" for v in resultados.values() for h in v) else 0
    )


if __name__ == "__main__":
    sys.exit(main())
