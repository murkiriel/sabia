"""O texto como o índice de busca guarda: sem acento, minúsculo, pontuação vira espaço.

Quem consome dobra o que a pessoa digita do mesmo jeito (regra em docs/CONSUMO.md), e assim não depende de como o
SQLite do aparelho trata acento."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from typing import Dict, Iterable


def fold(s: str) -> str:
    """'R. Cap. Caldas, 280' -> 'r cap caldas 280'; 'São-José' -> 'sao jose'."""
    decomposed = unicodedata.normalize("NFKD", s.lower())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in plain).split())


# Palavras que ficam minúsculas no meio de um nome, e siglas que ficam como estão.
_SMALL = {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "na", "no", "nas", "nos"}
_ACRONYMS = {"UPA", "UBS", "UTI", "SUS", "SAMU", "CAIS", "UFG", "HC", "PS", "PA", "AME", "CTI"}
_ROMAN = re.compile(r"X{0,3}(?:IX|IV|V?I{1,3})")   # de I a XXXIX, os que têm vogal: "João XXIII"
_VOWELS = set("AEIOUÁÉÍÓÚÂÊÔÃÕÀÜ")


def title_pt(s: str) -> str:
    """Nome em caixa alta de cadastro para caixa de título: 'HOSPITAL DAS CLÍNICAS DA UFG' -> 'Hospital das Clínicas
    da UFG'. Ficam como siglas as conhecidas e as palavras sem vogal ('HGG'); '24H' -> '24h'."""
    out = []
    for i, word in enumerate(s.split()):
        upper = word.upper()
        if upper in _ACRONYMS or _ROMAN.fullmatch(upper) or (word.isalpha() and not _VOWELS & set(upper)):
            out.append(upper)
        elif i > 0 and word.lower() in _SMALL:
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


# Depois destas, uma letra solta é nome ("Bloco E", "Rua A"), não ligação.
_LETTERED = {"rua", "avenida", "travessa", "alameda", "praca", "via", "viela", "beco", "quadra", "bloco", "conjunto",
             "lote", "modulo", "casa", "setor", "etapa", "entrada"}


class Accents:
    """A grafia mais comum de cada palavra nos nomes do pacote, para devolver os acentos aos nomes do CNEFE."""

    def __init__(self, names: Iterable[str]) -> None:
        forms: Dict[str, Counter] = defaultdict(Counter)
        for name in names:
            for word in name.split():
                if word.isalpha():
                    forms[fold(word)][word.lower()] += 1
        # no empate, a ordem alfabética: a saída não depende da ordem dos nomes
        self._best = {plain: min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0] for plain, c in forms.items()}

    def __call__(self, text: str) -> str:
        """'RUA SAO JOSE' -> 'Rua São José'; 'SQN 404 BLOCO E' -> 'SQN 404 Bloco E'."""
        words = title_pt(" ".join(self._best.get(w.lower(), w) if w.isascii() else w for w in text.split())).split()
        return " ".join(w.upper() if len(w) == 1 and (i == len(words) - 1 or fold(words[i - 1]) in _LETTERED) else w
                        for i, w in enumerate(words))
