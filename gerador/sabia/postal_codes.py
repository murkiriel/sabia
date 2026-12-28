"""O CEP: em que rua, bairro e ponto fica cada CEP (a medição, o formato e a consulta em docs/CEP.md).

- **Duas fontes.** O CNEFE do Censo 2022, o mesmo dos números das casas (todo endereço traz o CEP), e o CEP dos objetos
  do OpenStreetMap (osm_postal.py), que acompanha o que mudou desde o Censo.
- **Uma leitura só.** `cnefe.read` entrega cada linha ao `Collector`, que as separa em BUCKETS arquivos temporários pelo
  começo do CEP; cada um vira tabela sozinho, depois que os números das casas saem da memória.
- **Os pedaços** (`pieces_of`). Os endereços de um CEP em quadrados vizinhos de CELL_M são um pedaço. O Censo deu o CEP
  pelo nome da rua, e a "Rua 14" que existe em dois bairros levou o mesmo CEP nos dois: ficam os CANDIDATES maiores.
- **Um CEP é de um estado só** (`owned`): o da faixa dos Correios. O CEP da faixa de outro estado é erro de digitação
  ("98940-000", do RS, por 68940-000, do AP) ou a casa de um lado da divisa com o CEP da cidade do outro.
- **Os vizinhos decidem** (`resolve`). CEPs seguidos ficam no mesmo bairro: o pedaço longe dos CEPs vizinhos perde para
  outro que fica perto deles, ou para o OpenStreetMap. Num município que os Correios recodificaram depois do Censo
  (Contagem, MG) vale o OpenStreetMap.
- **O ponto** é um endereço de verdade: o mais perto do meio do pedaço, na rua dominante. `radius` é a distância dele
  que cobre 90% dos endereços do pedaço; na dúvida entre dois lugares, cobre os dois.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pyarrow as pa
import pyarrow.csv
import zstandard

from . import cnefe, geo
from .search_rules import NUMBERS
from .text import fold

BUCKETS = 64
# Quadrado dos pedaços: endereços em quadrados vizinhos (até ~1 km) são o mesmo pedaço.
CELL_M = 500.0
CANDIDATES = 3
# A rua é a do CEP se tem esta parcela dos endereços do pedaço; o CEP é o da cidade se tem esta parcela dos dela.
STREET_SHARE = 0.5
CITY_SHARE = 0.5
# Os vizinhos de um CEP: até NEIGHBORS de cada lado no mesmo prefixo de 5 dígitos; com menos de MIN_NEIGHBORS não
# dizem nada. Perto deles é a até FAR_M do centro, ou FAR_SPREADS vezes a dispersão deles.
NEIGHBORS = 5
MIN_NEIGHBORS = 4
FAR_M = 2_000.0
FAR_SPREADS = 3.0
# O CNEFE e o OpenStreetMap discordam do ponto a mais que isto. O município em que RECODED_SHARE dos CEPs comparados
# (ao menos RECODED_MIN) discordam mudou de CEP depois do Censo.
CONFLICT_M = 1_500.0
RECODED_MIN = 50
RECODED_SHARE = 0.4
# O CEP do OpenStreetMap em ao menos MAPPED_MIN objetos juntos, no município dos outros CEPs do prefixo, vale mesmo
# longe dos vizinhos (com 3 ou mais, os Correios confirmaram a rua em 16 de 22; com 1 ou 2, em 6 de 22).
MAPPED_MIN = 3
# O raio de um CEP de que se conhecem menos de FEW endereços: um ou dois pontos não dizem o tamanho dele.
FEW = 4
FEW_RADIUS_M = 300.0

# As faixas de CEP dos Correios: os 3 primeiros dígitos dos CEPs de cada estado, de um até o outro. De 789, sem dono, os
# CEPs de Rondônia passaram para 768 e 769.
RANGES: Dict[str, Tuple[Tuple[int, int], ...]] = {
    "SP": ((10, 199),), "RJ": ((200, 289),), "ES": ((290, 299),), "MG": ((300, 399),), "BA": ((400, 489),),
    "SE": ((490, 499),), "PE": ((500, 569),), "AL": ((570, 579),), "PB": ((580, 589),), "RN": ((590, 599),),
    "CE": ((600, 639),), "PI": ((640, 649),), "MA": ((650, 659),), "PA": ((660, 688),), "AP": ((689, 689),),
    "AM": ((690, 692), (694, 698)), "RR": ((693, 693),), "AC": ((699, 699),), "DF": ((700, 727), (730, 736)),
    "GO": ((728, 729), (737, 767)), "RO": ((768, 769),), "TO": ((770, 779),), "MT": ((780, 788),),
    "MS": ((790, 799),), "PR": ((800, 879),), "SC": ((880, 899),), "RS": ((900, 999),)}

# Os tipos de CEP (a coluna `kind`).
STREET, AREA, CITY = 0, 1, 2

_NUMBER_WORDS = {word: str(n) for n, words in NUMBERS.items() for word in words}
# O que divide uma quadra ou um condomínio: sem rua que domine, vale o que vem antes ("QUADRA 318 CONJUNTO M").
_DIVISIONS = {"conjunto", "bloco", "lote", "chacara", "casa", "modulo"}
_LINKS = {"de", "da", "do", "das", "dos"}
_NAMELESS = ("sem denominacao", "sem nome", "nao identificad")


def street_key(name: str) -> str:
    """A rua para agrupar os endereços: `cnefe.core`, com o número por extenso em algarismo ("RUA DEZ" e "RUA 10" são
    a mesma)."""
    words = [_NUMBER_WORDS.get(w, w) for w in cnefe.core(name).split()]
    return " ".join(str(int(w)) if w.isdecimal() else w for w in words) or fold(name)


def undivided(name: str) -> str:
    """O nome sem a divisão do fim: 'EDF QUADRA 318 CONJUNTO M' -> 'EDF QUADRA 318'; sem divisão ('RUA DA CHACARA'), o
    próprio nome."""
    words = name.split()
    for i in range(2, len(words) - 1):
        if fold(words[i]) in _DIVISIONS and fold(words[i - 1]) not in _LINKS:
            return " ".join(words[:i])
    return name


def has_name(street: str) -> bool:
    """'RUA SEM DENOMINACAO 12' não é nome de rua."""
    folded = fold(street)
    return bool(folded) and not any(word in folded for word in _NAMELESS)


# --- A leitura ------------------------------------------------------------------------------------------------------

@dataclass
class Rows:
    """Endereços em colunas, uma posição por endereço; `street` e `place` são índices nas listas."""
    cep: np.ndarray
    municipality: np.ndarray
    lat: np.ndarray
    lng: np.ndarray
    level: np.ndarray       # NV_GEO_COORD: 1 e 2, a coordenada do próprio endereço; 3 a 6, estimada
    street: np.ndarray
    place: np.ndarray
    streets: List[str]
    places: List[str]


_COLUMNS = {"cep": pa.int32(), "municipality": pa.int32(), "lat": pa.float64(), "lng": pa.float64(),
            "level": pa.int8(), "street": pa.dictionary(pa.int32(), pa.string()),
            "place": pa.dictionary(pa.int32(), pa.string())}


class Collector:
    """Recebe cada linha do CNEFE de uma UF durante a leitura (`add`) e a guarda, compactada, no arquivo do balde do
    CEP em `folder`; `close` fecha os arquivos e `buckets` os devolve um a um. Nada fica na memória."""

    def __init__(self, folder: Path) -> None:
        self._paths = [folder / f"cep-{n:02d}.tsv.zst" for n in range(BUCKETS)]
        # um compressor por arquivo: ele só serve a um fluxo de cada vez
        self._files = [zstandard.open(p, "wt", cctx=zstandard.ZstdCompressor(level=1), encoding="utf-8", newline="")
                       for p in self._paths]

    def add(self, row: Mapping[str, Optional[str]]) -> None:
        cep, municipality, level = row.get("CEP") or "", row.get("COD_MUNICIPIO") or "", row.get("NV_GEO_COORD") or ""
        digits = f"{cep}{municipality}{level}"
        if not (len(cep) == 8 and municipality and level and digits.isascii() and digits.isdecimal()):
            return
        try:
            lat, lng = float(row.get("LATITUDE") or ""), float(row.get("LONGITUDE") or "")
        except ValueError:
            return
        street = " ".join(row.get(c) or "" for c in ("NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR"))
        self._files[int(cep[:5]) % BUCKETS].write(
            f"{cep}\t{municipality}\t{lat}\t{lng}\t{level}\t{street}\t{row.get('DSC_LOCALIDADE') or ''}\n")

    def close(self) -> None:
        for f in self._files:
            f.close()

    def buckets(self) -> Iterable[Rows]:
        for path in self._paths:
            rows = _load(path)
            path.unlink()
            if len(rows.cep):
                yield rows


def _load(path: Path) -> Rows:
    with zstandard.open(path, "rb") as f:
        data = f.read()
    if not data:
        none = np.zeros(0)
        return Rows(none, none, none, none, none, none, none, [], [])
    table = pyarrow.csv.read_csv(
        pa.py_buffer(data),
        read_options=pyarrow.csv.ReadOptions(column_names=list(_COLUMNS), use_threads=False),
        parse_options=pyarrow.csv.ParseOptions(delimiter="\t", quote_char=False,
                                               invalid_row_handler=lambda row: "skip"),
        convert_options=pyarrow.csv.ConvertOptions(column_types=_COLUMNS))
    texts = {}
    for name in ("street", "place"):
        column = table[name].unify_dictionaries().combine_chunks()
        column = column.chunk(0) if isinstance(column, pa.ChunkedArray) else column
        texts[name] = (np.asarray(column.indices), [" ".join(t.split()) for t in column.dictionary.to_pylist()])
    cep, municipality, lat, lng, level = (np.asarray(table[name])
                                          for name in ("cep", "municipality", "lat", "lng", "level"))
    return Rows(cep, municipality, lat, lng, level, texts["street"][0], texts["place"][0], texts["street"][1],
                texts["place"][1])


# --- Os pedaços de cada CEP -----------------------------------------------------------------------------------------

@dataclass
class Pieces:
    """Os pedaços de cada CEP (até CANDIDATES), do maior ao menor: `cep` se repete, `rank` 0 é o maior."""
    cep: np.ndarray
    rank: np.ndarray
    municipality: np.ndarray
    lat: np.ndarray
    lng: np.ndarray
    n: np.ndarray           # endereços do pedaço
    total: np.ndarray       # endereços do CEP no município dele
    radius: np.ndarray      # 90% dos endereços do pedaço (os da rua, se ela domina) ficam a até isto do ponto
    spread: np.ndarray      # 90% dos endereços do CEP
    street: np.ndarray      # índice em streets; -1 sem rua dominante
    place: np.ndarray       # índice em places; -1 sem localidade dominante
    streets: List[str]
    places: List[str]

    ARRAYS = ("cep", "rank", "municipality", "lat", "lng", "n", "total", "radius", "spread", "street", "place")

    @classmethod
    def of(cls, columns: Mapping[str, np.ndarray], streets: List[str], places: List[str]) -> "Pieces":
        return cls(*(columns[name] for name in cls.ARRAYS), streets, places)   # type: ignore[arg-type,call-arg]

    def take(self, index: np.ndarray) -> "Pieces":
        return self.of({name: getattr(self, name)[index] for name in self.ARRAYS}, self.streets, self.places)

    def of_state(self, code: int) -> "Pieces":
        """Os pedaços nos municípios da UF de código `code` (IBGE); o maior deles na UF passa a ser o 0."""
        part = self.take(np.nonzero(self.municipality // 100_000 == code)[0])
        starts = np.nonzero(_first(part.cep))[0]
        part.rank = np.arange(len(part.cep)) - np.repeat(starts, np.diff(np.r_[starts, len(part.cep)]))
        return part


def _first(group: np.ndarray) -> np.ndarray:
    """Máscara do primeiro elemento de cada grupo de um vetor já ordenado pelo grupo."""
    return np.r_[True, group[1:] != group[:-1]] if len(group) else np.zeros(0, bool)


def _mode(group: np.ndarray, key: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(a chave mais comum de cada grupo, quantas vezes); no empate, a menor chave. Todo grupo tem elemento."""
    width = int(key.max()) + 1 if len(key) else 1
    pairs, count = np.unique(group.astype(np.int64) * width + key, return_counts=True)
    owner = pairs // width
    order = np.lexsort((pairs, -count, owner))
    top = order[_first(owner[order])]
    return pairs[top] % width, count[top]


