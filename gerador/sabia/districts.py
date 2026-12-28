"""Bairros (G4): a lista de bairros de cada estado e o bairro de cada registro.

- **Lista.** As áreas de bairro do OpenStreetMap (relações e vias fechadas com `place` suburb, quarter ou
  neighbourhood, ou limite administrativo de nível 10 ou 9), cada uma no município do ponto central dela; os pontos de
  bairro (nós `place=`) que não têm área de mesmo nome no mesmo município; e os bairros do Censo que os registros usam
  e o mapa não tem. O distrito-sede fica de fora (`_is_seat`): ele tem o nome do município e cobre a cidade toda.
- **Bairro de um registro** (`locate`), do melhor para o pior (D21):
  1. o da área que contém o ponto dele: bairro antes de vizinhança (kinds.DISTRICT_RANK) e, no mesmo nível, o menor;
  2. o que os endereços do Censo em volta dizem (census_districts.py), nas ruas e nos pontos de interesse;
  3. o ponto de bairro mais perto, a até FALLBACK_MAX_M e no mesmo município;
  4. a área de distrito (nível 9) que o contém.
- **Os dois nomes.** Onde a área do mapa e o Censo discordam, o registro mostra o do mapa e se acha pelos dois: o do
  Censo é o que os Correios escrevem no endereço.

Os municípios e os próprios bairros (lugares suburb, quarter, neighbourhood) ficam sem bairro.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Protocol, Sequence, Tuple

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

from . import config, geo, kinds
from .census_districts import Votes
from .municipalities import MunicipalityIndex
from .osm_reader import OsmData
from .records import Item
from .sources import Municipality
from .text import Accents, fold

# A reserva: o ponto de bairro mais próximo, até esta distância. Contra a localidade do CNEFE (12.817 ruas de Goiás fora
# das áreas de bairro), ele é o certo em 63% até 250 m, 47% até 500, 24% até 1 km, 7% até 1,5 km e em nenhuma a 2 km. O
# nome escrito de outro jeito conta como erro: dentro da área do bairro, o mesmo teste dá 75%.
FALLBACK_MAX_M = 500.0
_GRID_DEG = 0.05  # grade dos pontos de bairro para a reserva (bem mais que FALLBACK_MAX_M)
# O distrito-sede, quando não é o próprio nome do município.
_SEAT_NAMES = {"sede", "distrito sede", "sede municipal"}
# As localidades do CNEFE que não dizem um bairro.
_NO_DISTRICT = _SEAT_NAMES | {"zona rural", "area rural", "rural", "zona urbana", "area urbana", "perimetro urbano"}
# O tipo que um nome de bairro traz e outro não: "SANTO ANDRE" no CNEFE, "Setor Santo André" no mapa.
DISTRICT_TYPES = {"bairro", "setor", "vila", "jardim", "parque", "residencial", "conjunto", "habitacional",
                  "loteamento", "condominio", "nucleo"}
# O bairro do mapa com o mesmo nome a menos do tipo é o do Censo se fica a até isto dele.
SAME_DISTRICT_M = 3000.0
_WIDE = "admin_level=9"     # o distrito: a área maior, que tem bairros dentro


class Located(Protocol):
    """O que tem ponto e município: um registro (records.Item) ou um CEP (postal_codes.PostalCode)."""
    lat: float
    lng: float
    municipality: str


@dataclass
class District:
    name: str
    municipality: str
    kind: str                          # kinds.district_kind
    lat: float
    lng: float
    polygon: Optional[BaseGeometry]    # None: bairro conhecido só pelo ponto
    id: int = 0                        # 1, 2, ... dentro do estado


def _is_seat(kind: str, name: str, municipality: str) -> bool:
    """O distrito-sede (nível 9 com o nome do município, ou "Sede"): não diz em que bairro a rua está, e por cobrir a
    cidade toda tomava o lugar do ponto de bairro ao lado dela ("Rua X, Campinas, Campinas")."""
    return (kind == _WIDE and name == municipality) or (kind.startswith("admin_level=") and name in _SEAT_NAMES)


def same_district(a: str, b: str) -> bool:
    """O mesmo nome (dobrado), com o tipo a mais em um dos dois."""
    one, other = set(a.split()), set(b.split())
    return (one <= other or other <= one) and one ^ other <= DISTRICT_TYPES


def _core(name: str) -> FrozenSet[str]:
    """As palavras do nome sem o tipo: dois nomes que `same_district` aceita têm as mesmas."""
    words = frozenset(name.split())
    return words - DISTRICT_TYPES or words


def _number(found: List[District]) -> None:
    """Põe os bairros de um estado em ordem fixa (município, nome, posição), com `id` a partir de 1."""
    found.sort(key=lambda d: (d.municipality, fold(d.name), d.name, d.lat, d.lng, d.kind))
    for i, d in enumerate(found, 1):
        d.id = i


def build(data: OsmData, municipalities: Sequence[Municipality], states: Sequence[str]) -> Dict[str, List[District]]:
    """{UF: bairros}, em ordem fixa (município, nome, posição), com `id` a partir de 1 em cada estado."""
    wanted = set(states)
    index = MunicipalityIndex([m for m in municipalities if m.uf in wanted])
    names = {m.code: fold(m.name) for m in municipalities if m.uf in wanted}
    found: List[District] = []
    centers = [a.geometry.representative_point() for a in data.district_areas]
    area_mun = index.locate([c.y for c in centers], [c.x for c in centers])
    with_polygon = set()
    for area, center, code in zip(data.district_areas, centers, area_mun):
        if code is None or _is_seat(area.kind, fold(area.name), names[code]):
            continue
        found.append(District(area.name, code, area.kind, center.y, center.x, area.geometry))
        with_polygon.add((code, fold(area.name)))
    points = [p for p in data.places if p.kind in kinds.DISTRICT_PLACES and not p.from_area]
    point_mun = index.locate([p.lat for p in points], [p.lng for p in points])
    for place, code in zip(points, point_mun):
        if code is None or (code, fold(place.name)) in with_polygon:
            continue
        found.append(District(place.name, code, place.kind, place.lat, place.lng, None))
    out: Dict[str, List[District]] = {uf: [] for uf in sorted(wanted)}
    for d in found:
        out[config.IBGE_STATE_CODES[d.municipality[:2]]].append(d)
    for ds in out.values():
        _number(ds)
    return out


def _needs_district(item: Item) -> bool:
    if item.kind == "municipality":
        return False
    return not (item.cls == "place" and item.kind.removeprefix("place=") in kinds.DISTRICT_PLACES)


def _by_polygon(items: Sequence[Located], districts: Sequence[District]) -> List[Optional[District]]:
    polys = [d for d in districts if d.polygon is not None]
    out: List[Optional[District]] = [None] * len(items)
    if not polys or not items:
        return out
    tree = STRtree([d.polygon for d in polys])
    points = shapely.points(np.array([i.lng for i in items]), np.array([i.lat for i in items]))
    item_idx, poly_idx = tree.query(points, predicate="within")
    best: Dict[int, Tuple[int, float, int]] = {}
    for it, pi in zip(item_idx.tolist(), poly_idx.tolist()):
        d = polys[pi]
        key = (kinds.DISTRICT_RANK.get(d.kind, 9), d.polygon.area, d.id)  # type: ignore[union-attr]
        if it not in best or key < best[it]:
            best[it] = key
    by_id = {d.id: d for d in polys}
    for it, key in best.items():
        out[it] = by_id[key[2]]
    return out


def _by_nearest_point(points: Sequence[Located], districts: Sequence[District]) -> List[Optional[District]]:
    grid: Dict[Tuple[int, int], List[District]] = defaultdict(list)
    for d in districts:
        if d.polygon is None:
            grid[(int(d.lng // _GRID_DEG), int(d.lat // _GRID_DEG))].append(d)
    out: List[Optional[District]] = []
    for point in points:
        gx, gy = int(point.lng // _GRID_DEG), int(point.lat // _GRID_DEG)
        best, best_d = None, FALLBACK_MAX_M
        for d in (d for dx in (-1, 0, 1) for dy in (-1, 0, 1) for d in grid.get((gx + dx, gy + dy), ())):
            if d.municipality == point.municipality:
                dist = geo.dist_m(point.lat, point.lng, d.lat, d.lng)
                if dist <= best_d:
                    best, best_d = d, dist
        out.append(best)
    return out


class _Census:
    """O bairro do Censo de cada rua e ponto de interesse de uma UF, com o nome que o mapa dá a ele; `new` são os que o
    mapa não tem."""

    def __init__(self, votes: Votes, items: Sequence[Item], found: Sequence[District]) -> None:
        towns = {i.municipality: fold(i.name) for i in items if i.kind == "municipality"}
        self._names = [fold(raw) for raw in votes.places]
        self._votes = votes.only(lambda town, place: self._names[place] not in _NO_DISTRICT | {towns.get(town, "")})
        self._accents = Accents([*(i.name for i in items), *(d.name for d in found)])
        self._alike: Dict[Tuple[str, FrozenSet[str]], List[District]] = defaultdict(list)
        for d in found:
            self._alike[(d.municipality, _core(fold(d.name)))].append(d)
        self.new: List[District] = []

    def _named(self, town: str, place: int, center: Tuple[float, float]) -> District:
        """O bairro do pacote com esse nome (o mais perto) ou, a até SAME_DISTRICT_M, com o nome a menos do tipo; sem
        nenhum, um novo, no lugar em que o Censo tem mais endereços dele."""
        name = self._names[place]
        alike = self._alike[(town, _core(name))]
        ranked = [(fold(d.name) != name, geo.dist_m(*center, d.lat, d.lng), k) for k, d in enumerate(alike)
                  if same_district(fold(d.name), name)]
        best = min((r for r in ranked if not r[0] or r[1] <= SAME_DISTRICT_M), default=None)
        if best is not None:
            return alike[best[2]]
        added = District(self._accents(self._votes.places[place]), town, "neighbourhood", *center, None)
        alike.append(added)
        self.new.append(added)
        return added

    def _places(self, items: Sequence[Item]) -> List[Tuple[int, int]]:
        """(posição, bairro) das ruas e dos pontos de interesse que têm um."""
        asked = [n for n, i in enumerate(items) if i.cls in ("street", "poi")]
        found = self._votes.at([items[n].municipality for n in asked], [items[n].lat for n in asked],
                               [items[n].lng for n in asked])
        return [(n, p) for n, p in zip(asked, found.tolist()) if p >= 0]

    def __call__(self, items: Sequence[Item]) -> List[Optional[District]]:
        out: List[Optional[District]] = [None] * len(items)
        places = self._places(items)
        used, centers = {(items[n].municipality, p) for n, p in places}, self._votes.centers()
        # dos mais votados para os menos: de duas grafias que o mapa não tem, vale a mais comum
        named = {(town, p): self._named(town, p, centers[(town, p)]) for town, p, _ in self._votes.ranked()
                 if (town, p) in used}
        for n, p in places:
            out[n] = named[(items[n].municipality, p)]
        return out

    def index(self, items: Sequence[Item]) -> int:
        """Põe no índice de busca de cada registro o bairro do Censo, se ele diz mais que o do registro: é o que os
        Correios escrevem no endereço. Devolve quantos."""
        words: Dict[Optional[str], FrozenSet[str]] = {None: frozenset()}
        changed = 0
        for n, p in self._places(items):
            shown = items[n].district
            if shown not in words:
                words[shown] = frozenset(fold(shown or "").split())
            if not words[shown].issuperset(self._names[p].split()):
                items[n].census_district = self._names[p]
                changed += 1
        return changed


def locate(points: Sequence[Located], districts: Sequence[District],
           census: Optional[Callable[[Sequence[Any]], List[Optional[District]]]] = None,
           taken: Optional[List[int]] = None) -> List[Optional[District]]:
    """O bairro de cada ponto, ou None: a primeira resposta das quatro do cabeçalho do módulo (a segunda, só com
    `census`). `taken` recebe quantos pontos cada uma respondeu."""
    out: List[Optional[District]] = [None] * len(points)
    for step in (lambda rest: _by_polygon(rest, [d for d in districts if d.kind != _WIDE]),
                 census or (lambda rest: [None] * len(rest)),
                 lambda rest: _by_nearest_point(rest, districts),
                 lambda rest: _by_polygon(rest, [d for d in districts if d.kind == _WIDE])):
        rest = [n for n, d in enumerate(out) if d is None]
        answers = step([points[n] for n in rest])
        for n, d in zip(rest, answers):
            out[n] = d
        if taken is not None:
            taken.append(sum(d is not None for d in answers))
    return out


@dataclass
class Count:
    """Quantos registros de uma UF cada resposta de `locate` atendeu, quantos ficaram sem bairro, quantos bairros só o
    Censo tem e quantos registros se acham também pelo bairro do Censo."""
    area: int
    census: int
    point: int
    wide: int
    without: int
    added: int = 0
    both: int = 0


def assign(items_by_state: Dict[str, List[Item]], districts_by_state: Dict[str, List[District]],
           votes: Callable[[str], Optional[Votes]] = lambda uf: None) -> Dict[str, Count]:
    """Preenche `district` e `district_id` dos registros, estado por estado; `votes` dá os votos do Censo de uma UF. Os
    bairros que só o Censo tem entram na lista do estado."""
    counts = {}
    for uf, items in items_by_state.items():
        found = districts_by_state.setdefault(uf, [])
        counted = votes(uf)
        census = _Census(counted, items, found) if counted is not None else None
        targets = [i for i in items if _needs_district(i)]
        taken: List[int] = []
        chosen = locate(targets, found, census, taken)
        if census is not None:
            found += census.new
            _number(found)
        for item, d in zip(targets, chosen):
            if d is not None:
                item.district, item.district_id = d.name, d.id
        area, said, point, wide = taken
        counts[uf] = Count(area, said, point, wide, len(targets) - sum(taken))
        if census is not None:
            counts[uf].added, counts[uf].both = len(census.new), census.index(targets)
    return counts
