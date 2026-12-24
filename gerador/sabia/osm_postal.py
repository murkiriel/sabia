"""Os CEPs do OpenStreetMap: `addr:postcode` (casas e lugares) e `postal_code` (ruas), a segunda fonte do CEP
(postal_codes.py), que acompanha o que os Correios mudaram desde o Censo.

Uma passada própria pelo extrato, antes da leitura principal: um filtro de chaves no C++ deixa chegar ao Python só o
objeto com CEP (cerca de 1 milhão no Brasil), e uma segunda busca só a posição dos nós que as vias usam. De uma rua
entram até WAY_NODES nós, para o raio ser o tamanho dela; de um prédio, um canto basta.
"""
from __future__ import annotations

from array import array
from pathlib import Path
from typing import Dict, List, Tuple, Union

import numpy as np
import osmium

from .municipalities import MunicipalityIndex
from .postal_codes import Pieces, Rows, empty, pieces_of

KEYS = ("addr:postcode", "postal_code")
WAY_NODES = 12


def digits(value: str) -> int:
    """'74115-030', '74.115-030' ou '74115030' -> 74115030; o que não é um CEP -> 0."""
    plain = value.replace("-", "").replace(".", "").replace(" ", "")
    return int(plain) if len(plain) == 8 and plain.isascii() and plain.isdecimal() else 0


class _Texts:
    """Os textos repetidos, um número para cada."""

    def __init__(self) -> None:
        self.index: Dict[str, int] = {}

    def __call__(self, text: str) -> int:
        return self.index.setdefault(" ".join(text.split()), len(self.index))


def read(path: Union[str, Path]) -> Rows:
    """Os endereços com CEP do extrato, um por casa ou lugar e até WAY_NODES por rua. O município fica por saber (0)."""
    ceps, streets, places = array("i"), array("i"), array("i")
    lats, lngs, nodes = array("d"), array("d"), array("q")   # `nodes`: o nó que dá a posição; 0, a posição já está lida
    street_of, place_of = _Texts(), _Texts()
    for obj in (osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY)
                .with_filter(osmium.filter.KeyFilter(*KEYS))):
        tags = obj.tags
        cep = digits(tags.get(KEYS[0]) or tags.get(KEYS[1]) or "")
        if not cep:
            continue
        highway = "highway" in tags
        street = street_of(tags.get("addr:street") or (tags.get("name") if highway else "") or "")
        place = place_of(tags.get("addr:suburb") or "")
        if isinstance(obj, osmium.osm.Node):
            found: List[Tuple[int, float, float]] = [(0, obj.location.lat, obj.location.lon)]
        else:
            refs = [n.ref for n in obj.nodes]   # type: ignore[union-attr]   # só nós e vias passam no filtro
            step = max(1, len(refs) // WAY_NODES) if highway else len(refs) or 1
            found = [(ref, 0.0, 0.0) for ref in refs[::step]]
        for ref, lat, lng in found:
            ceps.append(cep)
            streets.append(street)
            places.append(place)
            nodes.append(ref)
            lats.append(lat)
            lngs.append(lng)
    lat_of, lng_of, node = (np.frombuffer(a, dtype=t).copy() if a else np.zeros(0, t)
                            for a, t in ((lats, np.float64), (lngs, np.float64), (nodes, np.int64)))
    known = _positions(path, np.unique(node[node > 0]), node, lat_of, lng_of)
    columns = [np.frombuffer(a, dtype=np.int32)[known] if a else np.zeros(0, np.int32)
               for a in (ceps, streets, places)]
    n = len(columns[0])
    return Rows(columns[0], np.zeros(n, np.int32), lat_of[known], lng_of[known], np.ones(n, np.int8), columns[1],
                columns[2], list(street_of.index), list(place_of.index))


def _positions(path: Union[str, Path], wanted: np.ndarray, node: np.ndarray, lat: np.ndarray,
               lng: np.ndarray) -> np.ndarray:
    """Preenche `lat` e `lng` de quem aponta para um nó e devolve a máscara dos que têm posição."""
    if not len(wanted):
        return np.ones(len(node), bool)
    at_lat, at_lng = np.full(len(wanted), np.nan), np.full(len(wanted), np.nan)
    place = {ref: i for i, ref in enumerate(wanted.tolist())}
    for obj in (osmium.FileProcessor(str(path), osmium.osm.NODE)
                .with_filter(osmium.filter.IdFilter(wanted.tolist()))):
        i, point = place[obj.id], obj.location   # type: ignore[union-attr]   # só nós passam no filtro
        at_lat[i], at_lng[i] = point.lat, point.lon
    pointing = np.nonzero(node > 0)[0]
    at = np.searchsorted(wanted, node[pointing])
    lat[pointing], lng[pointing] = at_lat[at], at_lng[at]
    return ~np.isnan(lat)


def pieces(rows: Rows, index: MunicipalityIndex) -> Pieces:
    """Os pedaços de cada CEP do mapa dentro dos municípios de `index`, com o município de cada um pelo ponto dele."""
    if not len(rows.cep):
        return empty()
    found, _ = pieces_of(rows)
    codes = index.locate(found.lat.tolist(), found.lng.tolist())
    found.municipality = np.array([int(c) if c else 0 for c in codes], dtype=np.int32)
    return found.take(np.nonzero(found.municipality > 0)[0])
