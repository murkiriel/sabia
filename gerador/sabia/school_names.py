"""O nome das escolas do INEP, arrumado para mostrar e para achar (schools.py).

O cadastro escreve em caixa alta e sem acento, e cada rede do seu jeito: o tipo soletrado ("E M E F SOL NASCENTE"),
abreviado ("ESC MUN SAO JOSE") ou no fim, com o título antes dele ("SANDRA REGINA SIVIERO PROFESSORA EMEF"); no Paraná,
com as etapas de ensino coladas ("XAVIER DA SILVA C E DREF M", de "Colégio Estadual Dr. Xavier da Silva, EF M"). Aqui:

- o tipo vem para a frente, junto ("EMEF"), e o título, logo antes do nome;
- só o tipo é escrito por extenso, e só quando não há dúvida ("ESC MUN" -> "Escola Municipal"; "EM", numa escola da
  prefeitura): as siglas ("EMEF", "CMEI") são como as escolas se chamam, e ficam;
- a escola pública sem tipo nenhum no nome ("ANCHIETA PADRE", da rede estadual de São Paulo) ganha o dela;
- `search_words` diz o que falta no nome para "escola municipal" ou "colégio estadual" acharem a escola pela rede dela.

Os acentos voltam depois, pela grafia do pacote (postal_table.Accents).
"""
from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple

STATE, CITY = 2, 3   # a rede (tp_dependencia do Censo Escolar): 1 federal, 2 estadual, 3 municipal, 4 particular

# As siglas de tipo de escola do cadastro (as que se repetem no começo ou no fim dos nomes, em 2026-12; quase todas o
# mapa também escreve em maiúsculas), e as das instituições.
ACRONYMS = set("""
    CAEE CAESP CAIC CAPE CAT CCI CDI CE CEB CEC CED CEDI CEDIN CEDUP CEE CEEBJA CEEFMTI CEEJA CEEP CEET CEF CEFM CEI
    CEIC CEIEF CEII CEIM CEINF CEITI CEJA CEM CEMAI CEMCEI CEMEB CEMEI CEMEIEF CEMEIS CEMI CEMPI CEP CEPEM CEPI CEPMG
    CER CESEC CESU CETAM CETEC CETI CEU CFP CIEI CIEJA CIEM CIEP CIL CIM CIME CIMEI CM CMAEE CMAEI CME CMEA CMEB CMEF
    CMEI CMEIEF CMEII CMEITI CMREI CPII CREI CTPM EB EBM EBMB EC ECI ECIM ECIT EDEIEF EDI EE EEB EEBM EEE EEEF EEEFM
    EEEIFM EEEM EEEMTI EEEP EEF EEFM EEFTI EEI EEIEF EEIEFM EEIEFTI EEIF EEIFM EEIFTI EEIP EEM EEMPC EEMTI EEP EETI
    EEUEF EF EFA EFM EI EIEB EIEEF EIEEFM EIEF EIEFEM EIEFM EIFM EIM EM EMAI EMC EMEB EMEBC EMEBI EMEBS EMEBTI EMEE
    EMEEF EMEF EMEFCI EMEFCM EMEFEI EMEFEIR EMEFEJA EMEFI EMEFM EMEFTI EMEI EMEIEF EMEIEFM EMEIEFTI EMEIETI EMEIF
    EMEIFI EMEIFQ EMEIFTI EMEII EMEIPEF EMEIPI EMEITI EMEJA EMEMI EMETI EMF EMI EMIEF EMM EMPEF EMPEIEF EMPEIF EMPEIPEF
    EMPEIUEF EMPG EMPI EMQ EMR EMTI EMTIEF EMUEF EMUEIEF EPAR EPG EPM EPMEIEF EQEIEF ER EREIEF ERM ETEC ETI EUM GE GEM
    IE IEI IEMA ITB JI NDI NEDI NEEJA NEI NEIC NEIM NEJA NMEI PEM UE UEB UEBQ UEF UEI UEM UEP UI UIM UME UMEF UMEI
    UMEIEF UMI UPE
    APAE COC FATEC IF IFAC IFAL IFAM IFAP IFB IFBA IFC IFCE IFES IFF IFG IFMA IFMG IFMS IFMT IFNMG IFPA IFPB IFPE IFPI
    IFPR IFRJ IFRN IFRO IFRR IFRS IFS IFSC IFSP IFSULDEMINAS IFTM IFTO SENAC SENAI SENAR SENAT SESC SESI SEST
""".split())
INSTITUTIONS = {a for a in ACRONYMS if a.startswith(("IF", "SE"))} | {"APAE", "COC", "ETEC", "FATEC"}
# As que no meio do nome são palavra ("Cantinho do Céu", "em", "Se"): sigla, só na frente.
_ALSO_WORDS = {"CAT", "CE", "CEU", "EM", "ER", "SE"}
_CAPITALS = {"ABC", "EJA", "MEC", "SEDUC"}   # siglas com vogal que não são tipo de escola
# As palavras que começam o tipo, e as que o continuam.
HEADS = set("""ESCOLA COLEGIO CRECHE CENTRO NUCLEO UNIDADE INSTITUTO EDUCANDARIO BERCARIO EXTERNATO INTERNATO GRUPO
    LICEU ESCOLINHA CLASSE PRE PREDIO""".split())
