"""As cópias versionadas das fontes que não respondem aos executores do GitHub Actions (desde 2026-11-04 o IBGE; o
DNIT e a ANAC na sonda de 2026-11-10; a ANTT na tarde do mesmo dia): a geração usa só as cópias
(sources._versioned_copy), conferidas pelo sha256 do config. `refresh` as baixa de novo de uma conexão que alcança as
fontes (scripts/update_copies.py), confere cada uma como a geração conferia o download e grava em gzip sem data no
cabeçalho (os mesmos bytes para o mesmo conteúdo); depois, os sha256 novos vão para o config à mão (a cópia nova muda
o resultado da geração). `stale` avisa quando uma cópia passa de STALE_DAYS dias, sem travar nada: as fontes mudam
pouco (a malha uma vez por ano, o SNV algumas vezes por ano), mas não devem ficar esquecidas. O aviso sai no
relatorio.json e no log do Actions, nas notas da release (publishing.release_notes) e na issue "Cópias para renovar"
(alert.copies_outcome), que não depende de haver geração. `renew_by` diz até que dia as cópias de agora valem.

Os marcos das rodovias estaduais se renovam à parte (`refresh_state_roads`, com --state-roads no script): são quatro
arquivos de três órgãos, e um deles fora do ar não deve segurar os outros.

| Cópia | Fonte | Conteúdo |
|---|---|---|
| `ibge_malha_municipios.json.gz` | API de malhas do IBGE | A malha municipal, como a API devolve |
| `ibge_municipios.json.gz` | API de localidades do IBGE | A lista dos municípios, como a API devolve |
| `dnit_snv_marcos.json.gz` | WFS do SNV do DNIT | Os marcos de km já calculados (snv.markers_json; o SNV, 128 MB) |
| `anac_aerodromos_publicos.json.gz`, `..._privados.json.gz` | Dados abertos da ANAC | As listas, como a ANAC publica |
| `antt_postos_prf.json.gz` | Dados abertos da ANTT | Os postos da PRF, como a ANTT publica |
| `rodovias_estaduais_marcos.json.gz` | DER-SP, Artesp, GOINFRA, CNEFE | Os marcos já calculados (state_roads.py) |

No topo, só a stdlib e o config: o workflow vigia usa `stale` no python3 da máquina, sem as dependências do gerador (os
módulos das fontes são importados dentro de `refresh`).
"""
from __future__ import annotations

import functools
import gzip
import hashlib
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple, TypeVar

from . import config

# Cópia mais velha que isso (em dias) entra no aviso: quatro meses, três renovações por ano (até 2026-12 eram 180).
STALE_DAYS = 120

# (constante da data no config, de que é a cópia)
DATES = (("IBGE_COPIES_DATE", "da malha e da lista de municípios do IBGE"),
         ("SNV_COPY_DATE", "dos marcos de km do SNV do DNIT"),
         ("ANAC_COPIES_DATE", "das listas de aeródromos da ANAC"),
         ("PRF_COPY_DATE", "da lista de postos da PRF da ANTT"),
         ("STATE_ROADS_COPY_DATE", "dos marcos de km das rodovias estaduais"))
# A que se renova à parte: a data e o sha256 dela no config, e a opção do script.
STATE_ROADS = ("STATE_ROADS_COPY_DATE", "STATE_ROADS_COPY_SHA256", "--state-roads")

T = TypeVar("T")


def stale(today: str, max_days: int = STALE_DAYS) -> List[str]:
    """Um aviso para cada cópia com mais de `max_days` dias em `today` (AAAA-MM-DD); vazio se todas estão em dia."""
    out = []
    for constant, label in DATES:
        day = getattr(config, constant)
        age = (date.fromisoformat(today) - date.fromisoformat(day)).days
        if age > max_days:
            option = f" {STATE_ROADS[2]}" if constant == STATE_ROADS[0] else ""
            out.append(f"a cópia {label} é de {day} ({age} dias): renovar com python scripts/update_copies.py{option} "
                       "de uma conexão no Brasil")
    return out