def _quantile(group: np.ndarray, value: np.ndarray, groups: int, q: float) -> np.ndarray:
    """O quantil `q` (elemento de baixo) de cada grupo 0..groups-1; todo grupo tem elemento."""
    order = np.lexsort((value, group))
    size = np.bincount(group, minlength=groups)
    start = np.r_[0, np.cumsum(size)[:-1]]
    return value[order][start + np.floor(q * (size - 1)).astype(np.int64)]


def _components(group: np.ndarray, y: np.ndarray, x: np.ndarray) -> Tuple[np.ndarray, int]:
    """(o pedaço de cada ponto, quantos pedaços): pontos do mesmo grupo em quadrados de CELL_M vizinhos (os 8 em volta)
    ficam juntos. Junta os quadrados pelo menor rótulo até nada mudar."""
    row, col = np.floor(y / CELL_M).astype(np.int64), np.floor(x / CELL_M).astype(np.int64)
    row, col = row - row.min() + 1, col - col.min() + 1
    width, height = int(col.max()) + 2, int(row.max()) + 2
    cells, of_point = np.unique((group.astype(np.int64) * height + row) * width + col, return_inverse=True)
    ends_a, ends_b = [], []
    for step in (1, width - 1, width, width + 1):
        found = np.searchsorted(cells, cells + step)
        found[found == len(cells)] = 0
        linked = np.nonzero(cells[found] == cells + step)[0]
        ends_a.append(linked)
        ends_b.append(found[linked])
    a, b = np.concatenate(ends_a), np.concatenate(ends_b)
    label = np.arange(len(cells))
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, label[a], low)
        np.minimum.at(new, label[b], low)
        while not np.array_equal(new, new[new]):
            new = new[new]
        if np.array_equal(new, label):
            break
        label = new
    roots, piece = np.unique(label, return_inverse=True)
    return piece[of_point], len(roots)


