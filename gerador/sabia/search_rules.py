"""As tabelas de busca que vão dentro de cada pacote (decisão D8): quem consome lê daqui, e uma regra nova melhora a
busca sem trocar o código de quem consome.

`word_form` (palavra, forma, regra), tudo já dobrado (sem acento, minúsculo):

| rule          | O que quem consome faz |
|---------------|------------------------|
| `abbr`        | nos dois sentidos: "dr" digitado casa com "doutor"; "doutor" digitado casa com nome que traz "dr" |
| `form`        | a palavra também casa com a outra forma: "rodoviaria" -> "rodoviario" |
| `number`      | número e número por extenso casam ("14" e "quatorze"); o gerador já grava os dois no índice. Também o
|               | ordinal ("1a" e "primeira"), nos dois sentidos, e o romano digitado ("xv" casa com "15") |
| `drop_prefix` | a expressão no começo da busca pode ser ignorada: "cidade de goias" -> "goias" |

`category` (palavra ou frase, tipos): a palavra vira filtro de `kind` (separados por vírgula) e a busca passa a ser por
distância: "posto ipiranga" -> postos (`amenity=fuel`) com "ipiranga" no nome. A frase ("posto de saude") vale antes
da palavra sozinha.

`brand` (marca, tipos): a marca fica no texto e o tipo dela vem antes: "ipiranga" -> os postos antes da Avenida
Ipiranga.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

ABBREVIATIONS = {
    "av": "avenida", "avda": "avenida", "r": "rua", "rod": "rodovia", "al": "alameda", "tv": "travessa",
    "trav": "travessa", "pca": "praca", "pc": "praca", "est": "estrada", "estr": "estrada", "lgo": "largo",
    "lg": "largo", "vd": "viaduto", "pte": "ponte", "cap": "capitao", "cel": "coronel", "cmte": "comandante",
    "dr": "doutor", "dra": "doutora", "eng": "engenheiro", "gen": "general", "gov": "governador", "mal": "marechal",
    "pres": "presidente", "prof": "professor", "profa": "professora", "sen": "senador", "dep": "deputado",
    "ver": "vereador", "des": "desembargador", "min": "ministro", "ten": "tenente", "sgt": "sargento",
    "brig": "brigadeiro", "alm": "almirante", "pe": "padre", "fr": "frei", "d": "dom", "sta": "santa",
    "sto": "santo", "s": "sao", "nsa": "nossa", "sra": "senhora", "jd": "jardim", "jdm": "jardim",
    "res": "residencial", "resid": "residencial", "cond": "condominio", "conj": "conjunto", "cj": "conjunto",
    "st": "setor",
    "vl": "vila", "pq": "parque", "qd": "quadra", "lt": "lote", "bl": "bloco", "ed": "edificio", "faz": "fazenda",
    "chac": "chacara", "hosp": "hospital", "esc": "escola", "univ": "universidade", "fac": "faculdade",
    "aerop": "aeroporto", "ctr": "centro", "cto": "centro",
    # medidas nos nomes de rua dos 27 pacotes em 2027-01-02: as que o prefixo não pega
    "prc": "praca", "lrg": "largo", "lad": "ladeira", "maj": "major", "sgto": "sargento", "dq": "duque",
    "visc": "visconde", "cons": "conselheiro", "mons": "monsenhor", "pdre": "padre", "jorn": "jornalista",
    "exp": "expedicionario",
    "km": "quilometro",  # quem fala diz "BR 060 quilômetro 120"; os marcos são "BR-060 km 120"
}

# Formas da mesma palavra que o prefixo não pega (masculino e feminino, singular e plural irregular). Valem nos dois
# sentidos.
FORMS = [("rodoviaria", "rodoviario"), ("ferroviaria", "ferroviario"), ("aerea", "aereo"),
         ("municipal", "municipio"), ("bombeiro", "bombeiros"), ("correio", "correios")]

# Números de uma palavra só (o que aparece em nome de rua: "Rua Quatorze", "Avenida Vinte").
NUMBERS = {
    0: ["zero"], 1: ["um", "uma"], 2: ["dois", "duas"], 3: ["tres"], 4: ["quatro"], 5: ["cinco"], 6: ["seis"],
    7: ["sete"], 8: ["oito"], 9: ["nove"], 10: ["dez"], 11: ["onze"], 12: ["doze"], 13: ["treze"],
    14: ["quatorze", "catorze"], 15: ["quinze"], 16: ["dezesseis"], 17: ["dezessete"], 18: ["dezoito"],
    19: ["dezenove"], 20: ["vinte"], 30: ["trinta"], 40: ["quarenta"], 50: ["cinquenta"], 60: ["sessenta"],
    70: ["setenta"], 80: ["oitenta"], 90: ["noventa"], 100: ["cem"], 200: ["duzentos"], 300: ["trezentos"],
    400: ["quatrocentos"], 500: ["quinhentos"], 600: ["seiscentos"], 700: ["setecentos"], 800: ["oitocentos"],
    900: ["novecentos"], 1000: ["mil"],
}
# Ordinais: o mapa escreve "Primeira Travessa" e "1ª Travessa" (dobrado, "1a").
ORDINALS = {1: ("primeiro", "primeira"), 2: ("segundo", "segunda"), 3: ("terceiro", "terceira"),
            4: ("quarto", "quarta"), 5: ("quinto", "quinta"), 6: ("sexto", "sexta"), 7: ("setimo", "setima"),
            8: ("oitavo", "oitava"), 9: ("nono", "nona"), 10: ("decimo", "decima")}
# Romanos de II a XXXIX ("João XXIII", "Rua XV de Novembro"). O de uma letra só é o nome da rua: "Rua V", "Rua X".
ROMANS = {"x" * (n // 10) + ("", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix")[n % 10]: n
          for n in range(2, 40) if n not in (5, 10)}
# Os que são também o começo de outras palavras ("Ivo", "Vila", "Xingu"): na tabela, "rua vi", ainda sendo digitado,
# traria a Rua 6.
_BEGIN_WORDS = {"iv", "vi", "xi"}
# "um" e "uma" são artigo antes de número: no índice, só "1" -> "um" (nunca "um" -> "1", que poria "1" em todo nome
# com "uma"). Na tabela, os dois sentidos valem só com a palavra inteira.
_WORD_TO_NUMBER = {w: str(n) for n, words in NUMBERS.items() for w in words if w not in ("um", "uma")}

DROP_PREFIXES = ["cidade de", "cidade do", "cidade da", "municipio de", "municipio do", "municipio da"]

CATEGORIES = {
    "posto": ["amenity=fuel"], "postos": ["amenity=fuel"], "combustivel": ["amenity=fuel"],
    "gasolina": ["amenity=fuel"], "etanol": ["amenity=fuel"], "diesel": ["amenity=fuel"],
    "borracharia": ["shop=tyres"], "borracheiro": ["shop=tyres"],
    "oficina": ["shop=car_repair", "shop=motorcycle_repair"], "mecanica": ["shop=car_repair", "shop=motorcycle_repair"],
    "mecanico": ["shop=car_repair", "shop=motorcycle_repair"], "concessionaria": ["shop=car", "shop=motorcycle"],
    "hospital": ["amenity=hospital"], "upa": ["amenity=hospital", "amenity=clinic"],
    "clinica": ["amenity=clinic", "healthcare=clinic"], "farmacia": ["amenity=pharmacy"],
    "drogaria": ["amenity=pharmacy"], "pedagio": ["barrier=toll_booth"],
    "hotel": ["tourism=hotel"], "pousada": ["tourism=guest_house"], "motel": ["tourism=motel"],
    "camping": ["tourism=camp_site"], "restaurante": ["amenity=restaurant"], "lanchonete": ["amenity=fast_food"],
    "padaria": ["shop=bakery"], "mercado": ["shop=supermarket", "shop=convenience", "amenity=marketplace"],
    "supermercado": ["shop=supermarket"], "banco": ["amenity=bank"], "policia": ["amenity=police"],
    "delegacia": ["amenity=police"], "bombeiros": ["amenity=fire_station"], "rodoviaria": ["amenity=bus_station"],
    "aeroporto": ["aeroway=aerodrome"], "estacionamento": ["amenity=parking"],
    "igreja": ["amenity=place_of_worship"], "escola": ["amenity=school"], "banheiro": ["amenity=toilets"],
    "recarga": ["amenity=charging_station"], "cachoeira": ["natural=waterfall", "waterway=waterfall"],
    "mirante": ["tourism=viewpoint"], "descanso": ["highway=rest_area", "highway=services"],
    "estadio": ["leisure=stadium"], "shopping": ["shop=mall"], "parque": ["leisure=park"],
    "museu": ["tourism=museum"], "universidade": ["amenity=university"],
    "faculdade": ["amenity=college", "amenity=university"], "teatro": ["amenity=theatre"],
    "cinema": ["amenity=cinema"], "zoologico": ["tourism=zoo"], "feira": ["amenity=marketplace"],
    "praia": ["natural=beach"],
    # frases (item 10): valem antes da palavra sozinha ("posto de saude" não é posto de combustível); comparadas sem
    # as palavras vazias ("de", "da", "do"...)
    "posto de saude": ["amenity=clinic", "healthcare=clinic", "healthcare=centre", "amenity=doctors"],
    "unidade basica de saude": ["amenity=clinic", "healthcare=clinic", "healthcare=centre", "amenity=doctors"],
    "ubs": ["amenity=clinic", "healthcare=clinic", "healthcare=centre", "amenity=doctors"],
    "pronto socorro": ["amenity=hospital"], "pronto atendimento": ["amenity=hospital", "amenity=clinic"],
    "posto de gasolina": ["amenity=fuel"], "posto de combustivel": ["amenity=fuel"],
    "caixa eletronico": ["amenity=atm"], "caixa 24 horas": ["amenity=atm"], "atm": ["amenity=atm"],
    "lava jato": ["amenity=car_wash"], "lavajato": ["amenity=car_wash"], "lava rapido": ["amenity=car_wash"],
    "loja de conveniencia": ["shop=convenience"], "conveniencia": ["shop=convenience"],
    "oficina de moto": ["shop=motorcycle_repair"], "mecanica de moto": ["shop=motorcycle_repair"],
    "moto pecas": ["shop=motorcycle"], "loja de moto": ["shop=motorcycle"],
    "pneu": ["shop=tyres"], "pneus": ["shop=tyres"],
    "posto de policia": ["amenity=police"], "posto policial": ["amenity=police"],
    "posto de recarga": ["amenity=charging_station"],
    "area de descanso": ["highway=rest_area", "highway=services"],
}

# Marcas (item 10): a palavra fica no texto (casa no nome) e o tipo da marca vem antes ("ipiranga": os postos antes
# da Avenida Ipiranga). Só as que quase sempre são a marca; "br" fica de fora (é sigla de rodovia).
BRANDS = {
    "ipiranga": ["amenity=fuel"], "shell": ["amenity=fuel"], "petrobras": ["amenity=fuel"], "raizen": ["amenity=fuel"],
    "texaco": ["amenity=fuel"], "ale": ["amenity=fuel"], "vibra": ["amenity=fuel"],
    "drogasil": ["amenity=pharmacy"], "drogaraia": ["amenity=pharmacy"], "raia": ["amenity=pharmacy"],
    "pacheco": ["amenity=pharmacy"], "panvel": ["amenity=pharmacy"], "nissei": ["amenity=pharmacy"],
}


def number_forms(token: str) -> List[str]:
    """As outras formas de um número no índice: '14' -> ['quatorze', 'catorze']; 'quatorze' -> ['14']."""
    if token.isdigit() and int(token) in NUMBERS and token == str(int(token)):
        return list(NUMBERS[int(token)])
    if token in _WORD_TO_NUMBER:
        return [_WORD_TO_NUMBER[token]]
    return []


def word_forms() -> List[Tuple[str, str, str]]:
    """As linhas da tabela `word_form`, em ordem fixa."""
    rows = [(a, full, "abbr") for a, full in ABBREVIATIONS.items()]
    rows += [(a, b, "form") for a, b in FORMS] + [(b, a, "form") for a, b in FORMS]
    for n, words in NUMBERS.items():
        for w in words:
            rows += [(str(n), w, "number"), (w, str(n), "number")]
    for n, (masculine, feminine) in ORDINALS.items():
        for digits, w in ((f"{n}o", masculine), (f"{n}a", feminine)):
            rows += [(digits, w, "number"), (w, digits, "number")]
    # só do romano para o algarismo: o nome em romano já vai para o índice com o algarismo junto (numerals.py)
    rows += [(roman, str(n), "number") for roman, n in ROMANS.items() if roman not in _BEGIN_WORDS]
    rows += [(p, "", "drop_prefix") for p in DROP_PREFIXES]
    return sorted(set(rows))


def categories() -> Dict[str, str]:
    """As linhas da tabela `category`: palavra (ou frase) -> tipos separados por vírgula."""
    return {word: ",".join(kinds) for word, kinds in sorted(CATEGORIES.items())}


def brands() -> Dict[str, str]:
    """As linhas da tabela `brand`: marca -> tipos separados por vírgula."""
    return {word: ",".join(kinds) for word, kinds in sorted(BRANDS.items())}
