"""Os números escritos dentro dos nomes, em algarismo. A "Rua Vinte e Cinco de Março", a "Praça João XXIII" e a "Rua
Primeiro de Maio" são, para quem digita, a "rua 25 de marco", a "praca joao 23" e a "rua 1 de maio"; o mapa e o CNEFE
escrevem a mesma rua dos dois jeitos.

O número de uma palavra só ("sete", "quatorze") é das tabelas da busca (`search_rules.NUMBERS`). Aqui ficam os que
elas não resolvem: o de mais de uma palavra, o romano, o dia primeiro do mês e o ordinal ou a letra no nome de um rei ou
de um papa. Usado no índice (`database.index_text`), no casamento do nome (`search.name_score`) e no das ruas com o
CNEFE (`street_names.parse`).
"""
from __future__ import annotations

from typing import List, NamedTuple, Optional, Sequence

from .search_rules import NUMBERS, ORDINALS, ROMANS

MONTHS = {"janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"}
# Depois destes, no fim do nome, o ordinal e a letra são o número: "Dom Pedro Segundo", "Dom Pedro I", "Pio X".
_KINGS_AND_POPES = {"pedro", "joao", "paulo", "pio"}
_LETTERS = {"i": 1, "v": 5, "x": 10}

VALUES = {word: n for n, words in NUMBERS.items() for word in words}
VALUES["cento"] = 100
_ORDERS = {masculine: n for n, (masculine, _) in ORDINALS.items()}


class Number(NamedTuple):
    start: int    # a primeira palavra do número
    end: int      # uma depois da última
    value: int


def _compound(words: Sequence[str], start: int) -> Optional[Number]:
    """"cento e trinta e oito" é 138; "quinze dezesseis" são dois números."""
    value = VALUES.get(words[start])
    if value is None:
        return None
    last, end = value, start + 1
    while True:
        k = end + 1 if words[end:end + 1] == ["e"] else end
        more = VALUES.get(words[k]) if k < len(words) else None
        if more is None:
            break
        if more == 1000 and value < 1000:
            value *= 1000
        elif 0 < more < last and (last >= 100 or (last >= 20 and more < 10)):
            value += more
        else:
            break
        last, end = more, k + 1
    return Number(start, end, value) if end > start + 1 else None


def _alone(words: Sequence[str], n: int) -> int:
    """O valor da palavra `n` pelo lugar dela no nome, ou 0."""
    word, before = words[n], words[n - 1] if n else ""
    if word in ("primeiro", "1o", "um") and words[n + 1:n + 2] == ["de"] and MONTHS.intersection(words[n + 2:n + 3]):
        return 1
    if n + 1 == len(words) and before in _KINGS_AND_POPES and (word in _ORDERS or word in _LETTERS):
        return _ORDERS.get(word) or _LETTERS[word]
    return 0 if word == "vi" and before in ("te", "ti") else ROMANS.get(word, 0)    # o bem-te-vi


def find(words: Sequence[str]) -> List[Number]:
    """Os números de um nome já dobrado (`fold(nome).split()`) que não são de uma palavra da tabela, em ordem."""
    words = list(words)
    out: List[Number] = []
    n = 0
    while n < len(words):
        found = _compound(words, n)
        if found is None and _alone(words, n):
            found = Number(n, n + 1, _alone(words, n))
        if found:
            out.append(found)
        n = found.end if found else n + 1
    return out


def in_digits(words: Sequence[str]) -> List[str]:
    """As palavras do nome com esses números em algarismo: "rua vinte e cinco de marco" -> "rua 25 de marco"."""
    out: List[str] = []
    n = 0
    for number in find(words):
        out += [*words[n:number.start], str(number.value)]
        n = number.end
    return out + list(words[n:])
