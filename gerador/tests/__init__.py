"""Os testes do gerador. Nenhum lê o índice de verdade das últimas cópias boas (gerador/fontes-ultima.json, que cada
publicação grava): com ele, o teste de uma fonte que falha baixaria a cópia da internet. Quem testa a cópia aponta
config.LAST_GOOD_INDEX para um índice próprio (tests/test_last_good.py).

Nenhum chega à internet: só os endereços desta máquina (os servidores falsos) são resolvidos. Um teste que dependesse da
rede passaria ou falharia conforme o que está publicado no dia."""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config  # noqa: E402

PUBLISHED_INDEX = config.LAST_GOOD_INDEX
config.LAST_GOOD_INDEX = config.DATA / "sem-indice-nos-testes.json"

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
_resolve = socket.getaddrinfo


def _only_this_machine(host, *args, **kwargs):
    if host not in LOCAL_HOSTS:
        raise OSError(f"os testes não usam a internet: {host}")
    return _resolve(host, *args, **kwargs)


socket.getaddrinfo = _only_this_machine