def renew_by(max_days: int = STALE_DAYS, renewed: Optional[Dict[str, str]] = None) -> str:
    """O último dia (AAAA-MM-DD) em que nenhuma cópia passa de `max_days` dias: a data da mais velha mais o limite. É a
    data da próxima renovação que o README do gerador diz. `renewed` traz as datas novas que ainda não estão no
    config (new_dates)."""
    days = {constant: getattr(config, constant) for constant, _ in DATES}
    oldest = min(date.fromisoformat(day) for day in {**days, **(renewed or {})}.values())
    return (oldest + timedelta(days=max_days)).isoformat()


def new_dates(found: Dict[str, str], today: str) -> Dict[str, str]:
    """{constante da data no config: `today`} das cópias que `refresh` ou `refresh_state_roads` acabou de trocar."""
    roads = STATE_ROADS[1] in found
    return {constant: today for constant, _ in DATES if (constant == STATE_ROADS[0]) == roads}


def config_lines(found: Dict[str, str], today: str) -> List[str]:
    """As linhas para o sabia/config.py depois de uma renovação: os sha256 e as datas das cópias trocadas."""
    return [f'{constant} = "{value}"' for constant, value in [*sorted(found.items()), *new_dates(found, today).items()]]


def write_copy(body: bytes, path: Path) -> str:
    """Grava `body` em gzip (nível 9, sem data nem nome no cabeçalho) e devolve o sha256 do conteúdo."""
    path.write_bytes(gzip.compress(body, compresslevel=9, mtime=0))
    return hashlib.sha256(body).hexdigest()


