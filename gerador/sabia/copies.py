"""As cópias versionadas das fontes que não respondem aos executores do GitHub Actions (desde 2026-11-04 o IBGE; o
DNIT e a ANAC na sonda de 2026-11-10; a ANTT na tarde do mesmo dia): a geração usa só as cópias
(sources._versioned_copy), conferidas pelo sha256 do config. `refresh` as baixa de novo de uma conexão que alcança as
fontes (scripts/update_copies.py), confere cada uma como a geração conferia o download e grava em gzip sem data no
cabeçalho (os mesmos bytes para o mesmo conteúdo); depois, os sha256 novos vão para o config à mão (a cópia nova muda
o resultado da geração). `stale` avisa quando uma cópia passa de STALE_DAYS dias, sem travar nada: as fontes mudam
pouco (a malha uma vez por ano, o SNV algumas vezes por ano), mas não devem ficar esquecidas. O aviso sai no
relatorio.json e no log do Actions, nas notas da release (publishing.release_notes) e na issue "Cópias para renovar"
(alert.copies_outcome), que não depende de haver geração. `renew_by` diz até que dia as cópias de agora valem.

| Cópia | Fonte | Conteúdo |
|---|---|---|
| `ibge_malha_municipios.json.gz` | API de malhas do IBGE | A malha municipal, como a API devolve |
| `ibge_municipios.json.gz` | API de localidades do IBGE | A lista dos municípios, como a API devolve |
| `dnit_snv_marcos.json.gz` | WFS do SNV do DNIT | Os marcos de km já calculados (snv.markers_json; o SNV, 128 MB) |
| `anac_aerodromos_publicos.json.gz`, `..._privados.json.gz` | Dados abertos da ANAC | As listas, como a ANAC publica |
| `antt_postos_prf.json.gz` | Dados abertos da ANTT | Os postos da PRF, como a ANTT publica |

No topo, só a stdlib e o config: o workflow vigia usa `stale` no python3 da máquina, sem as dependências do gerador (os
módulos das fontes são importados dentro de `refresh`).
"""
from __future__ import annotations

import functools
import gzip
import hashlib
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

from . import config

# Cópia mais velha que isso (em dias) entra no aviso: quatro meses, três renovações por ano (até 2026-12 eram 180).
STALE_DAYS = 120

# (constante da data no config, de que é a cópia)
DATES = (("IBGE_COPIES_DATE", "da malha e da lista de municípios do IBGE"),
         ("SNV_COPY_DATE", "dos marcos de km do SNV do DNIT"),
         ("ANAC_COPIES_DATE", "das listas de aeródromos da ANAC"),
         ("PRF_COPY_DATE", "da lista de postos da PRF da ANTT"))


def stale(today: str, max_days: int = STALE_DAYS) -> List[str]:
    """Um aviso para cada cópia com mais de `max_days` dias em `today` (AAAA-MM-DD); vazio se todas estão em dia."""
    out = []
    for constant, label in DATES:
        day = getattr(config, constant)
        age = (date.fromisoformat(today) - date.fromisoformat(day)).days
        if age > max_days:
            out.append(f"a cópia {label} é de {day} ({age} dias): renovar com python scripts/update_copies.py "
                       "de uma conexão no Brasil")
    return out


def renew_by(max_days: int = STALE_DAYS) -> str:
    """O último dia (AAAA-MM-DD) em que nenhuma cópia passa de `max_days` dias: a data da mais velha mais o limite. É a
    data da próxima renovação que o README do gerador diz."""
    oldest = min(date.fromisoformat(getattr(config, constant)) for constant, _ in DATES)
    return (oldest + timedelta(days=max_days)).isoformat()


def config_lines(found: Dict[str, str], today: str) -> List[str]:
    """As linhas para o sabia/config.py depois de `refresh`: os sha256 e as datas das cópias."""
    return ([f'{constant} = "{sha256}"' for constant, sha256 in sorted(found.items())]
            + [f'{constant} = "{today}"' for constant, _ in DATES])


def write_copy(body: bytes, path: Path) -> str:
    """Grava `body` em gzip (nível 9, sem data nem nome no cabeçalho) e devolve o sha256 do conteúdo."""
    path.write_bytes(gzip.compress(body, compresslevel=9, mtime=0))
    return hashlib.sha256(body).hexdigest()


def refresh(dest: Path, today: str) -> Dict[str, str]:
    """Baixa e confere as cinco fontes e grava as cópias em `dest` só se todas passarem. Devolve {nome da constante
    do sha256 no config: sha256}."""
    from . import anac, prf, snv, sources  # aqui: pedem as dependências do gerador (osmium, shapely)
    bodies: List[Tuple[str, str, bytes]] = []  # (constante, arquivo da cópia, conteúdo)
    mesh = sources._checked_download(config.IBGE_MESH_URL, sources.MESH_FILE, sources.mesh_problem,
                                     "a malha municipal")
    bodies.append(("IBGE_MESH_COPY_SHA256", config.IBGE_MESH_COPY.name, mesh.read_bytes()))
    names = sources._checked_download(config.IBGE_NAMES_URL, sources.NAMES_FILE, sources.names_problem,
                                      "a lista de municípios")
    bodies.append(("IBGE_NAMES_COPY_SHA256", config.IBGE_NAMES_COPY.name, names.read_bytes()))
    raw_snv = sources._checked_download(snv.url(today), "dnit_snv.json", snv.problem, "a malha do SNV", "dnit",
                                        "do DNIT")
    version, day = snv.version(raw_snv)
    markers = snv.markers_json(snv.markers(snv.load(raw_snv)), version, day)
    with tempfile.TemporaryDirectory() as tmp:
        check = Path(tmp) / "marcos.json"
        check.write_bytes(markers)
        problem = snv.markers_problem(check)
    if problem is not None:
        raise RuntimeError(f"os marcos do SNV {version} não servem ({problem})")
    bodies.append(("SNV_COPY_SHA256", config.SNV_COPY.name, markers))
    for constant, url, name, copy, minimum, label in (
            ("ANAC_PUBLIC_COPY_SHA256", config.ANAC_PUBLIC_URL, sources.ANAC_PUBLIC_FILE, config.ANAC_PUBLIC_COPY,
             anac.MIN_PUBLIC, "a lista de aeródromos públicos"),
            ("ANAC_PRIVATE_COPY_SHA256", config.ANAC_PRIVATE_URL, sources.ANAC_PRIVATE_FILE, config.ANAC_PRIVATE_COPY,
             anac.MIN_PRIVATE, "a lista de aeródromos privados")):
        path = sources._checked_download(url, name, functools.partial(anac.problem, minimum=minimum), label,
                                         "anac", "da ANAC")
        bodies.append((constant, copy.name, path.read_bytes()))
    path = sources._checked_download(config.PRF_URL, sources.PRF_FILE, prf.problem, "a lista de postos da PRF",
                                     "antt", "da ANTT")
    bodies.append(("PRF_COPY_SHA256", config.PRF_COPY.name, path.read_bytes()))
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        staged = []
        for constant, file_name, body in bodies:
            out[constant] = write_copy(body, Path(tmp) / file_name)
            staged.append(file_name)
        for file_name in staged:
            shutil.move(str(Path(tmp) / file_name), str(dest / file_name))
    return out
