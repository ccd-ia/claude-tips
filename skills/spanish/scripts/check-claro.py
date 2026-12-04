#!/usr/bin/env python3
"""Audita texto en español contra los principios de lenguaje claro.

Basado en UNE-ISO 24495-1:2024 (lenguaje claro), el Manual de Lenguaje
Ciudadano de la SFP (México, 2004) y, con --nivel facil, los umbrales
lingüísticos de UNE 153101:2018 EX (lectura fácil).

Pasada mecánica únicamente. Detecta lo que un regex puede ver con precisión:
longitud de oración y de párrafo, pasiva refleja y perifrástica, gerundio de
posterioridad, futuro de subjuntivo, "el mismo" pronominal, nominalizaciones,
formulismos, siglas sin definir, subordinación en cadena. Calcula legibilidad
con INFLESZ (Szigriszt-Pazos) y Fernández Huerta.

Lo que NO puede decidir, y por eso marca WARN y no ERROR: si un impersonal es
legítimo, si un término técnico es indispensable, si acortar pierde precisión
jurídica.

Uso:
    check-claro.py ARCHIVO [ARCHIVO ...]
    check-claro.py --json ARCHIVO
    check-claro.py --nivel facil ARCHIVO
    check-claro.py --solo-legibilidad ARCHIVO
    cat texto | check-claro.py -
    check-claro.py --notes presentacion.org   # solo #+begin_notes

Códigos de salida: 1 si hay algún ERROR; 2 fuera de ámbito; 3 con --notes
sobre un .org sin bloques de notas (no se revisó nada).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notas import solo_notas  # noqa: E402  # pyright: ignore[reportImplicitRelativeImport]

REFERENCIAS = Path(__file__).resolve().parent.parent / "references" / "claro"
SUSTITUCIONES_FILE = REFERENCIAS / "sustituciones.md"

# Ámbito de archivos. Prosa en documentos y nada más: el código, los datos y la
# configuración quedan fuera aunque contengan español. Ver
# ../references/precedencia.md §3.
EXTENSIONES_TEXTO = frozenset(
    {".org", ".md", ".markdown", ".html", ".htm", ".tex", ".txt"}
)
EXTENSIONES_BINARIAS = frozenset({".docx", ".pptx"})

NIVELES = {
    # nivel: (máx. palabras por oración, máx. oraciones por párrafo, INFLESZ objetivo)
    "tecnico": (30, 6, 45.0),
    "ciudadano": (25, 5, 55.0),
    "facil": (15, 3, 65.0),
}

VOCALES = "aeiouáéíóúüàèìòù"
FUERTES = "aeoáéó"
DEBILES_ACENTUADAS = "íú"


@dataclass
class Hallazgo:
    severidad: str
    linea: int
    regla: str
    mensaje: str
    extracto: str


# --------------------------------------------------------------------------
# Léxicos
# --------------------------------------------------------------------------

# Verbos de alta frecuencia en pasiva refleja administrativa.
PASIVA_REFLEJA_VERBOS = (
    r"procederá|procede|procedió|establece|establecerá|estableció|determina|"
    r"determinará|determinó|requiere|requerirá|solicita|solicitará|solicitó|"
    r"notifica|notificará|notificó|informa|informará|informó|realiza|"
    r"realizará|realizó|efectúa|efectuará|efectuó|emite|emitirá|emitió|"
    r"resuelve|resolverá|resolvió|considera|considerará|consideró|otorga|"
    r"otorgará|otorgó|aplica|aplicará|aplicó|acuerda|acordará|acordó|ordena|"
    r"ordenará|ordenó|dispone|dispondrá|dispuso|señala|señalará|señaló|"
    r"indica|indicará|indicó|advierte|apercibe|declara|declarará|declaró|"
    r"admite|admitirá|admitió|desecha|desechará|desechó|hace|hará|hizo|"
    r"tiene|tendrá|tuvo|da|dará|dio|remite|remitirá|remitió"
)

# Impersonales legítimos: no hay agente que nombrar (principio 3 no los prohíbe).
IMPERSONAL_LEGITIMO = re.compile(
    r"\bse\s+(prohíbe|prohíben|permite|permiten|vende|venden|renta|rentan|"
    r"busca|buscan|necesita|necesitan|habla|hablan|come|trata de|puede|pueden)\b"
)

PARTICIPIO = r"\w+(?:ad[oa]s?|id[oa]s?|t[oa]s?|ch[oa]s?|s[oa]s?)"

PASIVA_PERIFRASTICA = re.compile(
    rf"\b(es|son|era|eran|fue|fueron|será|serán|sería|serían|"
    rf"ha sido|han sido|había sido|habían sido|habrá sido|siendo)\s+({PARTICIPIO})\b"
)

# "es necesario", "es correcto": participio en función adjetiva, no pasiva.
ADJETIVAL = re.compile(
    r"\b(es|son|era|eran|fue|fueron|será|serán)\s+"
    r"(necesari[oa]s?|correct[oa]s?|complet[oa]s?|distint[oa]s?|"
    r"absolut[oa]s?|relativ[oa]s?|ciert[oa]s?|falsos?|falsa|previst[oa]s?|"
    r"debid[oa]s?|indebid[oa]s?|adecuad[oa]s?)\b"
)

FUTURO_SUBJUNTIVO_LISTA = {
    "hubiere",
    "hubieren",
    "fuere",
    "fueren",
    "tuviere",
    "tuvieren",
    "estuviere",
    "estuvieren",
    "pudiere",
    "pudieren",
    "presentare",
    "presentaren",
    "resultare",
    "resultaren",
    "correspondiere",
    "correspondieren",
    "procediere",
    "procedieren",
    "diere",
    "dieren",
    "viniere",
    "vinieren",
    "hiciere",
    "hicieren",
    "dijere",
    "dijeren",
    "quisiere",
    "quisieren",
    "supiere",
    "supieren",
    "llegare",
    "llegaren",
    "contraviniere",
    "contravinieren",
    "incurriere",
    "incurrieren",
    "acreditare",
    "acreditaren",
    "solicitare",
    "solicitaren",
    "realizare",
    "realizaren",
    "cumpliere",
    "cumplieren",
    "infringiere",
    "infringieren",
    "omitiere",
    "omitieren",
    "ejerciere",
    "ejercieren",
    "obtuviere",
    "obtuvieren",
    "otorgare",
    "otorgaren",
    "notificare",
    "notificaren",
    "compareciere",
    "comparecieren",
    "obrare",
    "obraren",
    "faltare",
    "faltaren",
    "excediere",
    "excedieren",
}

# Presente de indicativo terminado en -iere(n): NO es futuro de subjuntivo.
NO_FUTURO_SUBJUNTIVO = {
    "quiere",
    "quieren",
    "requiere",
    "requieren",
    "adquiere",
    "adquieren",
    "prefiere",
    "prefieren",
    "difiere",
    "difieren",
    "confiere",
    "confieren",
    "sugiere",
    "sugieren",
    "refiere",
    "refieren",
    "hiere",
    "hieren",
    "inquiere",
    "inquieren",
    "digiere",
    "digieren",
    "interfiere",
    "interfieren",
    "transfiere",
    "transfieren",
}
FUTURO_SUBJUNTIVO_RE = re.compile(r"\b(\w{4,}iere[n]?)\b")

# Sustantivos que hacen adjetival —y por tanto legítimo— a "mismo/misma":
# "del mismo modo", "en la misma fecha". Fuera de esta lista, "el mismo" en
# texto administrativo es casi siempre el pronombre que la RAE desaconseja.
SUSTANTIVOS_TRAS_MISMO = {
    "modo",
    "manera",
    "forma",
    "tiempo",
    "día",
    "dia",
    "fecha",
    "hora",
    "lugar",
    "sitio",
    "nivel",
    "sentido",
    "término",
    "términos",
    "termino",
    "terminos",
    "artículo",
    "articulo",
    "ley",
    "documento",
    "expediente",
    "año",
    "ano",
    "mes",
    "momento",
    "acto",
    "procedimiento",
    "criterio",
    "orden",
    "número",
    "numero",
    "monto",
    "importe",
    "plazo",
    "supuesto",
    "caso",
    "asunto",
    "punto",
    "tenor",
    "efecto",
    "efectos",
    "grado",
    "periodo",
    "período",
    "ejercicio",
    "domicilio",
    "sujeto",
    "titular",
}

# Palabras que, tras "el mismo / la misma", delatan uso pronominal.
TRAS_EL_MISMO = {
    "y",
    "o",
    "u",
    "e",
    "se",
    "que",
    "para",
    "por",
    "con",
    "en",
    "a",
    "de",
    "del",
    "al",
    "cuando",
    "según",
    "sin",
    "sobre",
    "ante",
    "hasta",
    "desde",
    "es",
    "son",
    "fue",
    "fueron",
    "será",
    "serán",
    "no",
    "ni",
    "si",
    "pero",
}

MAYUSCULAS_PERMITIDAS = {
    "NOTA",
    "NOTAS",
    "AVISO",
    "ADVERTENCIA",
    "IMPORTANTE",
    "ATENTAMENTE",
    "ANEXO",
    "ANEXOS",
    "TODO",
    "FIXME",
    "PDF",
    "HTML",
    "CSV",
    "JSON",
    "SQL",
    "URL",
    "API",
    "ID",
    "OK",
    "III",
    "IV",
    "VI",
    "VII",
    "VIII",
    "IX",
    "XI",
    "XII",
    "XIII",
    "XIV",
    "XV",
    "XVI",
    "XVII",
    "XVIII",
    "XIX",
    "XX",
    "II",
    "I",
    "V",
    "X",
    "L",
    "C",
    "D",
    "M",
    "A",
    "Y",
    "O",
    "E",
    "U",
}

ABREV_SEGURAS = re.compile(
    r"\b(?:art|arts|núm|nums|no|nos|pág|págs|fracc|inc|incs|cap|caps|"
    r"vol|vols|ed|eds|dir|dirs|coord|coords|p\.?\s?ej|aprox|etc|vgr|"
    r"Sr|Sra|Srta|Dr|Dra|Lic|Ing|Mtro|Mtra|C|Av|Col|Del|Ver|Cfr|Op\.?\s?cit)\.",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# Tabla de sustituciones
# --------------------------------------------------------------------------


def cargar_sustituciones() -> list[tuple[str, str, str, str]]:
    if not SUSTITUCIONES_FILE.exists():
        raise SystemExit(
            f"check-claro.py: no se encontró la tabla de sustituciones en "
            f"{SUSTITUCIONES_FILE}.\nEl directorio references/ debe estar junto a "
            "scripts/. Vuelve a copiar la skill spanish completa."
        )
    texto = SUSTITUCIONES_FILE.read_text(encoding="utf-8")
    try:
        bloque = texto.split("<!-- BEGIN-SUSTITUCIONES -->")[1]
        bloque = bloque.split("<!-- END-SUSTITUCIONES -->")[0]
    except IndexError:
        raise SystemExit(
            f"check-claro.py: {SUSTITUCIONES_FILE} no tiene los marcadores "
            "BEGIN-SUSTITUCIONES / END-SUSTITUCIONES alrededor de la tabla."
        )
    entradas: list[tuple[str, str, str, str]] = []
    for n, cruda in enumerate(bloque.splitlines(), start=1):
        linea = cruda.strip()
        if not linea:
            continue
        partes = linea.split("\t")
        if len(partes) != 4:
            raise SystemExit(
                f"check-claro.py: entrada mal formada en {SUSTITUCIONES_FILE} "
                f"(línea {n} de la tabla): {linea!r}. Se esperaban cuatro campos "
                "separados por tabulador: malo<TAB>bueno<TAB>regla<TAB>severidad."
            )
        entradas.append(tuple(p.strip() for p in partes))  # type: ignore[arg-type]
    entradas.sort(key=lambda e: len(e[0]), reverse=True)
    return entradas


# --------------------------------------------------------------------------
# Extracción de prosa
# --------------------------------------------------------------------------


def _blanquear(m: re.Match[str]) -> str:
    """Sustituye lo capturado por espacios y conserva sus saltos de línea.

    Los números de línea de los hallazgos siguen apuntando al archivo original.
    """
    return re.sub(r"[^\n]", " ", m.group(0))


def desmarcar_html(texto: str) -> str:
    """Quita etiquetas, <script>, <style> y comentarios, conservando las líneas."""
    texto = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", _blanquear, texto)
    texto = re.sub(r"(?s)<!--.*?-->", _blanquear, texto)
    texto = re.sub(r"(?s)<[^>]+>", _blanquear, texto)
    return html.unescape(texto)


# Entornos de LaTeX cuyo cuerpo no es prosa.
TEX_ENTORNOS_VERBATIM = (
    "verbatim|Verbatim|lstlisting|minted|code|tikzpicture|filecontents"
    "|equation|align|gather|multline|displaymath|eqnarray"
)

# Órdenes cuyo argumento es una clave, una ruta o un literal: nunca prosa.
TEX_ORDENES_OPACAS = (
    "label|ref|eqref|pageref|autoref|cref|Cref|nameref"
    "|cite|citep|citet|citeauthor|citeyear|nocite"
    "|includegraphics|input|include|usepackage|documentclass|RequirePackage"
    "|bibliography|bibliographystyle|addbibresource|printbibliography"
    "|url|href|texttt|verb|lstinline|path"
    "|hspace|vspace|setlength|addtolength|definecolor|color|textcolor"
    "|newcommand|renewcommand|providecommand|DeclareMathOperator"
    "|index|hypersetup|geometry|usetheme|usecolortheme|setbeamertemplate"
    "|graphicspath|bibitem|pagestyle|thispagestyle"
)

# Órdenes del preámbulo que sí llevan prosa y acaban en la portada.
TEX_ORDENES_PREAMBULO = re.compile(
    r"\\(title|subtitle|author|date|institute|keywords|thanks)\*?\s*"
    r"(?:\[[^\]]*\])?\{([^{}]*)\}"
)


def desmarcar_tex(texto: str) -> str:
    """Reduce una fuente LaTeX a su prosa, conservando los números de línea.

    Los títulos de sección, los pies de figura y los énfasis llevan prosa, así
    que esas órdenes se desenvuelven y se conserva su argumento. Las claves,
    rutas y literales se blanquean junto con la orden.

    Gemela de `strip_tex()` en `check-typography.py`: si se
    corrige una regla aquí, corregirla también allí.
    """
    m = re.search(r"\\begin\{document\}", texto)
    if m:
        cabeza, cuerpo = texto[: m.end()], texto[m.end() :]
        conservadas = []
        for linea in cabeza.split("\n"):
            k = TEX_ORDENES_PREAMBULO.search(linea)
            conservadas.append(
                " " * (len(linea) - len(k.group(2))) + k.group(2)
                if k
                else " " * len(linea)
            )
        texto = "\n".join(conservadas) + cuerpo
        texto = re.sub(r"(?s)\\end\{document\}.*", _blanquear, texto)

    texto = re.sub(
        rf"(?s)\\begin\{{({TEX_ENTORNOS_VERBATIM})\*?\}}.*?\\end\{{\1\*?\}}",
        _blanquear,
        texto,
    )
    texto = re.sub(r"(?<!\\)%[^\n]*", _blanquear, texto)
    texto = re.sub(
        r"(?s)\$\$.*?\$\$|\$[^$\n]*\$|\\\(.*?\\\)|\\\[.*?\\\]", _blanquear, texto
    )
    texto = re.sub(
        rf"\\({TEX_ORDENES_OPACAS})\*?\s*(\[[^\]]*\])?(\{{[^{{}}]*\}})*",
        _blanquear,
        texto,
    )
    for _ in range(3):
        texto = re.sub(
            r"\\[A-Za-z@]+\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}",
            lambda m: " " * (len(m.group(0)) - len(m.group(1))) + m.group(1),
            texto,
        )
    texto = re.sub(r"\\(begin|end)\{[^{}]*\}", _blanquear, texto)
    texto = re.sub(r"\\[A-Za-z@]+\*?|\\\\|\\[^A-Za-z\s]", _blanquear, texto)
    return texto


@dataclass
class Bloque:
    lineas: list[tuple[int, str]]
    es_lista: bool


def extraer_prosa(texto: str) -> list[Bloque]:
    bloques: list[Bloque] = []
    actual: list[tuple[int, str]] = []
    actual_es_lista = False
    en_valla = en_org = en_latex = en_frontmatter = False

    def volcar() -> None:
        nonlocal actual, actual_es_lista
        if actual:
            bloques.append(Bloque(lineas=actual, es_lista=actual_es_lista))
        actual = []
        actual_es_lista = False

    for idx, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.rstrip()
        limpia = linea.strip()

        if idx == 1 and limpia == "---":
            en_frontmatter = True
            continue
        if en_frontmatter:
            if limpia == "---":
                en_frontmatter = False
            continue

        if re.match(r"^\s*(```|~~~)", linea):
            en_valla = not en_valla
            volcar()
            continue
        if en_valla:
            continue
        if re.match(r"^\s*#\+begin_", linea, re.IGNORECASE):
            en_org = True
            volcar()
            continue
        if re.match(r"^\s*#\+end_", linea, re.IGNORECASE):
            en_org = False
            continue
        if en_org:
            continue
        if re.match(r"^\s*\\begin\{", linea):
            en_latex = True
            volcar()
            continue
        if re.match(r"^\s*\\end\{", linea):
            en_latex = False
            continue
        if en_latex:
            continue

        if not limpia:
            volcar()
            continue
        if re.match(r"^\s*(#\+|# |<!--|\||\+-|:[A-Z_]+:)", linea):
            continue
        if re.match(r"^\s*(#{1,6}\s|\*{1,6}\s)", linea):
            volcar()
            continue
        if re.match(r"^\s*!?\[[^\]]*\]\([^)]*\)\s*$", limpia):
            continue

        es_item = bool(re.match(r"^\s*(?:[-*+]\s|\d+(?:\.\d+)*[.)]\s)", linea))
        if es_item and not actual:
            actual_es_lista = True
        actual.append((idx, limpia))

    volcar()
    return bloques


def dividir_oraciones(parrafo: str) -> list[str]:
    protegido = ABREV_SEGURAS.sub(lambda m: m.group(0).replace(".", "\x00"), parrafo)
    partes = re.split(r"(?<=[.!?…])\s+|(?<=[?!])\s+", protegido)
    salida = []
    for p in partes:
        p = p.replace("\x00", ".").strip()
        if p:
            salida.append(p)
    return salida


def quitar_numeracion(oracion: str) -> str:
    return re.sub(r"^\s*(?:[-*+]\s+|\d+(?:\.\d+)*[.)]\s+|[a-z]\)\s+)", "", oracion)


def contar_palabras(oracion: str) -> int:
    s = quitar_numeracion(oracion)
    return len(
        [t for t in re.split(r"\s+", s) if re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]", t)]
    )


# --------------------------------------------------------------------------
# Legibilidad
# --------------------------------------------------------------------------


def contar_silabas(palabra: str) -> int:
    """Aproximación silábica del español: grupos vocálicos con hiatos."""
    p = palabra.lower()
    p = "".join(
        c for c in unicodedata.normalize("NFC", p) if c.isalpha() or c in VOCALES
    )
    if not p:
        return 0
    # La h se trata como consonante y separa el grupo vocálico: la silabación
    # ortográfica del español da pro-hi-bi-do (4), no proi-bi-do (3).
    # y final o entre consonantes actúa como vocal.
    p = re.sub(r"y\b", "i", p)

    silabas = 0
    i = 0
    while i < len(p):
        if p[i] in VOCALES:
            j = i
            while j < len(p) and p[j] in VOCALES:
                j += 1
            grupo = p[i:j]
            nucleos = 1
            for k in range(1, len(grupo)):
                a, b = grupo[k - 1], grupo[k]
                if (
                    (a in FUERTES and b in FUERTES)
                    or a in DEBILES_ACENTUADAS
                    or b in DEBILES_ACENTUADAS
                ):
                    nucleos += 1
            silabas += nucleos
            i = j
        else:
            i += 1
    return max(1, silabas)


def legibilidad(oraciones: list[str]) -> dict[str, float]:
    palabras: list[str] = []
    for o in oraciones:
        palabras.extend(re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", o))
    n_palabras = len(palabras)
    n_frases = max(1, len(oraciones))
    if n_palabras == 0:
        return {
            "inflesz": 0.0,
            "fernandez_huerta": 0.0,
            "palabras": 0,
            "frases": 0,
            "silabas": 0,
            "palabras_por_frase": 0.0,
        }
    n_silabas = sum(contar_silabas(w) for w in palabras)

    # Szigriszt-Pazos (perspicuidad), escala INFLESZ
    inflesz = 206.835 - 62.3 * (n_silabas / n_palabras) - (n_palabras / n_frases)
    # Fernández Huerta: L = 206.84 - 0.60*P - 1.02*F
    #   P = sílabas por cada 100 palabras
    #   F = media de palabras por frase (no frases por 100 palabras)
    p = n_silabas * 100 / n_palabras
    f = n_palabras / n_frases
    fh = 206.84 - 0.60 * p - 1.02 * f

    return {
        "inflesz": round(inflesz, 1),
        "fernandez_huerta": round(fh, 1),
        "palabras": n_palabras,
        "frases": n_frases,
        "silabas": n_silabas,
        "palabras_por_frase": round(n_palabras / n_frases, 1),
    }


def grado_inflesz(valor: float) -> str:
    if valor < 40:
        return "muy difícil"
    if valor < 55:
        return "algo difícil"
    if valor < 65:
        return "normal"
    if valor < 80:
        return "bastante fácil"
    return "muy fácil"


# --------------------------------------------------------------------------
# Comprobaciones por oración
# --------------------------------------------------------------------------


def revisar_oracion(
    oracion: str, linea: int, subs, max_palabras: int
) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    baja = oracion.lower()
    extracto = oracion if len(oracion) <= 90 else oracion[:87] + "..."
    vistos: set[str] = set()

    def add(sev, regla, msg):
        clave = f"{regla}:{msg}"
        if clave in vistos:
            return
        vistos.add(clave)
        h.append(Hallazgo(sev, linea, regla, msg, extracto))

    # --- longitud -------------------------------------------------------
    n = contar_palabras(oracion)
    if n > max_palabras:
        add("ERROR", "oracion-larga", f"{n} palabras (máx. {max_palabras})")

    # --- pasiva refleja --------------------------------------------------
    if not IMPERSONAL_LEGITIMO.search(baja):
        m = re.search(rf"\bse\s+({PASIVA_REFLEJA_VERBOS})\b", baja)
        if m:
            add(
                "WARN",
                "pasiva-refleja",
                f'"{m.group(0)}" esconde al agente — di quién actúa',
            )
        else:
            m = re.search(r"\bse\s+(\w{4,}(?:rá|rán))\b", baja)
            if m:
                add(
                    "WARN",
                    "pasiva-refleja",
                    f'"{m.group(0)}" esconde al agente — di quién actúa',
                )

    # --- pasiva perifrástica ---------------------------------------------
    m = PASIVA_PERIFRASTICA.search(baja)
    if m and not ADJETIVAL.search(baja):
        add("WARN", "pasiva", f'Voz pasiva: "{m.group(0)}" — usa voz activa')

    # --- gerundio ---------------------------------------------------------
    m = re.search(r",\s*(\w{4,}(?:ando|[ií]endo))\b", baja)
    if m:
        add(
            "WARN",
            "gerundio",
            f'Gerundio tras coma: "{m.group(1)}" — probable gerundio de posterioridad',
        )
    m = re.match(r"^\s*(\w{4,}(?:ando|[ií]endo))\b", quitar_numeracion(oracion), re.I)
    if m:
        add("WARN", "gerundio", f'Oración que abre con gerundio: "{m.group(1)}"')

    # --- futuro de subjuntivo ---------------------------------------------
    for palabra in re.findall(r"\b[a-záéíóúüñ]{4,}\b", baja):
        if palabra in FUTURO_SUBJUNTIVO_LISTA:
            add(
                "ERROR",
                "futuro-subjuntivo",
                f'"{palabra}" es futuro de subjuntivo — usa presente',
            )
            break
    else:
        m = FUTURO_SUBJUNTIVO_RE.search(baja)
        if m and m.group(1) not in NO_FUTURO_SUBJUNTIVO:
            add(
                "WARN",
                "futuro-subjuntivo",
                f'"{m.group(1)}" parece futuro de subjuntivo — verifica',
            )

    # --- "el mismo" pronominal --------------------------------------------
    for m in re.finditer(
        r"\b(?:l[ao]s?|de|a|en|con|por|para|del|al)\s+(mism[oa]s?)\b(\W*)(\w+)?", baja
    ):
        siguiente = (m.group(3) or "").strip()
        cierre = m.group(2)
        # Adjetival legítimo: "del mismo modo", "en la misma fecha". Cuando no
        # va seguido de uno de esos sustantivos, es uso pronominal.
        if siguiente in SUSTANTIVOS_TRAS_MISMO and not re.search(r"[,.;:)]", cierre):
            continue
        add(
            "WARN",
            "el-mismo",
            f'"{m.group(1)}" usado como pronombre — repite el sustantivo o usa "su/la/lo"',
        )
        break

    # --- subordinación en cadena ------------------------------------------
    n_que = len(re.findall(r"\bque\b", baja))
    if n_que >= 4:
        add(
            "WARN",
            "subordinacion",
            f'{n_que} veces "que" en una oración — divídela',
        )

    # --- sustituciones ----------------------------------------------------
    aciertos = 0
    for malo, bueno, regla, sev in subs:
        patron = r"\b" + re.escape(malo).replace(r"\ ", r"\s+") + r"\b"
        if re.search(patron, baja):
            add(sev, regla, f'"{malo}" → "{bueno}"')
            aciertos += 1
            if aciertos >= 3:
                break

    return h


def revisar_siglas(texto: str) -> list[Hallazgo]:
    hallazgos: list[Hallazgo] = []
    definidas = {m.group(1) for m in re.finditer(r"\(([A-ZÁÉÍÓÚÑ]{2,8})\)", texto)}
    vistas: set[str] = set()
    for idx, cruda in enumerate(texto.splitlines(), start=1):
        if re.match(r"^\s*(```|~~~|#\+|\||#{1,6}\s)", cruda):
            continue
        palabras = re.findall(r"\b[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,}\b", cruda)
        if (
            len(palabras) >= 3
            and sum(1 for w in palabras if w.isupper()) / len(palabras) > 0.6
        ):
            continue
        for m in re.finditer(r"\b([A-ZÁÉÍÓÚÑ]{2,8})\b", cruda):
            sigla = m.group(1)
            if sigla in MAYUSCULAS_PERMITIDAS or sigla in definidas or sigla in vistas:
                continue
            vistas.add(sigla)
            hallazgos.append(
                Hallazgo(
                    "INFO",
                    idx,
                    "sigla",
                    f'La sigla "{sigla}" no se define en su primera aparición',
                    cruda.strip()[:90],
                )
            )
    return hallazgos


def revisar_documento(texto: str, nivel: str) -> tuple[list[Hallazgo], dict]:
    max_palabras, max_oraciones, inflesz_objetivo = NIVELES[nivel]
    subs = cargar_sustituciones()
    hallazgos: list[Hallazgo] = []
    todas_oraciones: list[str] = []

    for bloque in extraer_prosa(texto):
        parrafo = " ".join(t for _, t in bloque.lineas)
        primera = bloque.lineas[0][0]
        oraciones = dividir_oraciones(parrafo)
        todas_oraciones.extend(oraciones)

        if not bloque.es_lista and len(oraciones) > max_oraciones:
            hallazgos.append(
                Hallazgo(
                    "WARN",
                    primera,
                    "parrafo-largo",
                    f"{len(oraciones)} oraciones en un párrafo (máx. {max_oraciones})",
                    parrafo[:87] + "..." if len(parrafo) > 90 else parrafo,
                )
            )

        for oracion in oraciones:
            linea = primera
            cabeza = quitar_numeracion(oracion)[:24]
            for ln, contenido in bloque.lineas:
                if cabeza and cabeza in contenido:
                    linea = ln
                    break
            hallazgos.extend(revisar_oracion(oracion, linea, subs, max_palabras))

    hallazgos.extend(revisar_siglas(texto))

    metricas = legibilidad(todas_oraciones)
    metricas["nivel"] = nivel
    metricas["inflesz_objetivo"] = inflesz_objetivo
    metricas["grado"] = grado_inflesz(metricas["inflesz"])

    if todas_oraciones and metricas["inflesz"] < inflesz_objetivo:
        hallazgos.append(
            Hallazgo(
                "WARN",
                1,
                "legibilidad",
                f"INFLESZ {metricas['inflesz']} ({metricas['grado']}) — "
                f"objetivo para nivel '{nivel}': {inflesz_objetivo}",
                "",
            )
        )

    hallazgos.sort(key=lambda x: (x.linea, x.regla))
    return hallazgos, metricas


# --------------------------------------------------------------------------
# Reporte
# --------------------------------------------------------------------------


def reportar(
    nombre: str, hallazgos: list[Hallazgo], metricas: dict, solo_leg: bool
) -> None:
    print(f"\n## {nombre}\n")
    if not solo_leg:
        if hallazgos:
            print("| Sev   | Línea | Regla             | Hallazgo |")
            print("|-------|-------|-------------------|----------|")
            for x in hallazgos:
                print(
                    f"| {x.severidad:<5} | {x.linea:<5} | {x.regla:<17} | {x.mensaje} |"
                )
            errores = sum(1 for x in hallazgos if x.severidad == "ERROR")
            avisos = sum(1 for x in hallazgos if x.severidad == "WARN")
            infos = sum(1 for x in hallazgos if x.severidad == "INFO")
            print(f"\nErrores: {errores} | Advertencias: {avisos} | Info: {infos}")
        else:
            print("Sin hallazgos.")

    print(
        f"\nLegibilidad: INFLESZ {metricas['inflesz']} ({metricas['grado']}) "
        f"| Fernández Huerta {metricas['fernandez_huerta']}"
    )
    print(
        f"Palabras: {metricas['palabras']} | Frases: {metricas['frases']} "
        f"| Media palabras/frase: {metricas['palabras_por_frase']} "
        f"| Objetivo INFLESZ ({metricas['nivel']}): {metricas['inflesz_objetivo']}"
    )


def motivo_de_rechazo(ruta: Path) -> str | None:
    """Devuelve el mensaje de rechazo si la ruta queda fuera del ámbito."""
    ext = ruta.suffix.lower()
    if ext in EXTENSIONES_TEXTO:
        return None
    permitidas = " ".join(sorted(EXTENSIONES_TEXTO))
    if ext in EXTENSIONES_BINARIAS:
        return (
            f"check-claro.py: {ruta.name} es un binario y este script no lo lee.\n"
            f"  La skill sí cubre .docx y .pptx: extrae el texto con las skills "
            f"`docx` / `pptx` y pásalo por stdin (check-claro.py -)."
        )
    return (
        f"check-claro.py: extensión fuera de ámbito: {ruta.name} "
        f"({ext or 'sin extensión'}).\n"
        f"  Solo se revisa prosa en documentos: {permitidas} (más .docx y .pptx\n"
        f"  vía texto extraído). El código, los datos y la configuración quedan\n"
        f"  fuera aunque contengan español: las métricas de legibilidad no\n"
        f"  significan nada sobre una consulta o un log, y reescribir una cadena\n"
        f"  o una clave rompe el archivo.\n"
        f"  Para revisar un fragmento suelto, pásalo por stdin:\n"
        f"    pbpaste | check-claro.py -"
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("archivos", nargs="+", help="archivos a auditar, o - para stdin")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    ap.add_argument(
        "--nivel",
        choices=tuple(NIVELES),
        default="ciudadano",
        help="umbrales: tecnico (30 pal.) | ciudadano (25) | facil (15)",
    )
    ap.add_argument(
        "--solo-legibilidad",
        action="store_true",
        help="calcula únicamente INFLESZ y Fernández Huerta",
    )
    ap.add_argument(
        "--notes",
        action="store_true",
        help="en un .org, auditar solo los bloques #+begin_notes",
    )
    args = ap.parse_args()

    resultados: dict[str, tuple[list[Hallazgo], dict]] = {}
    for nombre in args.archivos:
        if nombre == "-":
            if args.notes:
                print("check-claro.py: --notes necesita un .org, no stdin", file=sys.stderr)
                return 2
            texto = sys.stdin.read()
            etiqueta = "<stdin>"
        else:
            ruta = Path(nombre)
            if not ruta.exists():
                raise SystemExit(f"check-claro.py: no existe el archivo: {ruta}")
            rechazo = motivo_de_rechazo(ruta)
            if rechazo:
                print(rechazo, file=sys.stderr)
                return 2
            texto = ruta.read_text(encoding="utf-8")
            ext = ruta.suffix.lower()
            if args.notes:
                if ext != ".org":
                    print(f"check-claro.py: --notes solo aplica a .org: {ruta.name}", file=sys.stderr)
                    return 2
                texto, bloques = solo_notas(texto)
                if bloques == 0:
                    print(
                        f"check-claro.py: {ruta.name} no tiene bloques #+begin_notes — "
                        f"no se revisó nada.",
                        file=sys.stderr,
                    )
                    return 3
            if ext in {".html", ".htm"}:
                texto = desmarcar_html(texto)
            elif ext == ".tex":
                texto = desmarcar_tex(texto)
            etiqueta = str(ruta)
        resultados[etiqueta] = revisar_documento(texto, args.nivel)

    if args.json:
        print(
            json.dumps(
                {
                    k: {
                        "hallazgos": (
                            [] if args.solo_legibilidad else [asdict(x) for x in v[0]]
                        ),
                        "metricas": v[1],
                    }
                    for k, v in resultados.items()
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("# Reporte de lenguaje claro")
        for etiqueta, (hallazgos, metricas) in resultados.items():
            reportar(etiqueta, hallazgos, metricas, args.solo_legibilidad)

    if args.solo_legibilidad:
        return 0
    return (
        1
        if any(x.severidad == "ERROR" for v in resultados.values() for x in v[0])
        else 0
    )


if __name__ == "__main__":
    sys.exit(main())
