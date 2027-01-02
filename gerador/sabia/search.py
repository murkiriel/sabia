"""A busca de referência sobre um pacote: as regras que quem consome aplica (docs/CONSUMO.md), escritas aqui para as
travas de buscas de verdade (G7a) medirem o pacote do jeito que ele vai ser usado.

`db` é qualquer coisa com `execute(sql, params)` que devolve linhas (sqlite3.Connection ou o SQLite 3.22 da trava
G7e). Passos:

1. Dobrar o texto (sem acento, minúsculo); tirar o estado que fecha um endereço (`before_state`); trocar a palavra que
   não está no pacote pela mais parecida (`vocab`: erros de digitação); tirar a expressão dispensável do começo
   (`word_form`, `drop_prefix`).
2. Achar o município citado: a sequência de palavras que é o nome inteiro de um município (o mais longo) puxa os
   registros dele para cima.
3. Tirar as palavras vazias ("de", "da", "do", "dos", "das", "e").
4. Palavras de categoria (`category`) viram filtro de `kind`; as outras casam no texto.
5. Cada palavra vira alternativas: ela mesma, as abreviações nos dois sentidos, a outra forma e o número por extenso
   (`word_form`; este, só inteiro). O último número depois de outra palavra pode ser o número da casa ("rua 10 152"):
   as ruas com as outras palavras também entram, e a que tem o número na escada (`house_number`) vem antes, no ponto
   dele. Uma MATCH por combinação de alternativas, só com AND implícito (nunca OR: a precedência dele muda
   entre a sintaxe padrão e a estendida do FTS), juntadas por UNION. Toda palavra é prefixo (`termo*`), menos número e
   letra solta, que valem inteiros, exceto a última (quem digita ainda não terminou).
   Numa busca de km ("sp 330 km 50"), dos marcos só fica o pedido (asked_km).
6. Sem nenhum resultado, de novo com cada palavra trocada pela vizinha mais comum ("goiana" -> "goiania"); sem o lote,
   a quadra e o complemento (`looser`); a rua sem o bairro, perto dele (`_around_district`); e o número depois de uma
   letra solta como o da casa (`letter_number`). Ainda sem nada: com a letra e o número escritos de outro jeito
   (`other_forms`); só a rua, com o número, na cidade (`_address`); e com uma palavra trocada (`_one_word`).
7. Ordem: mais palavras no nome ou no bairro citado; do município citado; a rua com o número da casa; do tipo da
   categoria; e então uma nota que soma, com pesos, o casamento das palavras em ordem com o nome, o município no nome,
   quanto do nome a busca cobre, a importância (item.rank), a do município e, com `near`, a distância.

Antes de tudo isso, um CEP inteiro no texto responde pelo lugar dele (_postal_search e postal_search.py, docs/CEP.md).
"""
from __future__ import annotations

import itertools
import math
import re
import struct
from dataclasses import dataclass
from functools import cached_property, lru_cache
from typing import AbstractSet, Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import config, database, geo, numerals, postal_search, ranks, street_lines
from .records import Item
from .text import fold

STOPWORDS = {"de", "da", "do", "dos", "das", "e"}
MAX_COMBINATIONS = 16
MAX_ROWS = 2000
# "Que rua é esta?": mais longe que isto do traçado mais próximo, não há rua.
MAX_STREET_DISTANCE_M = 75.0

# Número da casa: o último número da busca, depois de outra palavra, é o número da casa ("rua 10, 152, setor oeste"),
# a não ser que venha logo depois de uma palavra que leva número no nome ("rua 14", "quadra 3", "km 120", "br 153") ou
# de uma letra solta ("avenida t 63"). "n", "nº", "nr", "num" e "numero" antes dele saem junto.
NAME_NUMBER_WORDS = {
    "rua", "r", "avenida", "av", "avda", "alameda", "al", "travessa", "tv", "trav", "quadra", "qd", "lote", "lt",
    "bloco", "bl", "conjunto", "conj", "km", "rodovia", "rod", "estrada", "est", "estr", "setor", "st", "etapa",
    "modulo", "area", "linha", "vicinal", "ramal", "via", "praca", "pca", "pc", "viela", "beco", "galeria", "casa",
    "residencial", "res", "chacara", "chac", "gleba", "ladeira", "acesso", "marginal", "anel", "vila", "vl", "jardim",
    "jd", "parque", "pq", "lago", "eixo", "trecho", "nucleo", "colonia", "loteamento", "condominio", "cond", "br",
    "ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma", "mt", "ms", "mg", "pa", "pb", "pr", "pe", "pi", "rj",
    "rn", "rs", "ro", "rr", "sc", "sp", "se", "to",
}
HOUSE_NUMBER_CONNECTORS = {"n", "no", "nr", "num", "numero"}
MAX_HOUSE_NUMBER = 99999

# O km de uma rodovia ("sp 330 km 50", "quilometro 120 da br 060"): dos marcos, só serve o que se pediu. As palavras
# casam soltas e a última pela metade, e sem isto o km que o pacote não tem virava outro, mostrado como se fosse o
# pedido ("sp 323 km 2" trazia o km 323 da SP-225; "sp 251 km 6", o km 60).
KM_WORDS = {"km", "quilometro"}
ROAD_WORDS = {"br", *(uf.lower() for uf in config.STATES)}

# Num endereço com CEP o número da casa é o primeiro, e estas palavras levam o do complemento ("apto 302").
UNIT_WORDS = {"apartamento", "apto", "apt", "ap", "sala", "sl", "loja", "lj", "andar", "torre", "box", "unidade", "un"}
# O lote e a quadra de um endereço ("rua 14 quadra 5 lote 3"): quando a busca inteira não acha nada, saem dela (looser).
LOT_WORDS = {"lote", "lt", "casa"}
BLOCK_WORDS = {"quadra", "qd"}
# O que pode ser do complemento ou do nome do lugar ("sqs 308 bloco b", em Brasília): só sai por último (other_forms).
BUILDING_WORDS = {"bloco", "bl", "conjunto", "conj", "cj"}
# O complemento que não leva número.
FLOOR_WORDS = {"fundos", "terreo", "sobreloja"}
ADDRESS_HEADS = UNIT_WORDS | LOT_WORDS | BLOCK_WORDS
# Outros jeitos de escrever o mesmo endereço, lidos por address_forms (só quando o texto inteiro não acha nada): o "s/n"
# dos cadastros, dobrado ("s n", "s no" de "s/nº"), e o "sem número"; a quadra e o lote colados no valor ("qd12", "l5")
# ou por uma letra só ("q 12, l 5"). Depois de NAMING_WORDS, a letra é o nome ("rua q 10", "via l 2", "rua s n").
NO_NUMBER_MARKS = (("sem", "numero"), ("sem", "no"), ("sem", "n"), ("s", "numero"), ("s", "no"), ("s", "n"), ("sn",))
GLUED_BLOCK = re.compile(r"(quadra|qd|lote|lt|q|l)([0-9]{1,4}[a-z]?)")
SHORT_HEADS = {"q": "quadra", "l": "lote"}
NAMING_WORDS = {"rua", "r", "avenida", "av", "avda", "alameda", "al", "travessa", "tv", "trav", "praca", "pca", "viela",
                "beco", "rodovia", "rod", "estrada", "linha", "via", "setor", "st", "jardim", "jd", "vila", "vl",
                "parque", "pq", "residencial", "res", "conjunto", "conj", "bloco", "bl", "area"}
# O endereço inteiro (_address, D28). O tipo no começo da rua: os da cidade e os da estrada trocam entre si (a "Avenida
# X" do cadastro é a "Rua X" do mapa). TITLES: o que o nome de uma pessoa pode trazer antes ou não. AFTER_STREET: sem
# vírgula nem número, onde a rua já acabou. PLACE_TYPES e DISTRICT_TYPES: o que vem antes do nome de um lugar e do de um
# bairro. STREET_COVER: quanto do nome da rua a busca tem de trazer. ALONE_LETTERS: o tamanho em que uma palavra sozinha
# no nome pode ser trocada.
CITY_TYPES = {"rua", "r", "avenida", "av", "avda", "alameda", "al", "travessa", "tv", "trav"}
SWAPPED_TYPES = CITY_TYPES | {"estrada", "est", "estr", "rodovia", "rod", "via"}
STREET_TYPES = SWAPPED_TYPES | {"praca", "pca", "pc", "largo", "ladeira", "beco", "viela"}
TITLES = {"doutor", "dr", "doutora", "dra", "professor", "prof", "professora", "profa", "engenheiro", "eng", "coronel",
          "cel", "capitao", "cap", "major", "maj", "tenente", "ten", "sargento", "sgt", "general", "gen", "gal",
          "marechal", "mal", "almirante", "brigadeiro", "comandante", "governador", "gov", "prefeito", "pref",
          "vereador", "ver", "deputado", "dep", "senador", "sen", "presidente", "pres", "ministro", "desembargador",
          "des", "padre", "pe", "frei", "monsenhor", "dom", "dona", "irma", "madre"}
AFTER_STREET = ADDRESS_HEADS | BUILDING_WORDS | FLOOR_WORDS | {
    "anexo", "edificio", "edif", "ed", "condominio", "cond", "esquina", "esq", "proximo", "bairro", "setor", "jardim",
    "jd", "vila", "vl", "parque", "pq", "residencial", "res", "loteamento", "centro", "zona", "distrito"}
DISTRICT_TYPES = {"bairro", "setor", "jardim", "jd", "vila", "vl", "parque", "pq", "residencial", "res", "conjunto",
                  "conj", "loteamento"}
PLACE_TYPES = {"povoado", "pov", "comunidade", "localidade", "distrito", "sitio", "fazenda", "assentamento", "aldeia",
               "vila", "bairro"}
STREET_COVER = 2 / 3
ALONE_LETTERS = 6
# As capitais e as outras cidades de mais de 500 mil habitantes (Censo de 2022): no fim de um endereço, o nome de uma é
# a cidade, e não o bairro de mesmo nome de outro município (D29).
BIG_CITIES = {"aparecida de goiania", "aracaju", "belem", "belo horizonte", "boa vista", "brasilia", "campinas",
              "campo grande", "contagem", "cuiaba", "curitiba", "duque de caxias", "feira de santana", "florianopolis",
              "fortaleza", "goiania", "guarulhos", "jaboatao dos guararapes", "joao pessoa", "joinville",
              "juiz de fora", "londrina", "macapa", "maceio", "manaus", "natal", "nova iguacu", "osasco", "palmas",
              "porto alegre", "porto velho", "recife", "ribeirao preto", "rio branco", "rio de janeiro", "salvador",
              "santo andre", "sao bernardo do campo", "sao goncalo", "sao jose dos campos", "sao luis", "sao paulo",
              "serra", "sorocaba", "teresina", "uberlandia", "vitoria"}