def _centers(piece: np.ndarray, y: np.ndarray, x: np.ndarray, pieces: int) -> np.ndarray:
    """O índice do endereço de cada pedaço mais perto do meio dele (a mediana de cada eixo)."""
    my, mx = _quantile(piece, y, pieces, 0.5), _quantile(piece, x, pieces, 0.5)
    order = np.lexsort((x, y, np.hypot(y - my[piece], x - mx[piece]), piece))
    return order[_first(piece[order])]


def _keys(texts: Sequence[str]) -> np.ndarray:
    """Um número por texto; textos da mesma rua (`street_key`) têm o mesmo."""
    index: Dict[str, int] = {}
    return np.array([index.setdefault(street_key(t), len(index)) for t in texts] or [0], dtype=np.int64)


def pieces_of(rows: Rows) -> Tuple[Pieces, Dict[int, int]]:
    """(os pedaços de cada CEP do balde, os endereços por município). Só a coordenada do próprio endereço conta; o CEP
    que só tem a estimada fica com ela."""
    codes, counts = np.unique(rows.municipality, return_counts=True)
    by_municipality = dict(zip(codes.tolist(), counts.tolist()))
    ceps, group = np.unique(rows.cep, return_inverse=True)
    own = rows.level <= 2
    has_own = np.zeros(len(ceps), bool)
    has_own[group[own]] = True
    keep = own | ~has_own[group]
    municipality, _ = _mode(group[keep], rows.municipality[keep])
    keep &= rows.municipality == municipality[group]
    group, lat, lng = group[keep], rows.lat[keep], rows.lng[keep]
    street, place = rows.street[keep].astype(np.int64), rows.place[keep].astype(np.int64)
    total = np.bincount(group, minlength=len(ceps))
    scale = np.cos(np.radians(np.bincount(group, weights=lat, minlength=len(ceps)) / total)) * geo.M_PER_DEG
    y, x = lat * geo.M_PER_DEG, lng * scale[group]

    piece, n_pieces = _components(group, y, x)
    size = np.bincount(piece, minlength=n_pieces)
    owner = np.zeros(n_pieces, np.int64)
    owner[piece] = group
    order = np.lexsort((np.arange(n_pieces), -size, owner))
    start = np.r_[0, np.cumsum(np.bincount(owner, minlength=len(ceps)))[:-1]]
    rank = np.empty(n_pieces, np.int64)
    rank[order] = np.arange(n_pieces) - start[owner[order]]
    kept = order[rank[order] < CANDIDATES]   # só os maiores, renumerados na ordem (CEP, tamanho)
    renumber = np.full(n_pieces, -1, np.int64)
    renumber[kept] = np.arange(len(kept))
    n_pieces, owner, size, rank = len(kept), owner[kept], size[kept], rank[kept]

    inside = np.nonzero(renumber[piece] >= 0)[0]
    p, street, place = renumber[piece[inside]], street[inside], place[inside]
    # a rua que domina o pedaço; sem ela, a quadra ou o condomínio dela (undivided)
    name_of = np.full(n_pieces, -1, np.int64)
    counted = np.ones(len(p), bool)   # o endereço conta para o ponto e o raio do pedaço
    trunks = [undivided(s) for s in rows.streets]
    for offset, texts in ((0, rows.streets), (len(rows.streets), trunks)):
        key = _keys(texts)[street]
        top, times = _mode(p, key)
        fits = (name_of < 0) & (times >= STREET_SHARE * size)
        mine = np.nonzero(fits[p] & (key == top[p]))[0]
        counted &= ~fits[p]
        counted[mine] = True
        if len(mine):
            groups, of = np.unique(p[mine], return_inverse=True)
            name_of[groups] = _mode(of, street[mine])[0] + offset
    top_place, in_place = _mode(p, place)

    sy, sx, sp = y[inside][counted], x[inside][counted], p[counted]
    center = _centers(sp, sy, sx, n_pieces)
    cy, cx = sy[center], sx[center]
    radius = _quantile(sp, np.hypot(sy - cy[sp], sx - cx[sp]), n_pieces, 0.9)
    spread = np.empty(n_pieces)
    for r in range(CANDIDATES):   # de cada candidato a todos os endereços do CEP
        chosen = np.nonzero(rank == r)[0]
        if not len(chosen):
            continue
        mine = np.full(len(ceps), -1, np.int64)
        mine[owner[chosen]] = np.arange(len(chosen))
        at = np.nonzero(mine[group] >= 0)[0]
        g = mine[group[at]]
        spread[chosen] = _quantile(g, np.hypot(y[at] - cy[chosen][g], x[at] - cx[chosen][g]), len(chosen), 0.9)
    return Pieces(ceps[owner].astype(np.int32), rank.astype(np.int8), municipality[owner].astype(np.int32),
                  cy / geo.M_PER_DEG, cx / scale[owner], size.astype(np.int32), total[owner].astype(np.int32),
                  radius.astype(np.float32), spread.astype(np.float32), name_of.astype(np.int32),
                  np.where(in_place >= STREET_SHARE * size, top_place, -1).astype(np.int32),
                  [*rows.streets, *trunks], rows.places), by_municipality


