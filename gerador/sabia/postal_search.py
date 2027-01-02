"""O CEP na busca (docs/CEP.md): reconhecê-lo no que a pessoa digitou (`parse`) e achar o lugar dele no banco (`find`).
A busca que os junta com o resto do texto é a search.search.

O lugar de um CEP, do mais certo ao menos (`Place.kind`):

- `street`, `area` e `city`: o CEP está em `postal_code`. É de uma rua, de um bairro (sem rua que o domine) ou da
  cidade toda (o CEP geral de cidade pequena, que não é um ponto e não pode parecer um);
- `nearby`: não está, mas os vizinhos dele sim. CEPs seguidos ficam no mesmo bairro: vale o meio deles;
- `municipality`: a base nacional só sabe o município de cada começo de CEP (`postal_area`).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from statistics import median
from typing import List, Optional, Tuple

from . import database, geo
from .config import IBGE_STATE_CODES
from .text import fold

# Um CEP: 5 dígitos e 3, com hífen, com espaço ou juntos, ou "74.120-020". Não é CEP o pedaço de um número maior nem
# as casas de um número com vírgula ou ponto ("-16,68695049"). Só [0-9]: \d muda de uma linguagem para outra.
_CODE = re.compile(r"(?<![0-9])(?:([0-9]{5}) ?- ?([0-9]{3})(?![0-9])|([0-9]{2})\.([0-9]{3}) ?- ?([0-9]{3})(?![0-9])"
                   r"|(?<![0-9][.,])([0-9]{5}) ?([0-9]{3})(?![0-9]|[.,][0-9]))")
# O que se copia da web traz outros traços e o espaço sem quebra.
_PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"), "\u00a0": " "})
_BREAK = re.compile(r"[,;\n]| - ")                       # o que separa as partes de um endereço
MIN_CODE = 1_000_000                                    # 01000-000, o primeiro (São Paulo)
# O que acompanha um CEP sem dizer lugar; a UF, só no fim ("Goiânia - GO, 74120-020, Brasil").
_NOISE = {"cep", "brasil", "brazil"}
_STATES = {uf.lower() for uf in IBGE_STATE_CODES.values()}
_KINDS = ("street", "area", "city")                     # postal_code.kind
CITY = 2

# O CEP fora da lista: até NEIGHBORS vizinhos de cada lado no mesmo prefixo de 5 dígitos. O raio é a distância típica
# deles ao meio vezes NEARBY_SPREADS, ao menos NEARBY_MIN_M: cobre 94% dos casos medidos (docs/CEP.md). Um vizinho só
# não diz quanto os outros se espalham: 4 de cada 5 ficam a até NEARBY_ALONE_M dele.
NEIGHBORS = 5
NEARBY_MIN_M = 1_500
NEARBY_SPREADS = 3
NEARBY_ALONE_M = 15_000


@dataclass(frozen=True)
class Query:
    """Uma busca com CEP: `words` é o resto do texto, dobrado, sem o que não diz lugar; `head`, a primeira parte dele
    (num endereço, a rua)."""
    cep: int
    words: Tuple[str, ...]
    head: Tuple[str, ...]


@dataclass
class Place:
    """O lugar de um CEP: `street` é o item da rua, ou None (e então `name`, se a fonte diz um); `place`, o bairro ou a
    localidade da fonte quando `district` é None; `radius`, em metros, None quando `kind` é `municipality`."""
    cep: int
    kind: str
    municipality: int
    lat: float
    lng: float
    radius: Optional[int]
    district: Optional[int] = None
    street: Optional[int] = None
    name: Optional[str] = None
    place: Optional[str] = None


def parse(query: str) -> Optional[Query]:
    """O primeiro CEP do texto e o que sobra: 'Rua 10, 152 - Setor Oeste, Goiânia - GO, 74120-020' -> 74120020,
    'rua 10 152 setor oeste goiania' e 'rua 10'. None sem um CEP inteiro."""
    text = query.translate(_PLAIN)
    for found in _CODE.finditer(text):
        cep = int("".join(part for part in found.groups() if part))
        if cep >= MIN_CODE:
            rest = f"{text[:found.start()]},{text[found.end():]}"
            parts = [words for words in map(_place_words, _BREAK.split(rest)) if words]
            return Query(cep, _place_words(rest), parts[0] if parts else ())
    return None


def first_part(text: str) -> str:
    """O texto até a primeira vírgula ou travessão: num endereço, a rua."""
    return _BREAK.split(text.translate(_PLAIN))[0]


def _place_words(text: str) -> Tuple[str, ...]:
    words = [w for w in fold(text).split() if w not in _NOISE]
    return tuple(words[:-1] if words and words[-1] in _STATES else words)


def find(db, cep: int) -> Optional[Place]:
    """O lugar do CEP neste banco, ou None: outro estado, ou um começo de CEP que ninguém conhece."""
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE name IN "
                                           "('postal_code', 'postal_area')")}
    if "postal_code" in tables:
        return _exact(db, cep) or _nearby(db, cep)
    return _municipality(db, cep) if "postal_area" in tables else None


_COLUMNS = "cep, kind, municipality, district, street, name, place, lat, lng, radius"


def _exact(db, cep: int) -> Optional[Place]:
    row = next(iter(db.execute(f"SELECT {_COLUMNS} FROM postal_code WHERE cep = ?", (cep,))), None)
    if row is None:
        return None
    _, kind, municipality, district, street, name, place, lat, lng, radius = row
    return Place(cep, _KINDS[kind], municipality, lat / database.SCALE, lng / database.SCALE, radius, district, street,
                 name, place)


def _nearby(db, cep: int) -> Optional[Place]:
    """O meio dos CEPs vizinhos, com o município e o bairro da maioria; se o prefixo só tem o CEP geral de uma cidade,
    ela."""
    first = cep // 1000 * 1000
    side = f"SELECT {_COLUMNS} FROM postal_code WHERE cep BETWEEN ? AND ? AND kind <> {CITY} ORDER BY cep"
    rows = [*db.execute(f"{side} DESC LIMIT {NEIGHBORS}", (first, cep)),
            *db.execute(f"{side} LIMIT {NEIGHBORS}", (cep, first + 999))]
    if not rows:
        city = next(iter(db.execute(f"SELECT cep FROM postal_code WHERE cep BETWEEN ? AND ? AND kind = {CITY} "
                                    "ORDER BY cep LIMIT 1", (first, first + 999))), None)
        found = _exact(db, city[0]) if city else None
        return found and Place(cep, "nearby", found.municipality, found.lat, found.lng, found.radius)
    lat, lng = median(r[7] for r in rows) / database.SCALE, median(r[8] for r in rows) / database.SCALE
    spread = median(geo.dist_m(lat, lng, r[7] / database.SCALE, r[8] / database.SCALE) for r in rows)
    radius = max(NEARBY_MIN_M, round(NEARBY_SPREADS * spread)) if len(rows) > 1 else NEARBY_ALONE_M
    municipality = _most_common([r[2] for r in rows])
    district, place = _most_common([(r[3], r[6] or "") for r in rows])
    if 2 * sum((r[3], r[6] or "") == (district, place) for r in rows) < len(rows):
        district, place = None, ""
    return Place(cep, "nearby", municipality, lat, lng, radius, district, place=place or None)


def _most_common(values: List):
    """O valor mais comum; no empate, o que aparece primeiro."""
    return Counter(values).most_common(1)[0][0]


def _municipality(db, cep: int) -> Optional[Place]:
    row = next(iter(db.execute("SELECT i.municipality, i.lat, i.lng FROM postal_area a JOIN item i ON "
                               "i.municipality = a.municipality AND i.kind = 'municipality' WHERE a.prefix = ?",
                               (cep // 1000,))), None)
    return row and Place(cep, "municipality", row[0], row[1] / database.SCALE, row[2] / database.SCALE, None)
