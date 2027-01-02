"""Onde fica cada quadra numa rua, pelo CNEFE do Censo 2022 (D26; medição em docs/ENDERECOS.md).

Em Goiás quase metade dos endereços é quadra e lote sem número: a busca achava a rua e mostrava o meio dela. O CNEFE diz
a quadra (`NOM_COMP_ELEMn` = "QUADRA") e a coordenada de cada endereço. Cada um vai para a rua do mapa pela mesma regra
do número (cnefe.place), e o ponto de (rua, quadra) é a mediana dos endereços dela. Fica de fora a quadra com menos de
MIN_ADDRESSES endereços e a espalhada demais (metade deles a mais de SPREAD_M do ponto): numa rua comprida, a "Quadra 1"
de dois bairros não é um lugar só, e ponto errado é pior que nenhum.

Só nos estados de STATES. O pacote ganha a tabela `street_block` (database.py), que um leitor antigo não lê.
"""
from __future__ import annotations

import statistics
from array import array
from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

from . import cnefe, geo, search
from .osm_reader import Way
from .records import Item

STATES = ("GO",)
MIN_ADDRESSES = 3
SPREAD_M = 150.0


class Collector:
    """Os endereços com quadra de uma UF, guardados enquanto o CNEFE é lido (`add` recebe toda linha, como o do CEP):
    por município, o logradouro e a quadra como posição em `streets` e `quadras`, e a coordenada."""

    def __init__(self) -> None:
        self.streets: Dict[str, int] = {}
        self.quadras: Dict[str, int] = {}
        self.towns: Dict[int, Tuple[array, array, array, array]] = {}

    def add(self, row: Mapping[str, str]) -> None:
        if row.get("NV_GEO_COORD") not in ("1", "2"):
            return
        for i in range(1, 6):
            if row.get(f"NOM_COMP_ELEM{i}") == "QUADRA":
                quadra = search.block_key(row.get(f"VAL_COMP_ELEM{i}") or "")
                break
        else:
            return
        try:
            town, lat, lng = int(row["COD_MUNICIPIO"]), float(row["LATITUDE"]), float(row["LONGITUDE"])
        except (KeyError, TypeError, ValueError):
            return
        name = cnefe.street_of(row)
        if not quadra or not name:
            return
        streets, quadras, lats, lngs = self.towns.setdefault(town, (array("i"), array("i"), array("d"), array("d")))
        streets.append(self.streets.setdefault(name, len(self.streets)))
        quadras.append(self.quadras.setdefault(quadra, len(self.quadras)))
        lats.append(lat)
        lngs.append(lng)


@dataclass
class Count:
    """O que `add` fez: as quadras postas, as de poucos endereços e as espalhadas, que ficam de fora."""
    blocks: int = 0
    streets: int = 0
    few: int = 0
    scattered: int = 0


def _point(lats: np.ndarray, lngs: np.ndarray) -> Tuple[float, float, float]:
    """(lat, lng, metade dos endereços está a até tantos metros)."""
    lat, lng = float(np.median(lats)), float(np.median(lngs))
    return lat, lng, statistics.median(geo.dist_m(la, lo, lat, lng) for la, lo in zip(lats.tolist(), lngs.tolist()))


def add(items: Sequence[Item], found: Collector, ways: Sequence[Way]) -> Count:
    """Põe em `blocks` das ruas de uma UF o ponto de cada quadra."""
    by_town: Dict[int, List[Item]] = {}
    for it in items:
        if it.cls == "street":
            by_town.setdefault(int(it.municipality), []).append(it)
    addresses, quadras = list(found.streets), list(found.quadras)
    count = Count()
    for code, (names, blocks, lats, lngs) in found.towns.items():
        streets = by_town.get(code)
        if not streets:
            continue
        used, street = np.unique(np.frombuffer(names, np.int32), return_inverse=True)
        lat, lng = np.frombuffer(lats, np.float64), np.frombuffer(lngs, np.float64)
        owner = cnefe.place(cnefe._Town(streets, ways), [addresses[n] for n in used.tolist()], street, lat, lng).owner
        here = np.nonzero(owner >= 0)[0]
        key = owner[here].astype(np.int64) * len(quadras) + np.frombuffer(blocks, np.int32)[here]
        for value, at in cnefe._groups(key):
            at = here[at]
            if len(at) < MIN_ADDRESSES:
                count.few += 1
                continue
            la, lo, spread = _point(lat[at], lng[at])
            if spread > SPREAD_M:
                count.scattered += 1
                continue
            item = streets[value // len(quadras)]
            if item.blocks is None:
                item.blocks = []
                count.streets += 1
            item.blocks.append((quadras[value % len(quadras)], la, lo))
            count.blocks += 1
    return count
