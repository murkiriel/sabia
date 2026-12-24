"""Sonda de pré-voo: confere que as fontes baixadas na hora respondem, antes de uma geração de ~90 min.

    python scripts/preflight.py                  # as fontes ao vivo, para os 27 estados
    python scripts/preflight.py --states DF,GO   # o CNEFE é o do primeiro estado
    python scripts/preflight.py --osm-file x.osm.pbf   # extrato local: não sonda o OpenStreetMap

Sai com código 1 e a lista do que não respondeu. Uma fonte fora do ar que tem a última cópia boa em dia
(sabia/last_good.py) só dá aviso: a geração segue com a cópia. A lógica fica em sabia/preflight.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config, last_good, preflight  # noqa: E402


def _states(text: str) -> List[str]:
    chosen = [s.strip().upper() for s in text.split(",") if s.strip()]
    unknown = sorted(set(chosen) - set(config.STATES))
    if unknown:
        raise argparse.ArgumentTypeError(f"UF desconhecida: {', '.join(unknown)}")
    return chosen


def main(argv: Optional[Sequence[str]] = None) -> None:
    for stream in (sys.stdout, sys.stderr):  # acentos certos também com a saída redirecionada para arquivo
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--states", type=_states, default=[], metavar="UF,UF", help="estados da geração (padrão: todos)")
    ap.add_argument("--osm-file", type=Path, default=None, metavar="ARQUIVO", help="extrato local: sem sonda do OSM")
    args = ap.parse_args(argv)
    found = preflight.sources(args.states, osm_local=args.osm_file is not None)
    lines, failed = preflight.check(found)
    print("\n".join(lines))
    stopped = []
    for source, reason in failed:
        ok, why = preflight.backup(source, last_good.today_utc())
        if ok:
            print(f"::warning::{source.name} não respondeu ({reason}); a geração segue: {why}")
        else:
            stopped.append(f"{source.name} ({reason}{'; ' + why if why else ''})")
    if stopped:
        sys.exit(f"{len(stopped)} de {len(found)} fontes não responderam: {'; '.join(stopped)}")
    print(f"{len(found) - len(failed)} fontes responderam"
          + (f"; {len(failed)} pela última cópia boa." if failed else "."))


if __name__ == "__main__":
    main()