def join(parts: Sequence[Pieces]) -> Pieces:
    """Os baldes de uma UF num só, em ordem de CEP, com uma lista só de ruas e de localidades (as usadas)."""
    columns = {name: [getattr(part, name) for part in parts] for name in Pieces.ARRAYS}
    lists: Dict[str, List[str]] = {}
    for name in ("street", "place"):
        index: Dict[str, int] = {}
        for k, part in enumerate(parts):
            texts, values = getattr(part, f"{name}s"), columns[name][k]
            to = np.full(len(texts) + 1, -1, np.int32)
            for used in np.unique(values[values >= 0]).tolist():
                to[used] = index.setdefault(texts[used], len(index))
            columns[name][k] = to[values]
        lists[name] = list(index)
    whole = {name: np.concatenate(v) for name, v in columns.items()}
    order = np.lexsort((whole["rank"], whole["cep"]))
    return Pieces.of({name: v[order] for name, v in whole.items()}, lists["street"], lists["place"])


def collect(collector: Collector, each: Callable[[Rows], None] = lambda rows: None
            ) -> Tuple[Pieces, Dict[int, int]]:
    """Os pedaços e os endereços por município de uma UF, balde a balde (a memória fica a do maior). `each` recebe as
    linhas de cada balde (o bairro do Censo, census_districts.py, sem ler o arquivo de novo)."""
    parts: List[Pieces] = []
    totals: Dict[int, int] = {}
    collector.close()
    for rows in collector.buckets():
        each(rows)
        pieces, by_municipality = pieces_of(rows)
        parts.append(join([pieces]))   # só os textos usados: o balde inteiro tem milhares de ruas sem CEP próprio
        for code, n in by_municipality.items():
            totals[code] = totals.get(code, 0) + n
    return (join(parts) if parts else empty()), totals


