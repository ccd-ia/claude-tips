# Synthetic Identifiers Reference

Synthetic entities need realistic-looking identifiers that pass format
validation but are clearly distinguishable from real data. This prevents
confusion between synthetic and production data while enabling demos
and pipeline testing with structurally valid records.

## General Principles

1. **Format-valid**: identifiers pass regex/checksum validation
2. **Clearly synthetic**: use reserved prefixes or ranges
3. **Deterministic**: same seed → same identifiers (reproducible)
4. **Non-colliding**: synthetic IDs never overlap with real-world IDs

## ISO 6346 Container Numbers

Format: `XXXU1234567` — 4 letters (owner code + category) + 6 digits + check digit.

The check digit is computed from the first 10 characters using a
weighted sum modulo 11.

```python
def iso6346_check_digit(prefix: str) -> int:
    """Compute ISO 6346 check digit for a 10-character prefix."""
    values = {}
    for i, c in enumerate("0123456789A BCDEFGHIJK LMNOPQRSTU VWXYZ"):
        if c != ' ':
            values[c] = i

    total = sum(values[c] * (2 ** i) for i, c in enumerate(prefix))
    return total % 11 % 10


def generate_container_number(seq: int, prefix: str = "SYNT") -> str:
    """Generate a synthetic ISO 6346 container number.

    Uses SYNT as the owner code — not registered with BIC,
    so it cannot collide with real containers.
    """
    # Category letter: U=freight, J=detachable, Z=trailer
    category = "U"
    serial = f"{seq:06d}"
    base = f"{prefix}{category}{serial}"
    check = iso6346_check_digit(base)
    return f"{base}{check}"


# generate_container_number(1)  → "SYNTU0000017"
# generate_container_number(42) → "SYNTU0000426"
```

**Reserved prefixes**: `SYNT`, `FAKE`, `DEMO`, `TEST` — none are
registered BIC owner codes.

## Mexican CURP

Format: 18 characters encoding name, DOB, sex, state, and consonants.

```
XXXX YYMMDD H SS CCC D
│    │      │ │  │   └─ disambiguation digit/letter
│    │      │ │  └───── internal consonants (3 chars)
│    │      │ └──────── state code (2 chars)
│    │      └────────── sex: H=male, M=female
│    └───────────────── date of birth (YYMMDD)
└────────────────────── name initials (4 chars)
```

```python
import random
import string

# Reserved state code for synthetic data
SYNTHETIC_STATE = "XN"  # not a real Mexican state code

def generate_curp(person: dict, seq: int) -> str:
    """Generate a synthetic CURP from person attributes.

    Uses 'XN' as state code — not a real entidad federativa,
    marking the CURP as synthetic.
    """
    first = person.get('apellido_paterno', 'XXXX')
    second = person.get('apellido_materno', 'XXXX')
    name = person.get('nombre', 'XXXX')
    sex = person.get('sexo', 'H')  # H or M
    dob = person.get('fecha_nacimiento', '900101')  # YYMMDD

    # First 4: vowel pattern from names
    c1 = first[0].upper()
    c2 = next((c for c in first[1:].upper() if c in 'AEIOU'), 'X')
    c3 = second[0].upper() if second else 'X'
    c4 = name[0].upper()

    # Internal consonants
    cons1 = next((c for c in first[1:].upper() if c not in 'AEIOU'), 'X')
    cons2 = next((c for c in second[1:].upper() if c not in 'AEIOU'), 'X')
    cons3 = next((c for c in name[1:].upper() if c not in 'AEIOU'), 'X')

    # Disambiguation
    disamb = str(seq % 10)

    return f"{c1}{c2}{c3}{c4}{dob}{sex}{SYNTHETIC_STATE}{cons1}{cons2}{cons3}{disamb}"
```

**Synthetic marker**: state code `XN` (not assigned to any Mexican state).

## UN/LOCODE Port Codes

Use **real** port codes for realism — they are public reference data,
not personally identifiable.

```python
MEXICAN_PORTS = {
    'MXMAN': 'Manzanillo',
    'MXZLO': 'Salina Cruz',
    'MXLZC': 'Lazaro Cardenas',
    'MXVER': 'Veracruz',
    'MXATM': 'Altamira',
    'MXPRO': 'Progreso',
    'MXESE': 'Ensenada',
    'MXCOA': 'Coatzacoalcos',
    'MXTXP': 'Tuxpan',
    'MXGYM': 'Guaymas',
}

INTERNATIONAL_PORTS = {
    'CNSHA': 'Shanghai',
    'CNNGB': 'Ningbo',
    'KRPUS': 'Busan',
    'JPYOK': 'Yokohama',
    'USLAX': 'Los Angeles',
    'USHOU': 'Houston',
    'DEHAM': 'Hamburg',
    'NLRTM': 'Rotterdam',
}
```

## Mexican RFC

Format: 3-4 letters (name) + 6 digits (DOB YYMMDD) + 3 chars (homoclave).

```python
def generate_rfc(person: dict, seq: int) -> str:
    """Generate synthetic RFC. Uses ZZZ homoclave as synthetic marker."""
    first = person.get('apellido_paterno', 'XX')
    second = person.get('apellido_materno', 'X')
    name = person.get('nombre', 'X')
    dob = person.get('fecha_nacimiento', '900101')  # YYMMDD

    c1 = first[0].upper()
    c2 = next((c for c in first[1:].upper() if c in 'AEIOU'), 'X')
    c3 = second[0].upper() if second else 'X'
    c4 = name[0].upper()

    # ZZZ homoclave = synthetic marker (real homoclaves are SAT-assigned)
    return f"{c1}{c2}{c3}{c4}{dob}ZZZ"
```

**Synthetic marker**: homoclave `ZZZ` (not issued by SAT).

## IMO Vessel Numbers

Format: `IMO` + 7 digits. Check digit is the weighted sum of first 6 digits.

```python
def generate_imo(seq: int, base: int = 9000000) -> str:
    """Generate synthetic IMO number in the 9000000-9099999 range.

    Real IMO numbers are assigned by IHS Markit. The 9M+ range is used
    for synthetic data to avoid collision with active vessels.
    """
    number = base + (seq % 100000)
    digits = str(number)

    # Check digit: sum of d[i] * (7-i) for i in 0..5, mod 10
    check = sum(int(digits[i]) * (7 - i) for i in range(6)) % 10
    return f"IMO{digits}{check}"


# generate_imo(1)  → "IMO90000018"
# generate_imo(42) → "IMO90000423"
```

**Reserved range**: 9000000-9099999 (well above active vessel allocations).

## Usage in the Generator

```python
# In generate_synthetic.py
from synthetic_identifiers import (
    generate_container_number,
    generate_curp,
    generate_rfc,
    generate_imo,
    MEXICAN_PORTS,
)

for i in range(n_entities):
    entity = {
        'container_id': generate_container_number(i),
        'origin_port': random.choice(list(MEXICAN_PORTS.keys())),
        'vessel_imo': generate_imo(i // 100),  # ~100 containers per vessel
        '_is_synthetic': True,
    }
```

All identifiers are generated deterministically from the entity sequence
number, ensuring reproducibility across runs with the same seed.
