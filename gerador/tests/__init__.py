"""Os testes do gerador. Nenhum lê o índice de verdade das últimas cópias boas (gerador/fontes-ultima.json, que cada
publicação grava): com ele, o teste de uma fonte que falha baixaria a cópia da internet. Quem testa a cópia aponta
config.LAST_GOOD_INDEX para um índice próprio (tests/test_last_good.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config  # noqa: E402

PUBLISHED_INDEX = config.LAST_GOOD_INDEX
config.LAST_GOOD_INDEX = config.DATA / "sem-indice-nos-testes.json"