def empty() -> Pieces:
    none = np.zeros(0, np.int32)
    return Pieces(none, none, none, np.zeros(0), np.zeros(0), none, none, np.zeros(0), np.zeros(0), none, none, [], [])


# --- A decisão ------------------------------------------------------------------------------------------------------

@dataclass(slots=True)
class PostalCode:
    """Um CEP pronto: onde fica e como se chama. `street` e `place`: os nomes da fonte, em caixa alta e sem acento no
    CNEFE."""
    cep: int
    kind: int               # STREET, AREA ou CITY
    municipality: str
    lat: float
    lng: float
    radius: float
    street: Optional[str]
    place: Optional[str]


@dataclass
class Stats:
    """O que `resolve` decidiu, para o log da geração."""
    moved: int = 0          # o maior pedaço ficava longe dos vizinhos; valeu outro
    mapped: int = 0         # valeu o ponto do OpenStreetMap
    added: int = 0          # CEP que só o OpenStreetMap tem
    doubtful: int = 0       # longe dos vizinhos e sem segunda opinião: o raio cobre os dois lugares
    dropped: int = 0        # descartado: nem o CNEFE nem o mapa o põem perto dos vizinhos
    foreign: int = 0        # da faixa de outro estado: fora
    recoded: Tuple[str, ...] = ()


