"""Quilômetros das rodovias estaduais de São Paulo e de Goiás: "SP-330 km 50", com a mesma cara dos das federais
(snv.py), para quem lê os bancos não precisar de nada novo.

**Na geração** só se lê a cópia versionada (config.STATE_ROADS_COPY), com os marcos já calculados. O cálculo roda na
renovação da cópia (`scripts/update_copies.py --state-roads`), à mão: o DER-SP responde mal de fora do Brasil, e a conta
lê 27 MB de placas e o Censo de Goiás.

A malha que o estado publica diz em que km cada trecho começa e acaba, e traz a linha dele. Sozinha, não basta: em Goiás
o km que se diz muitas vezes é outro, contado da cidade mais perto, e "GO-222 km 2" são dois lugares. Um km errado manda
a pessoa para o lugar errado, e "não sei" é melhor: **só entra o km que uma segunda fonte confirma**.

- **São Paulo: as placas** (`sign_markers`). O DER-SP publica onde está cada placa das rodovias dele, com o km, e a
  Artesp, os marcos das concedidas. Os marcos e as placas de km dão o lugar do km cheio; onde não há, três placas comuns
  que concordam (uma "A-2B no km 41,18") dão também. Das que caem na rodovia, vale a maior sequência em que a estrada
  anda junto com o km (`_coherent`): a placa de outra rodovia ou com o km trocado sobra. Entre dois km achados, a conta
  é proporcional; a mais de FAR_KM de um achado, não há marco.
- **Goiás: os endereços do Censo** (`census_markers`). O CNEFE tem milhares de endereços do tipo "Rodovia GO 060, km
  45", com o ponto tomado na porta. O km K entra se, em volta dele (WINDOW_KM para cada lado):

  1. os endereços dizem o mesmo que a malha (`_shift`): três km ditos ou mais a até TOLERANCE_KM dela, e não menos que
     os que divergem; e, dos que dizem K, dois em três estão mesmo lá, para um km dito em dois lugares não passar;
  2. a prova (`_proven`): cada endereço é tirado da conta e os outros respondem onde ele deveria estar. Precisam
     acertar, a até TOLERANCE_KM, nove em dez, com quatro km ditos diferentes ou mais.

  A diferença mediana entre o dito e a malha, quando passa de meio km, corrige o lugar.

Quantos km entram, quantos ficam de fora, o acerto medido, a escolha da regra e por que os outros estados não entram:
docs/DECISOES.md, D17."""
from __future__ import annotations

import bisect
import csv
import html
import json
import math
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from . import geo
from .merge import Point
from .snv import KIND, markers_problem

Place = Tuple[float, float]   # (lat, lng)

# Menos marcos que isto num estado é cópia quebrada (a de 2026-12-25 tem 16.792 de São Paulo e 187 de Goiás).
MIN_MARKERS = {"SP": 15_000, "GO": 100}


def problem(path: Path) -> Optional[str]:
    """O que há de errado com a cópia dos marcos, ou None se cada estado tem o mínimo dele."""
    return markers_problem(path, MIN_MARKERS)


# ---- O cálculo ----

# Dois trechos seguidos (um acaba no km em que o outro começa) são a mesma linha se as pontas se encostam.
JOIN_M = 100.0
# Uma placa é da rodovia se está a até isto da linha; o recenseador toma o ponto na porta, que pode ser longe da pista.
SIGN_M = 150.0
DOOR_M = 1000.0
# A linha que passa duas vezes perto do mesmo ponto (uma volta, um trevo): duas passagens, se há isto de estrada entre
# elas.
LOOP_M = 1000.0
# Placas: quantas comuns fazem um km cheio, e até onde vai o que um km achado diz dos vizinhos. Escondendo todas as
# placas a até 20 km, o erro passou de 1 km em 0,8% dos casos.
SIGNS_FOR_A_KM = 3
FAR_KM = 20
# Censo: a vizinhança, a tolerância, quantos km ditos diferentes para concordar e para provar, e a parte que acerta.
WINDOW_KM = 20
TOLERANCE_KM = 3.0
AGREE = 3
PROOF = 4
PROOF_SHARE = 0.9
# Um km pequeno dito longe do começo da rodovia é contagem de cidade: não desmente a malha dali.
LOCAL_KM = 30
SMALL_SHIFT_KM = 0.5
SAME_PLACE_KM = 0.5


