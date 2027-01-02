"""O número das casas pelo CNEFE do Censo 2022 do IBGE (SE1; medição e formato em docs/ENDERECOS.md).

- **Fonte.** O Cadastro Nacional de Endereços para Fins Estatísticos, um zip por UF no site do IBGE (GO 121 MB, SP
  1,08 GB), CSV com `;`: município, logradouro (tipo, título, nome), número e a coordenada com o nível
  (`NV_GEO_COORD` 1 e 2: a do próprio endereço; 3 a 6, estimada: não entra). Retrato do Censo: não muda.
- **A rua de cada endereço**, sempre no mesmo município e nesta ordem:
  1. a que passa a até NEAR_M dele com o mesmo nome e tipo (a mais perto);
  2. sem ela, a do mesmo nome e tipo mais perto, a até MATCH_M (GENERIC_M se o nome é só número ou letra);
  3. sem ela, a que passa a até NEAR_M com o mesmo nome e outro tipo e, sem essa, com nome parecido (street_names).
  O nome sozinho não basta (a mesma "Rua 1" existe em vários bairros) e a rua ao lado sozinha também não (na esquina
  passam duas). Sem rua, o endereço fica de fora (como registro novo, sem traçado, dobrava o pacote de GO e passava na
  frente da rodovia na busca "br-153 anapolis").
- **A escada.** Uma por rua, seja qual for a grafia, por lado (par, ímpar): um degrau a cada STEP números e o último;
  entre dois degraus quem consome interpola. Ela se quebra em pedaços onde não se pode interpolar: onde dois números
  seguidos ficam a mais de GAP_M, e onde outro endereço da cidade com o mesmo nome e tipo, de outra rua ou de nenhuma,
  tem um número entre os dois (a numeração é de outra "Rua 1", e entre os dois o número está lá, não aqui). O nome
  alternativo da rua vale como o dela, salvo se é o nome de outra rua da cidade.
- **Leitura em baldes.** O arquivo não vem agrupado por município: uma passada separa os endereços em baldes no disco
  pelo código do município, e cada balde entra na memória sozinho (o de SP tem 3,7 GB descompactado).
"""
from __future__ import annotations

import bisect
import csv
import io
import math
import struct
import tempfile
import zipfile
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import shapely

from . import geo, street_names
from .osm_reader import Way
from .records import Item, Rung
from .search_rules import ABBREVIATIONS
from .text import fold

STEP = 20
GAP_M = 300.0
NEAR_M = 60.0
# Mais longe que isso, o CEP do endereço já é o de outra rua em boa parte dos casos (docs/ENDERECOS.md).
GENERIC_M = 150.0
MATCH_M = 300.0
# O maior número que a busca aceita (search.MAX_HOUSE_NUMBER). O CNEFE tem números de até 10 dígitos, que não são de
# casa (no Tocantins, um degrau em cada seis); os maiores mal cabem no inteiro de 32 bits do pacote.
MAX_NUMBER = 99_999
BUCKETS = 64
# Quantos endereços se comparam de cada vez com as ruas (memória).
CHUNK = 100_000

_TYPES = street_names.TYPES

# Os números de um nome na cidade, em ordem e sem repetir: os pares e os ímpares.
Sides = Tuple[Sequence[int], Sequence[int]]


def core(name: str) -> str:
    """O nome para casar: dobrado, abreviações expandidas, sem o tipo do logradouro no começo (o CEP agrupa por ele)."""
    words = [ABBREVIATIONS.get(w, w) for w in fold(name).split()]
    while words and words[0] in _TYPES:
        words = words[1:]
    return " ".join(words)


def _usual(points: Sequence[Tuple[float, float]]) -> Tuple[float, float]:
    """Onde fica o número que a rua tem em mais de um endereço: no quadrado de 0,001 grau (110 m) com mais deles; no
    empate, no primeiro do arquivo. Costuma ser um prédio, mas em Goiás o mesmo número volta de quadra em quadra."""
    if len(points) == 1:
        return points[0]
    squares: Dict[Tuple[float, float], List[Tuple[float, float]]] = {}
    for la, lo in points:
        squares.setdefault((round(la, 3), round(lo, 3)), []).append((la, lo))
    return max(squares.values(), key=len)[0]