def _save(dest: Path, bodies: Sequence[Tuple[str, str, bytes]]) -> Dict[str, str]:
    """Grava as cópias, (constante do sha256, arquivo, conteúdo), em `dest`, depois de todas prontas."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = {constant: write_copy(body, Path(tmp) / name) for constant, name, body in bodies}
        for _, name, _ in bodies:
            shutil.move(str(Path(tmp) / name), str(dest / name))
    return out


def _checked_markers(body: bytes, problem: Callable[[Path], Optional[str]], label: str) -> bytes:
    """Os marcos já calculados, conferidos como a geração vai conferir a cópia."""
    with tempfile.TemporaryDirectory() as tmp:
        check = Path(tmp) / "marcos.json"
        check.write_bytes(body)
        found = problem(check)
    if found is not None:
        raise RuntimeError(f"os marcos {label} não servem ({found})")
    return body


def refresh(dest: Path, today: str) -> Dict[str, str]:
    """Baixa e confere as cinco fontes e grava as cópias em `dest` só se todas passarem. Devolve {nome da constante
    do sha256 no config: sha256}. Baixa mesmo com o arquivo em data/raw: ali está a cópia de antes, da geração."""
    from . import anac, prf, snv, sources  # aqui: pedem as dependências do gerador (osmium, shapely)
    fetch = functools.partial(sources._checked_download, fresh=True)
    bodies: List[Tuple[str, str, bytes]] = []  # (constante, arquivo da cópia, conteúdo)
    mesh = fetch(config.IBGE_MESH_URL, sources.MESH_FILE, sources.mesh_problem, "a malha municipal")
    bodies.append(("IBGE_MESH_COPY_SHA256", config.IBGE_MESH_COPY.name, mesh.read_bytes()))
    names = fetch(config.IBGE_NAMES_URL, sources.NAMES_FILE, sources.names_problem, "a lista de municípios")
    bodies.append(("IBGE_NAMES_COPY_SHA256", config.IBGE_NAMES_COPY.name, names.read_bytes()))
    raw_snv = fetch(snv.url(today), "dnit_snv.json", snv.problem, "a malha do SNV", "dnit", "do DNIT")
    version, day = snv.version(raw_snv)
    bodies.append(("SNV_COPY_SHA256", config.SNV_COPY.name, _checked_markers(
        snv.markers_json(snv.markers(snv.load(raw_snv)), version, day), snv.markers_problem, f"do SNV {version}")))
    for constant, url, name, copy, minimum, label in (
            ("ANAC_PUBLIC_COPY_SHA256", config.ANAC_PUBLIC_URL, sources.ANAC_PUBLIC_FILE, config.ANAC_PUBLIC_COPY,
             anac.MIN_PUBLIC, "a lista de aeródromos públicos"),
            ("ANAC_PRIVATE_COPY_SHA256", config.ANAC_PRIVATE_URL, sources.ANAC_PRIVATE_FILE, config.ANAC_PRIVATE_COPY,
             anac.MIN_PRIVATE, "a lista de aeródromos privados")):
        path = fetch(url, name, functools.partial(anac.problem, minimum=minimum), label, "anac", "da ANAC")
        bodies.append((constant, copy.name, path.read_bytes()))
    path = fetch(config.PRF_URL, sources.PRF_FILE, prf.problem, "a lista de postos da PRF", "antt", "da ANTT")
    bodies.append(("PRF_COPY_SHA256", config.PRF_COPY.name, path.read_bytes()))
    return _save(dest, bodies)


def _fetch_rows(url: str, name: str, read: Callable[[Path], List[T]], minimum: int, label: str, origin: str
                ) -> Tuple[List[T], str]:
    """(o que `read` tira do arquivo, a data da fonte): baixa e confere, com `minimum` linhas ou mais."""
    from . import sources
    rows: List[T] = []

    def problem(path: Path) -> Optional[str]:
        try:
            rows[:] = read(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile, ET.ParseError) as e:
            return f"não deu para ler ({e.__class__.__name__}: {e})"
        return None if len(rows) >= minimum else f"só {len(rows)} linhas que servem (mínimo {minimum})"
    sources._checked_download(url, name, problem, label, "rodovias", origin, fresh=True)
    return rows, str((sources.source_record(name) or {})["date"])


def refresh_state_roads(dest: Path) -> Dict[str, str]:
    """Refaz os marcos das rodovias estaduais (state_roads.py) das malhas e das placas de agora e do CNEFE de Goiás, e
    grava a cópia em `dest` se eles passarem na conferência. A versão da cópia é a data das duas malhas. Devolve
    {nome da constante do sha256 no config: sha256}."""
    from . import snv, sources, state_roads
    sp, sp_day = _fetch_rows(config.STATE_ROADS_SP_URL, "der_sp_malha.kmz", state_roads.sp_roads, 3000,
                             "a malha das rodovias de São Paulo", "do DER-SP")
    signs, _ = _fetch_rows(config.STATE_ROADS_SP_SIGNS_URL, "der_sp_placas.xlsx", state_roads.sp_signs, 200_000,
                           "a lista de placas de São Paulo", "do DER-SP")
    posts, _ = _fetch_rows(config.STATE_ROADS_SP_MARKERS_URL, "artesp_marcos.geojson", state_roads.artesp_markers,
                           6000, "a lista de marcos das concessões de São Paulo", "da Artesp")
    go, go_day = _fetch_rows(config.STATE_ROADS_GO_URL, "goinfra_malha.kmz", state_roads.go_roads, 1500,
                             "a malha das rodovias de Goiás", "da GOINFRA")
    addresses = state_roads.census_addresses(sources.cnefe_files(["GO"])[0], "GO")
    found = {"SP": state_roads.sign_markers(sp, signs + posts), "GO": state_roads.census_markers(go, addresses)}
    for uf, roads in (("SP", sp), ("GO", go)):
        print(f"[rodovias] {uf}: {len(found[uf])} marcos, de {state_roads.whole_kms(roads)} km da malha")
    body = snv.markers_json(found["SP"] + found["GO"], f"SP {sp_day}, GO {go_day}", max(sp_day, go_day))
    return _save(dest, [(STATE_ROADS[1], config.STATE_ROADS_COPY.name,
                         _checked_markers(body, state_roads.problem, "das rodovias estaduais"))])
