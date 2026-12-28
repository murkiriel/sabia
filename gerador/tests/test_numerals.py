"""Os números escritos dentro dos nomes (sabia/numerals.py): a mesma rua por extenso, em romano e em algarismo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import numerals  # noqa: E402


class InDigitsTest(unittest.TestCase):
    def digits(self, *pairs):
        for name, expected in pairs:
            self.assertEqual(expected, " ".join(numerals.in_digits(name.split())), name)

    def test_a_number_of_more_than_one_word(self):
        self.digits(("rua vinte e cinco de marco", "rua 25 de marco"), ("rua cento e nove", "rua 109"),
                    ("rua duzentos e vinte e cinco", "rua 225"), ("rua dois mil e tres", "rua 2003"),
                    ("rua mil duzentos e dez", "rua 1210"), ("rua trinta e um de marco", "rua 31 de marco"))

    def test_a_number_of_one_word_is_left_to_the_table(self):
        """A tabela `word_form` já casa "sete" e "7"; dois números lado a lado não são um só."""
        for name in ("rua sete de setembro", "rua um", "rua quinze dezesseis", "rua vinte", "rua 25 de marco"):
            self.digits((name, name))

    def test_roman_numerals(self):
        self.digits(("praca joao xxiii", "praca joao 23"), ("rua xv de novembro", "rua 15 de novembro"),
                    ("jardim america ii", "jardim america 2"), ("rua paulo vi", "rua paulo 6"),
                    ("rua xix", "rua 19"), ("rua xxxix", "rua 39"))

    def test_what_looks_like_a_roman_numeral(self):
        """Uma letra só é o nome da rua, e o bem-te-vi não é o sexto."""
        for name in ("rua v", "rua x", "rua i", "rua bem te vi", "rua ben ti vi", "rua iiii", "rua vv", "rua xxl"):
            self.digits((name, name))

    def test_the_first_of_the_month(self):
        self.digits(("rua primeiro de maio", "rua 1 de maio"), ("rua 1o de maio", "rua 1 de maio"),
                    ("rua um de maio", "rua 1 de maio"))
        for name in ("rua primeiro tenente silva", "rua um de nos", "primeira de maio", "rua primeiro"):
            self.digits((name, name))

    def test_kings_and_popes(self):
        """O ordinal e a letra só contam no fim do nome, depois do nome de um deles."""
        self.digits(("rua dom pedro segundo", "rua dom pedro 2"), ("rua dom pedro i", "rua dom pedro 1"),
                    ("avenida pio x", "avenida pio 10"), ("rua dom joao sexto", "rua dom joao 6"))
        for name in ("rua segundo", "segunda travessa", "rua pedro segundo da silva", "rua pedro i silva",
                     "rua jose x"):
            self.digits((name, name))


if __name__ == "__main__":
    unittest.main()
