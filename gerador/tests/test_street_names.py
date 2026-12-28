"""O nome da rua no CNEFE e no mapa (sabia/street_names.py). Os pares são da amostra de Goiás e de São Paulo que está em
docs/ENDERECOS.md, ou variações deles."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import street_names  # noqa: E402
from sabia.street_names import ALIKE, OTHER, SAME, SAME_NAME, Name, parse, rank, readings  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_the_kind_and_the_words_that_count(self):
        self.assertEqual(Name("rua", ("9",)), parse("R. 9"))
        self.assertEqual(Name("avenida", ("doutor", "joao")), parse("Av. Dr. João"))
        self.assertEqual(Name("avenida", ("lago",)), parse("AVENIDA DO LAGO"))
        self.assertEqual(Name("", ("perimetral", "norte")), parse("Perimetral Norte"))

    def test_numbers_in_words_become_digits(self):
        for name, number in (("RUA SETE", "7"), ("RUA CENTO E TRINTA E OITO", "138"), ("RUA VINTE E UM", "21"),
                             ("RUA DOIS MIL E TRES", "2003"), ("RUA MIL DUZENTOS E DEZ", "1210"), ("RUA CEM", "100"),
                             ("RUA DUZENTOS E VINTE E CINCO", "225")):
            self.assertEqual(Name("rua", (number,)), parse(name), name)
        self.assertEqual(("21", "abril"), parse("Rua Vinte e Um de Abril").words)
        self.assertEqual(("7", "setembro"), parse("RUA SETE DE SETEMBRO").words)

    def test_zeros_and_glued_letters(self):
        self.assertEqual(parse("Rua 10A"), parse("RUA 010 A"))
        self.assertEqual(parse("Rua N3"), parse("RUA N 003"))
        self.assertEqual(("0",), parse("Rua 00").words)

    def test_a_street_named_by_a_letter_keeps_it(self):
        """"Rua S" não é "Rua São", nem "Rua R" é "Rua Rua": a letra do fim é o nome, não uma abreviação."""
        self.assertEqual(("s",), parse("Rua S").words)
        self.assertEqual(("r",), parse("Rua R").words)
        self.assertEqual(("dom", "pedro"), parse("R D Pedro").words)

    def test_a_name_is_never_empty(self):
        self.assertEqual(Name("rua", ("rua",)), parse("Rua"))
        self.assertEqual(("de",), parse("Rua de").words)
        self.assertEqual(Name("", ()), parse(""))


class LaneTest(unittest.TestCase):
    def test_the_road_of_a_lane(self):
        for lane in ("(Pista Lateral)", "(Marginal)", "(Marginal Oeste)", "(Via Local)", "(Pista Central)"):
            self.assertEqual("Rodovia X", street_names.road_of_lane(f"Rodovia X {lane}"), lane)

    def test_what_is_not_a_lane(self):
        for name in ("Rua do Rodeio (Rodeio)", "Rua A (Norte)", "Rodovia X (RJ-178)", "Avenida Central", "Rua Local"):
            self.assertEqual("", street_names.road_of_lane(name), name)


class RankTest(unittest.TestCase):
    def rank(self, census, *street):
        return rank(readings(census), [parse(name) for name in street])

    def test_the_same_name_written_another_way(self):
        for census, street in (("RUA CENTO E TRINTA E OITO", "Rua 138"), ("RUA 10 A", "Rua 10A"),
                               ("AVENIDA DEPUTADO JAMEL CECILIO", "Av. Dep. Jamel Cecílio"), ("RUA 007", "R. 7"),
                               ("RUA VINTE E UM DE ABRIL", "Rua 21 de Abril"), ("AVENIDA LAGO", "Avenida do Lago")):
            self.assertEqual(SAME, self.rank(census, street), census)

    def test_the_same_number_in_words_digits_or_roman(self):
        """No Censo, "PRIMEIRO DE" (107 ruas de PB, AL e SC), "1 DE" (64) e "UM DE" (53) são a mesma data."""
        for census, street in (("RUA 1 DE MAIO", "Rua Primeiro de Maio"), ("RUA UM DE MAIO", "Rua 1º de Maio"),
                               ("RUA XV DE NOVEMBRO", "Rua Quinze de Novembro"),
                               ("RUA DOM PEDRO 2", "Rua Dom Pedro II"), ("RUA DOM PEDRO SEGUNDO", "Rua Dom Pedro II"),
                               ("RUA PAPA PIO X", "Rua Papa Pio Dez"),
                               ("RUA JOAO VINTE E TRES", "Rua João XXIII"), ("RUA BEM TE VI", "Rua Bem-te-vi"),
                               ("1A TRAVESSA SAO JOSE", "Primeira Travessa São José"),
                               ("RUA PRIMEIRO TENENTE SILVA", "Rua 1º Tenente Silva")):
            self.assertEqual(SAME, self.rank(census, street), census)
        for census, street in (("RUA DOM PEDRO I", "Rua Dom Pedro II"), ("RUA 1A", "Rua Primeira"),
                               ("RUA PIO XII", "Rua Pio XI"), ("SEGUNDA TRAVESSA SAO JOSE", "1ª Travessa São José")):
            self.assertEqual(OTHER, self.rank(census, street), census)

    def test_the_same_name_with_another_kind(self):
        self.assertEqual(SAME_NAME, self.rank("AVENIDA BRASIL", "Rua Brasil"))
        self.assertEqual(SAME_NAME, self.rank("AVENIDA PERIMETRAL NORTE", "Perimetral Norte"))

    def test_a_side_street_is_not_the_street_it_leaves_from(self):
        for census, street in (("TRAVESSA 7", "Rua 7"), ("VIELA SAO JOSE", "Rua São José"), ("RUA 7", "Travessa 7"),
                               ("BECO DA RUA DOZE", "Rua Doze"), ("TRAVESSA JOSE BONIFACIO", "Rua José Bonifácio")):
            self.assertEqual(OTHER, self.rank(census, street), census)

    def test_one_or_two_letters(self):
        for census, street in (("RUA LUIZ BORTOLIERO NETO", "Rua Luís Bortoliero Neto"),
                               ("RUA MANUEL DA NOBREGA", "Rua Manoel da Nóbrega"),
                               ("RUA IPIRNAGA", "Rua Ipiranga")):     # invertidas
            self.assertEqual(ALIKE, self.rank(census, street), census)
        for census, street in (("RUA SAO PAULO", "Rua São Pedro"), ("RUA JOSE DA SILVA", "Rua João da Silva"),
                               ("RUA SANTA RITA", "Rua Santa Rosa"), ("RUA GOIAS", "Rua Goiânia"),
                               ("RUA PARANA", "Rua Paraíba"), ("RUA MARIO", "Rua Marta")):
            self.assertEqual(OTHER, self.rank(census, street), census)

    def test_a_missing_word_or_an_initial(self):
        for census, street in (("AVENIDA MARECHAL CASTELO BRANCO", "Avenida Marechal Humberto Castelo Branco"),
                               ("RUA OSWALDO CRUZ", "Rua Dr. Oswaldo Cruz"),
                               ("RUA ANTONIO N DA SILVA", "Rua Antônio Neves da Silva"),
                               ("RUA JOAO B ALVES", "Rua João Batista Alves")):
            self.assertEqual(ALIKE, self.rank(census, street), census)

    def test_the_word_left_over_can_mean_another_street(self):
        for census, street in (("RUA PROJETADA", "Rua Projetada B"), ("RUA DOM PEDRO II", "Rua Dom Pedro"),
                               ("RUA DOM PEDRO II", "Rua Dom Pedro I"), ("RUA LATERAL DA RUA BRASILIA", "Rua Brasília"),
                               ("RUA VILA NOVA", "Rua Nova"), ("RUA PROJETADA A", "Rua Projetada B")):
            self.assertEqual(OTHER, self.rank(census, street), census)

    def test_the_numbers_have_to_be_the_same(self):
        for census, street in (("RUA PROJETADA 12", "Rua Projetada 13"), ("RUA 12", "Rua 12 Oeste"),
                               ("RUA 7 DE SETEMBRO", "Rua 8 de Setembro"), ("RUA 1", "Rua 10")):
            self.assertEqual(OTHER, self.rank(census, street), census)

    def test_words_together_or_apart(self):
        self.assertEqual(ALIKE, self.rank("RUA BOAVISTA", "Rua Boa Vista"))
        self.assertEqual(ALIKE, self.rank("RUA JACARANDA MIMOSO", "Rua Jacarandamimoso"))
        self.assertEqual(OTHER, self.rank("RUA A B", "Rua AB"))  # curto demais para provar alguma coisa

    def test_an_alike_name_needs_the_same_kind(self):
        """Incompleto e com outro tipo, um em cada seis era outra rua."""
        self.assertEqual(OTHER, self.rank("AVENIDA CASTELO BRANCO", "Rua Marechal Castelo Branco"))

    def test_two_names_in_one(self):
        """"RUA 225 OU ANTONIO TEODORO DA SILVEIRA": cada nome vale como parecido, mesmo quando é igual."""
        census = "RUA 225 OU ANTONIO TEODORO DA SILVEIRA"
        self.assertEqual(ALIKE, self.rank(census, "Rua 225"))
        self.assertEqual(ALIKE, self.rank(census, "Rua Antônio Teodoro da Silveira"))
        self.assertEqual(OTHER, self.rank(census, "Rua 226"))
        self.assertEqual(1, len(readings("RUA OURO PRETO")), "\"ou\" só como palavra inteira")

    def test_another_name_of_the_street_counts_as_its_name(self):
        self.assertEqual(SAME, self.rank("RUA DA ESTACAO", "Avenida Getúlio Vargas", "Rua da Estação"))

    def test_generic_names(self):
        for name in ("Rua 1", "Rua A", "Rua 10-A", "Rua Projetada 3", "Rua CP 12"):
            self.assertTrue(street_names.is_generic(parse(name).words), name)
        for name in ("Rua 7 de Setembro", "Rua Goiás", "Avenida Um Brasil"):
            self.assertFalse(street_names.is_generic(parse(name).words), name)


if __name__ == "__main__":
    unittest.main()