def _dist(lat1: np.ndarray, lng1: np.ndarray, lat2: np.ndarray, lng2: np.ndarray) -> np.ndarray:
    k = np.cos(np.radians((lat1 + lat2) / 2))
    return np.hypot((lat1 - lat2) * geo.M_PER_DEG, (lng1 - lng2) * geo.M_PER_DEG * k)


def _around(ceps: np.ndarray, known: np.ndarray, lat: np.ndarray, lng: np.ndarray) -> Tuple[np.ndarray, ...]:
    """Os vizinhos de cada CEP de `ceps`: (lat e lng do centro deles, a distância até a qual um ponto está perto deles;
    infinita com menos de MIN_NEIGHBORS). `known` em ordem crescente, com o ponto de cada um; o próprio CEP não
    conta."""
    n = len(ceps)
    lats, lngs = np.full((n, 2 * NEIGHBORS), np.nan), np.full((n, 2 * NEIGHBORS), np.nan)
    if len(known):
        left, right = np.searchsorted(known, ceps), np.searchsorted(known, ceps, side="right")
        steps = [(left, -k) for k in range(1, NEIGHBORS + 1)] + [(right, k) for k in range(NEIGHBORS)]
        for column, (start, step) in enumerate(steps):
            at = start + step
            ok = (at >= 0) & (at < len(known))
            at = np.where(ok, at, 0)
            ok &= known[at] // 1000 == ceps // 1000
            lats[ok, column], lngs[ok, column] = lat[at[ok]], lng[at[ok]]
    enough = np.sum(~np.isnan(lats), axis=1) >= MIN_NEIGHBORS
    center = np.full((n, 2), np.nan)
    limit = np.full(n, np.inf)
    if enough.any():
        some_lat, some_lng = lats[enough], lngs[enough]
        center[enough] = np.column_stack([np.nanmedian(some_lat, axis=1), np.nanmedian(some_lng, axis=1)])
        distance = _dist(center[enough, :1], center[enough, 1:], some_lat, some_lng)
        limit[enough] = np.maximum(FAR_M, FAR_SPREADS * np.nanmedian(distance, axis=1))
    return center[:, 0], center[:, 1], limit


