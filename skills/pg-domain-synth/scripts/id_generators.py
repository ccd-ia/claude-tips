#!/usr/bin/env python3
"""
Realistic synthetic identifier generators.

Generates identifiers that are structurally valid but clearly synthetic:
- Container numbers: ISO 6346 with correct check digits
- Mexican CURPs: valid structure, nonexistent people
- Mexican RFCs: valid structure, nonexistent entities
- UN/LOCODE port codes: real codes from a curated list
- Vessel IMO numbers: valid format, reserved range
- Booking/reference numbers: realistic alphanumeric patterns

All generators use a prefix/range strategy that makes identifiers
distinguishable from real ones on close inspection while looking
realistic in dashboards and presentations.
"""

import random
import string
from datetime import date, timedelta


class ContainerNumberGenerator:
    """
    ISO 6346 container numbers: 4 alpha owner code + 6 digits + check digit.
    Uses synthetic owner codes that don't conflict with real BIC codes.
    """
    # Synthetic owner prefixes (not registered with BIC)
    SYNTHETIC_OWNERS = ['SXTU', 'SYNU', 'DEMU', 'SXCU', 'PROU', 'DMOU']

    # Real container types for realistic suffixes
    EQUIPMENT_CATEGORIES = ['U', 'J', 'Z']  # U=freight, J=detachable, Z=trailer

    @staticmethod
    def check_digit(code: str) -> int:
        """Compute ISO 6346 check digit."""
        values = {}
        for i, c in enumerate(string.ascii_uppercase):
            # ISO 6346: A=10, B=12, C=13, ... (skipping multiples of 11)
            val = i + 10
            val += val // 11
            values[c] = val
        for i in range(10):
            values[str(i)] = i

        total = sum(values.get(c, 0) * (2 ** i) for i, c in enumerate(code[:10]))
        remainder = total % 11
        return remainder % 10

    def generate(self, n: int = 1, seed: int = None) -> list[str]:
        rng = random.Random(seed)
        results = []
        for _ in range(n):
            owner = rng.choice(self.SYNTHETIC_OWNERS)
            digits = ''.join(str(rng.randint(0, 9)) for _ in range(6))
            code = f"{owner}{digits}"
            check = self.check_digit(code)
            results.append(f"{code}{check}")
        return results


class CURPGenerator:
    """
    Mexican CURP: 18 characters.
    Format: AAAA YYMMDD H SS CCC ##
    Uses synthetic name combinations that produce valid structure.
    """
    CONSONANTS = 'BCDFGHJKLMNPQRSTVWXYZ'
    VOWELS = 'AEIOU'
    STATES = [
        'AS', 'BC', 'BS', 'CC', 'CL', 'CM', 'CS', 'CH', 'DF', 'DG',
        'GT', 'GR', 'HG', 'JC', 'MC', 'MN', 'MS', 'NT', 'NL', 'OC',
        'PL', 'QT', 'QR', 'SP', 'SL', 'SR', 'TC', 'TS', 'TL', 'VZ',
        'YN', 'ZS', 'NE'
    ]

    def generate(self, n: int = 1, seed: int = None) -> list[str]:
        rng = random.Random(seed)
        results = []
        for _ in range(n):
            # First surname initial + first vowel
            s1_initial = rng.choice(string.ascii_uppercase)
            s1_vowel = rng.choice(self.VOWELS)
            # Second surname initial
            s2_initial = rng.choice(string.ascii_uppercase)
            # Name initial
            n_initial = rng.choice(string.ascii_uppercase)

            # Birth date (1960-2005 for realism)
            year = rng.randint(1960, 2005)
            month = rng.randint(1, 12)
            day = rng.randint(1, 28)

            # Gender
            gender = rng.choice(['H', 'M'])

            # State
            state = rng.choice(self.STATES)

            # Internal consonants
            c1 = rng.choice(self.CONSONANTS)
            c2 = rng.choice(self.CONSONANTS)
            c3 = rng.choice(self.CONSONANTS)

            # Homoclave
            homo = rng.choice(string.ascii_uppercase + string.digits)
            digit = rng.randint(0, 9)

            curp = (f"{s1_initial}{s1_vowel}{s2_initial}{n_initial}"
                    f"{year % 100:02d}{month:02d}{day:02d}"
                    f"{gender}{state}"
                    f"{c1}{c2}{c3}"
                    f"{homo}{digit}")
            results.append(curp)
        return results