# Com a posição e sem uma cidade no texto, o que está a até isto de quem procura é perto: a rua daqui vale mais que a de
# mesmo nome, noutra cidade, que tem o número da casa (D29). Um bairro citado que existe em até DISTRICT_TOWNS
# municípios ainda diz qual é a cidade: "menino deus" é Porto Alegre; "centro" não é nenhuma.
NEAR_M = 30_000.0
DISTRICT_TOWNS = 3
# O texto que vem com um CEP é procurado a até isto do ponto dele (ou o raio do CEP, se maior), entre os primeiros
# POSTAL_TEXT_ROWS da busca comum: o que está longe sai depois.
POSTAL_TEXT_M = 1_000.0
POSTAL_TEXT_ROWS = 50
# O que fecha um endereço depois do estado ("Goiânia - GO, Brasil").
COUNTRY_WORDS = {"brasil", "brazil"}
# Os lugares que o nome do estado por extenso, e não só a sigla, situa ("Trancoso, Bahia"), além dos municípios.
TOWN_KINDS = {"place=city", "place=town", "place=village"}
# Sem nada com o bairro da busca, a rua é procurada a até isto do ponto dele, em até DISTRICT_TRIES bairros com o nome
# (docs/DECISOES.md, D24).
DISTRICT_REACH_M = 1_000.0
DISTRICT_ROWS = 50
DISTRICT_TRIES = 3
# Quantos resultados se leem para ficar só com as ruas de nome acabado na letra ("rua b 100").
LETTER_ROWS = 50
# O tipo do bairro, que a fonte do CEP muitas vezes não escreve: quem digita "Setor Coimbra" não diz mais que "Coimbra".
# Sozinho, ele também não cita um bairro ("rua 10 setor").
DISTRICT_FILLERS = "bairro setor residencial conjunto habitacional loteamento"

# Erros de digitação: quantos aceitar pelo tamanho da palavra digitada (menos de 4 letras, nenhum), como no Organic
# Maps; a primeira letra é a mesma ou do mesmo som (ou um h mudo no começo). A troca é pela mais perto, e entre as
# mais perto pela mais comum no pacote.
SOUND_GROUPS = ["ckqszx", "gj", "iy", "uvw"]
# Sem resultado em leitura nenhuma, troca-se UMA palavra de cada vez pelas vizinhas dela (_one_word): quantas vizinhas
# por palavra, e quantas buscas no total. A palavra errada pode existir no pacote ("kenedy"), e trocar todas de uma vez
# estraga as certas.
ONE_WORD_NEIGHBOURS = 3
ONE_WORD_TRIES = 12
# Com uma quadra no texto ("rua x quadra 12 lote 5"), quantos resultados se leem para pôr na frente as ruas que a têm
# (tabela `street_block`, D26): a mesma "Rua 1" existe em muitos bairros.
BLOCK_ROWS = 50


def max_errors(length: int) -> int:
    return 0 if length < 4 else 1 if length < 8 else 2


def edit_distance(a: str, b: str) -> int:
    """Letras a mais, a menos, trocadas, ou duas vizinhas trocadas de lugar (cada uma conta 1)."""
    prev2: List[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[len(b)]


def _same_sound(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in SOUND_GROUPS)


# Ordem, depois das palavras casadas, do município citado, do número da casa e do tipo da categoria: uma soma com
# estes pesos de notas de 0 a 1 (a ideia do modelo linear do Organic Maps, com os pesos calibrados nas buscas de
# verdade de buscas.json e nos testes):
# - W_FULL: o casamento das palavras da busca, em ordem, com o nome (name_score / 3), contando o município citado;
# - W_NAME: o mesmo sem as palavras do município citado ("rodoviaria de goiania" -> "Rodoviária de Campinas");
# - W_MUNICIPALITY: quanto do nome do município citado está no nome do registro;
# - W_COVER: quanto do nome a busca cobre (o nome comercial comprido, "Pet shop - banho e tosa - Jardim América", vale
#   menos que o bairro "Jardim América");
# - W_RANK: a importância (item.rank / 255);
# - W_PLACE: a importância do município do registro (das duas "Praça Cívica", a da capital);
# - W_DISTANCE: a perto, pelo logaritmo da distância (1 km e 10 km valem bem diferente; 500 e 600 km, quase igual),
#   zero a MAX_DISTANCE_KM ou mais.
# Só a categoria, com a posição: quantos quadrados em volta, um anel de cada vez, até achar `limit` registros.
CATEGORY_RINGS = (1, 2, 4)
W_FULL = 0.2
W_NAME = 0.4
W_MUNICIPALITY = 0.1
W_COVER = 0.2
W_RANK = 1.0
W_PLACE = 0.2
W_DISTANCE = 1.5
MAX_DISTANCE_KM = 2000.0


@dataclass
class Result:
    id: int
    cls: str
    kind: str
    name: str
    municipality: str
    district: Optional[str]
    lat: float
    lng: float
    distance_m: Optional[float] = None
    house_number: Optional[int] = None
    # Os critérios da ordem, na ordem em que valem (ver key em _search): as palavras casadas no nome ou no bairro
    # citado (`hits`), fora do município citado (`elsewhere`), a rua com o número da casa na escada (`house`), do tipo
    # da categoria (`kind_match`) e a nota (`score`, arredondada a 9 casas). Para quem porta a busca conferir cada
    # critério (docs/CONFORMIDADE.md); None no "que rua é esta?".
    criteria: Optional[Dict[str, Any]] = None
    # Só no resultado de um CEP (`cls` "postal_code"): o CEP, e o raio que cobre 9 de cada 10 endereços dele em volta
    # do ponto; None quando o ponto é o da casa ou o da sede do município.
    postal_code: Optional[int] = None
    radius_m: Optional[int] = None
    block: Optional[str] = None     # a quadra, quando o ponto é o dela (tabela `street_block`)

    @property
    def label(self) -> str:
        """'Rua 10, Setor Oeste, Goiânia'."""
        parts = [self.name or self.kind]
        if self.house_number is not None:
            parts.append(str(self.house_number))
        parts += [p for p in (self.district, self.municipality) if p and p != self.name]
        return ", ".join(parts)


class _Rules:
    """As tabelas de busca do pacote, lidas uma vez."""

    def __init__(self, db, cities: AbstractSet[str] = frozenset()) -> None:
        self.db = db
        self.cities = cities    # os municípios do país, de quem procura (search)
        self.has_vocab = _has_table(db, "vocab")
        # pacote anterior sem item.rank: a importância sai do tipo (ranks.rank), sem a população
        has_rank = any(r[1] == "rank" for r in db.execute("PRAGMA table_info(item)"))
        self.columns = ITEM_COLUMNS + (", i.rank" if has_rank else ", -1")
        self.municipality_rank: Dict[int, int] = (
            dict(db.execute("SELECT municipality, rank FROM item WHERE kind = 'municipality'")) if has_rank else {})
        # palavra -> {(alternativa, só a palavra inteira?)}
        self.alternatives: Dict[str, Set[Tuple[str, bool]]] = {}
        self.drop: List[str] = []
        for word, form, rule in db.execute("SELECT word, form, rule FROM word_form"):
            if rule == "drop_prefix":
                self.drop.append(word)
                continue
            # o número por extenso vale só inteiro: "10" casa com "dez", nunca com o começo de "dezesseis"
            self.alternatives.setdefault(word, set()).add((form, rule == "number"))
            if rule == "abbr":  # nos dois sentidos; a abreviação no nome vale só inteira ("St.", nunca "Styles")
                self.alternatives.setdefault(form, set()).add((word, True))
        self.categories = {w: k.split(",") for w, k in db.execute("SELECT word, kinds FROM category")}
        # as frases de categoria, sem as palavras vazias, da mais longa à mais curta
        self.category_phrases = sorted(((w, [t for t in w.split() if t not in STOPWORDS]) for w in self.categories
                                        if " " in w), key=lambda p: (-len(p[1]), p[0]))
        self.brands = ({w: k.split(",") for w, k in db.execute("SELECT word, kinds FROM brand")}
                       if _has_table(db, "brand") else {})
        self.municipalities = {fold(name): (mid, name)
                               for mid, name in db.execute("SELECT id, name FROM municipality")}
        self.names = {mid: name for _, (mid, name) in self.municipalities.items()}
        self.uf = next((str(value) for value, in db.execute("SELECT value FROM meta WHERE key = 'uf'")), "") \
            if _has_table(db, "meta") else ""
        self.districts: Dict[int, str] = (dict(db.execute("SELECT id, name FROM district"))
                                          if _has_table(db, "district") else {})
        self._options: Dict[Tuple[str, bool], List[Tuple[str, bool]]] = {}
        self._matched: Dict[Tuple[str, int, bool], List[Tuple[int, str, int, str]]] = {}
        # palavras que a busca entende sem estar nos nomes: nunca são "corrigidas" e servem de candidatas
        self.known: Set[str] = set(self.categories) | set(self.alternatives) | STOPWORDS | HOUSE_NUMBER_CONNECTORS
        self.known |= {f for forms in self.alternatives.values() for f, _ in forms} | NAME_NUMBER_WORDS
        self.known |= {w for phrase in self.drop for w in phrase.split()}
        self.known |= {t for _, tokens in self.category_phrases for t in tokens} | set(self.brands)

    @cached_property
    def district_points(self) -> List[Tuple[str, int, float, float]]:
        """(nome, município, lat, lng) de cada bairro."""
        if not self.districts:
            return []
        return [(name, mun, lat / database.SCALE, lng / database.SCALE)
                for name, mun, lat, lng in self.db.execute("SELECT name, municipality, lat, lng FROM district")]

    def correct_words(self, words: Sequence[str], force: bool = False) -> List[str]:
        return [self.correct(w, n == len(words) - 1, force) for n, w in enumerate(words)]

    def _in_vocab(self, word: str, prefix: bool) -> bool:
        if word in self.known or (prefix and any(k.startswith(word) for k in self.known)):
            return True
        if prefix:
            return bool(list(self.db.execute("SELECT 1 FROM vocab WHERE word >= ? AND word < ? LIMIT 1",
                                             (word, word + "{"))))
        return bool(list(self.db.execute("SELECT 1 FROM vocab WHERE word = ?", (word,))))

    def _candidates(self, word: str, k: int, prefix: bool) -> List[Tuple[str, int]]:
        """(palavra, registros) do pacote e das tabelas de busca que começam por uma letra do mesmo som, com o tamanho
        perto o bastante (a palavra digitada pela metade é comparada com o começo das outras)."""
        letters = next((g for g in SOUND_GROUPS if word[0] in g), word[0])
        low, high = len(word) - k, len(word) + k
        out: List[Tuple[str, int]] = []
        for first in letters:
            for start in (first, "h" + first):
                params = (start, start[:-1] + chr(ord(start[-1]) + 1), low + len(start) - 1,
                          10 ** 6 if prefix else high + len(start) - 1)
                out += list(self.db.execute("SELECT word, n FROM vocab WHERE word >= ? AND word < ? "
                                            "AND length(word) BETWEEN ? AND ?", params))
        out += [(w, 0) for w in self.known if w and _same_sound(w[0], word[0]) and (prefix or low <= len(w) <= high)]
        return out

    def _matches(self, word: str, k: int, prefix: bool) -> List[Tuple[int, str, int, str]]:
        """(erros, palavra a procurar, registros, candidata) das que parecem `word` com até `k` erros. Guardado: a
        busca que não acha nada compara a mesma palavra mais de uma vez, e a comparação é o que custa."""
        if (word, k, prefix) not in self._matched:
            self._matched[word, k, prefix] = [(d, chosen, n, cand) for cand, n in self._candidates(word, k, prefix)
                                              for d, chosen in _alike(word, cand, k, prefix)]
        return self._matched[word, k, prefix]

    def correct(self, word: str, prefix: bool, force: bool = False) -> str:
        """A palavra digitada, ou a mais parecida do pacote se ela não existe nele (ver max_errors e SOUND_GROUPS).
        Com `prefix` (a última palavra, ainda sendo digitada), vale o começo de uma palavra. Com `force` (a busca não
        achou nada), também a palavra que existe no pacote vira a vizinha mais comum, menos as das tabelas de busca."""
        k = max_errors(len(word))
        if not self.has_vocab or k == 0 or not word.isalpha():
            return word
        if (word in self.known) if force else self._in_vocab(word, prefix):
            return word
        best: Optional[Tuple[int, int, bool, str]] = None
        for d, chosen, n, cand in self._matches(word, k, prefix):
            if force and (chosen == word or cand == word):
                continue
            if force:  # a vizinha mais comum, não a mais perto (a mais perto é a própria palavra)
                d = 0
            # no empate, a palavra inteira (diz o município: "goiana" -> "goiania", não "goiani")
            option = (d, -n, chosen != cand, chosen)
            if best is None or option < best:
                best = option
        return best[3] if best else word

    def neighbours(self, word: str, prefix: bool) -> List[Tuple[int, int, bool, str]]:
        """As palavras parecidas com `word`, que não é ela, da mais perto e mais comum para a menos, no máximo
        ONE_WORD_NEIGHBOURS, como (erros, -registros, só um começo?, palavra). Uma de 3 letras, que `correct` não toca,
        aqui pode ganhar uma letra."""
        k = max_errors(len(word)) or (1 if len(word) == 3 else 0)
        if not self.has_vocab or k == 0 or not word.isalpha() or word in self.known:
            return []
        found: Dict[str, Tuple[int, int, bool, str]] = {}
        for d, chosen, n, cand in self._matches(word, k, prefix):
            if chosen == word or (len(word) == 3 and len(chosen) != 4):
                continue
            option = (d, -n, chosen != cand, chosen)
            if chosen not in found or option < found[chosen]:
                found[chosen] = option
        return sorted(found.values())[:ONE_WORD_NEIGHBOURS]

    def options(self, word: str, last: bool) -> List[Tuple[str, bool]]:
        """(termo, inteiro?) de uma palavra digitada: ela mesma e as alternativas. Número e letra solta valem
        inteiros, menos na última palavra (quem digita ainda não terminou)."""
        if (word, last) not in self._options:
            own = (word, (word.isdigit() or len(word) == 1) and not last)
            others = sorted(a for a in self.alternatives.get(word, set()) if a[0] and a[0] != word)
            self._options[word, last] = [own] + [(a, exact or ((a.isdigit() or len(a) == 1) and not last))
                                                 for a, exact in others]
        return self._options[word, last]


def _alike(word: str, cand: str, k: int, prefix: bool) -> Iterator[Tuple[int, str]]:
    """(erros, palavra a procurar) de cada jeito de `cand` parecer `word` com até `k` erros: inteira ou, com `prefix`,
    pelo começo (1 letra a mais ou a menos que a digitada). O h mudo no começo dela não conta."""
    bare = cand[1:] if cand[0] == "h" and word[0] != "h" else cand
    lengths = range(max(1, len(word) - 1), len(word) + 2) if prefix else [len(bare)]
    for length in lengths:
        piece = bare[:length]
        if not piece or not _same_sound(piece[0], word[0]):
            continue
        d = edit_distance(word, piece)
        if d <= k:
            yield d, cand[:length + (len(cand) - len(bare))] if prefix else cand


def _has_table(db, name: str) -> bool:
    return bool(list(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,))))