def recoded_municipalities(census: Pieces, mapped: Pieces) -> List[int]:
    """Os municípios que mudaram de CEP depois do Censo: em RECODED_SHARE dos CEPs comparados (ao menos RECODED_MIN), o
    ponto do CNEFE e o do OpenStreetMap ficam a mais de CONFLICT_M."""
    a, b = np.nonzero(census.rank == 0)[0], np.nonzero(mapped.rank == 0)[0]
    _, ia, ib = np.intersect1d(census.cep[a], mapped.cep[b], return_indices=True)
    a, b = a[ia], b[ib]
    same = census.municipality[a] == mapped.municipality[b]
    a, b = a[same], b[same]
    apart = _dist(census.lat[a], census.lng[a], mapped.lat[b], mapped.lng[b]) > CONFLICT_M
    codes, index = np.unique(census.municipality[a], return_inverse=True)
    compared = np.bincount(index, minlength=len(codes))
    share = np.bincount(index, weights=apart, minlength=len(codes)) / np.maximum(compared, 1)
    return codes[(compared >= RECODED_MIN) & (share >= RECODED_SHARE)].tolist()


def owned(pieces: Pieces, uf: str) -> Pieces:
    """Só os pedaços dos CEPs da faixa do estado (RANGES)."""
    region = pieces.cep // 100_000
    mine = np.zeros(len(region), bool)
    for first, last in RANGES[uf]:
        mine |= (region >= first) & (region <= last)
    return pieces.take(np.nonzero(mine)[0])