@dataclass
class Stretch:
    """Um trecho da malha do estado: a rodovia ("SP-330"), o km em que começa e acaba, e os pedaços da linha."""
    road: str
    start: float
    end: float
    parts: List[List[Place]]


class Sign(NamedTuple):
    """Uma placa ou marco: a rodovia, o km, o ponto e o peso (0 na placa comum, que só vale com outras)."""
    road: str
    km: float
    place: Place
    weight: float


class Address(NamedTuple):
    """Um endereço do Censo que diz o km: a rodovia, o km dito e o ponto."""
    road: str
    said: float
    place: Place


class Evidence(NamedTuple):
    """O que um endereço diz da rodovia: o km da malha onde ele está e o km que ele diz."""
    km: float
    said: float


class Line:
    """Uma rodovia sem vão, do começo ao fim de trechos seguidos. `along` é a distância de cada ponto ao começo, em
    metros; `marks`, em que distância a malha põe o km do começo e do fim de cada trecho."""

    def __init__(self, reach_m: float) -> None:
        self.points: List[Place] = []
        self.along: List[float] = []
        self.marks: List[Tuple[float, float]] = []
        self.reach_m = reach_m       # até onde `passes` procura
        self._cells: Dict[Tuple[int, int], List[int]] = defaultdict(list)

    @property
    def start(self) -> float:
        return self.marks[0][0]

    @property
    def end(self) -> float:
        return self.marks[-1][0]

    def whole_kms(self) -> range:
        return range(math.ceil(self.start), math.floor(self.end) + 1)

    def add(self, stretch: Stretch, parts: Sequence[Sequence[Place]]) -> None:
        for part in parts:
            for point in part:
                step = geo.dist_m(*self.points[-1], *point) if self.points else 0.0
                self.along.append(self.along[-1] + step if self.along else 0.0)
                self.points.append(point)
                if len(self.points) > 1:
                    self._index(len(self.points) - 1, step)
        if not self.marks:
            self.marks.append((stretch.start, 0.0))
        self.marks.append((stretch.end, self.along[-1]))

    # Quadrados com folga sobre o alcance, e cada pedaço da linha marcado de quarto em quarto dele: o pedaço a até
    # `reach_m` de um ponto está sempre num dos 9 quadrados em volta.
    def _cell(self, lat: float, lng: float) -> Tuple[int, int]:
        side = 1.25 * self.reach_m / geo.M_PER_DEG
        return math.floor(lat / side), math.floor(lng * math.cos(math.radians(self.points[0][0])) / side)

    def _index(self, i: int, length: float) -> None:
        (lat1, lng1), (lat2, lng2) = self.points[i - 1], self.points[i]
        steps = max(1, math.ceil(length / (self.reach_m / 4)))
        for n in range(steps + 1):
            cell = self._cells[self._cell(lat1 + (lat2 - lat1) * n / steps, lng1 + (lng2 - lng1) * n / steps)]
            if not cell or cell[-1] != i:
                cell.append(i)

    def at(self, meters: float) -> Place:
        i = min(max(bisect.bisect_left(self.along, meters), 1), len(self.along) - 1)
        length = self.along[i] - self.along[i - 1]
        t = min(max((meters - self.along[i - 1]) / length, 0.0), 1.0) if length > 0 else 0.0
        (lat1, lng1), (lat2, lng2) = self.points[i - 1], self.points[i]
        return lat1 + t * (lat2 - lat1), lng1 + t * (lng2 - lng1)

    def meters(self, km: float) -> float:
        """A distância em que a malha põe o km."""
        for (km1, m1), (km2, m2) in zip(self.marks, self.marks[1:]):
            if km <= km2:
                break
        return m1 + (m2 - m1) * (min(max(km, km1), km2) - km1) / (km2 - km1)

    def km(self, meters: float) -> float:
        """O km da malha nesta distância do começo."""
        for (km1, m1), (km2, m2) in zip(self.marks, self.marks[1:]):
            if meters <= m2:
                break
        return km1 + (km2 - km1) * (min(max(meters, m1), m2) - m1) / (m2 - m1) if m2 > m1 else km1

    def passes(self, place: Place) -> List[Tuple[float, float]]:
        """Cada vez que a linha passa a até `reach_m` do ponto: (distância ao ponto, distância do começo)."""
        row, col = self._cell(*place)
        near = {i for r in (-1, 0, 1) for c in (-1, 0, 1) for i in self._cells.get((row + r, col + c), ())}
        kx = geo.M_PER_DEG * math.cos(math.radians(place[0]))
        out: List[Tuple[float, float]] = []
        for i in sorted(near):
            (lat1, lng1), (lat2, lng2) = self.points[i - 1], self.points[i]
            ax, ay = (lng1 - place[1]) * kx, (lat1 - place[0]) * geo.M_PER_DEG
            dx, dy = (lng2 - lng1) * kx, (lat2 - lat1) * geo.M_PER_DEG
            square = dx * dx + dy * dy
            t = min(max(-(ax * dx + ay * dy) / square, 0.0), 1.0) if square > 0 else 0.0
            found = (math.hypot(ax + t * dx, ay + t * dy),
                     self.along[i - 1] + t * (self.along[i] - self.along[i - 1]))
            if found[0] > self.reach_m:
                continue
            if out and found[1] - out[-1][1] < LOOP_M:
                out[-1] = min(out[-1], found)
            else:
                out.append(found)
        return out