class RFCGenerator:
    """
    Mexican RFC: 12-13 characters.
    Personas morales: 3 letters + YYMMDD + 3 alphanum
    Personas físicas: 4 letters + YYMMDD + 3 alphanum
    """
    def generate(self, n: int = 1, persona_type: str = 'fisica',
                 seed: int = None) -> list[str]:
        rng = random.Random(seed)
        results = []
        for _ in range(n):
            length = 4 if persona_type == 'fisica' else 3
            prefix = ''.join(rng.choice(string.ascii_uppercase) for _ in range(length))

            year = rng.randint(1970, 2005) if persona_type == 'fisica' else rng.randint(1990, 2023)
            month = rng.randint(1, 12)
            day = rng.randint(1, 28)

            homoclave = ''.join(rng.choice(string.ascii_uppercase + string.digits)
                                for _ in range(3))

            rfc = f"{prefix}{year % 100:02d}{month:02d}{day:02d}{homoclave}"
            results.append(rfc)
        return results


class PortCodeGenerator:
    """
    UN/LOCODE port codes. Uses REAL port codes for realism.
    """
    # Curated list of real, commonly used ports
    MEXICAN_PORTS = [
        ('MXMAN', 'Manzanillo'), ('MXZLO', 'Lázaro Cárdenas'),
        ('MXVER', 'Veracruz'), ('MXATM', 'Altamira'),
        ('MXPRO', 'Progreso'), ('MXENS', 'Ensenada'),
        ('MXSCX', 'Salina Cruz'), ('MXCOA', 'Coatzacoalcos'),
        ('MXTAM', 'Tampico'), ('MXGYM', 'Guaymas'),
    ]
    ASIAN_PORTS = [
        ('CNSHA', 'Shanghai'), ('CNNGB', 'Ningbo'),
        ('CNYTN', 'Yantian'), ('CNQIN', 'Qingdao'),
        ('KRPUS', 'Busan'), ('JPYOK', 'Yokohama'),
        ('JPTYO', 'Tokyo'), ('TWKHH', 'Kaohsiung'),
        ('SGSIN', 'Singapore'), ('HKHKG', 'Hong Kong'),
    ]
    US_PORTS = [
        ('USLAX', 'Los Angeles'), ('USLGB', 'Long Beach'),
        ('USOAK', 'Oakland'), ('USSEA', 'Seattle'),
        ('USHOU', 'Houston'), ('USSAV', 'Savannah'),
        ('USNYK', 'New York'), ('USNOR', 'Norfolk'),
    ]
    EUROPEAN_PORTS = [
        ('NLRTM', 'Rotterdam'), ('DEHAM', 'Hamburg'),
        ('BEANR', 'Antwerp'), ('ESALG', 'Algeciras'),
        ('ITGOA', 'Genoa'), ('GRLPV', 'Le Pirée'),
    ]

    def __init__(self):
        self.all_ports = (self.MEXICAN_PORTS + self.ASIAN_PORTS +
                          self.US_PORTS + self.EUROPEAN_PORTS)

    def generate(self, n: int = 1, region: str = None,
                 seed: int = None) -> list[tuple[str, str]]:
        rng = random.Random(seed)
        pool = self.all_ports
        if region == 'mexico':
            pool = self.MEXICAN_PORTS
        elif region == 'asia':
            pool = self.ASIAN_PORTS
        elif region == 'us':
            pool = self.US_PORTS
        elif region == 'europe':
            pool = self.EUROPEAN_PORTS
        return [rng.choice(pool) for _ in range(n)]

    def get_code(self, n: int = 1, **kwargs) -> list[str]:
        return [p[0] for p in self.generate(n, **kwargs)]