@dataclass
class _Parsed:
    text: List[str]              # as palavras de texto (sem as vazias e sem as da categoria)
    kinds: List[str]             # os tipos da categoria ou da marca
    target: Optional[int]        # o município citado
    mun_words: Set[str]          # as palavras do nome dele
    words: List[str]             # todas as palavras sem as vazias, na ordem
    category_words: List[str]    # as palavras da categoria (a palavra, ou as da frase); a marca fica no texto
    # o nome do município também está antes dele ("avenida itapemirim 30 itapemirim"): é do nome da rua, e a cidade é
    # mesmo a citada
    repeated: bool = False


def _parse(rules: _Rules, folded: str) -> _Parsed:
    for prefix in sorted(rules.drop, key=len, reverse=True):
        if folded.startswith(prefix + " "):
            folded = folded[len(prefix) + 1:]
            break
    words = folded.split()
    # o município citado fecha a busca ("rua 90 goiania", "rua 10 aparecida de goiania"); o nome mais longo vence.
    # No meio da busca, o nome de um município é só palavra ("avenida anhanguera goiania": Anhanguera também é
    # município)
    target = None
    mun_words: Set[str] = set()
    for i in range(len(words)):
        phrase = " ".join(words[i:])
        if phrase in rules.municipalities:
            target, mun_words = rules.municipalities[phrase][0], set(words[i:])
            break
    only_municipality = bool(words) and set(words) <= mun_words
    repeated = bool(mun_words) and not only_municipality and mun_words <= set(words[:i])
    words = [w for w in words if w not in STOPWORDS] or words
    kinds: List[str] = []
    text = list(words)
    category_words: List[str] = []
    if only_municipality:  # "feira de santana" é o município, não uma busca de feiras
        return _Parsed(text, kinds, target, mun_words, words, category_words)
    # a frase de categoria primeiro, a mais longa ("posto de saude" antes de "posto"), sem as palavras vazias dela
    for phrase, tokens in rules.category_phrases:
        for i in range(len(text) - len(tokens) + 1):
            if text[i:i + len(tokens)] == tokens:
                kinds, category_words = rules.categories[phrase], tokens
                text = text[:i] + text[i + len(tokens):]
                break
        if kinds:
            break
    if not kinds:
        for i, w in enumerate(text):
            if w in rules.categories:
                kinds, category_words = rules.categories[w], [w]
                text = text[:i] + text[i + 1:]
                break
    if not kinds:  # a marca puxa o tipo dela, mas fica no texto ("ipiranga")
        kinds = next((rules.brands[w] for w in text if w in rules.brands), [])
    return _Parsed(text, kinds, target, mun_words, words, category_words, repeated)


def _without_municipality(parsed: _Parsed, words: List[str]) -> List[str]:
    """[words] sem as palavras do município citado; se elas também estão no nome da rua, sai só a última de cada."""
    if not parsed.repeated:
        return [w for w in words if w not in parsed.mun_words]
    out = list(words)
    for w in parsed.mun_words & set(out):
        del out[len(out) - 1 - out[::-1].index(w)]
    return out


def house_number_in(words: Sequence[str]) -> Optional[Tuple[int, List[str]]]:
    """(número da casa, as palavras sem ele e sem o "n"/"numero" antes dele), ou None se a busca não traz um."""
    for i in range(len(words) - 1, 0, -1):
        if not words[i].isdigit():
            continue
        start = i - 1 if words[i - 1] in HOUSE_NUMBER_CONNECTORS else i
        before = words[start - 1] if start >= 1 else ""
        number = int(words[i])
        if (start == i and (before in NAME_NUMBER_WORDS or (len(before) == 1 and not before.isdigit()))) \
                or not before or not 0 < number <= MAX_HOUSE_NUMBER:
            return None
        return number, list(words[:start]) + list(words[i + 1:])
    return None


def letter_number(words: Sequence[str]) -> Tuple[List[str], str]:
    """("rua b n 100", "b") de "rua b 100": o último número vem logo depois de uma letra solta. Ele costuma ser do nome
    ("avenida t 63"); se nada se acha assim, é o da casa, numa rua com o nome acabado na letra. ([], "") sem isso."""
    at = next((i for i in range(len(words) - 1, 1, -1) if words[i].isdigit()), 0)
    letter = words[at - 1] if at else ""
    if len(letter) != 1 or not letter.isalpha() or letter in HOUSE_NUMBER_CONNECTORS:
        return [], ""
    return [*words[:at], "n", *words[at:]], letter


def _without_pairs(words: Sequence[str], heads: Set[str], instead: str = "") -> List[str]:
    """As palavras sem cada uma de `heads` que leva um número ou uma letra, e sem o que ela leva; com `instead`, só o
    lugar dela muda ("lote 14" -> "n 14"), se é número."""
    out: List[str] = []
    n = 0
    while n < len(words):
        value = words[n + 1] if n + 1 < len(words) else ""
        if words[n] not in heads or not (value[:1].isdigit() or len(value) == 1):
            out.append(words[n])
            n += 1
            continue
        if instead and value.isdigit():
            out += [instead, value]
        n += 2
    return out


def address_forms(words: Sequence[str], short: bool = True) -> List[str]:
    """As palavras dobradas com o endereço escrito do jeito que a busca lê: sem o "s/n" ("rua x s n" -> "rua x"), com
    "qd12" e "lt5" como cabeça e valor ("quadra 12", "lote 5"), sem o "nº" entre os dois ("quadra no 12"), com a letra
    no número da quadra ("quadra 12 a" -> "quadra 12a") e sem ela no da casa ("rua x 50 a" -> "rua x 50"), e sem o andar
    ("2o andar", "terreo") nem a palavra "bairro". O "e" e o "n" depois do número não são letra dele ("quadra 12 e lote
    5", "quadra 12 n 50").

    Com `short`, também "q 12" e "q12" e, logo depois da quadra, "l 5" e "l5": sozinho, o "l" é nome ("l2 sul quadra
    605")."""
    split: List[str] = []
    for n, word in enumerate(words):
        glued = GLUED_BLOCK.fullmatch(word)
        head, value = (glued[1], glued[2]) if glued else (word, words[n + 1] if n + 1 < len(words) else "")
        named = bool(split) and split[-1] in NAMING_WORDS
        if head in SHORT_HEADS:
            read = short and not named and value[:1].isdigit() and (
                head == "q" or any(w in BLOCK_WORDS for w in split[-3:-1]))
        else:
            read = bool(glued) and not named
        split += [SHORT_HEADS.get(head, head), *([value] if glued else [])] if read else [word]
    marked: List[str] = []
    n = 0
    while n < len(split):
        mark = next((m for m in NO_NUMBER_MARKS if tuple(split[n:n + len(m)]) == m), ())
        after = split[n + len(mark)] if n + len(mark) < len(split) else ""
        if mark and marked and marked[-1] not in NAMING_WORDS and not after.isdigit():
            n += len(mark)
        else:
            marked.append(split[n])
            n += 1
    out: List[str] = []
    heads = BLOCK_WORDS | LOT_WORDS
    for n, word in enumerate(marked):
        before = out[-1] if out else ""
        owner = out[-2] if len(out) > 1 else ""   # de quem é o número que vem antes
        after = marked[n + 1] if n + 1 < len(marked) else ""
        if word in HOUSE_NUMBER_CONNECTORS and before in heads and after[:1].isdigit():
            continue
        if (word in FLOOR_WORDS or word == "bairro" and after) and len(out) > 1:
            continue
        if word == "andar" and len(out) > 2 and re.fullmatch(r"[0-9]{1,2}[oa]?", before) \
                and not after[:1].isdigit() and after not in FLOOR_WORDS:
            out.pop()
            continue
        if len(word) == 1 and word.isalpha() and word not in ("e", "n") and before.isdigit() and not after.isdigit():
            if owner in heads:
                out[-1] += word
                continue
            if len(owner) > 1 and owner not in NAME_NUMBER_WORDS and owner not in UNIT_WORDS:
                continue
        out.append(word)
    return out