# ---- As linhas ----

def _walk(parts: Sequence[List[Place]], start: Place) -> List[List[Place]]:
    """Os pedaços de um trecho na ordem e no sentido de quem anda a partir de `start`: o próximo é o da ponta mais
    perto."""
    left, out = list(parts), []
    while left:
        ends = [(geo.dist_m(*start, *p[-flip]), n, flip) for n, p in enumerate(left) for flip in (0, 1)]
        _, n, flip = min(ends)
        part = left.pop(n)
        out.append(part[::-1] if flip else part)
        start = out[-1][-1]
    return out


def _ends(parts: Sequence[List[Place]]) -> List[Place]:
    return [end for part in parts for end in (part[0], part[-1])]


def _away(point: Place, others: Iterable[Place]) -> float:
    """A distância ao mais perto dos outros, em metros."""
    return min(geo.dist_m(*point, *other) for other in others)


def lines(stretches: Iterable[Stretch], reach_m: float) -> Dict[str, List[Line]]:
    """{rodovia: linhas}: os trechos em ordem de km, emendados quando um acaba onde o outro começa. O sentido do
    primeiro trecho vem do segundo (a ponta mais longe dele); sem segundo, o do desenho."""
    roads: Dict[str, List[Stretch]] = defaultdict(list)
    for s in stretches:
        parts = [p for p in s.parts if len(p) > 1]
        if parts and s.end > s.start:
            roads[s.road].append(Stretch(s.road, s.start, s.end, parts))
    out: Dict[str, List[Line]] = {}
    for road, found in sorted(roads.items()):
        found.sort(key=lambda s: (s.start, s.end))
        out[road] = []
        for n, s in enumerate(found):
            line = out[road][-1] if out[road] else None
            if line and abs(s.start - line.end) <= 0.02 and _away(line.points[-1], _ends(s.parts)) <= JOIN_M:
                line.add(s, _walk(s.parts, line.points[-1]))
                continue
            start = s.parts[0][0]
            if n + 1 < len(found) and abs(found[n + 1].start - s.end) <= 0.02:
                following = _ends(found[n + 1].parts)
                start = max(_ends(s.parts), key=lambda end: _away(end, following))
            line = Line(reach_m)
            line.add(s, _walk(s.parts, start))
            out[road].append(line)
    return out


