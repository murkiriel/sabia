"""A busca de referência (sabia/search.py): as regras que quem consome aplica sobre o pacote (docs/CONSUMO.md), e o
"que rua é esta?". As travas de buscas de verdade (G7a) usam este mesmo código."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import database, districts, geo, osm_reader, records, search, search_rules, street_lines  # noqa: E402
from sabia.sources import Municipality  # noqa: E402
from tests.osm_builder import ANAPOLIS, GOIANIA, OsmBuilder, east, north  # noqa: E402

APARECIDA = Municipality("5201405", "Aparecida de Goiânia", "GO", box(-49.5, -17.0, -49.0, -16.9))
# um município cujo nome começa com palavra de categoria ("feira" é mercado), como Feira de Santana (BA)
FEIRA = Municipality("5200059", "Feira Nova de Goiás", "GO", box(-49.0, -16.9, -48.9, -16.8))
MUNICIPALITIES = [GOIANIA, APARECIDA, ANAPOLIS, FEIRA]
LAT, LNG = -16.68, -49.26


def sample():
    osm = OsmBuilder()
    osm.multipolygon([(LAT, LNG), (LAT, LNG + 0.02), (LAT + 0.02, LNG + 0.02), (LAT + 0.02, LNG)],
                     place="suburb", name="Setor Oeste")
    osm.street((LAT + 0.01, LNG + 0.002), 400, "Rua 10")
    osm.street((LAT + 0.05, LNG), 400, "Rua 10")
    osm.street((LAT + 0.012, LNG + 0.002), 400, "Avenida Goiás", highway="primary")
    osm.street((LAT - 0.05, LNG), 400, "Rua Quatorze")
    osm.street((LAT - 0.06, LNG), 400, "Rua 14")
    osm.street((LAT - 0.07, LNG), 400, "R. Cap. Caldas")
    osm.street((LAT - 0.08, LNG), 400, "Rua Doutor Olinto Manso")
    osm.street((-16.95, -49.30), 400, "Rua 90")       # Aparecida de Goiânia, antes na ordem do banco
    osm.street((LAT - 0.09, LNG), 400, "Rua 90")      # Goiânia
    osm.street((LAT - 0.1, LNG), 600, "Avenida Goiânia")
    osm.node(LAT + 0.011, LNG + 0.01, amenity="fuel", brand="Ipiranga")
    osm.node(LAT - 0.2, LNG, amenity="fuel", name="Posto Cerrado")
    osm.node(-16.33, -48.95, amenity="fuel", brand="Ipiranga")  # Anápolis
    osm.node(LAT - 0.03, LNG + 0.03, amenity="bus_station", name="Terminal Rodoviário de Goiânia")
    osm.node(-16.70, -49.30, place="city", name="Goiânia", population="1536097")
    osm.node(LAT - 0.03, LNG + 0.05, amenity="bus_station", name="Terminal Goiânia Viva")
    osm.node(LAT + 0.1, LNG + 0.1, place="suburb", name="Setor Marista")
    osm.node(LAT + 0.1, LNG + 0.101, place="town", name="Stella Marista")
    osm.node(LAT + 0.15, LNG + 0.1, place="suburb", name="Setor Central")
    osm.node(LAT + 0.15, LNG + 0.101, amenity="pharmacy", name="Farmácia St. Central Goiânia")
    osm.street((LAT - 0.12, LNG), 400, "Avenida Independência")
    osm.street((LAT - 0.115, LNG), 400, "Avenida Independência", highway="primary")
    osm.street((LAT - 0.14, LNG), 400, "Avenida Anápolis")
    osm.street((-16.30, -48.97), 400, "Avenida Goiânia")  # em Anápolis
    osm.node(LAT - 0.031, LNG + 0.04, amenity="bus_station", name="Rodoviária de Campinas")
    osm.street((LAT - 0.16, LNG), 400, "Rua R-16")
    osm.street((LAT - 0.17, LNG), 400, "Rua Goiana")
    osm.street((LAT - 0.18, LNG), 400, "Rua CM-14", highway="primary")
    osm.node(LAT - 0.19, LNG + 0.05, amenity="university", name="Universidade Católica de Goiás")
    osm.node(LAT - 0.19, LNG + 0.06, amenity="university", name="Universidade de Goiás - Campus Norte")
    osm.node(-16.95, -49.45, place="town", name="Rubiataba", population="18000")   # Aparecida, longe
    osm.street((LAT - 0.25, LNG), 300, "Rua Bahia")
    osm.node(LAT + 0.024, LNG + 0.01, amenity="fuel", name="Posto Central")   # 1,4 km ao norte do Ipiranga
    osm.node(LAT + 0.10, LNG - 0.10, aeroway="aerodrome", name="Aeroporto de Goiânia")   # ~15 km a noroeste
    osm.node(-16.32, -48.96, leisure="park", name="Praca Civica")    # Anápolis, antes na ordem do banco
    osm.node(LAT + 0.03, LNG, leisure="park", name="Praça Cívica")   # Goiânia
    osm.node(LAT + 0.04, LNG, amenity="university", name="Universidade Católica de Goiânia")
    osm.node(LAT + 0.04, LNG + 0.01, amenity="university",
             name="Universidade de Goiânia - Campus Sul Avenida Principal")
    osm.street((LAT + 0.05, LNG + 0.05), 300, "Rua das Flores")
    osm.street((LAT + 0.06, LNG + 0.05), 300, "Avenida Rua das Flores", highway="primary")
    # item 10: frases de categoria e marcas, a ~1 km de (LAT + 0.17, LNG)
    osm.node(LAT + 0.17, LNG + 0.005, amenity="clinic", name="Unidade Básica de Saúde Vila Nova")
    osm.node(LAT + 0.17, LNG + 0.007, amenity="hospital", name="Hospital Municipal")
    osm.node(LAT + 0.17, LNG + 0.009, amenity="atm", name="Banco 24 Horas")
    osm.node(LAT + 0.17, LNG + 0.003, amenity="fuel", name="Posto Ipiranga Centro")
    osm.street((LAT + 0.175, LNG), 300, "Avenida Ipiranga", highway="primary")
    osm.node(LAT + 0.17, LNG + 0.011, amenity="fuel", brand="Shell")
    osm.node(-16.85, -48.95, amenity="marketplace", name="Feira Nova do Centro")   # em Feira Nova de Goiás
    osm.street((LAT + 0.12, LNG - 0.1), 300, "Rua Soccorro")  # "socorro" a um erro: não pode virar "soccorro"
    return osm


# A escada de números do CNEFE da Rua 10 do Setor Oeste (a via vai 400 m para leste a partir de RUA_10): pares de 2 a
# 202 ao longo dela, ímpares de 1 a 101 só na primeira metade, e um segundo pedaço par (1002 a 1042) 100 m adiante.
RUA_10 = (LAT + 0.01, LNG + 0.002)
LADDER = [(0, 0, 2, *RUA_10), (0, 0, 102, *east(*RUA_10, 200)), (0, 0, 202, *east(*RUA_10, 400)),
          (1, 0, 1, *RUA_10), (1, 0, 101, *east(*RUA_10, 200)),
          (0, 1, 1002, *east(*RUA_10, 500)), (0, 1, 1042, *east(*RUA_10, 520))]


class Pack:
    def __init__(self, folder: Path):
        data = osm_reader.read(sample().write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        for km in (12, 120, 121):
            items["GO"].append(records.Item("poi", "highway=milestone", f"BR-060 km {km}", "5208707", LAT, LNG))
        street = next(i for i in items["GO"] if i.name == "Rua 10" and i.district == "Setor Oeste")
        street.numbers = records.Ladder(LADDER)
        self.path = folder / "sabia-GO.sqlite"
        database.write_state(self.path, "GO", items["GO"], found["GO"], street_lines.build(items["GO"], data),
                             MUNICIPALITIES, {"build_id": "x", "osm_timestamp": "y"})


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, **kw):
        found = search.search(self.db, query, **kw)
        self.assertTrue(found, f"nada para {query!r}")
        return found[0]

    def names(self, query, n=5, **kw):
        return [r.name for r in search.search(self.db, query, **kw)[:n]]

    def test_street_in_a_district(self):
        r = self.first("rua 10 setor oeste")
        self.assertEqual(("Rua 10", "Setor Oeste", "Goiânia"), (r.name, r.district, r.municipality))
        self.assertEqual("Rua 10, Setor Oeste, Goiânia", r.label)

    def test_accents_and_case_do_not_matter(self):
        self.assertEqual("Avenida Goiás", self.first("AVENIDA GOIÁS").name)

    def test_abbreviation_typed(self):
        self.assertEqual("Rua Doutor Olinto Manso", self.first("r dr olinto").name)

    def test_abbreviation_in_the_name(self):
        self.assertEqual("R. Cap. Caldas", self.first("rua capitao caldas").name)

    def test_numbers_in_words_and_digits(self):
        self.assertEqual({"Rua 14", "Rua Quatorze"}, set(self.names("rua quatorze", n=2)))
        self.assertEqual({"Rua 14", "Rua Quatorze"}, set(self.names("rua 14", n=2)))

    def test_number_in_words_is_a_whole_word(self):
        """"10" também casa com "dez", mas nunca com o começo de "dezesseis" (a "Rua R-16" no índice é "rua r 16
        dezesseis")."""
        self.assertNotIn("Rua R-16", self.names("rua 10 goiania", n=10))
        self.assertNotIn("Rua R-16", self.names("rua 10 setor", n=10))

    def test_number_is_not_a_prefix_except_the_last_word(self):
        """"rua 1 goiania" não traz "Rua 10"; "rua 1" (ainda digitando) traz."""
        self.assertNotIn("Rua 10", self.names("rua 1 goiania", n=10))
        self.assertIn("Rua 10", self.names("rua 1", n=10))

    def test_category_word_filters_by_kind(self):
        r = self.first("posto ipiranga", near=(LAT, LNG))
        self.assertEqual(("Ipiranga", "amenity=fuel", "Goiânia"), (r.name, r.kind, r.municipality))
        self.assertEqual("Anápolis", self.first("posto ipiranga anapolis").municipality)

    def test_category_word_that_is_also_in_the_name(self):
        self.assertEqual("Posto Cerrado", self.first("posto cerrado").name)

    def test_category_alone_is_the_nearest(self):
        r = self.first("posto", near=(LAT - 0.19, LNG))
        self.assertEqual("Posto Cerrado", r.name)
        self.assertLess(r.distance_m, 1500)

    def test_form_and_stopwords(self):
        self.assertEqual("Terminal Rodoviário de Goiânia", self.first("rodoviaria de goiania").name)

    def test_drop_prefix(self):
        r = self.first("cidade de goiania")
        self.assertEqual(("Goiânia", "municipality"), (r.name, r.kind))

    def test_city_before_street(self):
        """O município (nome igual à busca) primeiro; depois os nomes que só contêm a palavra, pela importância."""
        found = self.names("goiania", n=10)
        self.assertEqual("Goiânia", found[0])
        self.assertIn("Avenida Goiânia", found)

    def test_municipality_name_pulls_its_records(self):
        """A palavra que é o nome inteiro de um município puxa os registros dele: "goiania" não é "Aparecida de
        Goiânia", embora case pelo prefixo."""
        r = self.first("rua 90 goiania")
        self.assertEqual(("Rua 90", "Goiânia"), (r.name, r.municipality))
        self.assertEqual("Aparecida de Goiânia", self.first("rua 90 aparecida de goiania").municipality)

    def test_abbreviation_in_a_name_is_a_whole_word(self):
        """"setor" também casa com "St." no nome, mas nunca com o começo de "Stella" (que, cidade, viria antes)."""
        self.assertEqual("Setor Marista", self.first("setor marista").name)

    def test_municipality_word_in_a_name_does_not_count(self):
        """"goiania" na busca diz o município; no nome de uma farmácia não a põe na frente do bairro."""
        self.assertEqual("Setor Central", self.first("setor central goiania").name)

    def test_municipality_name_in_the_middle_is_just_a_word(self):
        """Só o fim da busca diz o município: "avenida anapolis goiania" é a avenida chamada Anápolis, em Goiânia."""
        r = self.first("avenida anapolis goiania")
        self.assertEqual(("Avenida Anápolis", "Goiânia"), (r.name, r.municipality))

    def test_municipality_name_in_the_record_breaks_ties(self):
        self.assertEqual("Terminal Rodoviário de Goiânia", self.first("rodoviaria goiania", near=None).name)

    def test_more_important_street_first(self):
        r = self.first("avenida independencia goiania")
        self.assertEqual(("Avenida Independência", "highway=primary"), (r.name, r.kind))

    def test_category_word_in_the_name_counts(self):
        self.assertIn(self.first("rodoviaria").name, ("Terminal Rodoviário de Goiânia", "Rodoviária de Campinas"))

    def test_the_km_of_a_road(self):
        """"BR-060 km 120"; o "quilômetro" de quem fala é o "km" do nome."""
        for query in ("br-060 km 120", "BR 060, km 120", "BR 060 quilômetro 120", "quilometro 120 da br 060"):
            self.assertEqual("BR-060 km 120", self.first(query).name, query)
        self.assertEqual(["BR-060 km 12"], self.names("br-060 km 12 goiania"))

    def test_a_km_the_package_does_not_have_shows_no_other_marker(self):
        """As palavras casam soltas e a última pela metade: sem a regra, o km 1 virava o 12, o 120 e o 121, e o km 60
        da BR-012 virava o km 12 da BR-060."""
        for query in ("br-060 km 1", "br 012 km 060", "br-060 quilômetro 6", "br-040 km 12", "go-060 km 12", "km 1"):
            self.assertEqual([], self.names(query), query)
        self.assertEqual(["BR-060 km 12"], self.names("br-060 km 12"))
        self.assertEqual(["BR-060 km 12"], self.names("km 12"))
        # sem o número do km, quem digita vê os marcos da rodovia
        self.assertEqual(3, len(self.names("br-060 km")))

    def test_match_strings_never_mix_or_with_implicit_and(self):
        """A precedência de OR muda entre a sintaxe padrão e a estendida do FTS: cada MATCH é só AND."""
        for query in ("r dr olinto", "rua quatorze", "posto ipiranga anapolis", "rodoviaria de goiania"):
            for match in search.match_strings(self.db, query):
                self.assertNotIn(" OR ", match.upper())


class OrderTest(unittest.TestCase):
    """A ordem (item 7): depois das palavras casadas, do número da casa, do município citado e do tipo da categoria,
    a qualidade do casamento com o nome (igual, começo, no meio) e então a importância e a distância juntas."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def names(self, query, n=3, **kw):
        return [r.name for r in search.search(self.db, query, **kw)[:n]]

    def test_the_whole_name_before_a_more_important_street(self):
        """"rua 14": a Rua 14 (o nome é a busca) antes da Rua CM-14, primária."""
        self.assertEqual("Rua 14", self.names("rua 14")[0])

    def test_the_name_that_starts_with_the_query(self):
        """"universidade de goias": a que começa com essas palavras antes da Católica, de nome mais curto."""
        self.assertEqual("Universidade de Goiás - Campus Norte", self.names("universidade de goias")[0])

    def test_near_beats_a_bigger_place_far_away(self):
        """"ru" na Rua Bahia: uma rua perto antes de Rubiataba (vila de 18 mil a ~40 km)."""
        found = search.search(self.db, "ru", near=(LAT - 0.25, LNG + 0.001))
        self.assertEqual("street", found[0].cls)
        self.assertLess(found[0].distance_m, 5000)

    def test_the_bigger_place_without_position(self):
        """Sem posição, a importância: Rubiataba (18 mil) antes das ruas que começam com "ru"."""
        self.assertEqual("Rubiataba", self.names("ru")[0])

    def test_category_alone_is_only_by_distance(self):
        """"posto" no posto sem nome (marca Ipiranga): ele, e não o "Posto Central" a 1,4 km por ter "posto" no nome."""
        r = search.search(self.db, "posto", near=(LAT + 0.011, LNG + 0.01))[0]
        self.assertEqual("Ipiranga", r.name)


class MoreOrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def test_a_name_with_the_municipality_words_is_not_pushed_down(self):
        """"avenida anapolis": Anápolis é município, mas a Avenida Anápolis (de Goiânia) tem a palavra no nome e vem
        antes das avenidas de Anápolis."""
        r = search.search(self.db, "avenida anapolis")[0]
        self.assertEqual(("Avenida Anápolis", "Goiânia"), (r.name, r.municipality))

    def test_the_city_word_alone_does_not_make_a_name_match(self):
        """"universidade de goiania": "Universidade Católica de Goiânia" não ganha como se "goiania" sozinho (sem a
        categoria) fosse o nome dela; o campus, que começa com "universidade de goiania", vem antes."""
        r = search.search(self.db, "universidade de goiania")[0]
        self.assertEqual("Universidade de Goiânia - Campus Sul Avenida Principal", r.name)

    def test_the_start_of_the_name_beats_the_middle(self):
        """"rua das flor": a Rua das Flores (começa com a busca) antes da Avenida Rua das Flores, primária."""
        self.assertEqual("Rua das Flores", search.search(self.db, "rua das flor")[0].name)

    def test_a_municipality_name_with_a_category_word(self):
        """"feira nova de goias" é o município, não uma busca de feiras (mercados) com "nova goias" no nome."""
        r = search.search(self.db, "feira nova de goias")[0]
        self.assertEqual(("Feira Nova de Goiás", "municipality"), (r.name, r.kind))

    def test_same_name_in_the_bigger_municipality(self):
        """Duas "Praça Cívica" iguais, sem posição: a do município maior (Goiânia, 1,5 milhão) primeiro."""
        self.assertEqual("Goiânia", search.search(self.db, "praca civica")[0].municipality)

    def test_category_alone_widens_the_neighbourhood(self):
        """"aeroporto" a ~15 km: fora dos 9 quadrados em volta (~5 km cada), achado abrindo a vizinhança."""
        r = search.search(self.db, "aeroporto", near=(LAT, LNG))
        self.assertTrue(r)
        self.assertEqual("Aeroporto de Goiânia", r[0].name)


class CategoryPhraseTest(unittest.TestCase):
    """Item 10: frases de categoria ("posto de saude" é clínica, não posto de combustível; "pronto socorro";
    "caixa eletronico") e marcas ("ipiranga", "shell": a palavra fica no texto e puxa o tipo da marca)."""

    HERE = (LAT + 0.17, LNG)

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, **kw):
        found = search.search(self.db, query, **kw)
        self.assertTrue(found, f"nada para {query!r}")
        return found[0]

    def test_a_phrase_beats_its_first_word(self):
        self.assertEqual("amenity=clinic", self.first("posto de saude", near=self.HERE).kind)
        self.assertEqual("amenity=fuel", self.first("posto", near=self.HERE).kind)

    def test_more_phrases(self):
        self.assertEqual("Hospital Municipal", self.first("pronto socorro", near=self.HERE).name)
        self.assertEqual("amenity=atm", self.first("caixa eletronico", near=self.HERE).kind)
        self.assertEqual("amenity=fuel", self.first("posto de gasolina", near=self.HERE).kind)

    def test_the_longest_phrase_first(self):
        lengths = [len(tokens) for _, tokens in search._Rules(self.db).category_phrases]
        self.assertEqual(sorted(lengths, reverse=True), lengths)
        self.assertGreater(lengths[0], lengths[-1])

    def test_the_words_of_a_phrase_are_not_typos(self):
        self.assertEqual("pronto socorro", search.corrected(self.db, "pronto socorro"))

    def test_a_brand_pulls_its_kind(self):
        """"ipiranga": os postos antes da Avenida Ipiranga, primária, que viria antes do "Posto Ipiranga Centro" pela
        importância."""
        names = [r.name for r in search.search(self.db, "ipiranga", limit=50)]
        self.assertLess(names.index("Posto Ipiranga Centro"), names.index("Avenida Ipiranga"))

    def test_a_brand_with_the_position(self):
        r = self.first("shell", near=self.HERE)
        self.assertEqual(("Shell", "amenity=fuel"), (r.name, r.kind))


class HouseNumberTest(unittest.TestCase):
    """O número da casa na busca (o CNEFE, tabela house_number): "rua 10, 150, setor oeste" é a Rua 10 no ponto do
    150. Antes, o número era mais uma palavra que o nome tinha de ter, e a busca não achava nada."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, **kw):
        found = search.search(self.db, query, **kw)
        self.assertTrue(found, f"nada para {query!r}")
        return found[0]

    def assertNear(self, r, point, meters):
        self.assertLess(geo.dist_m(r.lat, r.lng, *point), meters, f"{r.label} em ({r.lat}, {r.lng})")

    def test_number_on_the_even_side(self):
        r = self.first("rua 10, 152, setor oeste")
        self.assertEqual(("Rua 10", "Setor Oeste", 152), (r.name, r.district, r.house_number))
        self.assertNear(r, east(*RUA_10, 300), 3)  # entre o 102 (200 m) e o 202 (400 m)
        self.assertEqual("Rua 10, 152, Setor Oeste, Goiânia", r.label)

    def test_number_on_the_odd_side_and_the_municipality_at_the_end(self):
        r = self.first("rua 10 51 goiania")
        self.assertEqual(("Rua 10", "Setor Oeste", 51), (r.name, r.district, r.house_number))
        self.assertNear(r, east(*RUA_10, 100), 3)

    def test_a_number_of_a_rung(self):
        r = self.first("rua 10 102")
        self.assertEqual(102, r.house_number)
        self.assertNear(r, east(*RUA_10, 200), 1)

    def test_second_piece_of_the_street(self):
        r = self.first("rua 10 1022 setor oeste")
        self.assertEqual(1022, r.house_number)
        self.assertNear(r, east(*RUA_10, 510), 3)

    def test_written_with_n_or_numero(self):
        for query in ("rua 10 n 152", "rua 10 nº 152", "rua 10, número 152", "rua 10 nr 152"):
            self.assertEqual(152, self.first(query).house_number, query)

    def test_number_outside_the_ladder_is_the_street(self):
        """Sem degrau que cerque o número (o ímpar 151 passa do último ímpar), a rua, no ponto dela, sem número."""
        r = self.first("rua 10 151 setor oeste")
        self.assertEqual(("Rua 10", "Setor Oeste", None), (r.name, r.district, r.house_number))

    def test_between_two_pieces_there_is_no_number(self):
        """O 500 fica entre o fim do primeiro pedaço par (202) e o começo do segundo (1002): não se interpola de um
        pedaço para o outro (podem ser a mesma rua em dois bairros)."""
        self.assertIsNone(self.first("rua 10 500 setor oeste").house_number)

    def test_the_street_words_are_whole_when_the_number_ends_the_query(self):
        """"rua 1 152": o "1" já foi digitado inteiro (o número veio depois): não é o começo de "Rua 10"."""
        found = search.search(self.db, "rua 1 152")
        self.assertNotIn(152, [r.house_number for r in found])

    def test_the_numbered_street_beats_a_closer_one(self):
        """Perto da outra Rua 10, a que tem o 152 ainda vem antes."""
        r = self.first("rua 10 152", near=(LAT + 0.05, LNG))
        self.assertEqual(("Setor Oeste", 152), (r.district, r.house_number))

    def test_street_without_numbers_is_still_found(self):
        r = self.first("avenida goias 150")
        self.assertEqual(("Avenida Goiás", None), (r.name, r.house_number))

    def test_the_street_with_the_number_comes_first(self):
        """As duas "Rua 10" de Goiânia: a que tem o 152 vem antes."""
        self.assertEqual("Setor Oeste", self.first("rua 10 152 goiania").district)

    def test_a_number_in_the_name_is_not_a_house_number(self):
        """"rua 14", "rua 10 setor oeste": o número depois de rua, avenida, quadra, km... é do nome."""
        self.assertIsNone(self.first("rua 14").house_number)
        self.assertEqual("Rua 14", self.first("rua 14 goiania").name)
        r = self.first("rua 10 setor oeste")
        self.assertEqual(("Rua 10", None), (r.name, r.house_number))

    def test_house_position_reads_the_ladder(self):
        street = self.first("rua 10 setor oeste").id
        self.assertIsNone(search.house_position(self.db, street, 1500))
        self.assertIsNone(search.house_position(self.db, street, 0))
        lat, lng = search.house_position(self.db, street, 2)
        self.assertLess(geo.dist_m(lat, lng, *RUA_10), 1)


class CitedCityTest(unittest.TestCase):
    """A cidade digitada vence a rua de mesmo nome que tem o número da casa em outra cidade."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        osm = OsmBuilder()
        osm.street((-16.33, -48.95), 400, "Rua Central")       # Anápolis, sem números
        osm.street((LAT, LNG), 400, "Rua Central")             # Goiânia, com números
        osm.street((-16.32, -48.95), 400, "Avenida Anápolis")  # em Anápolis, sem números
        osm.street((LAT + 0.02, LNG), 400, "Avenida Anápolis")  # em Goiânia, com números
        data = osm_reader.read(osm.write(Path(cls._tmp.name) / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        for item in items["GO"]:
            if item.municipality == "5208707":
                item.numbers = records.Ladder(LADDER)
        path = Path(cls._tmp.name) / "sabia-GO.sqlite"
        database.write_state(path, "GO", items["GO"], [], street_lines.build(items["GO"], data), MUNICIPALITIES,
                             {"build_id": "x", "osm_timestamp": "y"})
        cls.db = sqlite3.connect(path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query):
        r = search.search(self.db, query)[0]
        return r.name, r.municipality, r.house_number

    def test_the_cited_city_beats_the_number_elsewhere(self):
        self.assertEqual(("Rua Central", "Anápolis", None), self.first("rua central 102 anapolis"))

    def test_the_number_still_decides_without_a_city(self):
        self.assertEqual(("Rua Central", "Goiânia", 102), self.first("rua central 102"))
        self.assertEqual(("Rua Central", "Goiânia", 102), self.first("rua central 102 goiania"))

    def test_the_city_name_repeated_is_the_street_and_the_city(self):
        """"avenida anapolis 102 anapolis": a primeira é da rua, a última é a cidade; a de Goiânia, que também tem a
        palavra no nome, não serve."""
        self.assertEqual(("Avenida Anápolis", "Anápolis", None), self.first("avenida anapolis 102 anapolis"))
        self.assertEqual(("Avenida Anápolis", "Anápolis", None), self.first("avenida anapolis anapolis"))
        self.assertEqual(("Avenida Anápolis", "Goiânia", 102), self.first("avenida anapolis 102 goiania"))


class LooserTest(unittest.TestCase):
    def test_lot_block_and_unit_leave_in_order(self):
        def steps(query):
            return [" ".join(s) for s in search.looser(query.split())]
        self.assertEqual(["qr 425 conjunto 1 n 14", "qr 425 conjunto 1"], steps("qr 425 conjunto 1 lote 14"))
        self.assertEqual(["rua 14 quadra 5 n 3 centro", "rua 14 quadra 5 centro", "rua 14 centro"],
                         steps("rua 14 quadra 5 lote 3 centro"))
        self.assertEqual(["sqs 111 bloco d"], steps("sqs 111 bloco d apto 302"))
        self.assertEqual(["quadra 5 conjunto b", "conjunto b"], steps("quadra 5 conjunto b casa 22a"))
        self.assertEqual([], steps("rua das flores 120"))
        self.assertEqual([], steps("casa das flores"))
        self.assertEqual([], steps("lote"))


class TypoTest(unittest.TestCase):
    """Erros de digitação (tabela `vocab`): a palavra que não está no pacote é trocada pela mais parecida, com até 1
    erro de 4 a 7 letras e 2 a partir de 8 (letra a mais, a menos, trocada ou duas trocadas de lugar), a primeira letra
    igual ou do mesmo som (c/k/q/s/z/x, g/j, i/y, u/v/w, h mudo); palavra conhecida e palavra curta ficam."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, **kw):
        found = search.search(self.db, query, **kw)
        self.assertTrue(found, f"nada para {query!r}")
        return found[0]

    def test_two_letters_swapped(self):
        self.assertEqual("Avenida Goiás", self.first("avenida goais").name)

    def test_one_letter_wrong(self):
        r = self.first("avenida independensia goiania")
        self.assertEqual(("Avenida Independência", "highway=primary"), (r.name, r.kind))

    def test_a_misspelled_municipality_still_says_the_municipality(self):
        r = self.first("rua 90 goianai")
        self.assertEqual(("Rua 90", "Goiânia"), (r.name, r.municipality))

    def test_the_first_letter_by_the_sound_and_the_search_tables(self):
        """"kapitao" -> "capitao" (da tabela de abreviações, que casa com "Cap." no nome)."""
        self.assertEqual("R. Cap. Caldas", self.first("rua kapitao caldas").name)

    def test_a_typo_in_the_word_being_typed(self):
        """A última palavra ainda está sendo digitada: "indepemd" é o começo de "independencia" com um erro."""
        self.assertEqual("Avenida Independência", self.first("avenida indepemd").name)

    def test_known_and_short_words_are_kept(self):
        self.assertEqual("rau 14", search.corrected(self.db, "rau 14"))
        self.assertEqual("borracharia", search.corrected(self.db, "borracharia"))  # categoria, sem registro
        self.assertEqual("setor marista", search.corrected(self.db, "Setor Marista"))
        self.assertEqual("rua 10 n 152", search.corrected(self.db, "rua 10 n 152"))
        self.assertEqual("avenida goias", search.corrected(self.db, "avenida goais"))

    def test_a_typo_that_is_another_word_of_the_pack(self):
        """"goiana" existe no pacote (Rua Goiana), mas "rua 90 goiana" não acha nada assim: sem resultado, a busca
        tenta de novo com cada palavra trocada pela vizinha mais comum ("goiania")."""
        self.assertEqual("goiana", search.corrected(self.db, "goiana"))
        r = self.first("rua 90 goiana")
        self.assertEqual(("Rua 90", "Goiânia"), (r.name, r.municipality))
        self.assertEqual("Rua Goiana", self.first("rua goiana").name)

    def test_a_misspelled_category_word(self):
        """"farmacai" vira "farmacia", uma palavra de categoria: a busca segue como busca por tipo."""
        r = self.first("farmacai central")
        self.assertEqual(("Farmácia St. Central Goiânia", "amenity=pharmacy"), (r.name, r.kind))

    def test_too_many_errors(self):
        self.assertEqual("avenida guais", search.corrected(self.db, "avenida guais"))  # 2 erros em 5 letras

    def test_a_pack_without_vocab(self):
        """Pacote anterior, sem a tabela: sem correção, e a busca segue."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "velho.sqlite"
            path.write_bytes(self.pack.path.read_bytes())
            db = sqlite3.connect(path)
            try:
                db.execute("DROP TABLE vocab")
                self.assertEqual([], search.search(db, "avenida goais"))
                self.assertEqual("Avenida Goiás", search.search(db, "avenida goias")[0].name)
            finally:
                db.close()


class OneWordTest(unittest.TestCase):
    """Sem resultado nenhum, uma palavra de cada vez vira uma vizinha dela (search._one_word): a errada que existe no
    pacote já não arrasta a troca das certas."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        osm = OsmBuilder()
        # "moraes" é certo, mas "morais" é mais comum; "kenedy" é errado, mas existe (há uma rua escrita assim)
        for n, name in enumerate(("Rua Moraes Kennedy", "Rua Morais Um", "Rua Morais Dois", "Rua Morais Três",
                                  "Rua Kenedy", "Rua Kennedy", "Rua Kennedy Filho", "Rua Campinas", "Rua Campina")):
            osm.street((LAT - 0.01 * n, LNG), 300, name)
        data = osm_reader.read(osm.write(Path(cls._tmp.name) / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        path = Path(cls._tmp.name) / "sabia-GO.sqlite"
        database.write_state(path, "GO", items["GO"], [], street_lines.build(items["GO"], data), MUNICIPALITIES,
                             {"build_id": "x", "osm_timestamp": "y"})
        cls.db = sqlite3.connect(path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def names(self, query):
        return [r.name for r in search.search(self.db, query)]

    def test_only_the_wrong_word_changes(self):
        """Trocar todas as palavras pela vizinha mais comum leva "moraes" a "morais" e não acha nada; trocar só
        "kenedy" acha a rua."""
        self.assertEqual("rua moraes kenedy", search.corrected(self.db, "rua moraes kenedy"))
        with mock.patch.object(search, "_one_word", return_value=[]):
            self.assertEqual([], self.names("rua moraes kenedy"))
        self.assertEqual(["Rua Moraes Kennedy"], self.names("rua moraes kenedy"))

    def test_a_three_letter_word_may_only_gain_a_letter(self):
        """Com 3 letras, `correct` não troca nada; aqui a vizinha tem uma letra a mais, e só. Com 2, nada."""
        rules = search._Rules(self.db)
        self.assertEqual("bar", rules.correct("bar", False, force=True))
        self.assertEqual([], rules.neighbours("ba", False))
        self.assertEqual([], [w for *_, w in rules.neighbours("baro", False) if w == "baro"])
        self.assertTrue(all(len(w) == 4 for *_, w in rules.neighbours("kne", False)))
        self.assertEqual([], rules.neighbours("rua", False))  # palavra das tabelas de busca: fica

    def test_a_query_that_answers_is_not_touched(self):
        with mock.patch.object(search, "_one_word", side_effect=AssertionError("não devia rodar")):
            self.assertEqual(["Rua Kenedy"], self.names("rua kenedy"))

    def test_an_address_does_not_lose_a_word_to_a_category(self):
        """"camping" é categoria e sairia do texto: a rua responderia sem a cidade que se pediu."""
        rules = search._Rules(self.db)
        self.assertIn("camping", [w for *_, w in rules.neighbours("campinas", False)])
        self.assertEqual([], self.names("rua kennedy 50 campinas"))
        self.assertEqual(["Rua Moraes Kennedy"], self.names("rua moraes kenedy 50"))

    def test_the_number_of_searches_is_bounded(self):
        calls = []
        with mock.patch.object(search, "_search", side_effect=lambda db, rules, text, *a: calls.append(text) or []):
            search._one_word(self.db, search._Rules(self.db),
                             "kenedy morai moraes kennedi filha dois tres".split(), None, 10)
        self.assertGreater(len(calls), 0)
        self.assertLessEqual(len(calls), search.ONE_WORD_TRIES)


class NewAbbreviationsTest(unittest.TestCase):
    """Abreviações que faltavam nos nomes de rua dos 27 pacotes (medido em 2027-01-02)."""

    def test_they_go_into_the_packs(self):
        forms = {(word, form) for word, form, rule in search_rules.word_forms() if rule == "abbr"}
        for pair in (("maj", "major"), ("mons", "monsenhor"), ("sgto", "sargento"), ("dq", "duque"),
                     ("pdre", "padre"), ("jorn", "jornalista"), ("exp", "expedicionario"), ("cons", "conselheiro"),
                     ("visc", "visconde"), ("lad", "ladeira"), ("lrg", "largo"), ("prc", "praca")):
            self.assertIn(pair, forms)


class AddressFormsTest(unittest.TestCase):
    """O mesmo endereço escrito de outros jeitos ("s/n", "qd12", "q. 12, l. 5", "12-A"): não achava nada, porque o
    dobrar deixa letras soltas a procurar."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        for n, name in enumerate(("Rua Alfa", "Rua Q", "Rua S", "Rua N", "Rua Beta L5")):
            osm.street((LAT + 0.002 * n, LNG), 400, name)
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        alfa = next(i for i in items["GO"] if i.name == "Rua Alfa")
        cls.block, cls.lettered = (LAT - 0.01, LNG), (LAT - 0.02, LNG)
        alfa.blocks = [("12", *cls.block), ("12a", *cls.lettered)]
        cls.path = folder / "sabia-GO.sqlite"
        database.write_state(cls.path, "GO", items["GO"], [], street_lines.build(items["GO"], data), MUNICIPALITIES,
                             {"build_id": "x", "osm_timestamp": "y"})
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query):
        found = search.search(self.db, query)
        return (found[0].name, found[0].block) if found else None

    def test_no_number(self):
        for query in ("Rua Alfa, S/N, Goiânia", "rua alfa sn goiania", "Rua Alfa, s/nº, Goiânia",
                      "Rua Alfa, sem número, Goiânia", "Rua Alfa, s/n - Goiânia - GO"):
            self.assertEqual(("Rua Alfa", None), self.first(query), query)
        for query in ("Rua Alfa, Quadra 12, S/N, Goiânia", "Rua Alfa, s/n, Quadra 12, Lote 5, Goiânia"):
            self.assertEqual(("Rua Alfa", "12"), self.first(query), query)

    def test_glued_and_short_block_and_lot(self):
        for query in ("Rua Alfa Qd12 Lt5 Goiânia", "Rua Alfa Q12 L5 Goiânia", "Rua Alfa, Q. 12, L. 5, Goiânia",
                      "Rua Alfa, Quadra nº 12, Lote nº 5, Goiânia", "Rua Alfa, Qd 12 Lt 5/6, Goiânia"):
            self.assertEqual(("Rua Alfa", "12"), self.first(query), query)

    def test_the_letter_goes_with_the_number(self):
        for query in ("Rua Alfa, Quadra 12-A, Goiânia", "Rua Alfa, quadra 12 a lote 5, Goiânia",
                      "Rua Alfa, Qd12A, Goiânia"):
            self.assertEqual(("Rua Alfa", "12a"), self.first(query), query)
        for query in ("Rua Alfa, Quadra 12, Lote 5-A, Goiânia", "Rua Alfa, quadra 12 e lote 5, Goiânia",
                      "Rua Alfa, quadra 12 n 50, Goiânia"):
            self.assertEqual(("Rua Alfa", "12"), self.first(query), query)

    def test_a_letter_of_the_name_stays(self):
        for text in ("rua q 10", "rua s", "rua n 10", "rua s n", "via l 2 sul", "rua l5", "rua sn 1",
                     "sqs 308 bloco b", "qr 425 conjunto 1 lote 14", "quadra 12 e lote 5", "quadra 12 n 50"):
            self.assertEqual(text.split(), search.address_forms(text.split()), text)
        self.assertEqual("rua s", " ".join(search.address_forms("rua s s n".split())))
        for query, name in (("rua q", "Rua Q"), ("rua s, s/n, goiania", "Rua S"), ("rua n, sn", "Rua N"),
                            ("rua beta l5", "Rua Beta L5"), ("rua beta l5, s/n", "Rua Beta L5")):
            self.assertEqual((name, None), self.first(query), query)

    def test_what_already_answers_does_not_change(self):
        with mock.patch.object(search, "address_forms", side_effect=lambda words, short=True: list(words)):
            before = [self.first(q) for q in ("rua alfa goiania", "rua q", "rua alfa quadra 12")]
        self.assertEqual(before, [self.first(q) for q in ("rua alfa goiania", "rua q", "rua alfa quadra 12")])

    def test_the_looser_steps(self):
        def steps(query):
            return [" ".join(s) for s in search.looser(query.split())]
        self.assertEqual(["rua x"], steps("rua x s n"))
        self.assertEqual(["rua x quadra 12 lote 5", "rua x quadra 12 n 5", "rua x quadra 12", "rua x"],
                         steps("rua x q 12 l 5"))
        # o "l" é lote só depois da quadra, e o que é certo sai antes do que se supõe: a L2 Sul não é o lote 2
        self.assertEqual(["l2 sul"], steps("l2 sul quadra 605"))
        self.assertEqual("l2 sul", steps("quadra 605 l2 sul")[0])

    def test_the_rest_of_the_complement(self):
        def forms(query):
            return " ".join(search.address_forms(query.split()))
        for text in ("rua alfa 50 fundos", "rua alfa 50 terreo", "rua alfa 50 2o andar", "rua alfa 50 12 andar",
                     "rua alfa 50 a"):
            self.assertEqual("rua alfa 50", forms(text), text)
        self.assertEqual("rua alfa setor bueno", forms("rua alfa bairro setor bueno"))
        for text in ("rua 50 a", "avenida t 63 a", "rua fundos", "rua alfa andar 2", "rua alfa bairro", "rua b 10 a"):
            self.assertEqual(text, forms(text), text)


class WholeAddressTest(unittest.TestCase):
    """O endereço inteiro, como vem num cadastro, num recibo ou numa mensagem: o complemento e o bairro que o pacote não
    conhece faziam a busca não achar nada (docs/DECISOES.md, D28)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        osm.multipolygon([(LAT, LNG), (LAT, LNG + 0.01), (LAT + 0.01, LNG + 0.01), (LAT + 0.01, LNG)], place="suburb",
                         name="Setor Bueno")
        names = ("Avenida Anhanguera", "Rua Santos Dumont", "Rua Vereador Floriano Stein", "Rua Geraldo Melo",
                 "Avenida Jaime Brasil", "Rua Nova do Moinho", "Rua T-53", "Rua 9", "W3 Sul", "SCS Quadra 1",
                 "Rua Alto da Serra", "Avenida Presidente Getúlio Vargas", "Rodovia dos Romeiros",
                 "Avenida Centenário", "Rua Centenaria da Paz Norte", "Rua Mangueira", "Rua Mangabeira Alta Norte")
        cls.places = {name: (LAT + 0.05 + 0.003 * n, LNG) for n, name in enumerate(names)}
        for name, start in cls.places.items():
            osm.street(start, 400, name)
        osm.street((LAT + 0.03, LNG), 300, "Rua Curitiba")    # a 3 km do Setor Bueno; a outra, a 7 km
        osm.street((LAT + 0.07, LNG + 0.05), 300, "Rua Curitiba", highway="primary")
        osm.street((-16.3, -48.95), 300, "Rua Amazonas")      # em Anápolis
        osm.node(LAT + 0.1, LNG + 0.1, place="village", name="Terra Nova")
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        avenue = next(i for i in items["GO"] if i.name == "Avenida Anhanguera")
        lat, lng = cls.places["Avenida Anhanguera"]
        avenue.numbers = [(0, 0, 2, lat, lng), (0, 0, 400, lat, lng + 0.004)]
        cls.path = folder / "sabia-GO.sqlite"
        database.write_state(cls.path, "GO", items["GO"], found["GO"], street_lines.build(items["GO"], data),
                             MUNICIPALITIES, {"build_id": "x", "osm_timestamp": "y", "uf": "GO"})
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, near=None):
        found = search.search(self.db, query, near=near)
        return (found[0].name, found[0].house_number) if found else None

    def test_the_complement_and_an_unknown_district_leave(self):
        for rest in ("", ", apto 101", ", bloco B", ", bloco B, apto 101", ", fundos", ", térreo", ", 2º andar",
                     ", sala 5", ", Ed. Solar das Flores, apto 101", ", esquina com a Rua 3"):
            for district in ("", ", Jardim Que Não Existe", " - Setor Bueno", ", Bairro Centro"):
                query = f"Av. Anhanguera, 50{rest}{district}, Goiânia - GO"
                self.assertEqual(("Avenida Anhanguera", 50), self.first(query), query)
        for query in ("avenida anhanguera 50 jardim que nao existe goiania", "Av. Anhanguera, 50-A, Goiânia",
                      "avenida anhanguera 50 predio azul goiania", "Av. Anhanguera, 0050, Centro, Goiânia"):
            self.assertEqual(("Avenida Anhanguera", 50), self.first(query), query)
        for query in ("Av. Anhanguera, s/n, Jardim Que Não Existe, Goiânia", "Av. Anhanguera, 0, Centro, Goiânia",
                      "Av. Anhanguera - Que Não Existe, Goiânia", "avenida anhanguera jardim que nao existe goiania"):
            self.assertEqual(("Avenida Anhanguera", None), self.first(query), query)

    def test_without_the_city_it_is_the_one_of_the_position(self):
        query = "avenida anhanguera 50 jardim que nao existe"
        self.assertEqual(("Avenida Anhanguera", 50), self.first(query, near=(LAT + 0.05, LNG)))
        self.assertIsNone(self.first(query), "sem a cidade nem a posição, o que sobra pode ser outra cidade")
        self.assertIsNone(self.first(query, near=(-16.3, -48.95)), "Anápolis não tem essa avenida")
        self.assertIsNone(self.first(query, near=(-10.0, -60.0)), "nada do pacote em volta")

    def test_the_city_of_the_position_is_not_the_one_of_another_state(self):
        """Quem está em Goiânia e pede a rua de São Paulo não pode ir parar na de Goiânia."""
        near = (LAT + 0.05, LNG)
        street = "Rua Santos Dumont, 50, Centro"
        self.assertEqual(("Rua Santos Dumont", None), self.first(f"{street}, Cantinho", near=near))
        for end in ("São Paulo - SP", "São Paulo, SP, Brasil", "Planaltina - DF"):
            self.assertIsNone(self.first(f"{street}, {end}", near=near), end)
        # sem a sigla, só quem conhece as cidades do país sabe
        cities = {"sao paulo", "goiania"}
        self.assertEqual([], search.search(self.db, f"{street}, São Paulo", near=near, cities=cities))
        self.assertEqual([], search.search(self.db, f"{street}, São Paulo, Brasil", near=near, cities=cities))
        self.assertEqual("Rua Santos Dumont", search.search(self.db, f"{street}, Cantinho, Goiânia",
                                                            near=near, cities=cities)[0].name)
        # o bairro que tem o nome de uma cidade: o do pacote, e o que o tipo diz que é bairro
        for district in ("Cantinho", "Setor Bueno", "Bueno", "Vila Esperança"):
            found = search.search(self.db, f"{street}, {district}", near=near, cities={"bueno", "esperanca"})
            self.assertEqual("Rua Santos Dumont", found[0].name, district)
        self.assertEqual([], search.search(self.db, f"{street}, Esperança", near=near, cities={"bueno", "esperanca"}))

    def test_a_city_of_another_state_is_not_dropped(self):
        for query in ("Rua Santos Dumont, 50, Centro, São Paulo - SP", "rua santos dumont 50 centro sao paulo"):
            self.assertIsNone(self.first(query), query)
        self.assertIsNone(self.first("Rua Amazonas, 50, Centro, Goiânia"), "a rua é de Anápolis")

    def test_the_name_has_to_be_the_one_typed(self):
        for street in ("Rua Geral", "Avenida Brasil", "Rua Nova", "Rua Melo", "Rua Santos", "Praça Santos Dumont",
                       "Avenida 9", "Rodovia dos Romeiros km 5"):
            query = f"{street}, 50, Jardim Que Não Existe, Goiânia"
            self.assertIsNone(self.first(query), query)

    def test_the_kind_and_the_title_may_change(self):
        for street, name in (("Avenida Santos Dumont", "Rua Santos Dumont"),
                             ("Rua Professor Santos Dumont", "Rua Santos Dumont"),
                             ("Rua Rua Santos Dumont", "Rua Santos Dumont"), ("Santos Dumont", "Rua Santos Dumont"),
                             ("Rua Floriano Stein", "Rua Vereador Floriano Stein"),
                             ("Av. Floriano Stein", "Rua Vereador Floriano Stein"),
                             ("Av. Presidente Vargas", "Avenida Presidente Getúlio Vargas")):
            query = f"{street}, 50, Jardim Que Não Existe, Goiânia"
            self.assertEqual((name, None), self.first(query), query)

    def test_one_word_written_another_way(self):
        rest = "50, Jardim Que Não Existe, Goiânia"
        for street, name in (("Rua Floriano Steim", "Rua Vereador Floriano Stein"),
                             ("Avenida Centenaria", "Avenida Centenário")):
            self.assertEqual((name, None), self.first(f"{street}, {rest}"), street)
        # sozinhas no nome: a curta e a que está a dois erros são outra palavra
        for street in ("Rua Nova", "Rua Mangabeira"):
            self.assertIsNone(self.first(f"{street}, {rest}"), street)

    def test_odd_texts_find_nothing_and_do_not_break(self):
        for text in ("", " ", ",", "-", "s/n", "n", "0", "00", "de", "rua", "rua, 50", "rua rua rua", "rua 0", "andar",
                     "fundos", "povoado,", "bloco b", "dr 5", "rua dr", "q 12", "l 5", "1 2 3 4 5", "\N{ROCKET}",
                     "rua \N{ROCKET} 50", "rua* 50", '"', "rua " * 20):
            for near in (None, (LAT, LNG), (0.0, 0.0)):
                found = search.search(self.db, text, near=near)
                self.assertIsInstance(found, list, (text, near))
        for near in (None, (LAT, LNG)):
            self.assertEqual([], search.search(self.db, "", near=near))

    def test_the_nearest_to_the_cited_district_first(self):
        """As duas ficam a mais de 1 km dele: vem antes a mais perto, e não a mais importante."""
        found = search.search(self.db, "Rua Curitiba, 50 - Setor Bueno, Goiânia", near=(LAT + 0.07, LNG + 0.05))
        self.assertEqual(2, len(found))
        self.assertLess(found[0].lat, found[1].lat)
        self.assertGreater(found[0].distance_m, found[1].distance_m, "a distância é de quem procura")

    def test_a_village_after_its_kind(self):
        for query in ("Povoado Terra Nova, s/n, Zona Rural, Goiânia", "povoado terra nova goiania",
                      "Comunidade Terra Nova, S/N - Rural, Goiânia", "Terra Nova, s/n, Goiânia"):
            self.assertEqual(("Terra Nova", None), self.first(query), query)

    def test_the_letter_and_the_number_another_way(self):
        for query, name in (("rua t53", "Rua T-53"), ("rua t53 goiania", "Rua T-53"), ("rua 09 goiania", "Rua 9"),
                            ("w-3 sul", "W3 Sul"), ("scs quadra 1 bloco a", "SCS Quadra 1"),
                            ("Rua T53, 50, Jardim Que Não Existe, Goiânia", "Rua T-53"),
                            ("Rua 09, 50, Jardim Que Não Existe, Goiânia", "Rua 9")):
            self.assertEqual((name, None), self.first(query), query)

    def test_the_words_of_an_address_are_not_typos(self):
        """"apto" não está em nome nenhum: virava "alto", da Rua Alto da Serra, e deixava de ser o apartamento."""
        self.assertEqual("avenida anhanguera 50 alto 101 goiania",
                         search.corrected(self.db, "avenida anhanguera 50 apto 101 goiania"))
        self.assertEqual(("Avenida Anhanguera", 50), self.first("avenida anhanguera 50 apto 101"))

    def test_street_parts(self):
        def parts(text, first=0):
            return [" ".join(p) for p in search.street_parts(text.split(), first)]
        self.assertEqual(["rua x n 50"], parts("rua x 50 predio azul"))
        self.assertEqual(["rua x n 50"], parts("rua x n 050a"))
        self.assertEqual(["rua x 50", "rua x n 50"], parts("rua x 50 bloco 2"))
        self.assertEqual(["rua x 50", "rua x n 50", "rua x"], parts("rua x 50 jardim y", 2))
        self.assertEqual(["rua 7 de setembro n 50"], parts("rua 7 de setembro 50"))
        self.assertEqual(["rua x s n", "rua x"], parts("rua x s n centro"))
        self.assertEqual(["rua x"], parts("rua x 00"))
        for text in ("rua x", "rua 10", "rua jardim y", "rua", ""):
            self.assertEqual([], parts(text), text)

    def test_other_forms(self):
        def forms(text):
            return [" ".join(f) for f in search.other_forms(text.split())]
        self.assertEqual(["rua 9 0"], forms("rua 09 0"))
        self.assertEqual(["rua t 53"], forms("rua t53"))
        self.assertEqual(["w3 sul"], forms("w 3 sul"))
        self.assertEqual(["br 153 km 5"], forms("br153 km5"))
        self.assertEqual(["sqs 308"], forms("sqs 308 bloco b"))
        for text in ("rua 10", "rua x n 50", "quadra 12 e 13", "conjunto habitacional", "bloco b"):
            self.assertEqual([], forms(text), text)

    def test_street_cover(self):
        rules = search._Rules(self.db)
        for street, name, cover in (("rua santos dumont", "Rua Santos Dumont", (1.0, True)),
                                    ("avenida santos dumont", "Rua Santos Dumont", (1.0, False)),
                                    ("av santos dumont", "Avenida Santos Dumont", (1.0, True)),
                                    ("santos dumont", "Rua Santos Dumont", (1.0, True)),
                                    ("rua dr jose melo", "Rua Doutor José de Melo", (1.0, True)),
                                    ("rua jose melo", "Rua Doutor José de Melo", (1.0, True)),
                                    ("rua jose melo", "Rua José Maria de Melo", (2 / 3, True)),
                                    ("rua desemb silva barros", "Rua Desembargador Silva Barros", (1.0, True)),
                                    ("rua 25 de marco", "Rua Vinte e Cinco de Março", (1.0, True)),
                                    ("rua geral", "Rua Geraldo Melo", (0.0, False)),
                                    ("avenida brasil", "Avenida Jaime Brasil", (0.0, False)),
                                    ("rua jose lima", "Rua José de Melo", (0.0, False)),
                                    ("rua", "Rua José de Melo", (0.0, False))):
            found = search.street_cover(rules, street.split(), name)
            self.assertAlmostEqual(cover[0], found[0], 6, f"{street} x {name}")
            self.assertEqual(cover[1], found[1], f"{street} x {name}")


class NearFirstTest(unittest.TestCase):
    """O endereço sem a cidade, de quem está noutra: a rua daqui antes da de longe, e o bairro daqui que tem o nome de
    uma cidade (docs/DECISOES.md, D29). Goiânia fica a uns 55 km de Anápolis."""

    HERE, THERE = (LAT, LNG), (-16.3, -48.95)

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        for n, name in enumerate(("Avenida Brasil", "Rua Bahia", "Rua Amazonas", "Rua 9", "Avenida Tapajós")):
            osm.street((LAT + 0.004 * n, LNG), 300, name)
        for n, name in enumerate(("Avenida Brasil", "Rua 9", "Rua Bahia", "Rua Iguaçu", "Rua Tapajós")):
            osm.street((-16.3 + 0.002 * n, -48.95), 300, name)
        osm.street((-16.505, -49.495), 300, "Rua do Limite")    # ainda em Goiânia, a 32 km das outras ruas
        # os bairros: só em Anápolis, nos quatro municípios ("centro") e com o nome de cidades
        areas = [("Maracanã", -16.302, -48.952), ("Bom Jesus", -16.285, -48.952)]
        for name, lat, lng in areas:
            osm.multipolygon([(lat, lng), (lat, lng + 0.01), (lat + 0.006, lng + 0.01), (lat + 0.006, lng)],
                             place="suburb", name=name)
        for name, lat, lng in (("Centro", LAT - 0.1, LNG), ("Centro", -16.23, -48.9), ("Centro", -16.95, -49.3),
                               ("Centro", -16.85, -48.95), ("Setor Anápolis", LAT - 0.1, LNG + 0.05),
                               ("Lapa", LAT - 0.1, LNG + 0.1), ("Feira Nova de Goiás", -16.24, -48.99),
                               ("São José", -16.22, -48.99), ("Santo André", -16.21, -48.99)):
            osm.node(lat, lng, place="suburb", name=name)
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        for n, item in enumerate(i for i in items["GO"] if i.cls == "street" and i.municipality == ANAPOLIS.code):
            item.numbers = [(0, 0, 2, -16.3 + 0.002 * n, -48.95), (0, 0, 400, -16.3 + 0.002 * n, -48.947)]
        cls.path = folder / "sabia-GO.sqlite"
        database.write_state(cls.path, "GO", items["GO"], found["GO"], street_lines.build(items["GO"], data),
                             MUNICIPALITIES, {"build_id": "x", "osm_timestamp": "y", "uf": "GO"})
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def first(self, query, near=HERE, **kw):
        found = search.search(self.db, query, near=near, **kw)
        return (found[0].name, found[0].municipality) if found else None

    def cities(self, query, near=HERE, **kw):
        return [r.municipality for r in search.search(self.db, query, near=near, **kw)]

    def test_the_street_here_before_the_one_with_the_number_far_away(self):
        self.assertEqual(["Goiânia", "Anápolis"], self.cities("avenida brasil 50"))
        self.assertEqual(["Anápolis", "Goiânia"], self.cities("avenida brasil 50", near=self.THERE))
        self.assertEqual(["Anápolis", "Goiânia"], self.cities("avenida brasil 50", near=None), "sem posição, o número")
        self.assertEqual(("Avenida Brasil", "Anápolis"), self.first("avenida brasil 50 anapolis"), "a cidade citada")
        self.assertEqual(("Rua Iguaçu", "Anápolis"), self.first("rua iguacu 50"), "só existe lá")

    def test_what_was_found_near_stays(self):
        with mock.patch.object(search, "_address", side_effect=AssertionError("nada a procurar")):
            self.assertEqual(["Goiânia", "Anápolis"], self.cities("avenida brasil 50"))
            self.assertEqual(["Anápolis"], self.cities("rua iguacu 50", near=self.THERE))

    def test_the_street_here_without_the_district_everybody_has(self):
        """O bairro casa com a rua de longe, e a daqui não tem bairro: o que há em toda parte não diz a cidade."""
        with mock.patch.object(search, "DISTRICT_TOWNS", 0):
            for query, name in (("avenida brasil 50 maracana", "Avenida Brasil"), ("rua 09 50 maracana", "Rua 9")):
                found = [(r.name, r.municipality) for r in search.search(self.db, query, near=self.HERE)]
                self.assertEqual([(name, "Goiânia"), (name, "Anápolis")], found, query)
            # a leitura em que o nome do estado é o da capital, sem nada nela
            with mock.patch.object(search, "_readings", return_value=[("avenida brasil 50 maracana".split(), "Goiás")]):
                self.assertEqual(["Goiânia", "Anápolis"], self.cities("avenida brasil 50 maracana goias"))

    def test_a_street_far_away_in_the_same_city_comes_once(self):
        near = (-16.505, -49.495)
        self.assertEqual(["Goiânia", "Anápolis"], self.cities("avenida brasil 50", near=near))
        for r in search.search(self.db, "avenida brasil 50", near=near):
            self.assertGreater(r.distance_m, search.NEAR_M)

    def test_only_an_address_looks_here_first(self):
        """Sem número nem complemento, o nome digitado é o da rua de lá; com ele, a daqui pode ser a de outro tipo."""
        self.assertEqual(("Rua Tapajós", "Anápolis"), self.first("rua tapajos"))
        self.assertEqual(("Avenida Tapajós", "Goiânia"), self.first("rua tapajos 50"))

    def test_the_cities_of_a_text(self):
        def cities(text, near=self.HERE, only_here=False, others=()):
            rules = search._Rules(self.db, frozenset(others))
            return [(" ".join(body), " ".join(city)) for body, city
                    in search._cities_of(self.db, rules, text.split(), near, only_here)]
        street = "rua amazonas 50"
        self.assertEqual([(street, "goiania")], cities(street))
        self.assertEqual([], cities(street, near=None))
        self.assertEqual([], cities(street, near=(0.0, 0.0)))
        self.assertEqual([(street, "anapolis"), (f"{street} anapolis", "goiania")], cities(f"{street} anapolis"))
        self.assertEqual([(f"{street} anapolis", "goiania")], cities(f"{street} anapolis", only_here=True))
        self.assertEqual([(street, "anapolis")], cities(f"{street} anapolis", near=None))
        # "vila x" é bairro mesmo que o pacote não o conheça, e antes de ser a cidade; o de outro município não é daqui
        aparecida = f"{street} vila aparecida de goiania"
        self.assertEqual([(aparecida, "goiania"), (f"{street} vila", "aparecida de goiania")], cities(aparecida))
        self.assertEqual([(aparecida, "goiania")], cities(aparecida, only_here=True))
        self.assertEqual([(f"{street} vila", "aparecida de goiania")], cities(aparecida, near=None))
        for city in ("feira nova de goias", "aparecida de goiania"):
            self.assertEqual([(street, city)], cities(f"{street} {city}"))
            self.assertEqual([], cities(f"{street} {city}", only_here=True))
        # a cidade de fora que acaba com o nome de um bairro daqui não é esse bairro
        others = ("lapa", "bom jesus da lapa")
        self.assertEqual([(f"{street} lapa", "goiania")], cities(f"{street} lapa", others=others))
        self.assertEqual([], cities(f"{street} bom jesus da lapa", others=others))

    def test_a_district_only_there_says_the_city(self):
        found = search.search(self.db, "avenida brasil 50 maracana", near=self.HERE)
        self.assertEqual(("Avenida Brasil", "Anápolis", "Maracanã"),
                         (found[0].name, found[0].municipality, found[0].district))
        with mock.patch.object(search, "DISTRICT_TOWNS", 0):
            self.assertEqual(["Goiânia", "Anápolis"], self.cities("avenida brasil 50 maracana"))

    def test_the_city_typed_stays(self):
        """O "Setor Anápolis" é de Goiânia, mas quem escreve "anapolis" depois de uma rua de lá quer a cidade."""
        for query in ("avenida brasil 50 anapolis", "rua iguacu 50 anapolis", "avenida brasil 50 anapolis go",
                      "avenida brasil 50 centro anapolis"):
            self.assertEqual("Anápolis", self.first(query)[1], query)
        # "paraíso do tocantins" perde o fim na leitura sem o estado: vale o que foi digitado
        with mock.patch.object(search, "_readings", return_value=[("avenida brasil 50 maracana".split(), "")]), \
                mock.patch.object(search, "DISTRICT_TOWNS", 0):
            self.assertEqual("Anápolis", self.first("avenida brasil 50 maracana anapolis")[1])
        # depois do tipo, ou se a cidade não tem a rua, é o bairro
        self.assertEqual(("Rua Amazonas", "Goiânia"), self.first("rua amazonas 50 setor anapolis"))
        self.assertEqual(("Rua Amazonas", "Goiânia"), self.first("rua amazonas 50 anapolis"))
        self.assertIsNone(self.first("rua amazonas 50 aparecida de goiania"), "não é bairro de Goiânia")

    def test_a_district_with_the_name_of_a_city_of_another_state(self):
        cities = {"sao jose", "santo andre", "santos", "campina grande"}
        for query in ("rua amazonas 50 sao jose", "rua amazonas 50 vila santos"):
            self.assertEqual(("Rua Amazonas", "Goiânia"), self.first(query, cities=cities), query)
        # nenhum bairro do pacote, ou uma cidade grande: só o bairro do próprio município
        for query in ("rua amazonas 50 santos", "rua amazonas 50 santo andre", "rua amazonas 50 sao jose sc",
                      "rua amazonas 50 sao jose santa catarina", "rua amazonas 50 campina grande paraiba",
                      "rua amazonas 50 sao jose campina grande"):
            self.assertIsNone(self.first(query, cities=cities), query)
        self.assertEqual(("Rua Iguaçu", "Anápolis"), self.first("rua iguacu 50 santo andre", near=self.THERE,
                                                                cities=cities))

    def test_the_ends_of_a_text(self):
        for text, city, ends in (("rua x anapolis", "anapolis", True), ("rua x setor anapolis", "anapolis", False),
                                 ("anapolis", "anapolis", False), ("rua x jardim goias", "goias", False),
                                 ("rua x paraiso do tocantins", "paraiso do tocantins", True), ("", "goias", False)):
            self.assertIs(ends, search._ends_with_city(text.split(), city), text)

    def test_the_big_cities_are_folded_names(self):
        self.assertEqual(47, len(search.BIG_CITIES))
        self.assertEqual(search.BIG_CITIES, {search.fold(name) for name in search.BIG_CITIES})

    def test_a_correction_of_two_words(self):
        """A palavra colada vira duas: as que vêm depois dela não trocam de lugar."""
        rules = search._Rules(self.db)
        with mock.patch.object(type(rules), "correct_words",
                               side_effect=lambda words, force=False: ["rua", "nao existe", "iguacu", "alto", "50"]), \
                mock.patch.object(search, "_fallbacks", return_value=iter(())) as fallbacks:
            search._steps(self.db, rules, ["rua", "naoexiste", "iguasu", "apto", "50"], None, 5)
        self.assertEqual(["rua", "nao", "existe", "iguacu", "apto", "50"], fallbacks.call_args[0][2])


class WhichStreetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack = Pack(Path(cls._tmp.name))
        cls.db = sqlite3.connect(cls.pack.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def test_point_on_a_street(self):
        lat, lng = north(*east(LAT + 0.01, LNG + 0.002, 200), 8)
        r = search.which_street(self.db, lat, lng)
        self.assertEqual(("Rua 10", "Setor Oeste"), (r.name, r.district))
        self.assertLess(r.distance_m, 10)

    def test_far_from_every_street(self):
        self.assertIsNone(search.which_street(self.db, LAT - 0.4, LNG - 0.2))


class NumbersInNamesTest(unittest.TestCase):
    """O nome por extenso ou em romano e a busca em algarismo (sabia/numerals.py)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        names = {"Rua Vinte e Cinco de Março": "primary", "Rua 25 de Março": "residential", "Rua Vinte": "residential",
                 "Rua Cinco de Março": "residential", "Rua Quinze de Novembro": "residential", "Rua 1": "residential",
                 "Rua Primeiro de Maio": "primary", "Rua Dom Pedro II": "residential", "Rua Dom Pedro": "primary",
                 "Praça João XXIII": "residential", "Praça João Pessoa": "primary",
                 "Primeira Travessa São José": "residential", "2ª Travessa São José": "residential"}
        for n, (name, highway) in enumerate(names.items()):
            osm.street((LAT - 0.015 * n, LNG), 400, name, highway=highway)
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        for item in items["GO"]:
            if item.name in ("Praça João Pessoa", "Rua Dom Pedro"):   # têm o 23 e o 2 na escada
                item.numbers = records.Ladder([(n % 2, 0, n, item.lat, item.lng) for n in (2, 40, 1, 41)])
        cls.path = folder / "sabia-GO.sqlite"
        meta = {"build_id": "x", "osm_timestamp": "y"}
        database.write_state(cls.path, "GO", items["GO"], [], [], MUNICIPALITIES, meta)
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def names(self, query, n=10):
        return [r.label.replace(", Goiânia", "") for r in search.search(self.db, query, limit=n)]

    def test_the_date_in_words_is_as_good_as_in_digits(self):
        """A mais importante vem antes: por extenso, ela sumia da busca ("rua 25 de marco sao paulo")."""
        self.assertEqual(["Rua Vinte e Cinco de Março", "Rua 25 de Março"], self.names("rua 25 de marco"))
        self.assertEqual(["Rua Vinte e Cinco de Março", "Rua 25 de Março"], self.names("rua 25 de marco goiania"))

    def test_part_of_a_number_is_another_number(self):
        """O "5" casa com o "cinco" de "vinte e cinco", mas a Rua Cinco vem antes, mesmo menos importante."""
        self.assertEqual("Rua Cinco de Março", self.names("rua 5 de marco goiania")[0])
        self.assertEqual("Rua Vinte", self.names("rua 20 goiania")[0])

    def test_the_first_of_may(self):
        for query in ("rua 1 de maio", "rua 1º de maio", "rua primeiro de maio"):
            self.assertEqual(["Rua Primeiro de Maio"], self.names(query), query)
        self.assertEqual("Rua 1", self.names("rua 1 goiania")[0])

    def test_a_roman_numeral_is_not_the_house_number(self):
        """"praca joao 23" é a João XXIII, não o número 23 da João Pessoa."""
        self.assertEqual("Praça João XXIII", self.names("praca joao 23")[0])
        self.assertEqual("Rua Dom Pedro II", self.names("rua dom pedro 2")[0])
        self.assertEqual("Praça João Pessoa, 23", self.names("praca joao pessoa 23")[0])

    def test_a_roman_numeral_typed(self):
        self.assertEqual(["Rua Quinze de Novembro"], self.names("rua xv de novembro"))

    def test_ordinals(self):
        self.assertEqual(["Primeira Travessa São José"], self.names("1a travessa sao jose"))
        self.assertEqual(["2ª Travessa São José"], self.names("segunda travessa sao jose"))


class CitedDistrictTest(unittest.TestCase):
    """"rua 10 setor oeste": o bairro da rua vale tanto quanto as palavras dele no nome de outra."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        for name, lat, lng in (("Setor Oeste", LAT, LNG), ("Setor Sul", -16.35, -49.0)):   # Goiânia e Anápolis
            osm.multipolygon([(lat, lng), (lat, lng + 0.02), (lat + 0.02, lng + 0.02), (lat + 0.02, lng)],
                             place="suburb", name=name)
        osm.street((LAT + 0.01, LNG + 0.005), 400, "Rua 10")
        osm.street((-16.34, -48.995), 400, "Rua 10 Oeste", highway="primary")
        osm.node(LAT + 0.012, LNG + 0.01, amenity="pharmacy", name="Drogaria Popular")
        osm.node(-16.338, -48.99, amenity="pharmacy", name="Farmácia Oeste")
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        cls.path = folder / "sabia-GO.sqlite"
        meta = {"build_id": "x", "osm_timestamp": "y"}
        database.write_state(cls.path, "GO", items["GO"], found["GO"], [], MUNICIPALITIES, meta)
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def labels(self, query):
        return [r.label for r in search.search(self.db, query)]

    def test_the_street_of_the_cited_district(self):
        """As duas trazem todas as palavras, e a de Anápolis tem mais delas no nome."""
        self.assertEqual(["Rua 10, Setor Oeste, Goiânia", "Rua 10 Oeste, Setor Sul, Anápolis"],
                         self.labels("rua 10 setor oeste"))

    def test_the_category_in_the_cited_district(self):
        """Vinha antes a farmácia com a palavra no nome, e depois o próprio bairro."""
        self.assertEqual("Drogaria Popular, Setor Oeste, Goiânia", self.labels("farmacia setor oeste")[0])

    def test_the_district_alone_is_the_district(self):
        """Quem está nele, sem nenhuma palavra no nome, não conta como ele."""
        self.assertEqual("Setor Oeste, Goiânia", self.labels("setor oeste")[0])
        others = [r for r in search.search(self.db, "setor oeste") if r.name == "Drogaria Popular"]
        self.assertEqual([0], [(r.criteria or {})["hits"] for r in others])

    def test_only_the_kind_of_the_district_does_not_cite_it(self):
        found = search.search(self.db, "rua 10 setor")
        self.assertEqual({2}, {(r.criteria or {})["hits"] for r in found})


class StateAtTheEndTest(unittest.TestCase):
    """Endereço brasileiro termina com o estado ("Avenida Brasil, 100 - Jundiaí, Anápolis - GO"), que nenhum registro
    do pacote dele tem no texto: todos são desse estado."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        towns = [Municipality("5208905", "Goiás", "GO", box(-50.2, -16.0, -50.0, -15.8)),
                 Municipality("5218904", "Rubiataba", "GO", box(-49.9, -15.3, -49.7, -15.1))]
        osm = OsmBuilder()
        osm.node(-15.16, -49.80, place="town", name="Rubiataba", population="18000")
        osm.multipolygon([(-15.93, -50.13), (-15.93, -50.12), (-15.92, -50.12), (-15.92, -50.13)], place="suburb",
                         name="Rubiataba")
        osm.node(-16.33, -48.95, place="city", name="Anápolis", population="390000")
        osm.node(-15.93, -50.14, place="town", name="Goiás", population="22000")
        osm.street((-16.32, -48.95), 400, "Avenida Brasil")
        osm.node(-16.34, -48.96, amenity="university", name="Faculdade Anápolis GO")
        osm.node(-16.30, -48.90, place="village", name="Souzânia")
        osm.node(-16.301, -48.90, tourism="hotel", name="Pousada Goiás de Souzânia GO")
        osm.node(LAT, LNG, tourism="hotel", name="Hotel Goiás")
        osm.street((-15.94, -50.14), 400, "Rua Anápolis")       # na cidade de Goiás
        for lat, lng, highway in ((-15.95, -50.14, "residential"), (-16.33, -48.96, "primary")):   # Goiás e Anápolis
            osm.street((lat, lng), 300, "Rua Moretti Foggia", highway=highway)
            osm.street((lat - 0.005, lng), 300, "Rua Barão de Anápolis", highway=highway)
        osm.multipolygon([(-16.36, -48.99), (-16.36, -48.98), (-16.35, -48.98), (-16.35, -48.99)], place="suburb",
                         name="Jardim Goiás")       # em Anápolis, com uma das duas
        osm.street((-16.355, -48.988), 300, "Rua Dois")
        osm.street((-16.28, -48.95), 300, "Rua Dois", highway="primary")
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        places = [*MUNICIPALITIES, *towns]
        items = records.build(data, places, ["GO"])
        found = districts.build(data, places, ["GO"])
        districts.assign(items, found)
        avenue = next(i for i in items["GO"] if i.name == "Avenida Brasil")
        avenue.numbers = [(0, 0, 2, -16.32, -48.95), (0, 0, 200, -16.32, -48.948)]
        cls.path = folder / "sabia-GO.sqlite"
        meta = {"build_id": "x", "osm_timestamp": "y"}
        database.write_state(cls.path, "GO", items["GO"], found["GO"], [], places, meta)
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def labels(self, query):
        return [r.label for r in search.search(self.db, query)]

    def test_the_city_and_its_state(self):
        """Sem a regra, a faculdade com a sigla no nome vinha antes da cidade."""
        for query in ("anapolis go", "Anápolis - GO", "Anápolis/GO", "Anápolis, Goiás", "Anápolis - GO, Brasil",
                      "anapols go"):
            self.assertEqual("Anápolis", self.labels(query)[0], query)

    def test_the_state_changes_nothing_in_an_address(self):
        for query in ("avenida brasil 100 anapolis", "av. Brasil, 100, Anápolis", "hotel souzania", "goiania"):
            for state in (" - GO", " go brasil"):
                self.assertEqual(self.labels(query), self.labels(query + state), query + state)
        self.assertEqual("Avenida Brasil, 100, Anápolis", self.labels("Avenida Brasil, 100 - Anápolis - GO")[0])

    def test_a_village_is_a_place_of_the_state(self):
        for query in ("souzania go", "souzania goias"):
            self.assertEqual("Souzânia, Anápolis", self.labels(query)[0], query)

    def test_the_name_of_the_state_can_be_in_the_name(self):
        """"Goiás" é o hotel e a cidade, até onde a busca inteira acha alguma coisa."""
        self.assertEqual("Hotel Goiás, Goiânia", self.labels("hotel goias")[0])
        self.assertEqual("Goiás", self.labels("cidade de goias")[0])
        self.assertEqual("Avenida Brasil, 100, Anápolis", self.labels("avenida brasil 100 anapolis goias")[0])
        self.assertEqual("Avenida Brasil, Anápolis", self.labels("avenida brasil goias")[0])

    def test_a_street_named_like_a_city_in_the_city_named_like_the_state(self):
        """"rua campinas sao paulo" é uma rua da capital; "rua 90 campinas sao paulo", uma rua de Campinas."""
        self.assertEqual("Rua Anápolis, Goiás", self.labels("rua anapolis goias")[0])
        self.assertEqual(["Rua Dois, Anápolis", "Rua Dois, Jardim Goiás, Anápolis"],
                         self.labels("rua dois anapolis goias"))
        self.assertEqual("Rua Dois, Jardim Goiás, Anápolis", self.labels("rua dois jardim goias")[0])
        # "rua barao de mesquita rio de janeiro" é a rua da Tijuca, e não uma rua de Mesquita
        self.assertEqual("Rua Barão de Anápolis, Goiás", self.labels("rua barao de anapolis goias")[0])
        self.assertEqual("Rua Barão de Anápolis, Anápolis", self.labels("rua barao de anapolis go")[0])

    def test_the_city_named_like_the_state_stays_when_the_unit_leaves(self):
        """"avenida paulista 1000 apto 51 sao paulo": sem o apartamento, a cidade ainda é a digitada."""
        self.assertEqual("Rua Moretti Foggia, Goiás", self.labels("rua moretti foggia goias")[0])
        for query in ("rua moretti foggia apto 5 goias", "Rua Moretti Foggia, Qd. 3, Lt. 7, Goiás"):
            self.assertEqual("Rua Moretti Foggia, Goiás", self.labels(query)[0], query)

    def test_the_name_of_the_state_after_a_city(self):
        """"Rua Dois, Anápolis, Paraíba" não é a Rua Dois da Vila Paraíba: o nome do estado, que aqui não é o de uma
        cidade, vem depois de um município."""
        osm = OsmBuilder()
        osm.multipolygon([(-16.33, -48.95), (-16.33, -48.94), (-16.32, -48.94), (-16.32, -48.95)], place="suburb",
                         name="Vila Paraíba")
        osm.street((-16.325, -48.948), 300, "Rua Dois")
        osm.street((-16.28, -48.95), 300, "Rua Dois", highway="primary")
        with tempfile.TemporaryDirectory() as tmp:
            data = osm_reader.read(osm.write(Path(tmp) / "x.osm.pbf"))
            items = records.build(data, MUNICIPALITIES, ["GO"])
            found = districts.build(data, MUNICIPALITIES, ["GO"])
            districts.assign(items, found)
            path = Path(tmp) / "sabia-PB.sqlite"
            meta = {"build_id": "x", "osm_timestamp": "y"}
            database.write_state(path, "PB", items["GO"], found["GO"], [], MUNICIPALITIES, meta)
            db = sqlite3.connect(path)
            try:
                for query in ("rua dois anapolis", "rua dois anapolis paraiba", "rua dois anapolis pb"):
                    self.assertEqual(["Rua Dois, Anápolis", "Rua Dois, Vila Paraíba, Anápolis"],
                                     [r.label for r in search.search(db, query)], query)
                self.assertEqual(["Rua Dois, Vila Paraíba, Anápolis"],
                                 [r.label for r in search.search(db, "rua dois vila paraiba")])
            finally:
                db.close()

    def test_a_district_of_the_city_named_like_the_state(self):
        """"pacaembu sao paulo" é o bairro da capital, e não o município do interior. Com a sigla não há dúvida."""
        self.assertEqual("Rubiataba, Goiás", self.labels("rubiataba goias")[0])
        self.assertEqual("Rubiataba", self.labels("rubiataba go")[0])

    def test_another_state_is_just_a_word(self):
        self.assertEqual([], self.labels("anapolis sp"))
        self.assertEqual((["anapolis"], True), search.before_state(["anapolis", "go"], "GO"))
        self.assertEqual(([], False), search.before_state(["anapolis", "sp"], "GO"))
        self.assertEqual(([], False), search.before_state(["go"], "GO"))
        self.assertEqual(([], False), search.before_state(["hospital", "de", "base"], "base"))


class AroundDistrictTest(unittest.TestCase):
    """O bairro de uma rua no pacote é um só, o do meio dela. A avenida que atravessa outro, e a rua que quem escreve o
    endereço põe no bairro vizinho, não tinham resultado nenhum com o nome dele na busca."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        # o último, em Anápolis
        for name, lat, lng, size in (("Setor Bueno", LAT, LNG, 0.01), ("Jardim América", LAT, LNG + 0.02, 0.01),
                                     ("13 de Julho", LAT + 0.011, LNG + 0.006, 0.004),
                                     ("Setor Bueno", -16.34, -48.96, 0.01)):
            osm.multipolygon([(lat, lng), (lat, lng + size), (lat + size, lng + size), (lat + size, lng)],
                             place="suburb", name=name)
        # começa a 320 m do ponto do Setor Bueno e tem o meio a 2,2 km dele, no Jardim América
        osm.street((LAT + 0.005, LNG + 0.008), 3800, "Avenida T-63", highway="primary")
        osm.street((LAT + 0.04, LNG + 0.005), 300, "Rua das Acácias")                     # a 4 km do Setor Bueno
        osm.street((LAT + 0.005, LNG + 0.012), 300, "Rua Curitiba")
        osm.street((LAT + 0.05, LNG + 0.05), 300, "Rua Curitiba")                         # a outra, a 7 km
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        avenue = next(i for i in items["GO"] if i.name == "Avenida T-63")
        avenue.numbers = [(0, 0, 2, LAT + 0.005, LNG + 0.008), (0, 0, 1200, LAT + 0.005, LNG + 0.019),
                          (0, 0, 3800, LAT + 0.005, LNG + 0.0435)]
        cls.path = folder / "sabia-GO.sqlite"
        meta = {"build_id": "x", "osm_timestamp": "y"}
        lines = street_lines.build(items["GO"], data)
        database.write_state(cls.path, "GO", items["GO"], found["GO"], lines, MUNICIPALITIES, meta)
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def labels(self, query, near=None):
        return [r.label for r in search.search(self.db, query, near=near)]

    def test_the_avenue_that_crosses_the_cited_district(self):
        for query in ("avenida t 63 setor bueno goiania", "Av. T-63 - Bueno, Goiânia", "avenida t 63 setor bueno"):
            self.assertEqual(["Avenida T-63, Jardim América, Goiânia"], self.labels(query), query)
        self.assertEqual(["Avenida T-63, 102, Jardim América, Goiânia"],
                         self.labels("Avenida T-63, 102 - Setor Bueno, Goiânia - GO"))
        # o número é longe do bairro: não é ele que acha, é a rua na cidade (WholeAddressTest)
        self.assertEqual(["Avenida T-63, 3800, Jardim América, Goiânia"],
                         self.labels("Avenida T-63, 3800 - Setor Bueno, Goiânia"))

    def test_the_place_of_the_street_is_the_one_near_the_district(self):
        """Quem diz o bairro quer a avenida ali, e não no meio dela, a 2 km. Com o número, o ponto é o dele."""
        found = search.search(self.db, "avenida t 63 setor bueno goiania")[0]
        self.assertLess(geo.dist_m(found.lat, found.lng, LAT + 0.005, LNG + 0.008), 5.0)
        found = search.search(self.db, "avenida t 63 602 setor bueno goiania")[0]
        self.assertAlmostEqual(LNG + 0.0135, found.lng, 4)

    def test_block_lot_and_unit_leave_too(self):
        self.assertEqual(["Avenida T-63, Jardim América, Goiânia"],
                         self.labels("Avenida T-63, Qd. 5, Lt. 102 - Setor Bueno, Goiânia"))
        self.assertEqual(["Avenida T-63, 102, Jardim América, Goiânia"],
                         self.labels("avenida t 63 102 apto 5 setor bueno goiania"))

    def test_a_district_named_with_a_number(self):
        self.assertEqual(["Avenida T-63, 102, Jardim América, Goiânia"],
                         self.labels("avenida t 63 102 13 de julho goiania"))

    def test_only_what_is_near_the_district(self):
        with mock.patch.object(search, "_address", return_value=[]):
            self.assertEqual([], self.labels("rua das acacias setor bueno goiania"))
        self.assertEqual(["Rua Curitiba, Goiânia"], self.labels("rua curitiba setor bueno goiania"))

    def test_the_district_of_the_cited_city(self):
        """O Setor Bueno de Anápolis não serve para uma rua de Goiânia, nem o de Goiânia para a busca em Anápolis."""
        self.assertEqual([], self.labels("avenida t 63 setor bueno anapolis"))
        # sem a cidade, vale o bairro que tem a rua por perto, a começar pelo mais perto de quem procura
        self.assertEqual(["Avenida T-63, Jardim América, Goiânia"],
                         self.labels("avenida t 63 setor bueno", (-16.33, -48.95)))

    def test_the_distance_is_from_who_searches(self):
        near = (LAT, LNG + 0.05)
        found = search.search(self.db, "rua curitiba setor bueno goiania", near=near)
        self.assertAlmostEqual(geo.dist_m(found[0].lat, found[0].lng, *near), found[0].distance_m or 0.0, 3)

    def test_a_district_with_nothing_before_it_is_not_a_street(self):
        """"rua setor bueno" não diz rua nenhuma: não vira qualquer rua por perto."""
        self.assertEqual([], self.labels("rua setor bueno goiania"))


class LetterStreetTest(unittest.TestCase):
    """"Rua B, 100": o número depois de uma letra solta quase sempre é do nome ("avenida t 63"), e as ruas com nome de
    letra não se achavam com o número da casa. São 4% dos endereços com número de Goiás."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        folder = Path(cls._tmp.name)
        osm = OsmBuilder()
        for name, lng in (("Setor Bueno", LNG), ("Jardim América", LNG + 0.012)):
            osm.multipolygon([(LAT, lng), (LAT, lng + 0.01), (LAT + 0.01, lng + 0.01), (LAT + 0.01, lng)],
                             place="suburb", name=name)
        streets = {"Rua B": (LAT + 0.005, LNG + 0.0125, "residential"),
                   "Rua B-5": (LAT + 0.006, LNG + 0.0125, "primary"),
                   "Rua 17 A": (LAT + 0.007, LNG + 0.014, "residential"), "Rua 17": (LAT + 0.03, LNG, "residential"),
                   "Avenida T-9": (LAT + 0.008, LNG + 0.014, "primary")}
        for name, (lat, lng, highway) in streets.items():
            osm.street((lat, lng), 400, name, highway=highway)
        data = osm_reader.read(osm.write(folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        found = districts.build(data, MUNICIPALITIES, ["GO"])
        districts.assign(items, found)
        for item in items["GO"]:
            if item.name in streets:
                lat, lng, _ = streets[item.name]
                item.numbers = [(side, 0, n, lat, lng + n / 100_000) for side in (0, 1) for n in (2 + side, 200 + side)]
        cls.path = folder / "sabia-GO.sqlite"
        meta = {"build_id": "x", "osm_timestamp": "y"}
        lines = street_lines.build(items["GO"], data)
        database.write_state(cls.path, "GO", items["GO"], found["GO"], lines, MUNICIPALITIES, meta)
        cls.db = sqlite3.connect(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def labels(self, query):
        return [r.label for r in search.search(self.db, query)]

    def test_the_house_number_after_the_letter(self):
        """Só a rua com o nome acabado na letra: a Rua B-5 também tem o 100, e é outra."""
        for query in ("rua b 100 goiania", "Rua B, 100, Goiânia - GO", "rua b 100", "rua b, 100 apto 3, goiania"):
            self.assertEqual(["Rua B, 100, Jardim América, Goiânia"], self.labels(query), query)
        self.assertEqual(["Rua 17 A, 40, Jardim América, Goiânia"], self.labels("rua 17 a 40 goiania"))

    def test_near_the_cited_district(self):
        self.assertEqual(["Rua B, 100, Jardim América, Goiânia"], self.labels("Rua B, 100 - Setor Bueno, Goiânia"))

    def test_the_number_of_the_name_is_not_a_house(self):
        self.assertEqual(["Avenida T-9, Jardim América, Goiânia"], self.labels("avenida t 9 goiania"))
        self.assertEqual([], self.labels("avenida t 63 goiania"), "o 63 da T-9 não é a Avenida T-63")

    def test_letter_number(self):
        self.assertEqual((["rua", "b", "n", "100", "goiania"], "b"), search.letter_number("rua b 100 goiania".split()))
        for text in ("rua 10 100 goiania", "b 100", "rua b", "rua b n 100", "avenida t 63 1200", ""):
            self.assertEqual(([], ""), search.letter_number(text.split()), text)

    def test_only_a_number_is_not_a_street(self):
        """"Quadra 138, 17, Planaltina" virava a Rua 17: sem a quadra, sobra um número solto."""
        self.assertEqual([], self.labels("quadra 138, 17, goiania"))
        self.assertEqual("Rua 17, Goiânia", self.labels("rua 17 quadra 138 goiania")[0])


if __name__ == "__main__":
    unittest.main()