def ladder(addrs: Sequence[Tuple[int, float, float]], elsewhere: Sides = ((), ())) -> List[Rung]:
    """Os degraus de uma rua: por lado, os números em ordem, quebrados em pedaços; em cada pedaço o primeiro, um a cada
    STEP números e o último. Os pedaços são numerados em cada lado. Entre dois números seguidos a escada se quebra se
    eles ficam a mais de GAP_M ou se `elsewhere` (os números do mesmo nome na cidade, de cada lado) tem um entre os
    dois: esse endereço não é desta rua, e interpolar o poria aqui."""
    out: List[Rung] = []
    for side in (0, 1):
        points: Dict[int, List[Tuple[float, float]]] = {}
        for n, la, lo in addrs:
            if n % 2 == side:
                points.setdefault(n, []).append((la, lo))
        pts = [(n, *_usual(points[n])) for n in sorted(points)]
        if not pts:
            continue
        others = elsewhere[side]
        pieces: List[List[Tuple[int, float, float]]] = [[pts[0]]]
        for p in pts[1:]:
            last = pieces[-1][-1]
            if (geo.dist_m(last[1], last[2], p[1], p[2]) > GAP_M
                    or bisect.bisect_right(others, last[0]) < bisect.bisect_left(others, p[0])):
                pieces.append([p])
            else:
                pieces[-1].append(p)
        for seg, piece in enumerate(pieces):
            kept = [piece[0]]
            for p in piece[1:]:
                if p[0] - kept[-1][0] >= STEP:
                    kept.append(p)
            if kept[-1] is not piece[-1]:
                kept.append(piece[-1])
            out += [(side, seg, n, la, lo) for n, la, lo in kept]
    return out


def street_of(row: Mapping[str, str]) -> str:
    """O logradouro de uma linha do CNEFE: tipo, título e nome."""
    parts = (row.get("NOM_TIPO_SEGLOGR"), row.get("NOM_TITULO_SEGLOGR"), row.get("NOM_SEGLOGR"))
    return " ".join(x.strip() for x in parts if x and x.strip())