# ---- São Paulo: as placas ----

class Found(NamedTuple):
    """Um km cheio achado na estrada: o km, a distância do começo da linha e o peso."""
    km: int
    meters: float
    weight: float


def _km_signs(line: Line, signs: Sequence[Sign]) -> List[Found]:
    """Os lugares que os marcos e as placas de km dão para cada km cheio; os dos dois lados da pista, juntos."""
    spots = sorted((int(s.km), meters, s.weight) for s in signs
                   if s.weight and s.km == int(s.km) and line.start <= s.km <= line.end
                   for _, meters in line.passes(s.place))
    out: List[Found] = []
    for km, meters, weight in spots:
        last = out[-1] if out else None
        if last and last.km == km and meters - last.meters <= SIGN_M:
            total = last.weight + weight
            out[-1] = Found(km, (last.meters * last.weight + meters * weight) / total, total)
        else:
            out.append(Found(km, meters, weight))
    return out


def _common_signs(line: Line, signs: Sequence[Sign], known: Iterable[int]) -> List[Found]:
    """Os km cheios sem placa própria que as placas comuns a até meio km dão: a mediana do maior grupo que concorda."""
    skip = set(known)
    votes: Dict[int, List[float]] = defaultdict(list)
    for s in signs:
        km = round(s.km)
        if not s.weight and km not in skip and line.start <= km <= line.end:
            for _, meters in line.passes(s.place):
                votes[km].append(meters - (s.km - km) * 1000.0)
    out = []
    for km, spots in sorted(votes.items()):
        spots.sort()
        best = max((spots[i:bisect.bisect_right(spots, spot + SIGN_M)] for i, spot in enumerate(spots)), key=len)
        if len(best) >= SIGNS_FOR_A_KM:
            out.append(Found(km, statistics.median(best), 0.2 + 0.02 * min(len(best), 20)))
    return out


def _coherent(found: Sequence[Found]) -> List[Found]:
    """A sequência de maior peso em que a estrada anda junto com o km: de 0,7 a 1,4 km de estrada por km, com 150 m de
    folga."""
    found = sorted(found)
    best, before = [f.weight for f in found], [-1] * len(found)
    for i, b in enumerate(found):
        for j in range(i - 1, -1, -1):
            a = found[j]
            step = (b.km - a.km) * 1000.0
            if step > 80_000.0:
                break
            if step and 0.7 * step - 150 <= b.meters - a.meters <= 1.4 * step + 150 and best[j] + b.weight > best[i]:
                best[i], before[i] = best[j] + b.weight, j
    out = []
    i = max(range(len(found)), key=lambda n: best[n]) if found else -1
    while i >= 0:
        out.append(found[i])
        i = before[i]
    return out[::-1]


def _between(found: Sequence[Found], km: int) -> Optional[float]:
    """A distância do começo do km, pelos km achados: entre dois, proporcional; na ponta, 1.000 m por km. None a mais de
    FAR_KM do mais perto."""
    i = bisect.bisect_left([f.km for f in found], km)
    around = found[max(i - 1, 0):i + 1]
    if not around or min(abs(f.km - km) for f in around) > FAR_KM:
        return None
    if len(around) == 2:
        a, b = around
        return a.meters + (b.meters - a.meters) * (km - a.km) / (b.km - a.km)
    return around[0].meters + (km - around[0].km) * 1000.0


