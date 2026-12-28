"""O nome da rua no CNEFE e o da rua no mapa: é a mesma rua? (o casamento é do cnefe.py; a amostra e as medidas estão em
docs/ENDERECOS.md)

Um nome vira o tipo do logradouro e as palavras que contam: sem acento, com as abreviações expandidas, o número por
extenso ou em romano em algarismo (numerals.py), a letra colada no número separada, sem zeros à esquerda e sem
preposição. Assim, são o mesmo nome "RUA CENTO E TRINTA E OITO" e "Rua 138", "RUA XV DE NOVEMBRO" e "Rua Quinze de
Novembro", "RUA 1 DE MAIO" e "Rua Primeiro de Maio", "RUA 010 A" e "Rua 10A", "AVENIDA DO LAGO" e "Av. Lago".

Dois nomes diferentes ainda podem ser a mesma rua: "RUA LUIZ BORTOLIERO" e "Rua Luís Bortoliero", "AVENIDA MARECHAL
CASTELO BRANCO" e "Avenida Marechal Humberto Castelo Branco", "RUA 225 OU ANTONIO TEODORO" e "Rua 225". Sozinho, o nome
parecido não prova nada: quem usa exige também que a rua passe ao lado do endereço.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import List, NamedTuple, Sequence, Tuple

from . import numerals
from .search_rules import ABBREVIATIONS, ORDINALS
from .text import fold

TYPES = {"rua", "avenida", "alameda", "travessa", "rodovia", "estrada", "praca", "largo", "viela", "via", "beco",
         "viaduto", "ponte"}
# Os tipos de passagem que costumam ter o nome da rua de onde saem: "Travessa 7" ao lado da "Rua 7" é outra rua em um
# terço dos casos ou mais (medido pela distância ao traçado), então o nome igual não basta.
SIDE_TYPES = {"travessa", "viela", "beco"}
# Palavras que, sobrando num dos nomes, dizem que a rua é outra: "Viela da Rua X", "Servidão X".
_MORE_TYPES = TYPES | {"passagem", "servidao", "ladeira", "vila", "caminho", "acesso", "passeio", "corredor", "quadra"}

# O que `rank` devolve, do melhor para o pior.
SAME, SAME_NAME, ALIKE, OTHER = 0, 1, 2, 3

Words = Tuple[str, ...]

# "1ª Travessa" e "1º Tenente" (dobrados, "1a" e "1o") são "Primeira Travessa" e "Primeiro Tenente".
_ORDINALS = {f"{n}{letter}": word for n, words in ORDINALS.items() for letter, word in zip("oa", words)}
_PREPOSITIONS = {"de", "da", "do", "das", "dos"}
_ROMAN = re.compile("[ivx]+")
# A pista de uma via, no fim do nome dela no mapa: "Rodovia Presidente Dutra (Pista Lateral)", "... (Marginal Oeste)".
_LANE = re.compile(r"\s*\((?:(?:pista|via) )?(?:lateral|marginal|central|expressa|local|interna|externa)"
                   r"(?: (?:norte|sul|leste|oeste))?\)$", re.IGNORECASE)
_PARTS = re.compile(r"\d+|[^\W\d_]+")
# Nomes de loteamento, que se repetem no município como "Rua 1" e "Rua A".
_PLACEHOLDERS = {"projetada", "projetado", "particular"}


class Name(NamedTuple):
    kind: str       # o tipo do logradouro no começo do nome ("rua"); "" sem ele
    words: Words    # as palavras que contam, sem o tipo


def _in_digits(words: Sequence[str]) -> List[str]:
    """Os números em algarismo, seja como for que o nome os escreva (numerals.py): "cento e trinta e oito" -> "138",
    "sete de setembro" -> "7 de setembro", "xv de novembro" -> "15 de novembro"."""
    return [str(numerals.VALUES[w]) if w in numerals.VALUES else w for w in numerals.in_digits(words)]


def parse(name: str) -> Name:
    """'R. CENTO E DOIS A' -> Name("rua", ("102", "a")). A letra sozinha no fim é o nome da rua, não uma abreviação:
    "Rua S" não é "Rua São"."""
    raw = fold(name).split()
    # no fim do nome, "1a" não é ordinal: a "Rua 1A" é a rua 1, letra A
    raw = [_ORDINALS.get(w, w) if n + 1 < len(raw) else w for n, w in enumerate(raw)]
    words = [ABBREVIATIONS.get(w, w) if len(w) > 1 or n + 1 < len(raw) else w for n, w in enumerate(raw)]
    kind = words[0] if words and words[0] in TYPES else ""
    while len(words) > 1 and words[0] in TYPES:
        words = words[1:]
    parts = [p.lstrip("0") or "0" if p.isdigit() else p for w in _in_digits(words) for p in _PARTS.findall(w)]
    return Name(kind, tuple([p for p in parts if p not in _PREPOSITIONS] or parts))


def readings(name: str) -> List[Name]:
    """O nome inteiro e, se o CNEFE escreveu dois ("RUA 225 OU ANTONIO TEODORO"), cada um; o que vem sem tipo fica com o
    do primeiro."""
    whole = parse(name)
    if " ou " not in fold(name):
        return [whole]
    parts = [parse(part) for part in fold(name).split(" ou ") if part]
    return [whole] + [part if part.kind else Name(parts[0].kind, part.words) for part in parts]


def road_of_lane(name: str) -> str:
    """O nome da via de que `name` é uma pista ("... (Marginal)"); "" se não é uma."""
    lane = _LANE.search(name)
    return name[:lane.start()] if lane else ""


def is_generic(words: Words) -> bool:
    """O nome não distingue a rua dentro do município: só número e letra ("Rua 1", "Rua 10 A", "Rua Projetada 3")."""
    return all(w.isdigit() or len(w) <= 2 or w in _PLACEHOLDERS for w in words)


def _edits(a: str, b: str, limit: int) -> int:
    """Letras trocadas, a mais, a menos ou invertidas entre `a` e `b`; `limit` + 1 quando passa do limite."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    older: List[int] = []
    before: List[int] = []
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        older, before, row = before, row, [i]
        for j, y in enumerate(b, 1):
            best = min(before[j - 1] + (x != y), before[j] + 1, row[j - 1] + 1)
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, older[j - 2] + 1)
            row.append(best)
        if min(row) > limit:
            return limit + 1
    return row[-1]


