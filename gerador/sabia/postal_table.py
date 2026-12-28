"""A tabela `postal_code` de cada estado e a `postal_area` da base (docs/CEP.md): cada CEP de postal_codes.resolve,
ligado à rua, ao bairro e ao município do pacote.

- **Rua.** A de mesmo nome no município mais perto do ponto do CEP, a até LINK_M dela: o CEP aponta para o registro, e
  o número da casa sai da escada dele. A do mesmo tipo vem antes, e uma travessa nunca é a rua de mesmo nome ao lado. A
  rua que o mapa não tem fica só com o nome.
- **Nomes.** O CNEFE escreve em caixa alta e sem acento; os acentos voltam pela grafia mais comum de cada palavra nos
  nomes do próprio pacote ("SAO JOSE" -> "São José").
- **Bairro.** O da fonte (a localidade do CNEFE), que é o bairro com que os Correios dão o CEP: `district`, se o pacote
  tem um de mesmo nome no município; senão o nome vai em `place`. O bairro que contém o ponto (districts.locate) é a
  reserva: onde os dois discordam, os Correios concordam quase sempre com a localidade (docs/CEP.md).
- **CEP da cidade.** O ponto é o do município, o mesmo que a busca pelo nome dele mostra.
"""
from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple

from . import cnefe, districts, geo
from .districts import District, same_district
from .postal_codes import CITY, STREET, PostalCode, street_key
from .records import Item
from .search_rules import ABBREVIATIONS
from .text import Accents, fold

LINK_M = 2_000.0
# A "Travessa Bom Sucesso" é outra via, ao lado da "Rua Bom Sucesso"; entre rua, avenida e estrada, o mapa e o CNEFE
# dão tipos diferentes à mesma.
_SMALL_WAYS = {"travessa", "beco", "viela"}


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


def way_type(name: str) -> str:
    """O tipo no começo do nome da via ("Av. Goiás" -> "avenida"), ou vazio."""
    first = fold(name).split()[:1]
    word = ABBREVIATIONS.get(first[0], first[0]) if first else ""
    return word if word in cnefe._TYPES else ""


def display_street(raw: str, accents: Accents) -> str:
    """O nome da rua para mostrar: sem o "EDF" com que o CNEFE começa os endereços do DF ("EDF SBN QUADRA 1")."""
    words = raw.split()
    if len(words) > 1 and words[0].upper() == "EDF":
        words = words[1:]
    return accents(" ".join(words))


def rows(codes: Sequence[PostalCode], items: Sequence[Item], found: Sequence[District]) -> Iterator[Row]:
    """As linhas de `postal_code` de um estado, em ordem de CEP, uma de cada vez (as de SP não ficam na memória)."""
    accents = Accents([*(i.name for i in items), *(d.name for d in found)])
    streets: Dict[Tuple[str, str], List[Tuple[int, str]]] = defaultdict(list)
    seats: Dict[str, Item] = {}
    for n, record in enumerate(items):
        if record.cls == "street":
            streets[(record.municipality, street_key(record.name))].append((n, way_type(record.name)))
        elif record.kind == "municipality":
            seats[record.municipality] = record
    named: Dict[Tuple[str, str], List[District]] = defaultdict(list)
    for d in found:
        named[(d.municipality, fold(d.name))].append(d)
    keys: Dict[str, str] = {}
    for code, inside in zip(codes, districts.locate(codes, found)):
        lat, lng, seat = code.lat, code.lng, seats.get(code.municipality)
        item: Optional[int] = None
        name: Optional[str] = None
        district: Optional[District] = None
        place: Optional[str] = None
        if code.kind == CITY:
            lat, lng = (seat.lat, seat.lng) if seat else (lat, lng)
        else:
            district, place = _neighborhood(code, inside, named, fold(seat.name) if seat else "")
        if code.kind == STREET and code.street:
            key = keys.setdefault(code.street, street_key(code.street))
            item = _nearest(code, way_type(code.street), streets.get((code.municipality, key), ()), items)
            name = display_street(code.street, accents) if item is None else None
        yield Row(code.cep, code.kind, int(code.municipality), district.id if district else None, item, name,
                  accents(place) if place else None, lat, lng, max(1, round(code.radius)))


def _neighborhood(code: PostalCode, inside: Optional[District], named: Mapping[Tuple[str, str], Sequence[District]],
                  municipality: str) -> Tuple[Optional[District], Optional[str]]:
    """(o bairro do pacote, ou o nome dele na fonte quando o pacote não o tem). Sem localidade na fonte, ou com o nome
    do próprio município no lugar dela, o bairro que contém o ponto."""
    source = fold(code.place or "")
    if source in ("", municipality) or (inside is not None and same_district(source, fold(inside.name))):
        return inside, None
    same = min(named.get((code.municipality, source), ()), default=None,
               key=lambda d: (geo.dist_m(d.lat, d.lng, code.lat, code.lng), d.id))
    return same, None if same else code.place


def _nearest(code: PostalCode, way: str, candidates: Sequence[Tuple[int, str]], items: Sequence[Item]) -> Optional[int]:
    """A rua do CEP entre as de mesmo nome (e o tipo de cada uma): antes a do mesmo tipo (`way`), depois a mais perto do
    ponto dele; o ponto de uma rua é o meio dela, então metade da extensão não conta."""
    best: Optional[Tuple[bool, float, float, int]] = None
    for n, other in candidates:
        differs = bool(way and other) and way != other
        if differs and not _SMALL_WAYS.isdisjoint((way, other)):
            continue
        distance = geo.dist_m(items[n].lat, items[n].lng, code.lat, code.lng)
        gap = max(0.0, distance - items[n].extent_m / 2)
        if gap <= LINK_M and (best is None or (differs, gap, distance, n) < best):
            best = (differs, gap, distance, n)
    return best[3] if best else None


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
