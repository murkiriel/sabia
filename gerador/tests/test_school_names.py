"""O nome das escolas do INEP, arrumado (sabia/school_names.py): os casos são nomes do cadastro."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia.postal_table import Accents  # noqa: E402
from sabia.school_names import CITY, STATE, display, search_words  # noqa: E402

FEDERAL, PRIVATE = 1, 4
ACCENTS = Accents(["Rua João Júlio", "Praça São José", "Rua Infância", "Colégio Médio", "Rua Céu", "Rua Fátima",
                   "Escola Indígena", "Rua Irmã Conceição", "Rua Antônio", "Rua Goiânia", "Rua Ângela", "Rua Básica",
                   "Rua Educação", "Rua Cidadã", "Escola Profª Ana"])


class DisplayTest(unittest.TestCase):
    def check(self, *cases):
        for raw, state, network, expected in cases:
            with self.subTest(raw=raw, state=state):
                self.assertEqual(expected, display(raw, state, network, ACCENTS))

    def test_the_type_comes_first_and_the_title_before_the_name(self):
        self.check(("SANDRA REGINA SIVIERO PROFESSORA EMEF", "SP", CITY, "EMEF Professora Sandra Regina Siviero"),
                   ("BOM PASTOR EMEI", "SP", CITY, "EMEI Bom Pastor"),
                   ("CHAPEUZINHO VERMELHO EMEI E EMEF", "SP", CITY, "EMEI e EMEF Chapeuzinho Vermelho"),
                   ("PINGO DE GENTE - C E I", "SP", CITY, "CEI Pingo de Gente"),
                   ("MOACIR CORDEIRO LEITE ESC MUL PE", "CE", CITY, "Escola Municipal Padre Moacir Cordeiro Leite"),
                   ("CEU EMEF PAULO GOMES CARDIM PROF DR", "SP", CITY, "CEU EMEF Prof Dr Paulo Gomes Cardim"))

    def test_the_inverted_names(self):
        self.check(("PIQUETE CRECHE MUNICIPAL DE", "SP", CITY, "Creche Municipal de Piquete"),
                   ("EMEF CAXIAS DUQUE DE", "SP", CITY, "EMEF Duque de Caxias"),
                   ("FATIMA CRECHE MUNICIPAL NOSSA SENHORA DE", "CE", CITY,
                    "Creche Municipal Nossa Senhora de Fátima"),
                   ("SAO LEOPOLDO VISCONDE DE", "SP", STATE, "Escola Estadual Visconde de São Leopoldo"))

    def test_the_type_spelled_or_abbreviated(self):
        self.check(("E M E F SOL NASCENTE", "PA", CITY, "EMEF Sol Nascente"),
                   ("ESC MUN SAO JOSE", "MG", CITY, "Escola Municipal São José"),
                   ("EM NS DA CONCEICAO", "MA", CITY, "Escola Municipal Nossa Senhora da Conceição"),
                   ("ESC EST ENS MED DR JULIO", "RS", STATE, "Escola Estadual de Ensino Médio Dr Júlio"),
                   ("CENTRO DE EDUC INF SOL", "MG", PRIVATE, "Centro de Educação Infantil Sol"),
                   ("CENTRO EDUC SAO JOSE", "MG", PRIVATE, "Centro Educacional São José"),
                   ("GR ESC MUL MARIA VITORIA", "PB", CITY, "Grupo Escolar Municipal Maria Vitoria"),
                   ("ESC DE EDUC ESP DR JONAS SALK", "RS", PRIVATE, "Escola de Educação Especial Dr Jonas Salk"))

    def test_what_each_network_always_abbreviates(self):
        self.check(("C MUN EDUC INF NAIR M CARVALHO", "MG", CITY,
                    "Centro Municipal de Educação Infantil Nair M Carvalho"),
                   ("CR P CONV DULCE IRMA", "SP", PRIVATE, "Creche Particular Conveniada Irmã Dulce"),
                   ("CEI DIRET JOAO CARLOS FAIRBANKS VER", "SP", CITY, "CEI Direto Ver João Carlos Fairbanks"),
                   ("CM ZILKA SALABERRY", "RJ", CITY, "Creche Municipal Zilka Salaberry"),
                   ("E MZ VITAL BRASIL", "RJ", CITY, "Escola Municipalizada Vital Brasil"),
                   ("JD ESC LIVRINHO DOURADO LTDA-ME", "RJ", PRIVATE, "Jardim Escola Livrinho Dourado"),
                   ("DR SAMUEL LINS ESC CID", "CE", CITY, "Escola Cidadã Dr Samuel Lins"),
                   ("ESCOLA CID SEIXAS FRAGA", "BA", CITY, "Escola Cid Seixas Fraga"),
                   ("NUCL E EJA E CP PAULO FREIRE", "RS", STATE, "NEEJA Paulo Freire"),
                   ("E M E F Q BOA VISTA", "PA", CITY, "EMEF Quilombola Boa Vista"),
                   ("CEU AT COMPL TIQUATIRA", "SP", CITY, "CEU Tiquatira"))

    def test_a_public_school_without_a_type_gets_the_one_of_its_network(self):
        self.check(("CAROLINA LOPES DE ALMEIDA PROFA", "SP", STATE,
                    "Escola Estadual Profª Carolina Lopes de Almeida"),
                   ("ANCHIETA PADRE", "SP", STATE, "Escola Estadual Padre Anchieta"),
                   ("SOL NASCENTE", "BA", CITY, "Escola Municipal Sol Nascente"),
                   ("SOL NASCENTE", "BA", PRIVATE, "Sol Nascente"),
                   ("CAIC", "SP", CITY, "CAIC"))

    def test_the_glued_names_of_parana(self):
        self.check(("XAVIER DA SILVA C E DREF M", "PR", STATE, "Colégio Estadual Dr Xavier da Silva"),
                   ("RONDON C E CM MALEF M", "PR", STATE, "Colégio Estadual Marechal Rondon"),
                   ("CARLOS GOMES E M CEI EF", "PR", CITY, "Escola Municipal do Campo Carlos Gomes"),
                   ("WATER OKANO C M E IPROF", "PR", CITY, "CMEI Prof Water Okano"),
                   ("KOFEJ C E IND CACIQUEEI EF M", "PR", STATE, "Colégio Estadual Indígena Cacique Kofej"),
                   ("PESTALOZZI EEI EF MOD ED ESP", "PR", PRIVATE, "Escola Pestalozzi"),
                   ("JARDIM ROMA E MEF", "PR", CITY, "Escola Municipal Jardim Roma"))

    def test_what_is_not_the_name_goes_away(self):
        self.check(("0817054 EM PROFESSOR JOAO JULIO", "RJ", CITY, "Escola Municipal Professor João Júlio"),
                   ("COLEGIO MARISTA GOIANIA EI EF EM", "GO", PRIVATE, "Colégio Marista Goiânia"),
                   ("COLEGIO DIMENSAO LTDA-ME", "PE", PRIVATE, "Colégio Dimensao"),
                   ("CEI-LAURA VICUNA", "MS", CITY, "CEI Laura Vicuna"))

    def test_a_word_is_not_an_acronym(self):
        self.check(("CENTRO INFANTIL CAMINHO DO CEU", "MG", PRIVATE, "Centro Infantil Caminho do Céu"),
                   ("ESCOLA CANTINHO DO ABC", "PA", PRIVATE, "Escola Cantinho do ABC"),
                   ("CMEI MARA BRYK", "PR", CITY, "CMEI Mara Bryk"),
                   ("ESCOLA TANCREDO DE A NEVES", "PR", PRIVATE, "Escola Tancredo de A Neves"),
                   ("SESI ES - CENTRO SERGIO", "ES", PRIVATE, "SESI ES - Centro Sergio"),
                   ("COL MUL SR DO BONFIM", "BA", CITY, "Colégio Municipal Sr do Bonfim"))


class SearchWordsTest(unittest.TestCase):
    def test_the_words_of_the_network_that_the_name_does_not_have(self):
        self.assertEqual("escola municipal", search_words("EMEF Sol Nascente", CITY))
        self.assertEqual("municipal", search_words("Escola Sol Nascente", CITY))
        self.assertEqual("", search_words("Escola Municipal Sol Nascente", CITY))
        self.assertEqual("colegio", search_words("Escola Estadual Sol Nascente", STATE))
        self.assertEqual("", search_words("Colégio Marista", PRIVATE))
        self.assertEqual("", search_words("IFG Goiânia", FEDERAL))


if __name__ == "__main__":
    unittest.main()