def looser(words: Sequence[str]) -> List[List[str]]:
    """O que procurar, em ordem, quando a busca inteira não acha nada e traz lote, quadra, complemento ou "s/n": o
    endereço como a busca o lê (address_forms); sem o apartamento e com o lote como número da casa ("qr 425 conjunto 1
    lote 14" -> "... n 14"); sem o lote; sem a quadra; e tudo de novo com a quadra e o lote dados por uma letra só."""
    out: List[List[str]] = []
    for short in (False, True):
        tidy = address_forms(words, short)
        whole = _without_pairs(tidy, UNIT_WORDS)
        without_lot = _without_pairs(whole, LOT_WORDS)
        for step in (tidy, _without_pairs(whole, LOT_WORDS, "n"), without_lot,
                     _without_pairs(without_lot, BLOCK_WORDS)):
            if step and step != list(words) and step not in out:
                out.append(step)
    return out


def other_forms(words: Sequence[str]) -> List[List[str]]:
    """A mesma busca de outros jeitos: sem o zero à esquerda ("rua 09" -> "rua 9"); com a letra e o número separados
    ("rua t53" -> "rua t 53", "br153" -> "br 153") e juntos ("w 3 sul" -> "w3 sul"); e sem o bloco e o conjunto ("scs
    quadra 1 bloco a" -> "scs quadra 1")."""
    bare = [w.lstrip("0") or w if w.isdigit() else w for w in words]
    split: List[str] = []
    joined: List[str] = []
    for word in words:
        glued = re.fullmatch(r"([a-z]{1,2})([0-9]{1,4}[a-z]?)", word)
        split += [glued[1], glued[2]] if glued else [word]
        if joined and word.isdigit() and len(joined[-1]) == 1 and joined[-1].isalpha() and joined[-1] not in ("e", "n"):
            joined[-1] += word
        else:
            joined.append(word)
    forms = (bare, split, joined, _without_pairs(words, BUILDING_WORDS))
    return [form for form in forms if form and form != list(words)]


def street_parts(words: Sequence[str], first: int = 0) -> List[List[str]]:
    """Os pedaços de um endereço dobrado, sem a cidade, que podem ser só a rua, do mais comprido ao mais curto: até um
    número, que fica ("rua x 50 bloco b" -> "rua x n 50"); até a primeira vírgula, depois de `first` palavras; e antes
    do "s/n", do zero e de uma palavra de AFTER_STREET ("rua x jardim y" -> "rua x")."""
    out: List[List[str]] = []
    for i in range(len(words) - 1, 0, -1):
        street, word = list(words[:i]), words[i]
        number = re.fullmatch(r"0*([1-9][0-9]{0,4})[a-z]?", word)
        parts: List[List[str]] = []
        if number and street[-1] not in ADDRESS_HEADS and street[-1] not in BUILDING_WORDS:
            named = street[:-1] if street[-1] in HOUSE_NUMBER_CONNECTORS else street
            parts.append([*named, "n", number[1]])
        if i == first or word in AFTER_STREET or not word.strip("0") \
                or any(tuple(words[i:i + len(mark)]) == mark for mark in NO_NUMBER_MARKS):
            parts.append(street)
        out += [part for part in parts if _says_street(street) and part not in out]
    return out


def asked_km(words: Sequence[str]) -> Optional[Tuple[Optional[Tuple[str, int]], int]]:
    """((sigla, número) da rodovia, ou None se a busca não a diz; o km) quando a busca traz "km N", ou None."""
    pairs = [(a, int(b)) for a, b in zip(words, words[1:]) if b.isdecimal()]
    km = next((n for word, n in pairs if word in KM_WORDS), None)
    return None if km is None else (next((p for p in pairs if p[0] in ROAD_WORDS), None), km)


def other_marker(name: str, asked: Tuple[Optional[Tuple[str, int]], int]) -> bool:
    """O marco ("SP-330 km 50") não é o que a busca pediu (asked_km): outro km ou outra rodovia."""
    road, km = asked
    words = fold(name).split()
    return words[-1] != str(km) or (road is not None and (words[0], int(words[1])) != road)


def before_state(words: Sequence[str], uf: str) -> Tuple[List[str], bool]:
    """(as palavras antes do estado `uf`, se quem o diz é a sigla) de uma busca que termina com ele: "campina grande pb"
    e "campina grande paraiba brasil", no pacote da Paraíba, dão "campina grande". ([], False) sem o estado no fim, ou
    só com ele."""
    if uf not in config.STATES:
        return [], False
    end = list(words[:-1] if words and words[-1] in COUNTRY_WORDS else words)
    for state, by_initials in (([uf.lower()], True), (fold(config.STATES[uf]).split(), False)):
        if len(end) > len(state) and end[-len(state):] == state:
            return end[:-len(state)], by_initials
    return [], False


def other_place(words: Sequence[str], uf: str, cities: AbstractSet[str] = frozenset()) -> str:
    """O lugar de fora que o texto traz no fim, com ou sem "brasil" depois: a sigla de outro estado ("rua augusta 500
    sao paulo sp") ou, sem ela, uma cidade de `cities`, com ou sem o nome do estado ("... consolacao sao paulo"); vazio
    se não traz. "vila esperanca" e "parque alvorada" são bairros, e não essas cidades."""
    at = len(words) - int(bool(words) and words[-1] in COUNTRY_WORDS)
    last = words[at - 1] if at else ""
    if last.upper() in config.STATES and last.upper() != uf:
        return last
    states = [fold(name).split() for name in config.STATES.values()]
    ends = [at, *(at - len(state) for state in states if list(words[max(0, at - len(state)):at]) == state)]
    return next((name for end in ends for i in range(end) for name in [" ".join(words[i:end])]
                 if name in cities and not (i and words[i - 1] in DISTRICT_TYPES)), "")


def _readings(db, rules: _Rules, words: List[str]) -> List[Tuple[List[str], str]]:
    """As leituras de uma busca que pode terminar com o estado, a segunda só se a primeira não responde: as palavras a
    procurar e, se houver, a cidade em que o primeiro resultado tem de estar. Todo registro é do estado do pacote e
    nenhum o diz: depois do nome de um lugar ("hotel campina grande pb"), ele não é palavra a procurar.

    O nome do estado é também o de ruas, de bairros e de hotéis: ele só é o estado depois do nome de um município ("rua
    dois campina grande paraiba") ou do nome inteiro de uma cidade ou vila ("trancoso bahia"). São Paulo, Rio de Janeiro
    e Goiás são ainda cidades: o "pacaembu sao paulo" e a "rua barao de mesquita rio de janeiro", um bairro e uma rua
    com nome de município, ficam na capital, se ela os tem."""
    place, by_initials = before_state(words, rules.uf)
    if not place:
        return [(words, "")]
    fixed = rules.correct_words(place)
    phrases = [" ".join(fixed[i:]) for i in range(len(fixed))]
    # onde começa, no fim das palavras, o nome do lugar
    start = next((i for i, phrase in enumerate(phrases) if phrase in rules.municipalities), None)
    if start is None:
        rows = _rows(db, "SELECT i.name, i.kind FROM item_text JOIN item i ON i.id = item_text.docid "
                         f"WHERE item_text MATCH ? AND i.cls = 'place' LIMIT {MAX_ROWS}", [f"name:{fixed[-1]}"])
        names = {fold(name) for name, kind in rows if by_initials or kind in TOWN_KINDS}
        start = next((i for i, phrase in enumerate(phrases) if phrase in names and (by_initials or i == 0)), None)
    mun, capital = rules.municipalities.get(fold(config.STATES[rules.uf]), (None, ""))
    if start is not None and (by_initials or start == 0 and not any(
            m == mun and fold(name) == phrases[0] for name, m, _, _ in rules.district_points)):
        return [(place, "")]
    if start and _says_street(fixed[:start]):
        return [(words, capital), (place, "")] if capital else [(place, "")]
    return [(words, ""), (place, "")]


def _says_street(words: Sequence[str]) -> bool:
    """As palavras dizem uma rua, com um nome ou um número, e não só o tipo dela?"""
    return any(w not in NAME_NUMBER_WORDS and w not in STOPWORDS for w in words)


def _combinations(rules: _Rules, words: Sequence[str], prefix_last: bool = True) -> List[str]:
    options = []
    for n, w in enumerate(words):
        options.append([a if exact else a + "*" for a, exact in rules.options(w, prefix_last and n == len(words) - 1)])
    out = []
    for combo in itertools.islice(itertools.product(*options), MAX_COMBINATIONS):
        out.append(" ".join(combo))
    return out


def match_strings(db, query: str) -> List[str]:
    """As MATCH que a busca faria (para conferir que nenhuma mistura OR e AND)."""
    rules = _Rules(db)
    folded = " ".join(rules.correct_words(fold(query).split()))
    parsed = _parse(rules, folded)
    out = _combinations(rules, parsed.text) if parsed.text else []
    if parsed.category_words:
        out += _combinations(rules, parsed.text + parsed.category_words)
    return out


def _name_hits(rules: _Rules, words: Sequence[str], name: str, last_word: str = "") -> int:
    """Quantas palavras da busca casam com uma palavra do nome (com as alternativas)."""
    tokens = database.index_text(name).split()
    hits = 0
    for w in words:
        for a, exact in rules.options(w, w == last_word):
            if any(t == a if exact else t.startswith(a) for t in tokens):
                hits += 1
                break
    return hits