def sign_markers(stretches: Iterable[Stretch], signs: Iterable[Sign]) -> List[Point]:
    """Os marcos de um estado que publica as placas."""
    by_road: Dict[str, List[Sign]] = defaultdict(list)
    for s in signs:
        by_road[s.road].append(s)

    def place(road: str, line: Line) -> Callable[[int], Optional[Place]]:
        own = _km_signs(line, by_road[road])
        found = _coherent(own + _common_signs(line, by_road[road], (f.km for f in own)))

        def of(km: int) -> Optional[Place]:
            meters = _between(found, km)
            # a conta que sai da linha por mais de um km não é desta estrada
            if meters is None or not -1000.0 <= meters <= line.along[-1] + 1000.0:
                return None
            return line.at(meters)
        return of
    return _markers(lines(stretches, SIGN_M), place)


# ---- Goiás: os endereços do Censo ----

def _shift(evidence: Sequence[Evidence], km: int) -> Optional[float]:
    """Quanto somar ao km que se diz para achar o lugar dele na malha; None se os endereços não o confirmam."""
    agree, differ, shifts = set(), set(), []
    here = elsewhere = 0
    for e in evidence:
        shift = e.km - e.said
        fits, says = abs(shift) <= TOLERANCE_KM, abs(e.said - km)
        if says <= WINDOW_KM or abs(e.km - km) <= WINDOW_KM:
            if fits:
                agree.add(round(e.said))
                shifts.append(shift)
            elif says <= WINDOW_KM or e.said >= LOCAL_KM:
                differ.add((round(e.said), round(e.km / 5)))   # um voto por km dito e lugar, não por casa
        if says <= TOLERANCE_KM:
            here += fits
            elsewhere += not fits
    if len(agree) < max(AGREE, len(differ)) or here < 2 * elsewhere:
        return None
    middle = sorted(shifts)[len(shifts) // 2]
    return middle if abs(middle) >= SMALL_SHIFT_KM else 0.0


class Answer(NamedTuple):
    """A resposta dos outros endereços sobre um deles: o km que ele diz, o da malha onde ele está e o erro, em km."""
    said: int
    km: float
    error: float


def answers(evidence: Sequence[Evidence]) -> List[Answer]:
    """Cada endereço fora da conta (com os vizinhos de até SAME_PLACE_KM), e onde os outros põem o km que ele diz."""
    out = []
    for e in evidence:
        shift = _shift([o for o in evidence if abs(o.km - e.km) > SAME_PLACE_KM], round(e.said))
        if shift is not None:
            out.append(Answer(round(e.said), e.km, abs(e.km - e.said - shift)))
    return out


def _proven(found: Sequence[Answer], km: int) -> bool:
    errors: Dict[int, List[float]] = defaultdict(list)
    for a in found:
        if min(abs(a.said - km), abs(a.km - km)) <= WINDOW_KM:
            errors[a.said].append(a.error)
    right = sum(statistics.median_high(e) <= TOLERANCE_KM for e in errors.values())
    return len(errors) >= PROOF and right >= PROOF_SHARE * len(errors)


def evidence_of(roads: Mapping[str, Sequence[Line]], addresses: Iterable[Address]) -> Dict[str, List[Evidence]]:
    """{rodovia: o que os endereços dela dizem}, só os que têm a rodovia a até DOOR_M da porta."""
    out: Dict[str, List[Evidence]] = defaultdict(list)
    for a in sorted(set(addresses)):
        near = [(away, line.km(meters)) for line in roads.get(a.road, ()) for away, meters in line.passes(a.place)]
        if near:
            out[a.road].append(Evidence(min(near)[1], a.said))
    return dict(out)


def census_markers(stretches: Iterable[Stretch], addresses: Iterable[Address]) -> List[Point]:
    """Os marcos de um estado que não publica as placas: só os que os endereços do Censo provam."""
    roads = lines(stretches, DOOR_M)
    evidence = evidence_of(roads, addresses)

    def place(road: str, line: Line) -> Callable[[int], Optional[Place]]:
        said = evidence.get(road, [])
        found = answers(said)

        def of(km: int) -> Optional[Place]:
            shift = _shift(said, km)
            if shift is None or not line.start <= km + shift <= line.end or not _proven(found, km):
                return None
            return line.at(line.meters(km + shift))
        return of
    return _markers(roads, place)


def _markers(roads: Mapping[str, Sequence[Line]], place: Callable[[str, Line], Callable[[int], Optional[Place]]]
             ) -> List[Point]:
    out: List[Point] = []
    seen = set()
    for road, found in sorted(roads.items()):
        for line in found:
            of = place(road, line)
            for km in line.whole_kms():
                spot = of(km) if (road, km) not in seen else None
                if spot is not None:
                    seen.add((road, km))
                    out.append(Point(f"{road} km {km}", KIND, *spot))
    return out


def whole_kms(stretches: Iterable[Stretch]) -> int:
    """Quantos km cheios a malha tem: os que entram e os que ficam de fora."""
    return len({(road, km) for road, found in lines(stretches, SIGN_M).items() for line in found
                for km in line.whole_kms()})


# ---- As fontes ----

_KML = "{http://www.opengis.net/kml/2.2}"
_XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_ROW = re.compile(r"<tr[^>]*>\s*<td>([^<]*)</td>\s*<td>([^<]*)</td>\s*</tr>")


def _placemarks(path: Path) -> Iterator[Tuple[Dict[str, str], List[List[Place]]]]:
    """Cada trecho de um KMZ: os campos da tabela que vem na descrição e os pedaços da linha."""
    with zipfile.ZipFile(path) as z:
        name = next((n for n in z.namelist() if n.lower().endswith(".kml")), None)
        if name is None:
            raise ValueError("KMZ sem o KML")
        with z.open(name) as f:
            for _, mark in ET.iterparse(f):
                if mark.tag != _KML + "Placemark":
                    continue
                fields = {html.unescape(k).strip(): html.unescape(v).strip()
                          for k, v in _ROW.findall(mark.findtext(_KML + "description") or "")}
                parts = [[(float(lat), float(lng)) for lng, lat, *_ in (c.split(",") for c in (e.text or "").split())]
                         for e in mark.iter(_KML + "coordinates")]
                mark.clear()
                yield fields, parts


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def sp_roads(path: Path) -> List[Stretch]:
    """O Sistema Rodoviário Estadual do DER-SP (KMZ): os eixos das rodovias SP; acessos e dispositivos, não. O DER
    desenha cada trecho do fim para o começo."""
    return [Stretch("SP-" + f["Rodovia"][3:], _number(f["KmInicial"]), _number(f["KmFinal"]),
                    [p[::-1] for p in reversed(parts)])
            for f, parts in _placemarks(path)
            if f.get("TipoRodovi") == "Eixo" and re.fullmatch(r"SP \d{3}", f["Rodovia"])]


def go_roads(path: Path) -> List[Stretch]:
    """O Sistema Rodoviário do Estado de Goiás da GOINFRA (KMZ): sem os trechos planejados nem os que repetem o traçado
    de outra rodovia."""
    return [Stretch(f["go"], _number(f["km_inicial"] or "0"), _number(f["km_final"]), parts)
            for f, parts in _placemarks(path)
            if re.fullmatch(r"GO-\d{3}", f["go"]) and f["principal"] == "Sim" and f["situacao"] != "PLA"
            and f["km_final"]]


def _sheet(path: Path) -> Iterator[Dict[str, str]]:
    """Cada linha da primeira planilha de um XLSX, pelo nome da coluna."""
    with zipfile.ZipFile(path) as z:
        texts = []
        with z.open("xl/sharedStrings.xml") as f:
            for _, e in ET.iterparse(f):
                if e.tag == _XLSX + "si":
                    texts.append("".join(t.text or "" for t in e.iter(_XLSX + "t")))
                    e.clear()
        header: Dict[str, str] = {}
        with z.open(min(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))) as f:
            for _, e in ET.iterparse(f):
                if e.tag != _XLSX + "row":
                    continue
                cells = {}
                for c in e.iter(_XLSX + "c"):
                    value = c.findtext(_XLSX + "v")
                    if value is not None:
                        cells[re.sub(r"\d", "", c.get("r", ""))] = (texts[int(value)] if c.get("t") == "s" else value)
                e.clear()
                if header:
                    yield {header[column]: value for column, value in cells.items() if column in header}
                else:
                    header = cells