def resolve(census: Pieces, totals: Mapping[int, int], mapped: Pieces, uf: str) -> Tuple[List[PostalCode], Stats]:
    """Um registro por CEP da UF, em ordem de CEP, e o que foi decidido. `census`: os pedaços do CNEFE; `totals`: os
    endereços de cada município; `mapped`: os pedaços do OpenStreetMap na UF."""
    stats = Stats()
    found = len(np.union1d(census.cep, mapped.cep))
    census, mapped = owned(census, uf), owned(mapped, uf)
    stats.foreign = found - len(np.union1d(census.cep, mapped.cep))
    recoded = recoded_municipalities(census, mapped)
    stats.recoded = tuple(str(c) for c in recoded)
    top = np.nonzero(census.rank == 0)[0]
    people = np.array([totals.get(m, 0) for m in census.municipality[top].tolist()], dtype=float)
    of_city = census.total[top] >= CITY_SHARE * np.maximum(people, 1.0)
    map_top = np.nonzero(mapped.rank == 0)[0]
    # os pontos que servem de vizinho: os do CNEFE; no município recodificado e nos CEPs que ele não tem, os do mapa
    trusted = top[~of_city & ~np.isin(census.municipality[top], recoded)]
    map_trusted = map_top[np.isin(mapped.municipality[map_top], recoded)
                          | ~np.isin(mapped.cep[map_top], census.cep[top])]
    known = np.concatenate([census.cep[trusted], mapped.cep[map_trusted]])
    order = np.argsort(known, kind="stable")
    known_lat = np.concatenate([census.lat[trusted], mapped.lat[map_trusted]])[order]
    known_lng = np.concatenate([census.lng[trusted], mapped.lng[map_trusted]])[order]

    ceps = np.union1d(census.cep[top], mapped.cep[map_top])
    center_lat, center_lng, limit = _around(ceps, known[order], known_lat, known_lng)
    at_census, at_map = _ranges(ceps, census.cep), _ranges(ceps, mapped.cep)
    away_census = _away(ceps, center_lat, center_lng, census)
    away_map = _away(ceps, center_lat, center_lng, mapped)
    prefixes = set((census.cep[top] // 100_000).tolist())
    prefix_codes, prefix_of = np.unique(census.cep[top] // 1000, return_inverse=True)
    prefix_city = dict(zip(prefix_codes.tolist(), _mode(prefix_of, census.municipality[top])[0].tolist()))
    city = dict(zip(census.cep[top].tolist(), of_city.tolist()))
    out: List[PostalCode] = []
    for i, cep in enumerate(ceps.tolist()):
        own, others, near = range(*at_census[i]), range(*at_map[i]), float(limit[i])
        alone = near == np.inf   # sem vizinhos: não há como conferir
        if own and city[cep]:
            out.append(_record(census, own[0], CITY, float(census.spread[own[0]])))
            continue
        good = [k for k in own if alone or away_census[k] <= near]
        close = [k for k in others if alone or away_map[k] <= near]
        if not close and others and mapped.n[others[0]] >= MAPPED_MIN \
                and prefix_city.get(cep // 1000) == mapped.municipality[others[0]]:
            close = [others[0]]
        if own and int(census.municipality[own[0]]) in recoded:   # vale o mapa; o CNEFE, só confirmado pelos vizinhos
            if not close and not alone and good:
                out.append(_record(census, good[0], None, float(census.radius[good[0]])))
                continue
        elif good:
            stats.moved += good[0] != own[0]
            agrees = bool(others) and _apart(census, good[0], mapped, others[0]) <= CONFLICT_M
            # Sem vizinhos, ou com metade dos endereços ou mais em outro lugar, só o mapa tira a dúvida; sem ele, o raio
            # cobre os endereços de todos os pedaços (nesses CEPs, 14 a 28% dos pontos erram por mais de 2 km).
            doubt = alone or 2 * census.n[good[0]] <= census.total[good[0]]
            radius = census.spread if doubt and not agrees else census.radius
            out.append(_record(census, good[0], None, float(radius[good[0]])))
            continue
        if close and (own or not alone or cep // 100_000 in prefixes):
            stats.mapped += bool(own)
            stats.added += not own
            out.append(_record(mapped, close[0], None, float(mapped.radius[close[0]])))
        elif own and int(census.municipality[own[0]]) not in recoded:   # na dúvida, o raio cobre os dois lugares
            stats.doubtful += 1
            out.append(_record(census, own[0], None, float(max(census.radius[own[0]], away_census[own[0]]))))
        else:
            stats.dropped += 1
    return out, stats


def _ranges(ceps: np.ndarray, sorted_ceps: np.ndarray) -> List[Tuple[int, int]]:
    """O intervalo de posições de cada CEP em `sorted_ceps` (vazio se não está lá)."""
    return list(zip(np.searchsorted(sorted_ceps, ceps).tolist(),
                    np.searchsorted(sorted_ceps, ceps, side="right").tolist()))


def _away(ceps: np.ndarray, lat: np.ndarray, lng: np.ndarray, pieces: Pieces) -> np.ndarray:
    """A distância de cada pedaço ao centro dos vizinhos do CEP dele (NaN sem vizinhos)."""
    at = np.searchsorted(ceps, pieces.cep)
    return _dist(lat[at], lng[at], pieces.lat, pieces.lng)


def _apart(a: Pieces, i: int, b: Pieces, j: int) -> float:
    return geo.dist_m(float(a.lat[i]), float(a.lng[i]), float(b.lat[j]), float(b.lng[j]))


def _record(pieces: Pieces, k: int, kind: Optional[int], radius: float) -> PostalCode:
    street = pieces.streets[pieces.street[k]] if pieces.street[k] >= 0 else None
    street = street if street and has_name(street) else None
    place = pieces.places[pieces.place[k]] if pieces.place[k] >= 0 else None
    if kind is None:
        kind = STREET if street else AREA
    if pieces.n[k] < FEW:
        radius = max(radius, FEW_RADIUS_M)
    return PostalCode(int(pieces.cep[k]), kind, str(pieces.municipality[k]), float(pieces.lat[k]), float(pieces.lng[k]),
                      radius, street if kind == STREET else None, (place or None) if kind != CITY else None)