def _rows(path: Path, each: Optional[Callable[[Mapping[str, str]], None]] = None
          ) -> Iterator[Tuple[str, str, int, float, float]]:
    """(município, logradouro, número, lat, lng) dos endereços numerados com a coordenada do próprio endereço. `each`
    recebe toda linha do arquivo, com número ou não (o CEP, postal_codes.py, sem ler o arquivo de novo)."""
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if not info.filename.lower().endswith(".csv"):
                continue
            with z.open(info) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                for r in csv.DictReader(text, delimiter=";"):
                    if each is not None:
                        each(r)
                    if r.get("NV_GEO_COORD") not in ("1", "2"):
                        continue
                    try:
                        number = int(r["NUM_ENDERECO"])
                        lat, lng = float(r["LATITUDE"]), float(r["LONGITUDE"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not 0 < number <= MAX_NUMBER:
                        continue
                    yield r["COD_MUNICIPIO"], street_of(r), number, lat, lng


@dataclass
class Addresses:
    """Os endereços numerados de um balde, uma posição por endereço em cada coluna, na ordem do arquivo; `street` é o
    índice do logradouro em `names` (como o CNEFE escreve)."""
    municipality: np.ndarray
    street: np.ndarray
    number: np.ndarray
    lat: np.ndarray
    lng: np.ndarray
    names: List[str]


_ROW = struct.Struct("<iiidd")
_ROW_TYPE = np.dtype([("municipality", "<i4"), ("street", "<i4"), ("number", "<i4"), ("lat", "<f8"), ("lng", "<f8")])


def read(path: Path, each: Optional[Callable[[Mapping[str, str]], None]] = None,
         workdir: Optional[Path] = None) -> Iterator[Addresses]:
    """Os endereços numerados do arquivo de uma UF, balde por balde. O arquivo não vem agrupado por município (as linhas
    se intercalam): uma passada as separa em BUCKETS arquivos temporários (em `workdir`; ~600 MB em São Paulo) pelo
    código do município, e cada um é lido sozinho. A passada acontece quando se pede o primeiro balde: só então `each`
    recebe as linhas, todas."""
    names: Dict[str, int] = {}
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        files = [open(Path(tmp) / f"{n}.bin", "wb") for n in range(BUCKETS)]
        try:
            for mun, name, number, lat, lng in _rows(path, each):
                code = int(mun)
                files[code % BUCKETS].write(_ROW.pack(code, names.setdefault(name, len(names)), number, lat, lng))
        finally:
            for f in files:
                f.close()
        listed = list(names)
        for n in range(BUCKETS):
            rows = np.fromfile(Path(tmp) / f"{n}.bin", _ROW_TYPE)
            if len(rows):
                yield Addresses(rows["municipality"], rows["street"], rows["number"], rows["lat"], rows["lng"], listed)


@dataclass
class Count:
    """O que `add` fez com os endereços numerados de uma UF."""
    addresses: int = 0      # no arquivo, com a coordenada do próprio endereço
    beside: int = 0         # na rua que passa ao lado
    beyond: int = 0         # na do mesmo nome e tipo mais perto, que passa mais longe
    streets: int = 0        # ruas que ficaram com número

    @property
    def left_out(self) -> int:
        return self.addresses - self.beside - self.beyond


def _groups(keys: np.ndarray) -> Iterator[Tuple[int, np.ndarray]]:
    """(chave, posições dela, em ordem) de cada valor de `keys`, em ordem de chave."""
    order = np.argsort(keys, kind="stable")
    values, starts = np.unique(keys[order], return_index=True)
    return zip(values.tolist(), np.split(order, starts[1:]))


def _first_of_each(keys: np.ndarray) -> np.ndarray:
    """Onde começa cada valor de `keys`, que vem em ordem e sem negativos."""
    return np.flatnonzero(np.diff(keys, prepend=-1))


def _by_side(numbers: np.ndarray) -> Sides:
    values = np.unique(numbers)
    return array("i", values[values % 2 == 0].tolist()), array("i", values[values % 2 == 1].tolist())


class _Town:
    """As ruas de um município, com os nomes e os traçados num plano em metros (na latitude média delas)."""

    def __init__(self, streets: Sequence[Item], ways: Sequence[Way]) -> None:
        self.names = [[street_names.parse(name) for name in (it.name, *it.aliases)] for it in streets]
        self.main = {names[0] for names in self.names}      # o nome de cada uma no mapa, sem os alternativos
        self.k = geo.M_PER_DEG * math.cos(math.radians(sum(it.lat for it in streets) / len(streets)))
        lines = [ways[w] for it in streets for w in it.ways]
        counts = [len(it.ways) for it in streets]
        self.owner = np.repeat(np.arange(len(streets)), counts)     # a rua de cada traçado
        self.first = np.cumsum([0, *counts])                        # o primeiro traçado de cada rua
        self.lines = np.array([], dtype=object)
        if lines:
            points = self._plane(np.concatenate([np.asarray(w.lats) for w in lines]),
                                 np.concatenate([np.asarray(w.lngs) for w in lines]))
            sizes = [len(w.lats) for w in lines]
            self.lines = shapely.linestrings(points, indices=np.repeat(np.arange(len(lines)), sizes))
        self.tree = shapely.STRtree(self.lines)
        self.same: Dict[street_names.Name, List[int]] = {}
        for n, names in enumerate(self.names):
            for name in dict.fromkeys(names):
                self.same.setdefault(name, []).append(n)
        self.lanes: Dict[int, int] = {}     # a pista de uma via ("... (Marginal)") -> a via, a mais perto com o nome
        for n, it in enumerate(streets):
            road = street_names.road_of_lane(it.name)
            if not road:
                continue
            found = [m for m in self.same.get(street_names.parse(road), [])
                     if not street_names.road_of_lane(streets[m].name)]
            if found:
                self.lanes[n] = min(found, key=lambda m: geo.dist_m(it.lat, it.lng, streets[m].lat, streets[m].lng))

    def _plane(self, lat: np.ndarray, lng: np.ndarray) -> np.ndarray:
        return np.column_stack([lng * self.k, lat * geo.M_PER_DEG])

    def beside(self, readings: Sequence[Sequence[street_names.Name]], street: np.ndarray, lat: np.ndarray,
               lng: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """A rua ao lado de cada endereço (-1 sem nenhuma) e se ela tem o mesmo nome e tipo: entre as que passam a até
        NEAR_M dele, a de melhor nome e, entre iguais, a mais perto. `street` é o logradouro do endereço em
        `readings`."""
        out = np.full(len(street), -1, np.int64)
        exact = np.zeros(len(street), bool)
        known: Dict[int, int] = {}
        for start in range(0, len(street), CHUNK):
            here = slice(start, start + CHUNK)
            points = shapely.points(self._plane(lat[here], lng[here]))
            who, line = self.tree.query(points, predicate="dwithin", distance=NEAR_M)
            found = self.owner[line]
            pairs, back = np.unique(street[here][who].astype(np.int64) * len(self.names) + found, return_inverse=True)
            for pair in pairs.tolist():
                if pair not in known:
                    a, b = divmod(pair, len(self.names))
                    known[pair] = street_names.rank(readings[a], self.names[b])
            rank = np.array([known[pair] for pair in pairs.tolist()], np.int8)[back]
            fits = np.nonzero(rank < street_names.OTHER)[0]
            who, line, found, rank = who[fits], line[fits], found[fits], rank[fits]
            far = shapely.distance(points[who], self.lines[line])
            best = np.lexsort((found, far, rank, who))
            best = best[_first_of_each(who[best])]
            out[start + who[best]] = found[best]
            exact[start + who[best]] = rank[best] == street_names.SAME
        return out, exact

    def nearest(self, name: street_names.Name, lat: np.ndarray, lng: np.ndarray) -> np.ndarray:
        """A rua com esse nome e esse tipo que passa mais perto de cada ponto, a até MATCH_M (GENERIC_M se o nome é só
        número ou letra); -1 sem nenhuma."""
        out = np.full(len(lat), -1, np.int64)
        if name not in self.same:
            return out
        line = np.concatenate([np.arange(self.first[n], self.first[n + 1]) for n in self.same[name]])
        tree = shapely.STRtree(self.lines[line])
        limit = GENERIC_M if street_names.is_generic(name.words) else MATCH_M
        for start in range(0, len(lat), CHUNK):
            here = slice(start, start + CHUNK)
            who, hit = tree.query_nearest(shapely.points(self._plane(lat[here], lng[here])), max_distance=limit)
            order = np.lexsort((hit, who))      # no empate (onde duas se encontram), o primeiro traçado
            first = order[_first_of_each(who[order])]
            out[start + who[first]] = self.owner[line[hit[first]]]
        return out

    def elsewhere(self, n: int, numbers: Mapping[street_names.Name, Sides]) -> Sides:
        """Os números que a cidade tem em endereços com algum dos nomes da rua `n`, de cada lado. O alternativo que é o
        nome de outra rua não conta: por ele se acha a outra primeiro, com o número dela, e quebrar a escada desta só
        tiraria o número de quem a procura pelo nome."""
        own, *others = dict.fromkeys(self.names[n])
        found = [numbers[name] for name in (own, *(o for o in others if o not in self.main)) if name in numbers]
        if len(found) == 1:
            return found[0]
        even, odd = (sorted(set().union(*(sides[side] for sides in found))) for side in (0, 1))
        return even, odd


class Placed(NamedTuple):
    """A rua de cada endereço de um município (`place`)."""
    owner: np.ndarray                           # a posição em `streets`; -1 sem rua
    key: np.ndarray                             # o nome e tipo de cada endereço, como posição em `names`
    names: Dict[street_names.Name, int]
    beyond: int                                 # quantos ficaram na de mesmo nome mais perto, e não na do lado


def place(town: "_Town", addresses: Sequence[str], street: np.ndarray, lat: np.ndarray, lng: np.ndarray) -> Placed:
    """A rua de cada endereço (a ordem do cabeçalho do módulo): `street` é o logradouro dele em `addresses`."""
    readings = [street_names.readings(name) for name in addresses]
    names: Dict[street_names.Name, int] = {}
    # o nome e o tipo de cada endereço (a primeira leitura), como número
    key = np.array([names.setdefault(r[0], len(names)) for r in readings], np.int64)[street]
    listed = list(names)

    owner, exact = town.beside(readings, street, lat, lng)
    rest = np.nonzero(~exact)[0]
    beyond = 0
    for k, at in _groups(key[rest]):
        at = rest[at]
        far = town.nearest(listed[k], lat[at], lng[at])
        owner[at[far >= 0]] = far[far >= 0]
        beyond += int((far >= 0).sum())
    # o endereço com o nome da via que caiu numa pista dela é da via: é o nome que se procura
    for lane, road in town.lanes.items():
        at = np.nonzero(owner == lane)[0]
        owner[at[np.isin(key[at], [names[name] for name in town.names[road] if name in names])]] = road
    return Placed(owner, key, names, beyond)


def _number(streets: Sequence[Item], ways: Sequence[Way], a: Addresses, rows: np.ndarray, count: Count) -> None:
    """Põe os endereços de um município (as posições `rows` do balde) nas ruas dele."""
    town = _Town(streets, ways)
    used, street = np.unique(a.street[rows], return_inverse=True)
    number, lat, lng = a.number[rows], a.lat[rows], a.lng[rows]
    owner, key, names, beyond = place(town, [a.names[n] for n in used.tolist()], street, lat, lng)
    listed = list(names)
    count.beyond += beyond
    count.beside += int((owner >= 0).sum()) - beyond

    numbers = {listed[k]: _by_side(number[at]) for k, at in _groups(key) if listed[k] in town.same}
    for n, at in _groups(owner):
        if n >= 0:
            streets[n].numbers.extend(ladder(list(zip(number[at].tolist(), lat[at].tolist(), lng[at].tolist())),
                                             town.elsewhere(n, numbers)))


def add(items: Dict[str, List[Item]], buckets: Iterable[Addresses], ways: Sequence[Way], uf: str) -> Count:
    """Põe nas ruas de uma UF a escada de números dos endereços de `buckets` (`read`). `ways` são as vias do extrato, em
    que `Item.ways` aponta o traçado de cada rua."""
    by_town: Dict[int, List[Item]] = {}
    for it in items.get(uf, []):
        if it.cls == "street":
            by_town.setdefault(int(it.municipality), []).append(it)
    count = Count()
    for a in buckets:
        count.addresses += len(a.number)
        for code, rows in _groups(a.municipality):
            if code in by_town:
                _number(by_town[code], ways, a, rows, count)
    count.streets = sum(1 for streets in by_town.values() for it in streets if len(it.numbers))
    return count