@lru_cache(maxsize=1 << 15)
def _district_words(name: str) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """(as palavras do bairro sem as vazias, as que o dizem: sem o tipo dele)."""
    tokens = tuple(t for t in fold(name).split() if t not in STOPWORDS)
    return tokens, tuple(t for t in tokens if t not in DISTRICT_FILLERS.split()) or tokens


def _cited(rules: _Rules, words: Sequence[str], district: str, last_word: str = "") -> List[str]:
    """As palavras da busca que são do bairro, se ela o cita: traz todas as palavras dele, menos o tipo ("rua 10 setor
    oeste" cita o Setor Oeste; "rua 10 setor", não)."""
    tokens, names = _district_words(district)
    if not names or not all(any(_token_match(rules, w, t, w == last_word) for w in words) for t in names):
        return []
    return [w for w in words if any(_token_match(rules, w, t, w == last_word) for t in tokens)]


def _token_match(rules: _Rules, word: str, token: str, last: bool) -> int:
    """2 a palavra (ou uma alternativa) é a do nome; 1 é o começo dela (prefixo); 0 nada."""
    best = 0
    for a, exact in rules.options(word, last):
        if token == a:
            return 2
        if not exact and token.startswith(a):
            best = 1
    return best


@lru_cache(maxsize=1 << 14)
def _name_readings(name: str) -> Tuple[Tuple[str, ...], ...]:
    """As palavras do nome sem as vazias: como está escrito e, se muda, com os números em algarismo (numerals.py), para
    a "Rua Vinte e Cinco de Março" valer o mesmo que a "Rua 25 de Março" em "rua 25 de marco"."""
    words = fold(name).split()
    readings = (tuple(w for w in reading if w not in STOPWORDS) for reading in (words, numerals.in_digits(words)))
    return tuple(tokens for tokens in dict.fromkeys(readings) if tokens)


def name_score(rules: _Rules, words: Sequence[str], name: str, prefix_last: bool = True) -> int:
    """Como as palavras da busca, em ordem, casam com o nome (sem as palavras vazias): 3 o nome é a busca, palavra
    por palavra inteira; 2 o nome começa com ela; 1 ela está no meio do nome; 0 o resto (palavras soltas)."""
    best = 0
    for tokens in _name_readings(name):
        for start in range(0, len(tokens) - len(words) + 1 if words else 0):
            found = [_token_match(rules, w, tokens[start + j], prefix_last and j == len(words) - 1)
                     for j, w in enumerate(words)]
            if all(found):
                if start > 0:
                    best = max(best, 1)
                elif len(words) == len(tokens) and all(m == 2 for m in found):
                    return 3
                else:
                    best = 2
    return best


def name_cover(rules: _Rules, words: Sequence[str], name: str, prefix_last: bool = True) -> float:
    """A fração das palavras do nome (sem as vazias) que alguma palavra da busca casa; a melhor das leituras dele."""
    best = 0.0
    for tokens in _name_readings(name):
        hit = sum(1 for t in tokens if any(_token_match(rules, w, t, prefix_last and n == len(words) - 1)
                                           for n, w in enumerate(words)))
        best = max(best, hit / len(tokens))
    return best


def street_cover(rules: _Rules, street: Sequence[str], name: str) -> Tuple[float, bool]:
    """(quanto do nome de uma rua as palavras de `street` trazem, de 0 a 1 e sem contar o tipo dela; o tipo é o mesmo?)
    de "rua santos dumont" e "Avenida Santos Dumont", (1, False). 0 se uma palavra não está nele inteira ou se ele não
    começa pela primeira: a "Avenida Jaime Brasil" não é a "avenida brasil", nem a "Rua Geraldo Melo" a "rua geral".
    Com duas inteiras, uma pode ser só o começo ("rua desemb silva barros"). O tipo que falta de um lado não conta, nem
    o título que só o nome traz ("rua floriano stein", a "Rua Vereador Floriano Stein")."""
    words = [w for w in street if w not in STOPWORDS]
    kind = words[0] if words and words[0] in STREET_TYPES else ""
    typed = words[1:] if kind else words
    best = (0.0, False)
    for tokens in _name_readings(name):
        own_kind = tokens[0] if tokens[0] in STREET_TYPES and len(tokens) > 1 else ""
        own = tokens[1:] if own_kind else tokens
        if len(own) > 1 and own[0] in TITLES and typed and not _token_match(rules, typed[0], own[0], False):
            own = own[1:]
        found = [[_token_match(rules, w, t, False) for t in own] for w in typed]
        whole = sum(1 for row in found if max(row) == 2)
        if not found or not found[0][0] or not all(max(row) for row in found) or len(found) - whole > int(whole > 1):
            continue
        same = not kind or not own_kind or _token_match(rules, kind, own_kind, False) == 2
        best = max(best, (sum(1 for column in zip(*found) if max(column)) / len(own), same))
    return best


def _closeness(meters: float) -> float:
    """1 no ponto, 0 a MAX_DISTANCE_KM ou mais, pelo logaritmo da distância."""
    return 1.0 - min(1.0, math.log10(1.0 + meters / 1000.0) / math.log10(1.0 + MAX_DISTANCE_KM))


def score(full: int, partial: int, rank: int, place_rank: int, mun_hits: int, mun_words: int,
          cover: Optional[float], distance_m: Optional[float]) -> float:
    """A nota (critério 5 da ordem), a soma com os pesos W_*: `full` e `partial` são o name_score com e sem as palavras
    do município citado (0 a 3); `rank` o do registro e `place_rank` o do município dele (0 a 255); `mun_hits` quantas
    das `mun_words` palavras do município citado estão no nome; `cover` o name_cover (None na busca só pela categoria
    com a posição); `distance_m` a distância até a posição (None sem ela). As parcelas somam nesta ordem."""
    weight = (W_FULL * full / 3 + W_NAME * partial / 3 + W_RANK * rank / ranks.MAX_RANK
              + W_PLACE * place_rank / ranks.MAX_RANK
              + (W_MUNICIPALITY * mun_hits / mun_words if mun_words else 0.0)
              + (0.0 if cover is None else W_COVER * cover))
    if distance_m is not None:
        weight += W_DISTANCE * _closeness(distance_m)
    return weight


def _rows(db, sql: str, params: Iterable) -> List[tuple]:
    return list(db.execute(sql, tuple(params)))


ITEM_COLUMNS = "i.id, i.cls, i.kind, i.name, i.municipality, i.district, i.lat, i.lng"


def corrected(db, query: str) -> str:
    """A busca dobrada com cada palavra que não está no pacote trocada pela mais parecida (a última, ainda sendo
    digitada, pelo começo de uma palavra)."""
    return " ".join(_Rules(db).correct_words(fold(query).split()))


def search(db, query: str, near: Optional[Tuple[float, float]] = None, limit: int = 10,
           cities: AbstractSet[str] = frozenset()) -> List[Result]:
    """Os `limit` primeiros resultados no pacote `db`. `near`: de onde se procura. `cities`: os nomes dobrados dos
    municípios do país (os da base), para o endereço de uma cidade que este pacote não tem não ir parar na de quem
    procura."""
    code = postal_search.parse(query)
    if code is not None:
        return _postal_search(db, code, near, limit)
    rules = _Rules(db, cities)
    words = fold(query).split()
    first = len(fold(postal_search.first_part(query)).split())
    block = block_in(words)
    if not block or not _has_table(db, "street_block"):
        return _answer(db, rules, words, near, limit, first)[1]
    found = _answer(db, rules, words, near, max(limit, BLOCK_ROWS), first)[1]
    return _in_block(db, found, block, near)[:limit]


def block_key(value: str) -> str:
    """O nome de uma quadra como o pacote grava e a busca compara: dobrado, sem espaço e sem zero à esquerda ("012" ->
    "12", "12-A" -> "12a"); vazio se não parece nome de quadra (até 4 algarismos e uma letra, ou uma letra e até 3)."""
    key = "".join(fold(value).split()).lstrip("0")
    return key if re.fullmatch(r"[0-9]{1,4}[a-z]?|[a-z][0-9]{0,3}", key) else ""


def block_in(words: Sequence[str]) -> str:
    """A quadra citada nas palavras dobradas ("quadra 12", "qd12", "q 12 a l 5" -> "12a"), ou vazio."""
    words = address_forms(words)
    for i, word in enumerate(words[:-1]):
        if word in BLOCK_WORDS:
            return block_key(words[i + 1])
    return ""


def _in_block(db, found: List[Result], block: str, near: Optional[Tuple[float, float]]) -> List[Result]:
    """As ruas que têm a quadra, no ponto dela, na frente das outras. A que já está no ponto do número da casa fica."""
    ids = [r.id for r in found if r.cls == "street" and r.house_number is None]
    points: Dict[int, Tuple[float, float]] = {}
    if ids:
        marks = ",".join("?" * len(ids))
        for street, blob in _rows(db, f"SELECT street, blocks FROM street_block WHERE street IN ({marks})", ids):
            point = decode_blocks(bytes(blob)).get(block)
            if point:
                points[street] = point
    for r in found:
        if r.cls == "street" and r.id in points:
            r.lat, r.lng = points[r.id]
            r.block = block
            r.distance_m = None if near is None else geo.dist_m(r.lat, r.lng, *near)
    return sorted(found, key=lambda r: r.block is None)


def decode_blocks(blob: bytes) -> Dict[str, Tuple[float, float]]:
    """{quadra: (lat, lng)} de uma linha de `street_block` (database.encode_blocks)."""
    out: Dict[str, Tuple[float, float]] = {}
    at = 0
    while at < len(blob):
        size = blob[at]
        name = blob[at + 1:at + 1 + size].decode("ascii")
        lat, lng = struct.unpack_from("<ii", blob, at + 1 + size)
        out[name] = (lat / database.SCALE, lng / database.SCALE)
        at += 9 + size
    return out