# Começam o nome de uma instituição, que fica como está.
_BODIES = set("SISTEMA ASSOCIACAO COMPLEXO SOCIEDADE FUNDACAO CASA ESPACO COOPERATIVA".split())
_LINKS = {"DE", "DA", "DO", "E", "EM"}
_TYPE = HEADS | _LINKS | set("""MUNICIPAL ESTADUAL FEDERAL PARTICULAR COMUNITARIA COMUNITARIO EDUCACAO EDUCACIONAL
    ENSINO INFANTIL FUNDAMENTAL MEDIO BASICA BASICO ESPECIAL ESPECIALIZADO INTEGRAL TEMPO PERIODO RURAL INDIGENA
    QUILOMBOLA PRIMARIA PRIMEIRO GRAU ESCOLAR RECREACAO RECREATIVO CONVIVENCIA ESTUDOS PROFISSIONAL INFANCIA CAMPO
    ISOLADA REUNIDAS INTEGRADA INTEGRADO INCOMPLETO NUCLEADA POLO TECNICA CIDADA MUNICIPALIZADA CONVENIADA DIRETO
    INDIRETO 1º 1ª""".split())
_COMPANY = re.compile(r"(?:[ -]+(?:LTDA|ME|EIRELI|EPP|SS|MEI))+$")
# As etapas de ensino no fim do nome, nas particulares: "COLEGIO MARISTA GOIANIA EI EF EM".
_STAGES = re.compile(r"(?:[ -]+(?:E )?(?:EI|EF|EM|EJA|EIEF|EIEFE?M)\b)+$")
# Abreviaturas do tipo, por extenso só nele (dentro do nome, "EST" ou "COL" podem ser outra coisa).
_SHORT = {"ESC": "ESCOLA", "COL": "COLEGIO", "MUN": "MUNICIPAL", "MUNIC": "MUNICIPAL", "MUL": "MUNICIPAL",
          "EST": "ESTADUAL", "ESTAD": "ESTADUAL", "ENS": "ENSINO", "FUN": "FUNDAMENTAL", "FUND": "FUNDAMENTAL",
          "MED": "MEDIO", "INC": "INCOMPLETO", "INF": "INFANTIL", "INFAN": "INFANTIL", "PART": "PARTICULAR",
          "EDUC": "EDUCACAO", "ED": "EDUCACAO", "UNID": "UNIDADE", "INST": "INSTITUTO", "CR": "CRECHE", "GR": "GRUPO",
          "INDIG": "INDIGENA", "IND": "INDIGENA", "PEDAG": "PEDAGOGICO", "BAS": "BASICA", "NUCL": "NUCLEO",
          "CENT": "CENTRO", "CTRO": "CENTRO", "PRE-ESC": "PRÉ-ESCOLA", "PRE-ESCOLA": "PRÉ-ESCOLA",
          "PRE-ESCOLAR": "PRÉ-ESCOLAR"}
