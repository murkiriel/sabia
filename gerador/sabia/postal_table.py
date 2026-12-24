"""A tabela `postal_code` de cada estado e a `postal_area` da base (docs/CEP.md): cada CEP de postal_codes.resolve,
ligado à rua, ao bairro e ao município do pacote.

- **Rua.** A de mesmo nome no município mais perto do ponto do CEP, a até LINK_M dela: o CEP aponta para o registro, e
  o número da casa sai da escada dele. A rua que o mapa não tem fica só com o nome.
- **Nomes.** O CNEFE escreve em caixa alta e sem acento; os acentos voltam pela grafia mais comum de cada palavra nos
  nomes do próprio pacote ("SAO JOSE" -> "São José").
- **Bairro.** O do pacote que contém o ponto (ou o mais perto, districts.locate); sem ele, a localidade da fonte.
- **CEP da cidade.** O ponto é o do município, o mesmo que a busca pelo nome dele mostra.
"""
from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from . import districts, geo
from .districts import District
from .postal_codes import AREA, CITY, STREET, PostalCode, street_key
from .records import Item
from .text import fold, title_pt

LINK_M = 2_000.0


@dataclass(slots=True)
class Row:
    """Uma linha de `postal_code`; `item` é o índice da rua na lista de registros do estado."""
    cep: int
    kind: int
    municipality: int
    district: Optional[int]
    item: Optional[int]
    name: Optional[str]
    place: Optional[str]
    lat: float
    lng: float
    radius: int


class Accents:
    """A grafia mais comum de cada palavra nos nomes do pacote, para devolver os acentos aos nomes do CNEFE."""

    def __init__(self, names: Iterable[str]) -> None:
        forms: Dict[str, Counter] = defaultdict(Counter)
        for name in names:
            for word in name.split():
                if word.isalpha():
                    forms[fold(word)][word.lower()] += 1
        # no empate, a ordem alfabética: a saída não depende da ordem dos nomes
        self._best = {plain: min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0] for plain, c in forms.items()}

    def __call__(self, text: str) -> str:
        """'RUA SAO JOSE' -> 'Rua São José'."""
        return title_pt(" ".join(self._best.get(w.lower(), w) if w.isascii() else w for w in text.split()))


def display_street(raw: str, accents: Accents) -> str:
    """O nome da rua para mostrar: sem o "EDF" com que o CNEFE começa os endereços do DF ("EDF SBN QUADRA 1")."""
    words = raw.split()
    if len(words) > 1 and words[0].upper() == "EDF":
        words = words[1:]
    return accents(" ".join(words))


def rows(codes: Sequence[PostalCode], items: Sequence[Item], found: Sequence[District]) -> Iterator[Row]:
    """As linhas de `postal_code` de um estado, em ordem de CEP, uma de cada vez (as de SP não ficam na memória)."""
    accents = Accents(i.name for i in items)
    streets: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    seats: Dict[str, Item] = {}
    for n, record in enumerate(items):
        if record.cls == "street":
            streets[(record.municipality, street_key(record.name))].append(n)
        elif record.kind == "municipality":
            seats[record.municipality] = record
    keys: Dict[str, str] = {}
    for code, district in zip(codes, districts.locate(codes, found)):
        lat, lng = code.lat, code.lng
        item: Optional[int] = None
        name: Optional[str] = None
        place = accents(code.place) if code.place else None
        if code.kind == CITY:
            seat = seats.get(code.municipality)
            lat, lng, district, place = (seat.lat, seat.lng, None, None) if seat else (lat, lng, None, None)
        elif code.kind == STREET and code.street:
            key = keys.setdefault(code.street, street_key(code.street))
            item = _nearest(code, streets.get((code.municipality, key), ()), items)
            name = display_street(code.street, accents) if item is None else None
        elif code.kind == AREA:
            name, place = place, None
        if district is not None and place is not None:
            place = None
        yield Row(code.cep, code.kind, int(code.municipality), district.id if district else None, item, name, place,
                  lat, lng, max(1, round(code.radius)))


def _nearest(code: PostalCode, candidates: Sequence[int], items: Sequence[Item]) -> Optional[int]:
    """A rua mais perto do ponto do CEP; o ponto de uma rua é o meio dela, então metade da extensão não conta."""
    best: Optional[Tuple[float, float, int]] = None
    for n in candidates:
        distance = geo.dist_m(items[n].lat, items[n].lng, code.lat, code.lng)
        gap = max(0.0, distance - items[n].extent_m / 2)
        if gap <= LINK_M and (best is None or (gap, distance, n) < best):
            best = (gap, distance, n)
    return best[2] if best else None


def areas(states: Iterable[Path]) -> List[Tuple[int, int]]:
    """`postal_area` da base, dos bancos dos estados: (os 5 primeiros dígitos do CEP, o município da maior parte dos
    CEPs que começam assim)."""
    counts: Dict[int, Counter] = defaultdict(Counter)
    for path in states:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            for prefix, municipality, n in db.execute("SELECT cep / 1000, municipality, count(*) FROM postal_code "
                                                      "GROUP BY 1, 2"):
                counts[prefix][municipality] += n
    return [(prefix, min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0]) for prefix, c in sorted(counts.items())]