# As placas de identificação do quilômetro no cadastro do DER-SP.
_KM_PLATES = ("IL-1", "IL-2")


def sp_signs(path: Path) -> List[Sign]:
    """A sinalização vertical do DER-SP (XLSX): as placas de km e as comuns."""
    out = []
    for row in _sheet(path):
        road = re.fullmatch(r"SP\s*(\d{3})", row.get("Rodovia", "").strip())
        try:
            km, place = float(row["KM"]), (float(row["Latitude"]), float(row["Longitude"]))
        except (KeyError, ValueError):
            continue
        if road:
            out.append(Sign(f"SP-{road[1]}", km, place, 1.0 if row.get("Código placa") in _KM_PLATES else 0.0))
    return out


def artesp_markers(path: Path) -> List[Sign]:
    """Os marcos quilométricos das rodovias concedidas de São Paulo, da Artesp (GeoJSON)."""
    out = []
    for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
        p = feature["properties"]
        road = re.fullmatch(r"SP\s*(\d{3})", (p["RODOVIA"] or "").strip())
        if road and p["KM"] is not None and p["LAT"] is not None and p["LONG"] is not None:
            out.append(Sign(f"SP-{road[1]}", float(p["KM"]), (float(p["LAT"]), float(p["LONG"])), 3.0))
    return out