_SHORT_HEADS = set("ESC COL UNID INST CR GR NUCL CENT CTRO PRE-ESC PRE-ESCOLA PRE-ESCOLAR".split())
# O que o cadastro abrevia sempre do mesmo jeito, numa rede ou no país, e quem lê não adivinha.
_SPELLED = [(re.compile(short), full) for short, full in (
    (r"(?:^|(?<=- )|(?<=APAE ))C (?=(?:DE )?(?:MUN|EDUC|INF|PEDAG|ENS|ED)\b)", "CENTRO "),   # Minas: "C MUN EDUC INF"
    (r"^CR(?:ECHE)? P CONV\b", "CRECHE PARTICULAR CONVENIADA"),         # cidade de São Paulo
    (r"^CEI DIRET\b", "CEI DIRETO"), (r"^CEI INDIR\b", "CEI INDIRETO"),
    (r"^E MZ\b", "ESCOLA MUNICIPALIZADA"),                              # Rio de Janeiro
    (r"^(E M E (?:I )?F) Q\b", r"\1 QUILOMBOLA"),                       # Pará
    (r"^NUCL E EJA E CP\b", "NEEJA"),                                   # Rio Grande do Sul
    (r"\bESC CID$", "ESCOLA CIDADA"),                                   # Ceará
    (r"\b(?:JD|JARDIM) DE INF\b", "JARDIM DE INFANCIA"), (r"\bJD ESC\b", "JARDIM ESCOLA"), (r"\bJD\b", "JARDIM"),
    (r"(?<!MOD )\b(EDUC|ED|ENS|ESC) ESP\b", r"\1 ESPECIAL"),
    (r"\b(?:N S|NS) (?:(?:SRA?|SENHORA) )?|\b(?:N|NOSSA) SRA?(?: SENHORA)? ", "NOSSA SENHORA "),
    (r"-(?=APAE\b)", " - "),
)]
_TITLES = set("""PROFESSORA PROFESSOR PROFA PROF DOUTORA DOUTOR DRA DR PADRE PE DONA DOM FREI IRMA CORONEL CEL CAPITAO
    CAP TENENTE TEN GENERAL GEN GAL MAJOR MARECHAL MAL SARGENTO SGTO SGT PREFEITO PREFEITA PREF PRESIDENTE PRES VEREADOR
    VEREADORA VER DEPUTADO DEPUTADA DEP SENADOR SEN GOVERNADOR GOV MINISTRO MIN MAESTRO MONSENHOR MONS COMENDADOR COMEND
    PEDAGOGA CONEGO CON PASTOR REVERENDO REV ENGENHEIRO ENG DESEMBARGADOR DES EXPEDICIONARIO JORNALISTA POETA BARAO
    VISCONDE PRINCESA BRIG ALM MADRE CDE""".split())
_AFTER = {"DR", "DRA", "PROF", "PROFA", "PROFESSOR", "PROFESSORA"}   # no fim do nome, são sempre o título
_NOBLE = {"BARAO", "CONDE", "DUQUE", "MARQUES", "NOSSA", "VISCONDE"}   # pedem "DE": "SAO LEOPOLDO VISCONDE DE"
# A primeira palavra do nome, quando só tem um jeito por extenso; "PE" sem isso viraria "Pé".
_FULL = {"ALM": "ALMIRANTE", "ASSOC": "ASSOCIACAO", "BRIG": "BRIGADEIRO", "CAP": "CAPITAO", "CDE": "CONDE",
         "CEL": "CORONEL", "CON": "CONEGO", "DQ": "DUQUE", "FR": "FREI", "GAL": "GENERAL", "GEN": "GENERAL",
         "GOV": "GOVERNADOR", "MAL": "MARECHAL", "MIN": "MINISTRO", "MONS": "MONSENHOR", "PE": "PADRE",
         "PRES": "PRESIDENTE", "PRINC": "PRINCESA", "SEN": "SENADOR", "SGT": "SARGENTO", "SGTO": "SARGENTO",
         "TEN": "TENENTE", "VISC": "VISCONDE"}
_SHORT_TITLES = {t for t in _TITLES if not set(t) & set("AEIOU")} | {"SR"}   # "Dr", e não "DR", a sigla de title_pt
# Paraná: "<nome> <tipo soletrado> <título> <etapas>", com o último pedaço colado à primeira etapa: "C E DREF M" é
# "Colégio Estadual Dr.", etapas EF e M; "E MEF", "Escola Municipal", etapa EF; "C E CEF M", "Colégio Estadual do
# Campo".
_PR_TYPES = {"C E IND": "COLEGIO ESTADUAL INDIGENA", "E E IND": "ESCOLA ESTADUAL INDIGENA",
             "C E C": "COLEGIO ESTADUAL DO CAMPO", "E E C": "ESCOLA ESTADUAL DO CAMPO",
             "E M C": "ESCOLA MUNICIPAL DO CAMPO", "E C M": "ESCOLA MUNICIPAL DO CAMPO",
             "E R M": "ESCOLA RURAL MUNICIPAL", "E M R": "ESCOLA MUNICIPAL RURAL", "C E": "COLEGIO ESTADUAL",
             "E E": "ESCOLA ESTADUAL", "E M": "ESCOLA MUNICIPAL", "E R": "ESCOLA RURAL"}
