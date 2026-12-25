"""Renova as cópias versionadas das fontes que não respondem aos executores do GitHub Actions, de uma conexão que as
alcança:

    python scripts/update_copies.py                 # IBGE (malha e municípios), marcos do SNV do DNIT, aeródromos da
                                                    # ANAC e postos da PRF da ANTT
    python scripts/update_copies.py --state-roads   # os marcos das rodovias estaduais (DER-SP, Artesp, GOINFRA)

Grava em gerador/ e imprime os sha256 e as datas para o config. Cada fonte é baixada e conferida como a geração
conferia o download (sabia/copies.py). Depois, à mão: as linhas impressas no sabia/config.py, a data da próxima
renovação no README do gerador, os testes e uma geração local, porque uma cópia nova muda o resultado da geração. Uma
cópia com mais de 120 dias (copies.STALE_DAYS) vira aviso no log, nas notas da release e na issue "Cópias para
renovar"; renovar 3 vezes por ano basta (a malha do IBGE muda uma vez por ano, o SNV algumas vezes por ano).
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config, copies  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Renova as cópias versionadas das fontes.")
    ap.add_argument(copies.STATE_ROADS[2], action="store_true", dest="state_roads",
                    help="só os marcos das rodovias estaduais, que o comando sem opção não renova")
    args = ap.parse_args(argv)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    found = (copies.refresh_state_roads(config.GENERATOR_DIR) if args.state_roads
             else copies.refresh(config.GENERATOR_DIR, today))
    print(f"[cópias] gravadas em {config.GENERATOR_DIR} em {today}; para o sabia/config.py:")
    for line in copies.config_lines(found, today):
        print(line)
    print(f"E no gerador/README.md: Próxima renovação: até {copies.renew_by(renewed=copies.new_dates(found, today))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
