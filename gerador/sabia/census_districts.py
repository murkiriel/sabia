"""O bairro do Censo: a localidade que o CNEFE escreve em cada endereço, contada em quadrados pequenos do mapa (D21).

- **Por quê.** O OpenStreetMap só tem a área de parte dos bairros; dos outros tem um ponto, e o ponto mais perto erra: a
  mais de 1 km, quase sempre. No CNEFE todo endereço diz o bairro, e onde ele e a área do mapa discordam os Correios
  concordam com ele (docs/CEP.md).
- **Os votos** (`Tally`). Cada endereço com a coordenada dele vota no quadrado de CELL grau (~110 m) em que está, com o
  nome do bairro. O voto é do município do endereço: na divisa, o bairro da cidade vizinha não vale.
- **O bairro de um ponto** (`Votes.at`): o mais votado nos quadrados em volta, primeiro nos 9 e, com menos de MIN_VOTES
  neles, nos 49 (até ~350 m). Sem votos, nenhum: aí não há casas.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np

from .postal_codes import Rows

CELL = 0.001
RINGS = (1, 3)      # quadrados para cada lado do que tem o ponto
MIN_VOTES = 3
# Quantos pontos se procuram de cada vez (memória).
CHUNK = 20_000

# O município, a linha e a coluna do quadrado num inteiro só.
_ROW, _TOWN = 1 << 19, 1 << 37


def _cells(municipality: np.ndarray, lat: np.ndarray, lng: np.ndarray) -> np.ndarray:
    row, col = np.floor((lat + 90) / CELL).astype(np.int64), np.floor((lng + 180) / CELL).astype(np.int64)
    return municipality.astype(np.int64) * _TOWN + row * _ROW + col


def _starts(*keys: np.ndarray) -> np.ndarray:
    """Onde começa cada grupo de vetores já ordenados por eles."""
    new = np.zeros(len(keys[0]), bool)
    new[:1] = True
    for key in keys:
        new[1:] |= key[1:] != key[:-1]
    return np.flatnonzero(new)


def _total(cell: np.ndarray, place: np.ndarray, count: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Os votos somados por quadrado e bairro, nessa ordem."""
    order = np.lexsort((place, cell))
    cell, place, count = cell[order], place[order], count[order]
    if not len(cell):
        return cell, place, count
    first = _starts(cell, place)
    return cell[first], place[first], np.add.reduceat(count, first)


@dataclass
class Votes:
    """Os votos de uma UF, uma linha por quadrado e bairro, em ordem; `place` é o índice em `places`, como o CNEFE
    escreve."""
    cell: np.ndarray
    place: np.ndarray
    count: np.ndarray
    places: List[str]

    def ranked(self) -> List[Tuple[str, int, int]]:
        """(município, bairro, votos) de cada bairro de cada município, do mais votado ao menos."""
        town, place, count = _total(self.cell // _TOWN, self.place, self.count)
        order = np.lexsort((place, town, -count))
        return [(str(t), p, n) for t, p, n in zip(town[order].tolist(), place[order].tolist(), count[order].tolist())]

    def only(self, wanted: Callable[[str, int], bool]) -> "Votes":
        """Os votos nos bairros que servem: `wanted(código do município, índice em places)`."""
        width = len(self.places)
        kept = np.array([int(t) * width + p for t, p, _ in self.ranked() if wanted(t, p)], np.int64)
        mask = np.isin(self.cell // _TOWN * width + self.place, kept)
        return Votes(self.cell[mask], self.place[mask], self.count[mask], self.places)

    def centers(self) -> Dict[Tuple[str, int], Tuple[float, float]]:
        """{(município, bairro): o meio do quadrado em que ele tem mais votos}."""
        town = self.cell // _TOWN
        order = np.lexsort((self.cell, -self.count, self.place, town))
        best = order[_starts(town[order], self.place[order])] if len(order) else order
        row, col = self.cell[best] % _TOWN // _ROW, self.cell[best] % _ROW
        lat, lng = (row + 0.5) * CELL - 90, (col + 0.5) * CELL - 180
        return {(str(t), p): (la, lo) for t, p, la, lo in zip(town[best].tolist(), self.place[best].tolist(),
                                                              lat.tolist(), lng.tolist())}

    def at(self, municipality: Sequence[str], lat: Sequence[float], lng: Sequence[float]) -> np.ndarray:
        """O bairro de cada ponto (índice em `places`), ou -1."""
        out = np.full(len(lat), -1, np.int64)
        if not len(self.cell) or not len(lat):
            return out
        cells = _cells(np.array(municipality, np.int64), np.asarray(lat, np.float64), np.asarray(lng, np.float64))
        for ring in RINGS:
            around = range(-ring, ring + 1)
            steps = np.array([r * _ROW + c for r in around for c in around], np.int64)
            missing = np.flatnonzero(out < 0)
            for start in range(0, len(missing), CHUNK):
                here = missing[start:start + CHUNK]
                out[here] = self._most_voted(cells[here], steps)
        return out

    def _most_voted(self, cells: np.ndarray, steps: np.ndarray) -> np.ndarray:
        wanted = (cells[:, None] + steps).ravel()
        low, high = np.searchsorted(self.cell, wanted, "left"), np.searchsorted(self.cell, wanted, "right")
        size = high - low
        point = np.repeat(np.repeat(np.arange(len(cells)), len(steps)), size)
        row = np.repeat(low - np.cumsum(size) + size, size) + np.arange(size.sum())
        point, place, count = _total(point, self.place[row], self.count[row])
        out = np.full(len(cells), -1, np.int64)
        if len(point):
            votes = np.bincount(point, weights=count, minlength=len(cells))
            order = np.lexsort((place, -count, point))   # no empate, o primeiro bairro do arquivo
            best = order[_starts(point[order])]
            best = best[votes[point[best]] >= MIN_VOTES]
            out[point[best]] = place[best]
        return out


class Tally:
    """Conta os votos das linhas do CNEFE (postal_codes.Rows), balde a balde."""

    def __init__(self) -> None:
        self._parts: List[Tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        self._places: Dict[str, int] = {}

    def add(self, rows: Rows) -> None:
        own = (rows.level <= 2) & np.array([bool(p) for p in rows.places] or [False])[rows.place]
        to = np.array([self._places.setdefault(p, len(self._places)) for p in rows.places] or [0], np.int64)
        cell = _cells(rows.municipality[own], rows.lat[own], rows.lng[own])
        self._parts.append(_total(cell, to[rows.place[own]].astype(np.int32), np.ones(len(cell), np.int32)))

    def votes(self) -> Votes:
        if not self._parts:
            return Votes(np.zeros(0, np.int64), np.zeros(0, np.int32), np.zeros(0, np.int32), [])
        cell, place, count = (np.concatenate(column) for column in zip(*self._parts))
        return Votes(*_total(cell, place, count), list(self._places))