_PR_LEVEL = re.compile(
    r"(?: (?:MOD E E|ED E|E I E F|E I|E F|EIEF|EFM|EF|EI|EE|MOD|ED|ESP|EJA|PROFIS?|(?:(?<=F M )|(?<=F M N ))PROF|"
    r"NORMAL|TI|M|N|P))+$")
_PR_GLUED = re.compile(r" ([A-Z]{1,7}?)(?:EIEF|EFM|EF|EI)$")
_PR_FORM = re.compile(rf"^(.+) ({'|'.join(_PR_TYPES)})(?: CM)?((?: [A-Z]{{1,7}}){{0,3}})$")


def _clean(raw: str) -> str:
    """O nome sem o que não é nome: o número da prefeitura no começo, o "LTDA - ME" do fim, os hífens de separar
    ("CMEI-JAQUELINE-LEAL", "SAO JOSE- ANEXO") e os sinais de "PROFª", "PROFº" e "Mª"."""
    text = re.sub(r"^\d{4,}\s*-?\s+", "", raw.upper().strip()).replace("CEU AT COMPL ", "CEU ")
    if " " not in text:
        text = text.replace("-", " ")
    text = re.sub(r"-(?=E[IF]\b)", " ", _COMPANY.sub("", text))   # "PROFA-EF": a etapa
    text = re.sub(r"\s*-\s+|\s+-\s*", " - ", text).strip(" -")
    text = re.sub(r" - (?=E[IFM]\b[ EIFMJA-]*$)", " ", text)   # "DOMINOS E - EI EF"
    text = re.sub(rf"^({'|'.join(sorted(ACRONYMS, key=len, reverse=True))})-(?=[A-Z])", r"\1 ", text)
    text = re.sub(r"\bMª", "MARIA", re.sub(r"\bPRE[ -]+ESC", "PRE-ESC", text))
    text = re.sub(r"(?<=[A-Z])º", "", re.sub(r"(?<=[A-Z])ª", "A", text))
    for short, full in _SPELLED:
        text = short.sub(full, text)
    return text


def _joined(words: List[str]) -> List[str]:
    """As letras soltas que soletram uma sigla de tipo, juntas: no começo do nome, as primeiras ("E M E F D PEDRO");
    depois, as últimas ("MARIA B C M E I")."""
    out: List[str] = []
    i = 0
    while i < len(words):
        j = i
        while j < len(words) and len(words[j]) == 1 and words[j].isalpha():
            j += 1
        run = words[i:j] or [words[i]]
        for n in range(len(run), 1, -1):
            a, b = (0, n) if i == 0 else (len(run) - n, len(run))
            if "".join(run[a:b]) in ACRONYMS:
                run = [*run[:a], "".join(run[a:b]), *run[b:]]
                break
        out += run
        i = max(j, i + 1)
    return out


