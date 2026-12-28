"""Os endereços por quadra do Distrito Federal, pelo CNEFE do Censo 2022 (D19).

No DF quase ninguém mora numa rua com número: o endereço é "SQS 111 Bloco D" ou "QR 425 Conjunto 1, Lote 14". O CNEFE
escreve isso no nome do logradouro, com o tipo EDF, e dá a coordenada de cada porta; o OpenStreetMap só tem uma parte.

- **O nome** (`read_name`): as abreviações por extenso ("QNL 12 BL C" -> "QNL 12 Bloco C"), sem o que o recenseador pôs
  a mais ("SETOR L NORTE QNL 12", "... COMERCIO"). Sem quadra, conjunto, bloco... com número ou letra, não é daqui.
- **O registro.** Um por nome e localidade ("Quadra 1 Conjunto D" existe em várias), com MIN_ADDRESSES portas ou mais,
  no ponto da porta mais central. Espalhado por mais de SPREAD_M, o nome é de lugares diferentes: fica de fora.
- **O lote** vira a escada de números da rua (cnefe.ladder), como o número da casa: "qr 425 conjunto 1, 14".
- **O que o mapa já tem** com o mesmo nome, a até SAME_M, não se repete: a rua dele só ganha os lotes. O bairro ou o
  ponto de mesmo nome ("CSB 9" é um restaurante) não leva escada: a quadra que tem lotes entra ao lado dele.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Mapping, Optional, Tuple

import numpy as np

from . import cnefe, geo
from .records import Item, order_key
from .postal_table import Accents
from .search_rules import ABBREVIATIONS
from .text import fold

STATES = ("DF",)
KIND = "address=block"
MIN_ADDRESSES = 5
SAME_M = 500.0
SPREAD_M = 600.0
MAX_LOT = 999

# O que divide o chão no DF e leva número ou letra depois. A quadra com sigla ("QNL 12") é _CODE.
_DIVISIONS = {"quadra", "conjunto", "bloco", "chacara", "modulo", "lote", "trecho", "etapa", "condominio"}
_SHORT = {"q": "quadra", "qdra": "quadra", "cj": "conjunto", "cjto": "conjunto", "conjto": "conjunto", "ch": "chacara",
          "mod": "modulo", "md": "modulo", "tr": "trecho"}
# SQS, SQN, CLS, QNL, QR, QI, QE, SHIS, SCRN...: a sigla de uma quadra, com o número logo depois
_CODE = re.compile(r"(?:S[A-Z]{1,5}|Q[A-Z]{1,3}|C[A-Z]{1,4}|A[EDC]|EQ[A-Z]{0,3})")
_WORDS_NOT_CODES = {"SETOR", "SAO", "SUL", "CASA", "QD", "COND", "CONJ", "CHAC", "SANTA", "SITIO", "CJ", "CH",
                    "SOL", "SEM"}
# O setor que o recenseador pôs antes da sigla: "SETOR L NORTE QNL 12", "QUADRA QN 12B", "SETOR B SUL CSB 07"
_LEAD = re.compile(r"^(?:SETOR|QUADRA|Q)\s(?:\S+\s){0,3}?(?=(?:Q[A-Z]{1,3}|CS[A-Z]|S[HCQ][A-Z]{1,3}|EQ[A-Z]*)\s\d)")
_TAIL = re.compile(r"\s(?:COMERCIO|COMERCIAL|RESIDENCIA|RESIDENCIAL|SN|S N)$")
_VAGUE = re.compile(r"\b(?:ENTRE|FRENTE|LADO|ESQUINA|PROXIMO|FUNDOS|ATRAS|ACESSO|INVASAO)\b")
_DIVISION_ACCENTS = {"chacara": "Chácara", "modulo": "Módulo", "condominio": "Condomínio"}
# Siglas de setor que têm vogal; sem vogal nenhuma ("SHPS"), a palavra curta é sempre sigla
_SECTORS = {"SOE", "SCE", "SRES", "QELC", "SHA", "SHIS", "SHIN", "SMAS", "SGAS", "SGAN", "SIA", "SOF", "SAAN", "SCIA",
            "SEPS", "SEPN", "ADE", "SHCES", "SAI", "SMSE", "SLE", "SOFN", "SOFS", "SSU", "SIG", "AR", "AE"}
_SMALL = {"de", "da", "do", "das", "dos", "e"}


def _word(word: str, before: str, following: str) -> str:
    low = word.lower()
    if low == "q" and following[:1].isdigit():
        return "Quadra"
    if any(c.isdigit() for c in word):
        return (word.lstrip("0") or "0") if word.isdigit() else word
    full = _SHORT.get(low) or ABBREVIATIONS.get(low, low)
    if len(word) == 1:
        after_name = before.lower()
        leads = _SHORT.get(after_name) or ABBREVIATIONS.get(after_name, after_name)
        return low if low in _SMALL and leads not in _DIVISIONS else word
    if low in _SMALL:
        return low
    sector = word in _SECTORS or (len(word) <= 6 and not set(word) & set("AEIOU") and full == low)
    if sector or (following[:1].isdigit() and _CODE.fullmatch(word) and word not in _WORDS_NOT_CODES):
        return word
    return _DIVISION_ACCENTS.get(full, full.capitalize())


def read_name(raw: str) -> Optional[str]:
    """'SETOR L NORTE QNL 12 BL C' -> 'QNL 12 Bloco C'; None se o nome não é de uma quadra, um conjunto, um bloco..."""
    text = " ".join(re.sub(r"[^0-9A-Z ]", " ", raw.upper()).split())
    if not text or _VAGUE.search(text):
        return None
    text = _TAIL.sub("", _LEAD.sub("", text))
    words = text.split()
    nexts = [*words[1:], ""]
    out = [_word(w, b, n) for w, b, n in zip(words, ["", *words], nexts)]
    named = any(fold(w) in _DIVISIONS and (n[:1].isdigit() or 0 < len(n) <= 2) for w, n in zip(out, nexts))
    code = any(n[:1].isdigit() and _CODE.fullmatch(w) and w not in _WORDS_NOT_CODES for w, n in zip(words, nexts))
    return " ".join(out) if named or code else None


def _key(name: str) -> str:
    """O nome para comparar com o do mapa: "QNM 36 - Conjunto K" e "QNM 36 Conjunto K" são o mesmo."""
    words = (_SHORT.get(w) or ABBREVIATIONS.get(w, w) for w in fold(name).split())
    return " ".join(w.lstrip("0") or "0" if w.isdigit() else w for w in words)


def _lot(row: Mapping[str, str]) -> int:
    """O número da porta: o do endereço ou, sem ele, o do lote ou da casa; 0 sem nenhum que seja só número."""
    units = {row.get(f"NOM_COMP_ELEM{i}") or "": (row.get(f"VAL_COMP_ELEM{i}") or "").strip() for i in range(1, 6)}
    for value in ((row.get("NUM_ENDERECO") or "").strip(), units.get("LOTE", ""), units.get("CASA", "")):
        if value.isdecimal() and 0 < int(value) <= MAX_LOT:
            return int(value)
    return 0


@dataclass
class Block:
    municipality: str
    name: str
    lat: float
    lng: float
    locality: str
    lots: List[Tuple[int, float, float]]


@dataclass
class Count:
    added: int = 0       # registros novos
    known: int = 0       # o mapa já tinha
    scattered: int = 0   # nome de lugares diferentes, de fora


def _rows(path: Path) -> Iterator[Mapping[str, str]]:
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.filename.lower().endswith(".csv"):
                with z.open(info) as raw:
                    yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""),
                                              delimiter=";")


def read(path: Path, count: Count) -> List[Block]:
    """As quadras, os conjuntos e os blocos do arquivo de uma UF, em ordem de município, nome e localidade."""
    names: Dict[str, Optional[str]] = {}
    doors: Dict[Tuple[str, str, str], List[Tuple[int, float, float]]] = {}
    for r in _rows(path):
        if r.get("NOM_TIPO_SEGLOGR") not in ("EDF", "QUADRA", "CONJUNTO") or r.get("NV_GEO_COORD") not in ("1", "2"):
            continue
        kind = "" if r["NOM_TIPO_SEGLOGR"] == "EDF" else r["NOM_TIPO_SEGLOGR"]
        raw = " ".join(x for x in (kind, r.get("NOM_TITULO_SEGLOGR"), r.get("NOM_SEGLOGR")) if x)
        if raw not in names:
            names[raw] = read_name(raw)
        name = names[raw]
        if name is None:
            continue
        try:
            at = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except (TypeError, ValueError):
            continue
        doors.setdefault((r["COD_MUNICIPIO"], name, r.get("DSC_LOCALIDADE") or ""), []).append((_lot(r), *at))
    out = []
    for (municipality, name, locality), found in sorted(doors.items()):
        if len(found) < MIN_ADDRESSES:
            continue
        points = np.array([d[1:] for d in found])
        middle = np.median(points, axis=0)
        far = np.array([geo.dist_m(la, lo, *middle) for la, lo in points])
        if np.percentile(far, 80) > SPREAD_M:
            count.scattered += 1
            continue
        lat, lng = points[int(np.argmin(far))]
        lots = [d for d, m in zip(found, far) if d[0] and m <= SPREAD_M]
        out.append(Block(municipality, name, float(lat), float(lng), locality, lots))
    return out


def _accented(name: str, accents: Accents) -> str:
    """Os acentos que as outras palavras do pacote têm; as siglas ("SHIGS") e o que tem número ficam como estão."""
    return " ".join(w if w.isupper() or any(c.isdigit() for c in w) else a
                    for w, a in zip(name.split(), accents(name).split()))


def add(items: List[Item], blocks: List[Block], count: Count) -> None:
    """Junta as quadras aos registros da UF: as que o mapa já tem só ganham os lotes, na rua ainda sem número."""
    known: Dict[Tuple[str, str], List[Item]] = {}
    for it in items:
        if it.name:
            known.setdefault((it.municipality, _key(it.name)), []).append(it)
    accents = Accents(it.name for it in items)
    for b in blocks:
        same = [it for it in known.get((b.municipality, _key(b.name)), [])
                if geo.dist_m(it.lat, it.lng, b.lat, b.lng) <= SAME_M]
        ladder = cnefe.ladder(b.lots) if b.lots else []
        street = min((it for it in same if it.cls == "street"),
                     key=lambda it: geo.dist_m(it.lat, it.lng, b.lat, b.lng), default=None)
        if street is not None and not len(street.numbers):
            street.numbers.extend(ladder)
        # o bairro ou o ponto com o nome da quadra não tem escada: com lotes, ela entra ao lado dele
        if street is not None or (same and not ladder):
            if street is not None and b.locality and fold(b.locality) not in fold(street.name):
                street.aliases.append(b.locality.capitalize())
            count.known += 1
            continue
        new = Item("street", KIND, _accented(b.name, accents), b.municipality, b.lat, b.lng)
        if b.locality:
            new.aliases.append(b.locality.capitalize())     # "qr 305 conjunto 1 samambaia sul"
        new.numbers.extend(ladder)
        items.append(new)
        known.setdefault((b.municipality, _key(b.name)), []).append(new)
        count.added += 1
    items.sort(key=order_key)