@lru_cache(maxsize=1 << 16)
def _same_word(a: str, b: str) -> int:
    """2: a mesma palavra, com até 1 letra de diferença (2, nas de 7 letras ou mais); 1: uma é a inicial da outra
    ("Antônio N. da Silva"); 0: outra palavra."""
    if a == b:
        return 2
    if a.isdigit() or b.isdigit():
        return 0
    short, long = sorted((a, b), key=len)
    if len(short) == 1:
        return int(short == long[0] and len(long) > 2 and not _ROMAN.fullmatch(long))
    if len(short) < 4:
        return 0
    limit = 1 if len(short) < 7 else 2
    return 2 if _edits(a, b, limit) <= limit else 0


def _says_other_street(words: Words, n: int) -> bool:
    """A palavra `n`, que sobra num dos nomes, muda a rua? O tipo de outro logradouro ("... da Rua X") ou a letra ou o
    algarismo romano do fim ("Rua Projetada B", "Rua Dom Pedro II")."""
    word = words[n]
    return word in _MORE_TYPES or (n + 1 == len(words) and (len(word) <= 2 or bool(_ROMAN.fullmatch(word))))


def alike(a: Words, b: Words) -> bool:
    """Os dois podem ser o mesmo nome escrito de outro jeito? Os números são os mesmos, as palavras do mais curto estão
    no mais longo, na mesma ordem, e alguma de 4 letras ou mais é a mesma palavra; ou a diferença é só o espaço entre
    elas ("Boa Vista" e "Boavista")."""
    if [w for w in a if w.isdigit()] != [w for w in b if w.isdigit()]:
        return False
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    left: List[int] = []
    strong = False
    k = 0
    for word in short:
        while k < len(long) and not _same_word(word, long[k]):
            left.append(k)
            k += 1
        if k == len(long):
            break
        strong = strong or (len(word) >= 4 and not word.isdigit() and _same_word(word, long[k]) == 2)
        k += 1
    else:
        left += range(k, len(long))
        return strong and not any(_says_other_street(long, n) for n in left)
    x, y = "".join(a), "".join(b)
    size = max(len(x), len(y))
    limit = max(1, size // 8)
    return size >= 8 and [w for w in a if len(w) < 3] == [w for w in b if len(w) < 3] and _edits(x, y, limit) <= limit


def rank(census: Sequence[Name], street: Sequence[Name]) -> int:
    """Quanto o logradouro do CNEFE (`readings`) parece a rua do mapa (o nome e os alternativos): SAME, o mesmo nome e
    tipo; SAME_NAME, o mesmo nome com outro tipo ("Avenida Brasil" e "Rua Brasil"); ALIKE, nome parecido do mesmo tipo,
    ou um dos nomes de "X OU Y"; OTHER, outra rua. A travessa, a viela e o beco nunca são a rua ou avenida do mesmo
    nome."""
    best = OTHER
    for n, a in enumerate(census):
        for b in street:
            if a.words == b.words:
                if a.kind == b.kind:
                    found = SAME
                elif (a.kind in SIDE_TYPES) != (b.kind in SIDE_TYPES):
                    found = OTHER
                else:
                    found = SAME_NAME
            else:
                found = ALIKE if a.kind == b.kind and alike(a.words, b.words) else OTHER
            best = min(best, max(found, ALIKE) if n else found)
        if best == SAME:
            break
    return best