def _parana(words: List[str]) -> Optional[Tuple[List[str], List[str]]]:
    """(tipo, nome) de um nome do Paraná, sem as etapas; None se ele não está nesse molde."""
    text = re.sub(r" EM (?=[A-Z]+(?:EF|EI)\b)| (?<= C )EM\b ?", " E M ", " ".join(words)).strip()
    # o tipo colado ao nome ("MENINO JESUSC M E I", "TERESA CRISTINAC E CEFM", "LOPES CORREAE MEF") e à etapa ("C EEF")
    text = re.sub(r"(?<=[A-Z]{2})C (?=M E I\b|E (?:DO )?(?!M)[A-Z]{1,5}EFM?\b)", " C ", text)
    text = re.sub(r"(?<=[A-Z]{2})E (?=MEF\b)", " E ", text)
    text = re.sub(r"(?<= [CE] )E(?=E ?[FM])", "E ", re.sub(r"(?<= E C )M(?=E[IF]\b)", "M ", text))
    nursery = re.match(r"^(.+?)(?<! E [MER]) (C (?:M )?E I ?|CM?EI ?)([A-Z]*?)( DO C(?:AMPO)?)?$", text)
    if nursery:   # "LYGIA MARA BRYK RIBEIRO C M E I PROFA", "WATER OKANO C M E IPROF"
        country = ["DO", "CAMPO"] if nursery[4] else []
        return ["CMEI" if "M" in nursery[2] else "CEI", *country], \
            [*({nursery[3]} & _TITLES), *nursery[1].split()]
    if words[0] in ("CEEBJA", "CEEP"):   # "CEEBJA DE UNIAO DA VITORIAEF M"
        return words[:1], re.sub(r" ?(EF ?M)?( P| PROFIS)?$", "", " ".join(words[1:])).split()
    cut = _PR_LEVEL.sub("", text)
    if text.endswith(" E M") or cut.endswith((" E", " E R", " E C")) and text[len(cut):].startswith(" M"):
        cut = text[:len(cut) + 2]   # o M de "E M" não é a etapa
    glued = _PR_GLUED.search(cut)
    if glued:
        cut = f"{cut[:glued.start()]} {glued[1]}"
    form = _PR_FORM.match(cut)
    if form:
        kind, title = _PR_TYPES[form[2]].split(), form[3].split()
        if title[-1:] == ["C"] and "CAMPO" not in kind:   # "C E DO CEF"
            kind, title = [*kind, "DO", "CAMPO"], []
        return kind, [*title, *form[1].split()]
    rest = cut.split()
    if len(rest) > 2 and rest[-1] in _TITLES and rest[-2] in ("E", "C"):   # "SELMA R DOS SANTOS E PROFAEI EF"
        return ["ESCOLA" if rest[-2] == "E" else "COLEGIO"], [rest[-1], *rest[:-2]]
    if len(rest) > 1 and cut != text and rest[-1] == "E":   # "PELICANO EEI EF"
        return ["ESCOLA"], rest[:-1]
    if len(rest) > 1 and glued and rest[-1] in _TITLES:   # "JOAO R V B DU VERNAYCE PROFEF M": sem o tipo
        return [], [rest[-1], *rest[:-1]]
    return None


def _is_type(words: List[str]) -> bool:
    return all(w in _TYPE or w in _SHORT or w in ACRONYMS and w != "CEU" for w in words)


def _starts(word: str) -> bool:
    return word in HEADS or word in ACRONYMS and word != "CEU" or word in _SHORT_HEADS


def _split(words: List[str]) -> Tuple[List[str], List[str]]:
    """(tipo, nome): o tipo do começo do nome; se não há, o do fim, com o título que vem antes dele levado para a
    frente do nome ("SANDRA REGINA SIVIERO PROFESSORA EMEF")."""
    if words[-1] in ("DE", "DA", "DO", "DAS", "DOS", "SAO", "SANTA", "SANTO"):
        # invertido: "PIQUETE CRECHE MUNICIPAL DE", "EMEF CAXIAS DUQUE DE"
        first = 1 if _starts(words[0]) else 0
        for i in range(first + 1, len(words) - 1):
            if words[i] in _NOBLE or not first and _starts(words[i]):
                words = [*words[:first], *words[i:], *words[first:i]]
                break
    if _starts(words[0]) or words[0] == "JARDIM" and "INFANCIA" in words[:3] \
            or words[0] == "CEU" and _starts("".join(words[1:2])):
        end = 1
        for n in range(2, len(words) + 1):
            if not _is_type(words[1:n]):
                break
            end = end if words[n - 1] in _LINKS else n   # um "DE" ou "E" só entre duas palavras do tipo
        return words[:end], words[end:]
    last = len(words) - (words[-1] in _TITLES)   # "MOACIR CORDEIRO LEITE ESC MUL PE"
    at = next((i for i in range(1, last) if words[i] not in INSTITUTIONS and _starts(words[i])
               and _is_type(words[i + 1:last])), None)
    if at is None:
        at = last = len(words)
    name = [*words[:at], *words[last:]]
    if len(name) > 1 and name[-1] in _TITLES and name[-2:] != ["BOM", "PASTOR"]:
        name = [name[-1], *name[:-1]]
    return words[at:last], name


