"""Notas del orador en org: conservar solo los bloques #+begin_notes.

Caso que resuelve: una presentación en inglés (`#+LANGUAGE: en`) con las notas
del orador en español. Sin esto, los cuatro verificadores fallan de maneras
distintas: `check-typography.py` y `check-spelling.sh` salen con 3 porque el
archivo no declara español, y con `--lang es` marcan como errores las
diapositivas en inglés; `check-natural.py`, `check-claro.py` y
`check-spelling.sh` saltan todo bloque `#+begin_`, notas incluidas.

Ambas funciones conservan la numeración de líneas, de modo que un hallazgo
apunta a la línea real del archivo.
"""

from __future__ import annotations

import re

INICIO = re.compile(r"^\s*#\+begin_notes\b", re.IGNORECASE)
FIN = re.compile(r"^\s*#\+end_notes\b", re.IGNORECASE)


def mascara_notas(lineas: list[str]) -> tuple[list[bool], int]:
    """(True para cada línea DENTRO de un bloque de notas, número de bloques).
    Los delimitadores quedan en False."""
    mascara: list[bool] = []
    dentro = False
    bloques = 0
    for linea in lineas:
        if not dentro and INICIO.match(linea):
            dentro = True
            bloques += 1
            mascara.append(False)
        elif dentro and FIN.match(linea):
            dentro = False
            mascara.append(False)
        else:
            mascara.append(dentro)
    return mascara, bloques


def solo_notas(texto: str) -> tuple[str, int]:
    """TEXTO con cada línea fuera de las notas —y los delimitadores— en blanco."""
    lineas = texto.splitlines(keepends=True)
    mascara, bloques = mascara_notas(lineas)
    salida = [
        linea if dentro else ("\n" if linea.endswith("\n") else "")
        for linea, dentro in zip(lineas, mascara)
    ]
    return "".join(salida), bloques
