"""A busca de referência (sabia/search.py): as regras que quem consome aplica sobre o pacote (docs/CONSUMO.md), e o
"que rua é esta?". As travas de buscas de verdade (G7a) usam este mesmo código."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import database, districts, geo, osm_reader, records, search, street_lines  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
