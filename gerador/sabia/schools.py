"""Escolas do INEP: as que o mapa não tem, e o nome oficial das que ele tem abreviado ou só como "Escola Municipal".

- **Fonte.** O Catálogo de Escolas do INEP (Censo Escolar 2025), no arquivo que o pacote geobr, do Ipea, publica no
  GitHub (config.SCHOOLS_URL): uma linha por escola, com a rede, se está ativa, o ponto do cadastro e o endereço dela
  geocodificado pelo CNEFE. O site do INEP só entrega o Catálogo por um painel, sem arquivo para baixar.
- **Repetir é pior que faltar.** Os nomes do cadastro e do mapa raramente são iguais ("EMEF ANTONIO COUTINHO" e "Escola
  Antônio Coutinho Oliveira"). Cada escola do cadastro, até as fechadas, é casada com no máximo um registro do pacote:
  o mais perto, a até NAME_M, em que as palavras próprias do nome de um estão todas no do outro. A que sobra só entra se
  o nome ou o código provar que é outra (`decide`):
    - nenhum registro do município com o nome dela, a não ser o de outra escola do cadastro, a até SAME_M;
    - nenhuma escola a até BESIDE_M, nem uma com palavra em comum a até SAME_M, a não ser que ela já seja outra do
      cadastro.
- **O ponto.** Fica de fora a escola sem ponto, com o ponto em outro município, a mais de ADDRESS_M do endereço dela, ou
  no mesmo ponto de outras duas ou mais (é o da prefeitura).
- **O nome** sai arrumado (school_names.py) e com os acentos do pacote. As palavras da rede que faltam nele ("escola
  municipal", numa EMEF) vão para o índice da busca.

As medições estão em docs/DECISOES.md.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from . import config, geo, school_names
from .merge import MAX_ALIASES, _Grid
from .municipalities import MunicipalityIndex
from .postal_table import Accents
from .records import Item, order_key
from .search_rules import ABBREVIATIONS
from .text import fold

KIND = "amenity=school"
ORIGIN = "inep"
# Menos escolas ativas com ponto que isto no país é arquivo quebrado (2025: 145.734).
MIN_SCHOOLS = 130_000

NAME_M = 3000.0      # um registro com o nome da escola a até isto é ela
SAME_M = 500.0       # o ponto do cadastro e o do mapa da mesma escola: 95% a até isto
BESIDE_M = 100.0     # o que está a até isto, sem outra explicação, é ela com outro nome
ADDRESS_M = 5000.0   # do ponto ao endereço: mais que isto é ponto errado
ADDRESS_ERROR_M = 1000.0   # o endereço que não acha a rua nem isto não serve de prova
STACK = 3            # escolas no mesmo ponto
ADDRESSES = ("numero", "numero_aproximado", "logradouro", "cep")

COLUMNS = ["code_muni", "code_school", "name_school", "abbrev_state", "tp_dependencia", "tp_situacao_funcionamento",
           "lat_inep", "lon_inep", "lat_geocodebr", "lon_geocodebr", "precisao_geocodebr", "desvio_metros_geocodebr"]
ACTIVE = 1

# Os tipos de registro que podem ser uma escola do cadastro.
TEACHING = {"amenity=school", "amenity=kindergarten", "amenity=childcare", "amenity=college", "amenity=university",
            "amenity=prep_school", "office=educational_institution", "overture=education", "overture=preschool",
            "overture=day_care_preschool", "overture=child_care_and_day_care", "overture=middle_school",
            "overture=vocational_and_technical_school", "overture=specialty_school", "overture=religious_school",
            "overture=educational_service", "overture=montessori_school", "overture=adult_education_center"}
# As palavras que não dizem qual é a escola.
GENERIC = {fold(w) for w in school_names.ACRONYMS} | set("""
    a o e as os de da do das dos em com para i ii iii iv 1 2 grau
    escola escolas escolar escolinha colegio centro creche pre pro unidade unid uni nucleo instituto inst grupo classe
    educandario externato casa sede polo anexo jardim infancia municipal mun mul estadual est federal particular part
    educacao educacional educativo educ ed ensino ens infantil inf fundamental fund fun medio med basica basico integral
    tempo periodo comunitaria campo especial profissional tecnico tecnica rural indigena quilombola integrada reunida
    isolada associacao pais amigos excepcionais professor professora doutor doutora padre dom dona coronel militar
    militarizada policia civico cidada conveniada conv direto diret indireto indir eireli ltda me""".split())
# O começo do nome de uma escola que o mapa diz ser outra coisa.
_BY_NAME = re.compile(r"(?:escola|escolinha|colegio|creche|educandario|apae|cmei|cemei|emei|emef|emeb|umei|eeef|eeem"
                      r"|eef|eeb|eei|e m|e e)\b")
# Um nome só com estas palavras não diz qual é a escola, e ganha o do cadastro.
_PLAIN = set("""escola escolar escolinha colegio creche centro unidade grupo nucleo pre municipal estadual publica
    educacao ensino infantil fundamental medio basica basico rural indigena militar integral tempo primeiro grau
    cmei cemei cei emei emef emeb umei de da do e em""".split())
# O que o cadastro conta como escola e não é um lugar aonde se vai pelo nome: a turma dentro de presídio ou de unidade
# de internação, a "unidade descentralizada" da educação de adultos de Santa Catarina ("UD DE CALMON") e o centro de
# línguas numa escola estadual de São Paulo ("CEL JTO A EE ..."), que funcionam em prédio de outra escola.
_LOCKED = re.compile(r"PENITENCIARI|PRISIONAL|DETENCAO|RESSOCIALIZACAO|SOCIO-? ?EDUC|CADEIA PUB|^PRESIDIO")
_HOSTED = re.compile(r"^UD |^CEL JTO ")


@dataclass
class School:
    name: str           # como no cadastro
    kind: str           # o tipo dela por extenso (school_names.arrange)
    network: int
    municipality: str
    lat: float
    lng: float
    active: bool
    placed: bool        # o ponto não contradiz o endereço nem é o de outras escolas
    words: FrozenSet[str]


@dataclass
class Stats:
    added: int = 0
    known: int = 0      # já estavam no pacote
    named: int = 0      # registros que só diziam o tipo ("Escola Municipal") e ganharam o nome
    aliased: int = 0    # registros que ganharam o nome oficial no índice da busca
    left_out: Counter = field(default_factory=Counter)


def problem(path: Path) -> Optional[str]:
    """O que há de errado com o arquivo das escolas, ou None se ele tem o país inteiro."""
    import pyarrow
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    try:
        found = pq.ParquetFile(path)
        missing = [c for c in COLUMNS if c not in found.schema_arrow.names]
        if missing:
            return f"faltam as colunas {', '.join(missing)}"
        table = found.read(["abbrev_state", "tp_situacao_funcionamento", "lat_inep"])
    except (OSError, pyarrow.ArrowException) as e:
        return f"não é um parquet legível ({e.__class__.__name__})"
    table = table.filter(pc.and_(pc.equal(table["tp_situacao_funcionamento"], ACTIVE), pc.is_valid(table["lat_inep"])))
    absent = sorted(set(config.STATES) - set(table["abbrev_state"].to_pylist()))
    if absent:
        return f"faltam as UFs {', '.join(absent)}"
    if len(table) < MIN_SCHOOLS:
        return f"só {len(table)} escolas ativas com ponto (mínimo {MIN_SCHOOLS})"
    return None


def own_words(name: str) -> FrozenSet[str]:
    """As palavras do nome que dizem qual é a escola: "EMEF Dr. João Silva" -> {"joao", "silva"}."""
    words = (ABBREVIATIONS.get(w, w) for w in fold(name).split())
    return frozenset(w for w in words if len(w) > 1 and w not in GENERIC)


def load(path: Path, uf: str) -> List[School]:
    """As escolas do estado com ponto no cadastro, ativas ou não, na ordem do código."""
    import pyarrow.parquet as pq
    rows = pq.read_table(path, columns=COLUMNS, filters=[("abbrev_state", "=", uf)]).to_pylist()
    rows = sorted((r for r in rows if r["lat_inep"] is not None and any(c.isalpha() for c in r["name_school"] or "")),
                  key=lambda r: r["code_school"])
    spots = Counter((round(r["lat_inep"], 5), round(r["lon_inep"], 5)) for r in rows
                    if r["tp_situacao_funcionamento"] == ACTIVE)
    out = []
    for r in rows:
        lat, lng = float(r["lat_inep"]), float(r["lon_inep"])
        placed = spots[round(lat, 5), round(lng, 5)] < STACK
        if r["precisao_geocodebr"] in ADDRESSES and (r["desvio_metros_geocodebr"] or 1e9) <= ADDRESS_ERROR_M:
            placed = placed and geo.dist_m(lat, lng, r["lat_geocodebr"], r["lon_geocodebr"]) <= ADDRESS_M
        network = int(r["tp_dependencia"] or 0)
        kind, name = school_names.arrange(r["name_school"], uf, network)
        out.append(School(r["name_school"], kind, network, str(int(r["code_muni"])), lat, lng,
                          r["tp_situacao_funcionamento"] == ACTIVE, placed, own_words(f"{kind} {name}")))
    return out


def _is_school(item: Item) -> bool:
    """Um registro que pode ser uma escola do cadastro: pelo tipo ou, com o tipo errado (a creche que a Overture diz ser
    "home_service"), pelo nome."""
    return item.cls == "poi" and (item.kind.split(";")[0] in TEACHING or _BY_NAME.match(fold(item.name)) is not None)


def _fits(record: Item, school: School) -> bool:
    """Um registro que só diz o tipo pode ser esta escola: "Escola Municipal" não é a do estado, nem "Creche" um
    colégio."""
    words = set(fold(record.name).split())
    if not words <= _PLAIN or "municipal" in words and school.network != school_names.CITY \
            or "estadual" in words and school.network != school_names.STATE \
            or "militar" in words and "MILITAR" not in school.name:
        return False
    if words & {"creche", "infantil", "cmei", "cemei", "cei", "emei"}:
        return re.search(r"CRECHE|INFANTIL|INFANCIA|EI\b|EIM\b|\bEDI\b", school.kind) is not None
    return True


class _Names:
    """Os registros achados pelas palavras próprias: os que têm todas as de uma escola, ou só palavras dela."""

    def __init__(self, words: Sequence[FrozenSet[str]]) -> None:
        self.words = words
        count = Counter(w for own in words for w in own)
        self._rarity = lambda own: min(own, key=lambda w: (count[w], w))
        self._with: Dict[str, List[int]] = defaultdict(list)
        self._rarest: Dict[str, List[int]] = defaultdict(list)
        for j, own in enumerate(words):
            for w in own:
                self._with[w].append(j)
            if own:
                self._rarest[self._rarity(own)].append(j)

    def same(self, own: FrozenSet[str]) -> List[int]:
        if not own:
            return []
        found = {j for w in own for j in self._rarest[w] if self.words[j] <= own}
        return sorted(found | {j for j in self._with[self._rarity(own)] if own <= self.words[j]})


@dataclass
class Decision:
    """O que fazer com as escolas de um estado: as que entram, e o nome para os registros do pacote (posições)."""
    new: List[int]
    names: Dict[int, int]       # registro -> a escola que dá o nome a ele
    aliases: Dict[int, int]     # registro -> a escola que dá a ele o nome oficial, no índice
    known: int
    left_out: Counter


def decide(schools: Sequence[School], records: Sequence[Item]) -> Decision:
    """As regras do começo do módulo. `records`: os registros do estado que podem ser escolas (`_is_school`)."""
    words = [own_words(r.name) for r in records]
    names = _Names(words)
    same = [names.same(s.words) for s in schools]

    def distance(i: int, j: int) -> float:
        return geo.dist_m(schools[i].lat, schools[i].lng, records[j].lat, records[j].lng)

    # um registro para cada escola, as ativas primeiro, do par mais perto para o mais longe
    pairs = sorted((not schools[i].active, d, i, j) for i, found in enumerate(same) for j in found
                   for d in (distance(i, j),) if d <= NAME_M)
    match: Dict[int, int] = {}
    owner: Dict[int, float] = {}    # registro -> a distância da escola que ele é
    for _, d, i, j in pairs:
        if i not in match and j not in owner:
            match[i], owner[j] = j, d

    def free(j: int) -> bool:
        return owner.get(j, SAME_M + 1) > SAME_M

    grid: _Grid = _Grid(SAME_M)
    position = {id(r): j for j, r in enumerate(records)}
    for r in records:
        if r.kind.split(";")[0] in TEACHING:
            grid.put(r)
    out = Decision([], {}, {}, sum(s.active and i in match for i, s in enumerate(schools)), Counter())
    out.aliases = {j: i for i, j in match.items() if schools[i].active and owner[j] <= SAME_M
                   and not schools[i].words <= words[j]}
    unnamed: List[Tuple[float, int, int]] = []
    waiting = []
    for i, s in enumerate(schools):
        if not s.active or i in match:
            continue
        near = sorted((d, j) for r in grid.near(s.lat, s.lng) for j in (position[id(r)],)
                      for d in (distance(i, j),) if d <= SAME_M and free(j))
        beside = [j for d, j in near if d <= BESIDE_M]
        twins = [j for j in same[i] if records[j].municipality == s.municipality]
        if _LOCKED.search(s.name):
            out.left_out["em presídio ou unidade de internação"] += 1
        elif _HOSTED.search(s.name):
            out.left_out["dentro de outra escola"] += 1
        elif not s.placed:
            out.left_out["com o ponto errado"] += 1
        elif not s.words:
            out.left_out["sem nome próprio"] += 1
        elif any(free(j) or distance(i, j) <= SAME_M for j in twins):
            out.left_out["com o nome de uma que já está no município"] += 1
        elif beside and all(not words[j] and _fits(records[j], s) for j in beside):
            unnamed.append((distance(i, beside[0]), i, beside[0]))
        elif beside:
            out.left_out[f"a até {BESIDE_M:.0f} m de outra"] += 1
        elif any(s.words & words[j] for _, j in near):
            out.left_out[f"com palavra em comum com outra a até {SAME_M:.0f} m"] += 1
        else:
            waiting.append(i)
    for _, i, j in sorted(unnamed):
        if j in out.names:
            out.left_out[f"a até {BESIDE_M:.0f} m de outra"] += 1
        else:
            out.names[j] = i
    spots: Dict[FrozenSet[str], List[int]] = defaultdict(list)
    for i in waiting:
        s = schools[i]
        if any(geo.dist_m(s.lat, s.lng, schools[k].lat, schools[k].lng) <= SAME_M for k in spots[s.words]):
            out.left_out["repetidas no cadastro"] += 1
            continue
        spots[s.words].append(i)
        out.new.append(i)
    return out


def add(items: Dict[str, List[Item]], path: Path, index: MunicipalityIndex, states: Sequence[str]) -> Stats:
    """Junta as escolas do INEP aos registros dos estados pedidos (`decide`), um estado de cada vez."""
    stats = Stats()
    for uf in states:
        schools = load(path, uf)
        codes = index.locate([s.lat for s in schools], [s.lng for s in schools])
        for s, code in zip(schools, codes):
            s.placed = s.placed and code == s.municipality
        found = items.setdefault(uf, [])
        records = [it for it in found if _is_school(it)]
        choice = decide(schools, records)
        accents = Accents(it.name for it in found)

        def shown(i: int) -> str:
            return school_names.display(schools[i].name, uf, schools[i].network, accents)

        for j, i in {**choice.aliases, **choice.names}.items():
            name, record = shown(i), records[j]
            if j in choice.names:
                record.name = name
                stats.named += 1
                name = school_names.search_words(name, schools[i].network)
            else:
                stats.aliased += 1
            if name and len(record.aliases) < MAX_ALIASES:
                record.aliases.append(name)
        for i in choice.new:
            s, name = schools[i], shown(i)
            extra = school_names.search_words(name, s.network)
            found.append(Item("poi", KIND, name, s.municipality, s.lat, s.lng, aliases=[extra] if extra else [],
                              origin=ORIGIN))
        found.sort(key=order_key)
        stats.added += len(choice.new)
        stats.known += choice.known
        stats.left_out.update(choice.left_out)
    return stats


def left_out_text(left_out: Mapping[str, int]) -> str:
    return ", ".join(f"{n} {reason}" for reason, n in sorted(left_out.items(), key=lambda kv: (-kv[1], kv[0])))