def _answer(db, rules: _Rules, typed: List[str], near: Optional[Tuple[float, float]],
            limit: int, first: int = 0) -> Tuple[List[str], List[Result]]:
    """(as palavras da leitura que respondeu, os resultados dela). `first`: as palavras antes da primeira vírgula."""
    rest: Tuple[List[str], List[Result]] = (typed, [])
    readings = _readings(db, rules, typed)

    def here_first(found: List[Result], texts: Iterable[Tuple[List[str], str]], first: int) -> List[Result]:
        """Um endereço de que nada se achou perto: antes, a rua na cidade de quem procura. Não se o texto diz a cidade
        do que se achou, com o nome dela no fim ou com um bairro que quase só ela tem."""
        if near is None or any(geo.dist_m(r.lat, r.lng, *near) <= NEAR_M for r in found):
            return found
        theirs, bodies = fold(found[0].municipality), [words for words, _ in texts]
        if any(_ends_with_city(words, theirs) for words in (typed, *bodies)):
            return found
        bodies = [words for words in bodies if street_parts(words, first)]    # só um texto que é mesmo um endereço
        for words in bodies:
            towns = {spot[0] for spot in _cited_district(rules, words, None, near)[1]}
            if rules.municipalities[theirs][0] in towns and len(towns) <= DISTRICT_TOWNS:
                return found
        here = next(filter(None, (_address(db, rules, words, near, limit, first, only_here=True)
                                  for words in bodies)), [])
        ids = {r.id for r in here}
        return [*here, *(r for r in found if r.id not in ids)][:limit]

    for words, city in readings:
        found = _search(db, rules, " ".join(rules.correct_words(words)), near, limit) if city \
            else _steps(db, rules, words, near, limit)
        if found and city in ("", found[0].municipality):
            return words, here_first(found, readings, first)
        rest = rest if rest[1] else (words, found)
    if rest[1]:
        return rest[0], here_first(rest[1], readings, first)
    # nada em leitura nenhuma: só agora, para não mudar o que já respondia
    others = [reading for form in other_forms(typed) for reading in _readings(db, rules, form)]
    tries: List[Tuple[Iterable[Tuple[List[str], str]], Any]] = [
        (readings, lambda words: _address(db, rules, words, near, limit, first)),
        (others, lambda words: _steps(db, rules, words, near, limit)),
        (others, lambda words: _address(db, rules, words, near, limit)),
        (readings, lambda words: _one_word(db, rules, words, near, limit)),
        (readings, lambda words: _address(db, rules, words, near, limit, first, swap=True))]
    for texts, attempt in tries:
        for words, city in texts:
            found = attempt(words)
            if found and city in ("", found[0].municipality):
                return words, here_first(found, others, 0) if texts is others else found
    return rest


def _address(db, rules: _Rules, words: Sequence[str], near: Optional[Tuple[float, float]], limit: int,
             first: int = 0, swap: bool = False, only_here: bool = False) -> List[Result]:
    """O último recurso de um endereço inteiro (docs/DECISOES.md, D28): só a rua, com o número, na cidade do fim; se o
    texto não traz uma, na de quem procura. Sai o que vem depois da rua: o complemento e o bairro que o pacote não
    conhece ou põe longe dela. Nada sem a cidade, com a de outro lugar (_cities_of) ou com o km de uma estrada (ela
    inteira não diz onde). Com `only_here`, só na cidade de quem procura.

    Em ordem, até achar: a rua; a de outro tipo ou sem o título ("Avenida Doutor X" que o mapa chama de Rua X); e, se o
    texto não começa com o tipo de uma rua, o lugar com o nome ("povoado terra nova, s/n"). Com `swap`, só a rua com uma
    palavra trocada, como em _one_word."""
    if not words or asked_km(words) and words[0] not in CITY_TYPES:
        return []
    found = next(filter(None, (_street_in(db, rules, body, city, near, limit, first, swap)
                               for body, city in _cities_of(db, rules, words, near, only_here))), [])
    for r in found:
        r.distance_m = None if near is None else geo.dist_m(r.lat, r.lng, *near)
    return found


def _ends_with_city(words: Sequence[str], city: str) -> bool:
    """O texto acaba com a cidade? "jardim goias" é um bairro, e não a cidade de Goiás."""
    at = len(words) - len(city.split())
    return at > 0 and " ".join(words[at:]) == city and words[at - 1] not in DISTRICT_TYPES


def _cities_of(db, rules: _Rules, words: Sequence[str], near: Optional[Tuple[float, float]],
               only_here: bool) -> Iterator[Tuple[List[str], List[str]]]:
    """(o que vem antes da cidade, a cidade) de cada leitura de um endereço: com a cidade do fim dele e, com a posição,
    na de quem procura. Esta, só se o texto não acaba com uma cidade ou um estado de fora (other_place), ou se a cidade
    do fim é aqui um bairro (_is_district); depois do tipo de um bairro ("jardim goias"), ela vem antes."""
    at = next((i for i in range(1, len(words)) if " ".join(words[i:]) in rules.municipalities), len(words))
    typed = [(list(words[:at]), list(words[at:]))] if at < len(words) and not only_here else []
    kind = at < len(words) and words[at - 1] in DISTRICT_TYPES
    yield from [] if kind else typed
    code = _municipality_at(db, *near) if near else 0
    if code in rules.names and (kind or _is_district(rules, words, at, code, near)):
        yield list(words), fold(rules.names[code]).split()
    yield from typed if kind else []


def _is_district(rules: _Rules, words: Sequence[str], at: int, municipality: int,
                 near: Optional[Tuple[float, float]]) -> bool:
    """O texto não acaba com outra cidade (a do estado começa em `at`), ou ela é aqui um bairro: do município, com ou
    sem o tipo ("campinas", em Goiânia); ou, a de outro estado que não é grande (BIG_CITIES), com o mesmo nome em
    qualquer município do pacote ("sao jose")."""
    city = " ".join(words[at:]) or other_place(words, rules.uf, rules.cities)
    start, spots = _cited_district(rules, words, municipality, near) if city else (0, [])
    return not city or bool(spots) and " ".join(words[start:]).endswith(city) \
        or at == len(words) and city not in BIG_CITIES and " ".join(words).endswith(city) \
        and any(fold(name) == city for name, *_ in rules.district_points)


def _street_in(db, rules: _Rules, body: List[str], city: List[str], near: Optional[Tuple[float, float]], limit: int,
               first: int, swap: bool) -> List[Result]:
    """O que _address acha em uma cidade, com o endereço `body` sem ela."""
    if len(body) > 2 and body[0] in STREET_TYPES and body[1] in STREET_TYPES:   # "rua rua do cruzeiro"
        body, first = body[1:], first - 1
    code, municipality = rules.municipalities[" ".join(city)]
    parts = street_parts(body, first)
    _, spots = _cited_district(rules, body, code, near) if parts else (0, [])
    spot = spots[0][1:] if spots else None

    def streets(typed: List[str], swapped: bool) -> List[Result]:
        street = typed[:-2] if typed[-2:-1] == ["n"] else typed
        if swapped:
            bare = street[2:] if len(street) > 2 and street[1] in TITLES else street[1:]
            typed, street = [*bare, *typed[len(street):]], bare
        kept: List[Tuple[bool, bool, float, int, Result]] = []
        for r in _search(db, rules, " ".join([*typed, *city]), spot or near, DISTRICT_ROWS):
            cover, same = street_cover(rules, street, r.name)
            if r.cls not in ("street", "road") or r.municipality != municipality or not same \
                    or cover < (1.0 if swapped else STREET_COVER) \
                    or swapped and fold(r.name).split()[0] not in SWAPPED_TYPES:
                continue
            far = geo.dist_m(r.lat, r.lng, *spot) if spot else 0.0
            kept.append((cover < 1.0, r.house_number is None, far, len(kept), r))
        return [r for *_, r in sorted(kept, key=lambda k: k[:4])]

    def attempts() -> Iterator[List[Result]]:
        whole = [(part, [rules.correct(w, False) for w in part]) for part in parts or [body]]
        if swap:
            part, typed = whole[-1] if parts else ([], [])    # o pedaço mais curto: a rua e o número
            # o nome de uma palavra só: a "rua nova" virava a "Rua Nove", e a "centenaria" é mesmo a Centenário
            alone = sum(1 for w in part if len(w) > 1 and w.isalpha() and w not in STOPWORDS
                        and w not in STREET_TYPES) < 2
            swaps = sorted((d, common, n, chosen) for n, word in enumerate(part)
                           for d, common, _, chosen in rules.neighbours(word, False)
                           if chosen != typed[n] and not (alone and (d > 1 or len(word) < ALONE_LETTERS)))
            for _, _, n, chosen in swaps[:ONE_WORD_TRIES]:
                yield streets([*typed[:n], chosen, *typed[n + 1:]], False)
            return
        for _, typed in whole if parts else []:
            yield streets(typed, False)
        for part, typed in whole:
            # "rua 10" não vira a "avenida 10": só um nome de verdade
            named = any(w.isalpha() and len(w) > 3 and w not in NAME_NUMBER_WORDS for w in part)
            if named and part[0] in SWAPPED_TYPES:
                yield streets(typed, True)
        for part in [] if body[0] in STREET_TYPES else [body, *parts]:
            name = [w for w in (part[1:] if part[0] in PLACE_TYPES else part) if w not in STOPWORDS]
            if name and (part is not body or body[0] in PLACE_TYPES):
                yield [r for r in _search(db, rules, " ".join([*name, *city]), near, limit) if r.cls == "place"
                       and r.kind != "municipality" and r.municipality == municipality
                       and name_score(rules, name, r.name, False) == 3]

    return next(filter(None, attempts()), [])[:limit]


def _one_word(db, rules: _Rules, words: Sequence[str], near: Optional[Tuple[float, float]],
              limit: int) -> List[Result]:
    """A busca com UMA palavra trocada por uma vizinha, as outras como na primeira tentativa (já corrigidas): vale o
    primeiro texto que acha algo, na ordem das vizinhas (menos erros, mais comum, mais perto do começo do texto), em
    ONE_WORD_TRIES buscas no máximo. Num endereço com número, nunca por uma categoria, que sairia do texto: "campinas"
    virava "camping", e a rua de outra cidade respondia."""
    fixed = rules.correct_words(words)
    swaps = sorted((d, common, n, chosen) for n, word in enumerate(words)
                   for d, common, _, chosen in rules.neighbours(word, n == len(words) - 1) if chosen != fixed[n]
                   and not (chosen in rules.categories and house_number_in(fixed)))
    for _, _, n, chosen in swaps[:ONE_WORD_TRIES]:
        found = _search(db, rules, " ".join([*fixed[:n], chosen, *fixed[n + 1:]]), near, limit)
        if found:
            return found
    return []


def _steps(db, rules: _Rules, words: Sequence[str], near: Optional[Tuple[float, float]], limit: int) -> List[Result]:
    """A busca de um texto e, enquanto nada tem todas as palavras dele, o que se tenta depois, em ordem."""
    # cada palavra que não está no pacote, trocada pela mais parecida (erro de digitação); daqui em diante, só esta
    corrected = rules.correct_words(words)
    folded = " ".join(corrected)
    found = _search(db, rules, folded, near, limit)
    if not found and rules.has_vocab:
        # nada: o erro pode ter dado outra palavra do pacote ("goiana" por "goiania"); de novo, com a vizinha mais comum
        forced = " ".join(rules.correct_words(words, force=True))
        if forced != folded:
            found = _search(db, rules, forced, near, limit)
    # daqui em diante, as palavras do endereço são as digitadas: "apto", que não é nome de nada, virava "alto"
    # (e a corrigida pode ser duas: "postodesaude")
    fixed = [t for w, c in zip(words, corrected)
             for t in ([w] if w in ADDRESS_HEADS or w in FLOOR_WORDS else c.split())]
    return found or next(filter(None, _fallbacks(db, rules, fixed, near, limit)), [])