_KM_TEXT = re.compile(r"\bKM\.?\s*:?\s*(\d{1,3})(?:\s*[,.+]\s*(\d{1,3}))?\b")


def _said(number: str, modifier: str, extra: str, street: str) -> Optional[float]:
    """O km que o endereço diz: o número com o modificador "KM", ou o "KM 45" do complemento ou do nome da rua. O "1 KM
    DO SETOR XAVIER" é uma distância, e não entra."""
    if modifier.strip() == "KM" and number.strip("0 "):
        return float(number) if len(number.strip()) <= 3 else None
    m = _KM_TEXT.search(f"{modifier} {extra}") or _KM_TEXT.search(street)
    return float(f"{m[1]}.{m[2] or 0}") if m else None


def census_addresses(path: Path, uf: str) -> List[Address]:
    """Os endereços do CNEFE de uma UF que dizem o km de uma rodovia estadual só, com ponto."""
    road = re.compile(rf"\b{uf}[ \-./]{{0,3}}(\d{{2,3}})\b")
    out = set()
    with zipfile.ZipFile(path) as z, z.open(next(n for n in z.namelist() if n.lower().endswith(".csv"))) as raw:
        header = raw.readline().decode("utf-8-sig").strip().split(";")
        kept = (line.decode("utf-8", "replace") for line in raw if b"KM" in line)
        for r in csv.DictReader(kept, fieldnames=header, delimiter=";"):
            street = " ".join(r[k] or "" for k in ("NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR"))
            roads = {f"{uf}-{int(n):03d}" for n in road.findall(street)}
            if len(roads) != 1 or not r["LATITUDE"]:
                continue
            said = _said(r["NUM_ENDERECO"] or "", r["DSC_MODIFICADOR"] or "",
                         f"{r['NOM_COMP_ELEM1'] or ''} {r['VAL_COMP_ELEM1'] or ''}", street)
            if said is not None:
                # 4 casas (~10 m): as casas do mesmo portão são um endereço só
                place = (round(float(r["LATITUDE"]), 4), round(float(r["LONGITUDE"]), 4))
                out.add(Address(roads.pop(), said, place))
    return sorted(out)
