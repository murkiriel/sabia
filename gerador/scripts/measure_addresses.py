"""Mede a busca de referência em endereços como as pessoas os escrevem: os dos postos (ANP) e das unidades de saúde
(CNES), com o complemento e o bairro do cadastro, contra a coordenada dele (docs/QUALIDADE.md).

    python scripts/measure_addresses.py --dbs PASTA
    python scripts/measure_addresses.py --dbs PASTA --raw PASTA --per-kind 30 --seed 5 --json saida.json

`--dbs`: os bancos descompactados de uma geração (scripts/build_conformance.py diz como baixar). `--raw`: a pasta com
os cadastros que a geração baixa, `anp_postos.json` e `cnes_estabelecimentos.zip`. Cada estado entra com até
`--per-kind` endereços de cada tipo, sorteados com `--seed`; com 12, são uns 1.300, em um a dois minutos.

O cadastro também erra: o ponto pode ser o da sede da cidade e o endereço, um antigo. Os números servem para comparar
duas versões da busca nos mesmos endereços e bancos, e não como a taxa de acerto de um endereço qualquer.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import anp, cnes, config, geo, search, sources  # noqa: E402

PER_KIND = 12
SEED = 77
REACHES_M = (300.0, 1_000.0)
# O endereço de rodovia não diz uma rua da cidade: fica de fora.
ROAD = re.compile(r"\b(BR|ROD|RODOVIA|ESTRADA|KM|[A-Z]{2}-?[0-9]{3})\b")


class Address(NamedTuple):
    uf: str
    kind: str
    text: str
    lat: float
    lng: float


class Found(NamedTuple):
    address: Address
    distances: Tuple[float, ...]    # do ponto do cadastro a cada um dos 10 resultados, na ordem deles
    first: str                      # o rótulo do primeiro


def clean(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", text or "").strip(" ,;:-.")


def point(lat: object, lng: object) -> Optional[Tuple[float, float]]:
    """O ponto do cadastro; None se falta, se não é do Brasil ou se é um grau redondo."""
    try:
        at = float(str(lat).replace(",", ".")), float(str(lng).replace(",", "."))
    except ValueError:
        return None
    south, west, north, east = anp.BRAZIL
    return at if south < at[0] < north and west < at[1] < east and abs(at[0] - round(at[0])) > 1e-4 else None


def stations(path: Path) -> Iterator[Address]:
    """"AVENIDA BRASIL, 100, LOJA 2, CENTRO, ANÁPOLIS - GO": os postos da ANP."""
    for row in anp._rows(path):
        street, rest = clean(row.get("endereco")), clean(row.get("complemento"))
        at = point(row.get("latitude"), row.get("longitude"))
        if at and street and row.get("uf") in config.STATES and not ROAD.search(f"{street} {rest}".upper()):
            parts = [street, rest, clean(row.get("bairro")), f"{clean(row.get('municipio'))} - {row['uf']}"]
            yield Address(row["uf"], "posto com complemento" if rest else "posto sem complemento",
                          ", ".join(p for p in parts if p), *at)


def units(path: Path, cities: Dict[str, Tuple[str, str]]) -> Iterator[Address]:
    """"RUA 10, S/N - CENTRO, Anápolis - GO": as unidades do CNES. `cities`: o código de 6 algarismos -> (nome, UF)."""
    for row in cnes._rows(path):
        street, number = clean(row.get("NO_LOGRADOURO")), clean(row.get("NU_ENDERECO"))
        at, city = point(row.get("NU_LATITUDE"), row.get("NU_LONGITUDE")), cities.get(row["CO_IBGE"][:6])
        if at and city and street and number and not ROAD.search(street.upper()):
            yield Address(city[1], "saúde sem número" if number.upper() in ("S/N", "SN") else "saúde com número",
                          f"{street}, {number} - {clean(row.get('NO_BAIRRO'))}, {city[0]} - {city[1]}", *at)


def sample(addresses: Iterable[Address], per_kind: int, seed: int) -> List[Address]:
    """Até `per_kind` de cada estado e tipo, sorteados (a mesma semente dá os mesmos)."""
    rnd = random.Random(seed)
    chosen: Dict[Tuple[str, str], List[Address]] = {}
    seen: Dict[Tuple[str, str], int] = {}
    for address in addresses:
        key = address.uf, address.kind
        group = chosen.setdefault(key, [])
        seen[key] = seen.get(key, 0) + 1
        if len(group) < per_kind:
            group.append(address)
        else:
            at = rnd.randrange(seen[key])
            if at < per_kind:
                group[at] = address
    return [address for key in sorted(chosen) for address in chosen[key]]


def measure(job: Tuple[str, Sequence[Address]]) -> List[Found]:
    path, addresses = job
    out = []
    with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as db:
        for address in addresses:
            found = search.search(db, address.text)
            out.append(Found(address, tuple(geo.dist_m(r.lat, r.lng, address.lat, address.lng) for r in found),
                             found[0].label if found else ""))
    return out


def table(found: Sequence[Found]) -> str:
    """Por tipo: quantos endereços, quantos sem nenhum resultado e quantos com o primeiro a até cada distância."""
    heads = ["endereços", "nada", *(f"1º até {reach:.0f} m" for reach in REACHES_M), f"algum até {REACHES_M[-1]:.0f} m"]
    lines = ["| Tipo | " + " | ".join(heads) + " |", "|---|" + "---:|" * len(heads)]
    for kind in [*sorted({f.address.kind for f in found}), "todos"]:
        group = [f.distances for f in found if kind in (f.address.kind, "todos")]
        counts = [sum(1 for d in group if not d), *(sum(1 for d in group if d and d[0] <= r) for r in REACHES_M),
                  sum(1 for d in group if d and min(d) <= REACHES_M[-1])]
        shares = [f"{100 * n / len(group):.1f}%".replace(".", ",") if group else "" for n in counts]
        lines.append(" | ".join([f"| {kind}", str(len(group)), *shares]) + " |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--dbs", type=Path, default=config.BUILD, help="pasta dos bancos descompactados")
    ap.add_argument("--raw", type=Path, default=config.RAW, help="pasta dos cadastros")
    ap.add_argument("--per-kind", type=int, default=PER_KIND, help="endereços de cada tipo por estado")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--jobs", type=int, default=4, help="estados ao mesmo tempo")
    ap.add_argument("--json", type=Path, default=None, help="grava cada endereço e o que a busca trouxe")
    args = ap.parse_args()
    with closing(sqlite3.connect(f"{(args.dbs / 'sabia-base.sqlite').resolve().as_uri()}?mode=ro", uri=True)) as db:
        cities = {str(code)[:6]: (name, uf) for code, name, uf in db.execute("SELECT id, name, uf FROM municipality")}
    addresses = sample(stations(args.raw / sources.ANP_FILE), args.per_kind, args.seed)
    addresses += sample(units(args.raw / sources.CNES_FILE, cities), args.per_kind, args.seed)
    jobs: Dict[str, List[Address]] = {}
    for address in addresses:
        path = args.dbs / f"sabia-{address.uf}.sqlite"
        if path.exists():
            jobs.setdefault(str(path), []).append(address)
    with ProcessPoolExecutor(args.jobs) as pool:
        found = [f for group in pool.map(measure, jobs.items()) for f in group]
    print(table(found))
    if args.json:
        args.json.write_text(json.dumps([{**f.address._asdict(), "first": f.first, "distances_m":
                                          [round(d) for d in f.distances]} for f in found], ensure_ascii=False,
                                        indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