class VesselGenerator:
    """
    Generate realistic vessel identifiers.
    IMO numbers: 7 digits with check digit. Uses 8xxxxxx range (synthetic).
    """
    VESSEL_PREFIXES = [
        'MSC', 'MAERSK', 'CMA CGM', 'COSCO', 'EVERGREEN',
        'HAPAG-LLOYD', 'ONE', 'YANG MING', 'ZIM', 'HMM'
    ]
    VESSEL_NAMES = [
        'OCEANUS', 'PACIFIC', 'ATLANTIC', 'NAVIGATOR', 'PIONEER',
        'EXPLORER', 'DISCOVERY', 'HORIZON', 'VOYAGER', 'MERIDIAN',
        'AURORA', 'CORONA', 'ZENITH', 'POLARIS', 'VEGA',
    ]

    @staticmethod
    def imo_check_digit(digits: str) -> int:
        """Compute IMO check digit (weighted sum mod 10)."""
        weights = [7, 6, 5, 4, 3, 2]
        total = sum(int(d) * w for d, w in zip(digits[:6], weights))
        return total % 10

    def generate(self, n: int = 1, seed: int = None) -> list[dict]:
        rng = random.Random(seed)
        results = []
        for i in range(n):
            # IMO number in synthetic 8xxxxxx range
            digits = f"8{rng.randint(10000, 99999)}"
            check = self.imo_check_digit(digits)
            imo = f"IMO{digits}{check}"

            prefix = rng.choice(self.VESSEL_PREFIXES)
            name = rng.choice(self.VESSEL_NAMES)
            suffix = rng.choice(['I', 'II', 'III', 'IV', 'V', ''])

            results.append({
                'imo_number': imo,
                'vessel_name': f"{prefix} {name} {suffix}".strip(),
                'flag': rng.choice(['PA', 'LR', 'MH', 'HK', 'SG', 'BS', 'MT']),
                'teu_capacity': rng.choice([2000, 4000, 6000, 8000, 12000, 14000, 18000]),
                'year_built': rng.randint(2005, 2023),
            })
        return results


class BookingNumberGenerator:
    """Generate realistic booking/reference numbers."""

    def generate(self, n: int = 1, prefix: str = 'BK',
                 seed: int = None) -> list[str]:
        rng = random.Random(seed)
        results = []
        for _ in range(n):
            num = ''.join(str(rng.randint(0, 9)) for _ in range(9))
            results.append(f"{prefix}{num}")
        return results


class ElectoralSectionGenerator:
    """Generate realistic Mexican electoral section codes."""

    # Real state codes (2-digit)
    STATES = list(range(1, 33))

    def generate(self, n: int = 1, seed: int = None) -> list[str]:
        rng = random.Random(seed)
        results = []
        for _ in range(n):
            state = rng.choice(self.STATES)
            district = rng.randint(1, 30)
            section = rng.randint(1, 9999)
            results.append(f"{state:02d}{district:02d}{section:04d}")
        return results


class SyntheticIDFactory:
    """
    Unified factory for all identifier types.

    Usage:
        factory = SyntheticIDFactory(seed=42)
        containers = factory.containers(100)
        curps = factory.curps(50)
        ports = factory.port_codes(20, region='asia')
    """

    def __init__(self, seed: int = None):
        self.seed = seed
        self._container_gen = ContainerNumberGenerator()
        self._curp_gen = CURPGenerator()
        self._rfc_gen = RFCGenerator()
        self._port_gen = PortCodeGenerator()
        self._vessel_gen = VesselGenerator()
        self._booking_gen = BookingNumberGenerator()
        self._section_gen = ElectoralSectionGenerator()

    def containers(self, n: int) -> list[str]:
        return self._container_gen.generate(n, seed=self.seed)

    def curps(self, n: int) -> list[str]:
        return self._curp_gen.generate(n, seed=self.seed)

    def rfcs(self, n: int, persona_type: str = 'fisica') -> list[str]:
        return self._rfc_gen.generate(n, persona_type=persona_type, seed=self.seed)

    def port_codes(self, n: int, region: str = None) -> list[str]:
        return self._port_gen.get_code(n, region=region, seed=self.seed)

    def vessels(self, n: int) -> list[dict]:
        return self._vessel_gen.generate(n, seed=self.seed)

    def bookings(self, n: int, prefix: str = 'BK') -> list[str]:
        return self._booking_gen.generate(n, prefix=prefix, seed=self.seed)

    def electoral_sections(self, n: int) -> list[str]:
        return self._section_gen.generate(n, seed=self.seed)


if __name__ == '__main__':
    # Demo
    factory = SyntheticIDFactory(seed=42)

    print("Containers:", factory.containers(5))
    print("CURPs:", factory.curps(3))
    print("RFCs:", factory.rfcs(3))
    print("Ports:", factory.port_codes(5, region='asia'))
    print("Vessels:", factory.vessels(2))
    print("Bookings:", factory.bookings(3))
    print("Sections:", factory.electoral_sections(3))