def _fallbacks(db, rules: _Rules, words: List[str], near: Optional[Tuple[float, float]],
               limit: int) -> Iterator[List[Result]]:
    """O que cada tentativa acha, na ordem, quando nada tem todas as palavras: sem o apartamento, o lote e a quadra; a
    rua sem o bairro, perto dele; e o número que vem depois de uma letra como o da casa ("rua b 100")."""
    texts = [words, *(simpler for simpler in looser(words) if not _only_a_number(rules, simpler))]
    for text in texts[1:]:
        yield _search(db, rules, " ".join(text), near, limit)
    for text in texts:
        yield _around_district(db, rules, text, near, limit)
    for text in texts:
        numbered, letter = letter_number(text)
        if letter:
            for found in (_search(db, rules, " ".join(numbered), near, LETTER_ROWS),
                          _around_district(db, rules, numbered, near, LETTER_ROWS)):
                yield [r for r in found if fold(r.name).split()[-1:] == [letter]][:limit]


def _only_a_number(rules: _Rules, words: Sequence[str]) -> bool:
    """Sem a quadra, sobrou só um número solto ("quadra 138, 17, planaltina"): ele não diz uma rua."""
    parsed = _parse(rules, " ".join(words))
    rest = [w for w in _without_municipality(parsed, parsed.text) if w not in HOUSE_NUMBER_CONNECTORS]
    return bool(rest) and all(w.isdigit() for w in rest)


def _cited_district(rules: _Rules, words: Sequence[str], target: Optional[int], near: Optional[Tuple[float, float]]) \
        -> Tuple[int, List[Tuple[int, float, float]]]:
    """(onde começa, os pontos dele) do bairro que as palavras do fim citam: depois da rua, o nome inteiro de um. Com
    vários de mesmo nome, antes o mais perto de quem procura; sem a posição, o da cidade mais importante."""
    # só os bairros da cidade em que a última palavra é do nome: as outras se conferem a cada começo possível
    last = next((w for w in reversed(words) if w not in STOPWORDS), "")
    names: Dict[str, List[Tuple[int, float, float]]] = {}
    for name, mun, lat, lng in rules.district_points:
        if target in (None, mun) and (name in names or any(_token_match(rules, last, t, False)
                                                           for t in _district_words(name)[0])):
            names.setdefault(name, []).append((mun, lat, lng))
    for i in range(1, len(words)):
        cited = [w for w in words[i:] if w not in STOPWORDS]
        if not cited or not _says_street(words[:i]):
            continue
        spots = [spot for name, found in names.items() if len(_cited(rules, cited, name)) == len(cited)
                 for spot in found]
        if spots:
            spots.sort(key=lambda s: geo.dist_m(s[1], s[2], *near) if near else -rules.municipality_rank.get(s[0], 0))
            return i, spots
    return 0, []


def _around_district(db, rules: _Rules, words: Sequence[str], near: Optional[Tuple[float, float]],
                     limit: int) -> List[Result]:
    """Nada tem todas as palavras, e as do fim (antes da cidade) são o nome inteiro de um bairro: a rua, sem ele, perto
    dele. O bairro de uma rua no pacote é o do meio dela: "avenida t 63 setor bueno" não achava a avenida, que tem o
    meio no Jardim América."""
    target = _parse(rules, " ".join(words)).target
    city = next((words[i:] for i in range(len(words)) if " ".join(words[i:]) in rules.municipalities), [])
    words = words[:len(words) - len(city)]
    at, spots = _cited_district(rules, words, target, near)
    for mun, lat, lng in spots[:DISTRICT_TRIES]:
        text = " ".join([*words[:at], *(city or fold(rules.names.get(mun, "")).split())])
        around = _within_reach(db, _search(db, rules, text, (lat, lng), DISTRICT_ROWS), lat, lng)
        if around:
            for r in around:
                r.distance_m = None if near is None else geo.dist_m(r.lat, r.lng, *near)
            return around[:limit]
    return []


def _within_reach(db, found: Sequence[Result], lat: float, lng: float) -> List[Result]:
    """Os que ficam a até DISTRICT_REACH_M do ponto do bairro. A rua sem número da casa vem no lugar dela mais perto
    dele: quem diz o bairro quer a avenida ali, e não no meio dela, a quilômetros."""
    streets = [r.id for r in found if r.cls in ("street", "road") and r.house_number is None]
    nearest: Dict[int, Tuple[float, float, float]] = {}
    if streets and _has_table(db, "street_line"):
        cells = _cells_around(lat, lng)
        marks, ids = ",".join("?" * len(cells)), ",".join("?" * len(streets))
        for item, coords in _rows(db, f"SELECT item, coords FROM street_line WHERE cell IN ({marks}) "
                                      f"AND item IN ({ids})", [*cells, *streets]):
            spot = street_lines.closest(lat, lng, street_lines.decode(bytes(coords)))
            nearest[item] = min(spot, nearest.get(item, spot))
    out = []
    for r in found:
        meters, r.lat, r.lng = nearest.get(r.id, (geo.dist_m(r.lat, r.lng, lat, lng), r.lat, r.lng))
        if meters <= DISTRICT_REACH_M:
            out.append(r)
    return out


def _postal_search(db, code: postal_search.Query, near: Optional[Tuple[float, float]], limit: int) -> List[Result]:
    """O lugar do CEP, com o número da casa quando o texto traz um e a rua o tem na escada. O texto que o lugar não
    explica ("farmacia 74120-020"; a rua, num CEP que é da cidade toda) é procurado em volta dele: vem depois do CEP de
    uma rua, que já é um lugar só, e antes dos outros."""
    place = postal_search.find(db, code.cep)
    if place is None:
        return []
    rules = _Rules(db)
    municipality = rules.names.get(place.municipality, str(place.municipality))
    district = rules.districts.get(place.district or 0) or place.place
    name = place.name
    if place.street is not None:
        ((name,),) = _rows(db, "SELECT name FROM item WHERE id = ?", [place.street])
    if place.kind in ("city", "municipality") or not (name or district):
        name, district = municipality, None
    own = Result(place.street or 0, "postal_code", f"postal_code={place.kind}", name or district or "", municipality,
                 district, place.lat, place.lng, postal_code=place.cep, radius_m=place.radius)
    house = _address_number(code.words)
    point = house_position(db, place.street, house.number) if house and place.street is not None else None
    if house and point:
        own.lat, own.lng = point
        own.house_number, own.radius_m = house.number, None
    others = []
    known = f"{own.name} {district or ''} {municipality} {DISTRICT_FILLERS}"
    left = [w for w in (house.others if house else code.words) if w not in STOPWORDS]
    if place.radius is not None and any(not _name_hits(rules, [w], known) for w in left):
        others = [r for r in _around_code(db, rules, code, place, house, municipality) if r.id != place.street]
    found = [own, *others] if place.kind == "street" else [*others[:limit - 1], own]
    for r in found:
        r.distance_m = None if near is None else geo.dist_m(r.lat, r.lng, *near)
    return found[:limit]


class HouseNumber(NamedTuple):
    number: int
    position: int              # a palavra do número no texto
    others: Tuple[str, ...]    # o texto sem ele


def _around_code(db, rules: _Rules, code: postal_search.Query, place: postal_search.Place,
                 house: Optional[HouseNumber], municipality: str) -> List[Result]:
    """O texto que veio com o CEP, procurado em volta dele: a rua e o número ("rua 5 120"); sem nada, a primeira parte
    do endereço. O bairro fica de fora: com ele, a busca achava uma rua onde acha seis (docs/CEP.md)."""
    texts = [code.words[:house.position + 1]] if house and house.position else []
    reach = max(POSTAL_TEXT_M, float(place.radius or 0))
    for words in dict.fromkeys([*texts, code.head]):
        parsed = _parse(rules, " ".join(rules.correct_words(words)))
        # o município fecha a busca, menos na categoria sozinha, que já procura por perto
        text = [*words, municipality] if parsed.text and parsed.target is None else list(words)
        found = [r for r in search(db, " ".join(text), near=(place.lat, place.lng), limit=POSTAL_TEXT_ROWS)
                 if geo.dist_m(r.lat, r.lng, place.lat, place.lng) <= reach]
        if found:
            return found
    return []


def _address_number(words: Sequence[str]) -> Optional[HouseNumber]:
    """O número da casa de um endereço com CEP: o primeiro que não é do nome da rua nem do complemento ("rua 10 152
    apto 302" -> 152; "avenida t 63 1200 sala 5" -> 1200), ou None."""
    for i, word in enumerate(words):
        if not word.isdigit() or not 0 < int(word) <= MAX_HOUSE_NUMBER:
            continue
        before = words[i - 1] if i else ""
        if before in HOUSE_NUMBER_CONNECTORS:
            return HouseNumber(int(word), i, (*words[:i - 1], *words[i + 1:]))
        if before not in NAME_NUMBER_WORDS and before not in UNIT_WORDS and (len(before) != 1 or before.isdigit()):
            return HouseNumber(int(word), i, (*words[:i], *words[i + 1:]))
    return None