def _written(kind: List[str], state: str, network: int) -> List[str]:
    """O tipo por extenso: "ESC MUN ENS FUND" -> "ESCOLA MUNICIPAL DE ENSINO FUNDAMENTAL"."""
    if kind[:1] == ["EM"] and network == CITY:
        kind = ["ESC", "MUN", *kind[1:]]
    elif kind == ["CM"] and network == CITY:
        kind = ["CRECHE", "MUN"]
    elif kind[:1] == ["EE"] and network == STATE:
        kind = ["ESC", "EST", *kind[1:]]
    elif kind[:1] == ["CE"] and network == STATE and state == "RJ":
        kind = ["COL", "EST", *kind[1:]]
    out: List[str] = []
    for i, word in enumerate(kind):
        full = _SHORT.get(word, word)
        if word == "EDUC" and out[-1:] != ["DE"] \
                and "".join(kind[i + 1:i + 2]) not in ("INF", "INFANTIL", "BAS", "BASICA", "ESPECIAL"):
            full = "EDUCACIONAL"   # "CENTRO EDUC SAO JOSE"
        elif word == "ESC" and out[-1:] in (["GRUPO"], ["UNIDADE"], ["NUCLEO"], ["CENTRO"]):
            full = "ESCOLAR"
        if full in ("ENSINO", "EDUCACAO") and out and out[-1] not in _LINKS | ACRONYMS:
            out.append("DE")
        out.append(full)
    return out


def arrange(raw: str, state: str, network: int) -> Tuple[str, str]:
    """(o tipo, o nome próprio), em caixa alta, de um nome do cadastro: "SANDRA REGINA SIVIERO PROFESSORA EMEF" ->
    ("EMEF", "PROFESSORA SANDRA REGINA SIVIERO"). `network`: a rede (tp_dependencia)."""
    text = _clean(raw)
    found = _parana([w for w in text.split() if w != "-"]) if state == "PR" else None
    if not found and network not in (STATE, CITY):
        text = _STAGES.sub("", text)
    if not found and state == "PR":
        text = _PR_LEVEL.sub("", text)
    main, _, tail = text.partition(" - ")
    words, rest = _joined(main.split()), _joined(tail.split())
    if not words:
        return "", raw.strip()
    if found:
        tail = ""
    elif rest and (_is_type(words) or _starts(rest[0]) and _is_type(rest)):
        words, tail = [*words, *rest], ""   # "EMEI - IRMA OLGA", "PINGO DE GENTE - C E I"
    kind, words = found or _split(words)
    # na rede da cidade de São Paulo, o título vem no fim, como em "EMEF AMORIM LIMA DES"
    after = _TITLES if state == "SP" and (kind[:1] and kind[0] in ACRONYMS or "CONVENIADA" in kind) else _AFTER
    while len(words) > 1 and words[-1] in after and words[-2:] != ["BOM", "PASTOR"] \
            and not (len(words) == 2 and words[0] in _TITLES):
        words = [words[-1], *words[:-1]]
    kind = _written(kind, state, network)
    if not kind and network in (STATE, CITY) and words[0] not in _BODIES \
            and not any(w in ACRONYMS or w in HEADS for w in words):
        kind = ["ESCOLA", "ESTADUAL" if network == STATE else "MUNICIPAL"]
    if len(words) > 1:
        words = [_FULL.get(words[0], words[0]), *words[1:]]
    return " ".join(kind), " ".join(words) + (f" - {tail}" if tail else "")


def display(raw: str, state: str, network: int, accents: Callable[[str], str]) -> str:
    """O nome para mostrar: "SANDRA REGINA SIVIERO PROFESSORA EMEF" -> "EMEF Professora Sandra Regina Siviero".
    `accents` põe a caixa de título e os acentos (postal_table.Accents)."""
    kind, name = arrange(raw, state, network)
    words = f"{kind} {name}".split()
    out: List[str] = []
    for i, word in enumerate(accents(" ".join(words)).split()):
        if words[i] in _CAPITALS or words[i] in ACRONYMS and (i == 0 or words[i] not in _ALSO_WORDS) \
                or words[i] == state and i and words[i - 1] in INSTITUTIONS | {"-"}:   # "SESI ES"
            word = words[i]
        elif words[i] in _SHORT_TITLES or word.isupper() and len(word) > 2 and "Y" in word \
                or len(word) == 1 and i and len(out[-1]) == 1 and word != "e" \
                or word == "a" and words[i - 1] in ("DE", "DA", "DO"):
            word = word.capitalize()   # "Dr" e "Bryk" não são siglas; "Clélia M O Albuquerque", "Tancredo de A Neves"
        out.append(word)
    return " ".join(out)


def search_words(name: str, network: int) -> str:
    """As palavras da rede que o nome não traz, para o índice da busca: "EMEF Sol Nascente", municipal, também é
    "escola municipal"."""
    have = set(name.upper().split())
    want = {CITY: ("ESCOLA", "MUNICIPAL"), STATE: ("ESCOLA", "COLEGIO", "ESTADUAL")}.get(network, ())
    return " ".join(w for w in want if w not in have).lower()