def _search(db, rules: _Rules, folded: str, near: Optional[Tuple[float, float]], limit: int) -> List[Result]:
    parsed = _parse(rules, folded)
    text, kinds, target, mun_words, all_words = parsed.text, parsed.kinds, parsed.target, parsed.mun_words, parsed.words
    columns = rules.columns
    found: Dict[int, tuple] = {}
    for match in (_combinations(rules, text) if text else []):
        for row in _rows(db, f"SELECT {columns} FROM item_text JOIN item i ON i.id = item_text.docid "
                             f"WHERE item_text MATCH ? LIMIT {MAX_ROWS}", [match]):
            found[row[0]] = row
    # O número da casa ("rua 10 152"): as ruas com as outras palavras; as palavras da rua já estão completas quando o
    # número fecha a busca. Quem tem o número na escada vem antes, no ponto dele.
    complete = list(found)
    house_number = house_number_in(text)
    prefix_last = True
    if house_number is not None:
        text = house_number[1]
        prefix_last = not folded.split()[-1].isdigit()
        for match in _combinations(rules, text, prefix_last):
            for row in _rows(db, f"SELECT {columns} FROM item_text JOIN item i ON i.id = item_text.docid "
                                 f"WHERE item_text MATCH ? AND i.cls = 'street' LIMIT {MAX_ROWS}", [match]):
                found[row[0]] = row
    if kinds:
        marks = ",".join("?" * len(kinds))
        if text:
            # a categoria também pode ser parte do nome ("Posto Cerrado"): as duas buscas valem
            for match in _combinations(rules, text + parsed.category_words):
                for row in _rows(db, f"SELECT {columns} FROM item_text JOIN item i ON i.id = item_text.docid "
                                     f"WHERE item_text MATCH ? LIMIT {MAX_ROWS}", [match]):
                    found[row[0]] = row
            for match in _combinations(rules, text):
                for row in _rows(db, f"SELECT {columns} FROM item_text JOIN item i ON i.id = item_text.docid "
                                     f"WHERE item_text MATCH ? AND i.kind IN ({marks}) LIMIT {MAX_ROWS}",
                                 [match, *kinds]):
                    found[row[0]] = row
        else:
            sql = f"SELECT {columns} FROM item i WHERE i.kind IN ({marks})"
            if near is None:
                for row in _rows(db, sql + f" LIMIT {MAX_ROWS}", kinds):
                    found[row[0]] = row
            else:
                # os quadrados em volta, abrindo a vizinhança (3x3, 5x5, 9x9: até ~20 km) até achar o bastante
                for ring in CATEGORY_RINGS:
                    cells = _cells_around(*near, ring=ring)
                    for row in _rows(db, sql + f" AND i.cell IN ({','.join('?' * len(cells))}) LIMIT {MAX_ROWS}",
                                     [*kinds, *cells]):
                        found[row[0]] = row
                    if len(found) >= limit:
                        break

    asked = asked_km(folded.split())
    if asked:
        found = {rid: row for rid, row in found.items()
                 if row[2] != "highway=milestone" or not other_marker(row[3], asked)}

    # Só a categoria ("posto") com a posição: a busca é por perto; o nome não conta (o posto sem nome ao lado vem
    # antes do "Posto Central" a 1 km)
    only_category = bool(kinds) and not text and near is not None
    category_words = [] if only_category else parsed.category_words
    # O nome do município citado é palavra de área: não conta no nome de um registro ("Farmácia Central Goiânia"
    # não passa na frente do bairro Setor Central), a não ser que a busca seja só ele ("goiania", "rio verde").
    only_municipality = bool(text) and not kinds and all(w in mun_words for w in text)
    counted = text if only_municipality else _without_municipality(parsed, text)
    last_word = text[-1] if text and prefix_last else ""
    # as palavras para o casamento com o nome: as da busca, na ordem, sem o número da casa; sem as do município
    # citado, a não ser que o nome as tenha ("Universidade de Brasília - Campus Planaltina" para "universidade de
    # brasilia")
    full_words = (house_number_in(all_words) or (0, all_words))[1]
    in_name = full_words if only_municipality else _without_municipality(parsed, full_words)

    cited: Dict[int, List[str]] = {}    # por bairro, as palavras da busca que o citam

    def district_hits(district: Optional[int], name: str) -> int:
        """O bairro citado conta como o nome, sem contar duas vezes a palavra que está nos dois."""
        if not district:
            return 0
        if district not in cited:
            cited[district] = _cited(rules, counted, rules.districts.get(district, ""), last_word)
        return sum(1 for w in cited[district] if not _name_hits(rules, [w], name, last_word))

    def hits_of(row: tuple) -> int:
        kind, name = row[2], row[3]
        hits = _name_hits(rules, counted, name, last_word)
        # a categoria conta uma vez: pelo tipo ou pela palavra (ou a outra forma dela) no nome ("Posto Cerrado" de
        # outro tipo); o "Posto Ipiranga" não passa o posto chamado só "Ipiranga", mais perto, por ter "posto" no nome
        in_name = bool(category_words) and _name_hits(rules, category_words, name) > 0
        hits += int(kind in kinds or in_name) + int(row[0] in whole)
        # só de quem já casou alguma coisa: "setor oeste" é o bairro, não tudo o que está nele
        return hits + (district_hits(row[5], name) if hits else 0)

    # "sqn 305 bloco c", "qng 42", "praca joao 23": o que parece o número da casa é do nome de um lugar que tem a busca
    # toda. Ele vem antes da "SQN 102 Bloco C", e o 42 não é uma porta dele
    whole = {rid for rid in complete if house_number is not None and found[rid][1] != "poi"
             and str(house_number[0]) in database.index_text(found[rid][3]).split()}
    hits = {rid: hits_of(row) for rid, row in found.items()}
    houses: Dict[int, Tuple[float, float]] = {}
    if house_number is not None:
        # a escada só das ruas com mais palavras casadas (as outras não passariam na frente por causa do número)
        best = max((hits[rid] for rid, row in found.items() if row[1] == "street"), default=None)
        for rid, row in found.items():
            if row[1] == "street" and hits[rid] == best and rid not in whole:
                point = house_position(db, rid, house_number[0])
                if point is not None:
                    houses[rid] = point

    def name_scores(name: str) -> Tuple[int, int]:
        """(casamento com as palavras todas, casamento sem as do município citado); "posto ipiranga": o posto chamado
        só "Ipiranga" casa o nome inteiro sem "posto" (só o nome inteiro: "Universidade Católica de Brasília" não
        ganha por "brasilia" sem "universidade")."""
        if only_category:
            return 0, 0
        out = []
        for words in (full_words, in_name):
            score = name_score(rules, words, name, prefix_last)
            if category_words and name_score(rules, [w for w in words if w not in category_words], name,
                                             prefix_last) == 3:
                score = 3
            out.append(score)
        return out[0], out[1]

    def key(row: tuple):
        rid, cls, kind, name, mun, _, lat, lng, rank = row
        if rank < 0:
            rank = ranks.rank(Item(cls, kind, name, str(mun), 0.0, 0.0))
        mun_hits = 0 if only_municipality else _name_hits(rules, sorted(mun_words), name, last_word)
        full, partial = name_scores(name)
        meters = None if near is None else geo.dist_m(lat / database.SCALE, lng / database.SCALE, *near)
        weight = score(full, partial, rank, rules.municipality_rank.get(mun, 0), mun_hits, len(mun_words),
                       None if only_category else name_cover(rules, full_words, name, prefix_last), meters)
        # fora do município citado vai para baixo, a não ser que o nome tenha as palavras dele ("avenida anapolis" é
        # também a Avenida Anápolis de Goiânia)
        elsewhere = bool(target) and mun != target and (parsed.repeated or mun_hits < len(mun_words))
        # a cidade citada vem antes do número: a rua dela sem o número na escada passa à frente da de mesmo nome, em
        # outra cidade, que o tem. Sem cidade no texto, a de perto também
        far = house_number is not None and not target and meters is not None and meters > NEAR_M
        return (-hits[rid], elsewhere, far, rid not in houses, kind not in kinds if kinds else False,
                -round(weight, 9), len(name), rid)

    keys = {rid: key(row) for rid, row in found.items()}
    ordered = sorted(found.values(), key=lambda row: keys[row[0]])[:limit]
    out = []
    for rid, cls, kind, name, mun, district, lat, lng, _ in ordered:
        k = keys[rid]
        criteria = {"hits": -k[0], "house": not k[3], "elsewhere": k[1], "kind_match": bool(kinds) and not k[4],
                    "score": -k[5]}
        r = Result(rid, cls, kind, name, rules.names.get(mun, str(mun)), rules.districts.get(district),
                   lat / database.SCALE, lng / database.SCALE, criteria=criteria)
        if rid in houses:
            r.lat, r.lng = houses[rid]
            r.house_number = house_number[0] if house_number else None
        if near is not None:
            r.distance_m = geo.dist_m(r.lat, r.lng, *near)
        out.append(r)
    return out


def house_position(db, street: int, number: int) -> Optional[Tuple[float, float]]:
    """O ponto do número na escada do CNEFE da rua (tabela house_number), ou None se nenhum pedaço do lado do número
    o cerca: um degrau com o número, ou a interpolação entre os dois degraus do mesmo pedaço que o cercam."""
    if number <= 0 or not _has_table(db, "house_number"):
        return None
    row = next(iter(db.execute("SELECT rungs FROM house_number WHERE street = ?", (street,))), None)
    if row is None:
        return None
    return ladder_position(struct.unpack(f"<{len(row[0]) // 4}i", row[0]), number)


def ladder_position(flat: Sequence[int], number: int) -> Optional[Tuple[float, float]]:
    """O ponto do número numa escada já lida (`house_number.rungs` como inteiros, de 5 em 5: lado, pedaço, número,
    lat, lng), ou None; a conta de house_position, sem o banco."""
    if number <= 0:
        return None
    side = number % 2
    pieces: Dict[int, List[Tuple[int, int, int]]] = {}
    for k in range(0, len(flat), 5):
        if flat[k] == side:
            pieces.setdefault(flat[k + 1], []).append((flat[k + 2], flat[k + 3], flat[k + 4]))
    for _, rungs in sorted(pieces.items()):
        rungs.sort()
        for (n1, lat1, lng1), (n2, lat2, lng2) in zip(rungs, rungs[1:] + rungs[-1:]):
            if n1 == number:
                return lat1 / database.SCALE, lng1 / database.SCALE
            if n1 < number < n2:
                t = (number - n1) / (n2 - n1)
                return (lat1 + t * (lat2 - lat1)) / database.SCALE, (lng1 + t * (lng2 - lng1)) / database.SCALE
    return None


def _cells_around(lat: float, lng: float, ring: int = 1) -> List[int]:
    """O quadrado do ponto e os `ring` quadrados em volta em cada direção (1: os 9; 2: os 25)."""
    n = 1 << geo.CELL_ZOOM
    x, y = divmod(geo.cell(lat, lng), n)
    return [(x + dx) * n + (y + dy) for dx in range(-ring, ring + 1) for dy in range(-ring, ring + 1)]


def _municipality_at(db, lat: float, lng: float) -> int:
    """O município do registro mais perto do ponto, no quadrado dele ou nos 8 em volta; 0 se não há nenhum."""
    for ring in (0, 1):
        cells = _cells_around(lat, lng, ring)
        rows = _rows(db, "SELECT municipality, lat, lng FROM item WHERE cell IN "
                         f"({','.join('?' * len(cells))})", cells)
        if rows:
            return min(rows, key=lambda r: geo.dist_m(r[1] / database.SCALE, r[2] / database.SCALE, lat, lng))[0]
    return 0


def which_street(db, lat: float, lng: float) -> Optional[Result]:
    """"Que rua é esta?": a rua (ou rodovia) do traçado mais perto do ponto, nos 9 quadrados em volta; None se a
    mais perta passa de MAX_STREET_DISTANCE_M."""
    cells = _cells_around(lat, lng)
    best, best_d = None, math.inf
    for item, coords in _rows(db, f"SELECT item, coords FROM street_line WHERE cell IN "
                                  f"({','.join('?' * len(cells))})", cells):
        d = street_lines.distance_to_line(lat, lng, street_lines.decode(bytes(coords)))
        if d < best_d:
            best, best_d = item, d
    if best is None or best_d > MAX_STREET_DISTANCE_M:
        return None
    rules = _Rules(db)
    ((rid, cls, kind, name, mun, district, ilat, ilng),) = _rows(
        db, f"SELECT {ITEM_COLUMNS} FROM item i WHERE i.id = ?", [best])
    return Result(rid, cls, kind, name, rules.names.get(mun, str(mun)), rules.districts.get(district),
                  ilat / database.SCALE, ilng / database.SCALE, distance_m=best_d)
