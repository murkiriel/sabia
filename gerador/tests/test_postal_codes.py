"""O CEP (docs/CEP.md): a separação das linhas do CNEFE durante a leitura, os pedaços de cada CEP e a decisão entre
eles, pelos CEPs vizinhos e pelo OpenStreetMap."""
import csv
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import cnefe, config, postal_codes  # noqa: E402
from sabia.postal_codes import AREA, CITY, STREET, Pieces, Rows  # noqa: E402
from tests.osm_builder import east, north  # noqa: E402

GYN, ANAPOLIS = 5208707, 5201108
LAT, LNG = -16.70, -49.25
HEAD = ["COD_UNICO_ENDERECO", "COD_MUNICIPIO", "CEP", "DSC_LOCALIDADE", "NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR",
        "NOM_SEGLOGR", "NUM_ENDERECO", "LATITUDE", "LONGITUDE", "NV_GEO_COORD"]


def line(cep, street, number, point, municipality=GYN, place="SETOR OESTE", level="1"):
    """Uma linha do CNEFE; `street` com o tipo na primeira palavra."""
    kind, _, name = street.partition(" ")
    return ["1", str(municipality), str(cep), place, kind, "", name, str(number), f"{point[0]:.6f}", f"{point[1]:.6f}",
            level]


def write_cnefe(path, lines, name="52_GO.csv"):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\n")
    writer.writerow(HEAD)
    writer.writerows(lines)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(name, out.getvalue().encode("utf-8"))
    return path


def along(cep, street, start, n, step=20.0, **more):
    """`n` endereços a cada `step` metros para leste."""
    return [line(cep, street, 2 * i + 1, east(*start, i * step), **more) for i in range(n)]


def rows(lines):
    """As linhas do CNEFE em colunas, sem passar pelo disco."""
    names = [" ".join(" ".join(x[4:7]).split()) for x in lines]
    streets = sorted(set(names))
    places = sorted({x[3] for x in lines})
    return Rows(np.array([int(x[2]) for x in lines], np.int32), np.array([int(x[1]) for x in lines], np.int32),
                np.array([float(x[8]) for x in lines]), np.array([float(x[9]) for x in lines]),
                np.array([int(x[10]) for x in lines], np.int8),
                np.array([streets.index(n) for n in names], np.int32),
                np.array([places.index(x[3]) for x in lines], np.int32), streets, places)


def pieces(lines) -> Pieces:
    return postal_codes.join([postal_codes.pieces_of(rows(lines))[0]]) if lines else postal_codes.empty()


def meters(a, b):
    return postal_codes.geo.dist_m(*a, *b)


def addresses_of(buckets):
    return [(a.municipality.tolist(), [a.names[n] for n in a.street], a.number.tolist(), a.lat.tolist(), a.lng.tolist())
            for a in buckets]


class Names(unittest.TestCase):
    def test_the_same_street_written_in_two_ways(self):
        self.assertEqual(postal_codes.street_key("RUA DEZ"), postal_codes.street_key("RUA 10"))
        self.assertEqual("15 novembro", postal_codes.street_key("AVENIDA QUINZE NOVEMBRO"))
        self.assertNotEqual(postal_codes.street_key("RUA 10"), postal_codes.street_key("RUA 100"))

    def test_the_block_without_its_division(self):
        self.assertEqual("EDF QUADRA 318", postal_codes.undivided("EDF QUADRA 318 CONJUNTO M"))
        self.assertEqual("EDF SETOR HABITACIONAL IAPI", postal_codes.undivided("EDF SETOR HABITACIONAL IAPI CHACARA 2"))
        for whole in ("RUA DA CHACARA", "RUA DA CASA BRANCA", "RUA CASA BRANCA", "QUADRA 318", "RUA 10"):
            self.assertEqual(whole, postal_codes.undivided(whole))

    def test_a_street_without_a_name(self):
        self.assertFalse(postal_codes.has_name("RUA SEM DENOMINACAO 153"))
        self.assertFalse(postal_codes.has_name(""))
        self.assertTrue(postal_codes.has_name("RUA PROJETADA A"))


class Reading(unittest.TestCase):
    def test_the_same_pass_gives_the_house_numbers_and_the_postal_codes(self):
        lines = along(74120020, "RUA DEZ", (LAT, LNG), 5) + [
            line(74120020, "RUA DEZ", 0, (LAT, LNG)),                    # sem número: só o CEP
            line(74120020, "RUA DEZ", 9, (LAT, LNG), level="4"),         # coordenada estimada: só o CEP
            line("", "RUA DEZ", 11, (LAT, LNG)), line("7412002X", "RUA DEZ", 13, (LAT, LNG))]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_cnefe(Path(tmp) / "52_GO.zip", lines)
            collector = postal_codes.Collector(Path(tmp))
            numbers = list(cnefe.read(path, collector.add))
            self.assertEqual(addresses_of(cnefe.read(path)), addresses_of(numbers), "the addresses do not change")
            collector.close()
            (got,) = list(collector.buckets())
            self.assertEqual([], list(Path(tmp).glob("*.zst")), "each bucket goes away once read")
        self.assertEqual([74120020] * 7, got.cep.tolist())
        self.assertEqual(["RUA DEZ"], got.streets)
        self.assertEqual(["SETOR OESTE"], got.places)
        self.assertEqual([1] * 6 + [4], got.level.tolist())
        self.assertAlmostEqual(LAT, got.lat[0])

    def test_collect_puts_the_buckets_of_a_state_together(self):
        lines = (along(74120020, "RUA 10", (LAT, LNG), 5) + along(75000010, "RUA 1", (-16.33, -48.95), 3,
                 municipality=ANAPOLIS, place="CENTRO") + along(74115030, "AVENIDA GOIAS", north(LAT, LNG, 500), 4))
        with tempfile.TemporaryDirectory() as tmp:
            collector = postal_codes.Collector(Path(tmp))
            list(cnefe.read(write_cnefe(Path(tmp) / "52_GO.zip", lines), collector.add))
            got, totals = postal_codes.collect(collector)
        self.assertEqual([74115030, 74120020, 75000010], got.cep.tolist())
        self.assertEqual(["AVENIDA GOIAS", "RUA 10", "RUA 1"], [got.streets[i] for i in got.street])
        self.assertEqual(["SETOR OESTE", "SETOR OESTE", "CENTRO"], [got.places[i] for i in got.place])
        self.assertEqual({GYN: 9, ANAPOLIS: 3}, totals)

    def test_many_rows_going_to_all_the_buckets_at_once(self):
        """Os arquivos dos baldes são escritos intercalados, cada um com a sua compactação."""
        n, buckets = 40_000, postal_codes.BUCKETS
        with tempfile.TemporaryDirectory() as tmp:
            collector = postal_codes.Collector(Path(tmp))
            for i in range(n):
                cep = 74_000_000 + 1000 * (i % buckets) + i % 7
                collector.add(dict(zip(HEAD, line(cep, f"RUA {i}", i, (LAT, LNG)))))
            collector.close()
            got = list(collector.buckets())
        self.assertEqual((buckets, n), (len(got), sum(len(r.cep) for r in got)))
        self.assertEqual(n, len({street for r in got for street in r.streets}))

    def test_a_row_with_a_broken_value_is_left_out(self):
        good = dict(zip(HEAD, line(74120020, "RUA 10", 1, (LAT, LNG))))
        with tempfile.TemporaryDirectory() as tmp:
            collector = postal_codes.Collector(Path(tmp))
            for broken in ({}, {"LATITUDE": "S/N"}, {"LONGITUDE": None}, {"CEP": "٧٤١١٥٠٣٠"}, {"COD_MUNICIPIO": ""},
                           {"NV_GEO_COORD": "x"}):
                collector.add({**good, **broken})
            got, _ = postal_codes.collect(collector)
        self.assertEqual([1], got.n.tolist())

    def test_a_state_without_postal_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            got, totals = postal_codes.collect(postal_codes.Collector(Path(tmp)))
        self.assertEqual((0, {}), (len(got.cep), totals))


class PiecesOf(unittest.TestCase):
    def test_the_point_is_the_address_in_the_middle_and_the_radius_covers_nine_in_ten(self):
        got = pieces(along(74120020, "RUA DEZ", (LAT, LNG), 11, step=50))
        self.assertEqual(1, len(got.cep))
        self.assertLess(meters((got.lat[0], got.lng[0]), east(LAT, LNG, 250)), 1)
        self.assertAlmostEqual(250, float(got.radius[0]), delta=1)   # 11 pontos: o nono é a ponta
        self.assertEqual((11, 11), (got.n[0], got.total[0]))
        self.assertEqual(("RUA DEZ", "SETOR OESTE"), (got.streets[got.street[0]], got.places[got.place[0]]))

    def test_a_long_street_is_one_piece(self):
        got = pieces(along(74120020, "AVENIDA GOIAS", (LAT, LNG), 60, step=200))
        self.assertEqual([60], got.n.tolist())

    def test_the_same_name_in_two_districts_makes_two_pieces(self):
        got = pieces(along(74120020, "RUA 14", (LAT, LNG), 8) + along(74120020, "RUA 14", north(LAT, LNG, 6000), 3))
        self.assertEqual([(0, 8), (1, 3)], list(zip(got.rank.tolist(), got.n.tolist())))
        self.assertEqual([11, 11], got.total.tolist())
        self.assertLess(got.radius[0], 200)
        self.assertGreater(got.spread[0], 5000)

    def test_only_the_three_largest_pieces(self):
        lines = [x for k in range(5) for x in along(74120020, "RUA 1", north(LAT, LNG, 5000 * k), 6 - k)]
        self.assertEqual([6, 5, 4], pieces(lines).n.tolist())

    def test_the_stray_addresses_do_not_move_the_point(self):
        good = along(74120020, "RUA 10", (LAT, LNG), 10)
        got = pieces(good + [line(74120020, "RUA 10", 77, north(LAT, LNG, 40_000))])
        self.assertLess(meters((got.lat[0], got.lng[0]), (LAT, LNG)), 100)
        self.assertLess(got.spread[0], 200)   # um em onze

    def test_the_estimated_coordinate_only_when_there_is_no_other(self):
        estimated = along(74120020, "RUA 10", north(LAT, LNG, 5000), 9, level="4")
        got = pieces(estimated + along(74120020, "RUA 10", (LAT, LNG), 2))
        self.assertEqual([2], got.n.tolist())
        self.assertEqual([9], pieces(estimated).n.tolist())

    def test_the_street_of_the_code_counts_not_the_corner_houses(self):
        got = pieces(along(74120020, "RUA 10", (LAT, LNG), 10) + along(74120020, "RUA 20", north(LAT, LNG, 600), 6))
        self.assertEqual("RUA 10", got.streets[got.street[0]])
        self.assertAlmostEqual(LAT, float(got.lat[0]), places=5)
        self.assertLess(got.radius[0], 150)

    def test_a_block_with_many_sets_is_the_block(self):
        lines = [x for k, letter in enumerate("ABCD")
                 for x in along(71593240, f"EDF QUADRA 318 CONJUNTO {letter}", north(LAT, LNG, 60 * k), 4)]
        got = pieces(lines)
        self.assertEqual("EDF QUADRA 318", got.streets[got.street[0]])

    def test_many_streets_and_no_main_one(self):
        lines = [x for k in range(4) for x in along(72901562, f"RUA {k + 1}", north(LAT, LNG, 60 * k), 4)]
        got = pieces(lines)
        self.assertEqual(-1, got.street[0])
        self.assertEqual("SETOR OESTE", got.places[got.place[0]])

    def test_the_municipality_is_the_most_common_one(self):
        got = pieces(along(74120020, "RUA 1", (LAT, LNG), 5) + along(74120020, "RUA 1", north(LAT, LNG, 300), 2,
                                                                     municipality=ANAPOLIS))
        self.assertEqual(([GYN], [5]), (got.municipality.tolist(), got.total.tolist()))

    def test_the_pieces_of_one_state(self):
        got = pieces(along(74120020, "RUA 1", (LAT, LNG), 3) + along(74120020, "RUA 1", north(LAT, LNG, 5000), 2))
        got.municipality = np.array([5300108, GYN])   # o maior pedaço cai no DF
        goias = got.of_state(52)
        self.assertEqual(([0], [2]), (goias.rank.tolist(), goias.n.tolist()))
        self.assertEqual(0, len(got.of_state(35).cep))


def neighborhood(start=(LAT, LNG), first=74120010, n=6):
    """`n` CEPs seguidos de um bairro, um a cada 100 m para o norte."""
    return [x for k in range(n) for x in along(first + 10 * k, f"RUA {k + 1}", north(*start, 100 * k), 6)]


def decide(census, mapped=(), totals=None, uf="GO"):
    codes, stats = postal_codes.resolve(pieces(census), {GYN: 10_000} if totals is None else totals,
                                        pieces(list(mapped)), uf)
    return {c.cep: c for c in codes}, stats


class OneState(unittest.TestCase):
    """Um CEP é do estado da faixa dele. Os casos são da lista de 2026-12: no CNEFE, estavam em dois estados, ou só no
    errado."""

    # CEP -> (o estado dele, o estado em que o endereço está)
    REAL = {98940000: ("RS", "AP"),    # Tuparendi; em Mazagão, 68940-000 digitado errado
            71693703: ("DF", "SP"), 71693704: ("DF", "SP"), 71693705: ("DF", "SP"),   # São Sebastião; Torrinha
            59225000: ("RN", "PB"),    # Jaçanã; Nova Floresta, do outro lado da divisa
            12830000: ("SP", "RJ"),    # São José do Barreiro; Resende
            68527970: ("PA", "MA"),    # São Pedro da Água Branca
            49117148: ("SE", "BA"), 64464000: ("PI", "PA"), 12890000: ("SP", "RJ"), 52288899: ("PE", "RN"),
            58288990: ("PB", "RN"), 31317200: ("MG", "SP")}

    def test_every_state_has_its_range_and_no_two_share_one(self):
        self.assertEqual(set(config.STATES), set(postal_codes.RANGES))
        regions = [r for ranges in postal_codes.RANGES.values() for first, last in ranges
                   for r in range(first, last + 1)]
        self.assertEqual(len(regions), len(set(regions)))
        self.assertEqual({789}, set(range(10, 1000)) - set(regions))

    def test_the_real_cases(self):
        for cep, (owner, other) in self.REAL.items():
            found = along(cep, "RUA 1", (LAT, LNG), 9)
            self.assertEqual({cep}, set(decide(found, uf=owner)[0]), cep)
            got, stats = decide(found, uf=other)
            self.assertEqual(({}, 1), (got, stats.foreign), cep)

    def test_the_state_across_the_border_does_not_disturb_the_neighbors(self):
        alone, _ = decide(neighborhood())
        got, stats = decide(neighborhood() + along(71693703, "RUA 3", (LAT, LNG), 9),
                            along(98940000, "Rua 1", (LAT, LNG), 3))
        self.assertEqual((alone, 2), (got, stats.foreign))


class Resolve(unittest.TestCase):
    def test_a_street_code(self):
        got, stats = decide(neighborhood())
        self.assertEqual(6, len(got))
        code = got[74120020]
        self.assertEqual((STREET, str(GYN), "RUA 2", "SETOR OESTE"), (code.kind, code.municipality, code.street,
                                                                     code.place))
        self.assertLess(code.radius, 100)
        self.assertEqual(postal_codes.Stats(), stats)

    def test_the_general_code_of_a_small_town(self):
        got, _ = decide(along(72930000, "RUA 1", (LAT, LNG), 9), totals={GYN: 12})
        self.assertEqual((CITY, None, None), (got[72930000].kind, got[72930000].street, got[72930000].place))

    def test_the_piece_near_the_neighbors_beats_the_largest(self):
        there = north(LAT, LNG, 9000)
        twice = along(74120035, "RUA 14", there, 12) + along(74120035, "RUA 14", north(LAT, LNG, 250), 5)
        got, stats = decide(neighborhood() + twice)
        self.assertLess(meters((got[74120035].lat, got[74120035].lng), (LAT, LNG)), 400)
        self.assertEqual((1, 0), (stats.moved, stats.doubtful))

    def test_far_from_the_neighbors_the_map_decides(self):
        far = along(74120035, "RUA 14", north(LAT, LNG, 9000), 12)
        got, stats = decide(neighborhood() + far, along(74120035, "Rua 14", north(LAT, LNG, 250), 3, place=""))
        self.assertLess(meters((got[74120035].lat, got[74120035].lng), (LAT, LNG)), 400)
        self.assertEqual((1, 0), (stats.mapped, stats.doubtful))

    def test_far_and_without_a_second_opinion_the_radius_covers_both_places(self):
        far = along(74120035, "RUA 14", north(LAT, LNG, 9000), 12)
        got, stats = decide(neighborhood() + far)
        self.assertGreater(meters((got[74120035].lat, got[74120035].lng), (LAT, LNG)), 8000)
        self.assertAlmostEqual(8750, got[74120035].radius, delta=300)
        self.assertEqual(1, stats.doubtful)

    def test_the_census_confirmed_by_the_neighbors_beats_the_map(self):
        got, stats = decide(neighborhood(), along(74120020, "Rua 2", north(LAT, LNG, 9000), 3))
        self.assertLess(meters((got[74120020].lat, got[74120020].lng), (LAT, LNG)), 400)
        self.assertEqual(0, stats.mapped)

    def test_a_code_only_the_map_has(self):
        got, stats = decide(neighborhood(), along(74120015, "Rua Nova", north(LAT, LNG, 150), 1, place="")
                            + along(74120025, "Rua Errada", north(LAT, LNG, 9000), 1)       # longe dos vizinhos
                            + along(74199010, "Rua de Bairro Novo", north(LAT, LNG, 3000), 1)   # prefixo sem vizinhos
                            + along(1310100, "Avenida Paulista", (LAT, LNG), 1))            # CEP de outro estado
        self.assertEqual({74120015, 74199010}, set(got) - {74120010 + 10 * k for k in range(6)})
        self.assertEqual((2, 1, 1), (stats.added, stats.dropped, stats.foreign))
        self.assertEqual(postal_codes.FEW_RADIUS_M, got[74120015].radius)   # um objeto não diz o tamanho da rua

    def test_far_from_the_neighbors_the_map_needs_three_objects_in_the_same_city(self):
        far = north(LAT, LNG, 9000)
        got, stats = decide(neighborhood(), along(74120015, "Estrada Nova", far, 3)
                            + along(74120025, "Rua Errada", far, 2)
                            + along(74120035, "Rua de Lá", far, 3, municipality=ANAPOLIS))
        self.assertEqual({74120015}, set(got) - {74120010 + 10 * k for k in range(6)})
        self.assertEqual((1, 2), (stats.added, stats.dropped))

    def test_a_city_recoded_after_the_census(self):
        n = 60
        census = [x for k in range(n) for x in along(74120010 + k, f"RUA {k + 1}", north(LAT, LNG, 100 * k), 5)]
        # no mapa, os CEPs de hoje: as mesmas ruas na ordem inversa, a até 6 km de onde o Censo os pôs
        mapped = [x for k in range(n - 5)
                  for x in along(74120010 + k, f"Rua {n - k}", north(LAT, LNG, 100 * (n - 1 - k)), 2)]
        got, stats = decide(census, mapped)
        self.assertEqual((str(GYN),), stats.recoded)
        self.assertEqual("Rua 60", got[74120010].street)
        self.assertEqual(n - 5, stats.mapped)
        # o CEP que o mapa não tem só fica se o ponto do Censo está perto dos vizinhos de hoje
        self.assertNotIn(74120010 + n - 1, got)

    def test_a_city_that_got_its_street_codes_after_the_census(self):
        """Osório (RS): o Censo só conhece o CEP geral; os de rua, com outro começo, o mapa tem, e uns confirmam os
        outros."""
        mapped = neighborhood(first=94660010) + along(94660035, "Rua Longe", north(LAT, LNG, 30_000), 1)
        got, stats = decide(along(95520000, "RUA 1", (LAT, LNG), 9), mapped, totals={GYN: 9}, uf="RS")
        self.assertEqual({95520000} | {94660010 + 10 * k for k in range(6)}, set(got))
        self.assertEqual((6, 1), (stats.added, stats.dropped))

    def test_a_code_without_neighbors_covers_all_its_addresses(self):
        lonely = along(75813000, "RUA 1", (LAT, LNG), 5) + along(75813000, "RUA 1", north(LAT, LNG, 7000), 4)
        got, _ = decide(lonely)
        self.assertGreater(got[75813000].radius, 6000)
        got, _ = decide(lonely, along(75813000, "Rua 1", (LAT, LNG), 2))   # o mapa confirma
        self.assertLess(got[75813000].radius, 100)

    def test_a_code_split_in_two_places_covers_both(self):
        """Coronel Freitas (SC), 89840-959: metade dos endereços na cidade, metade no campo, e nada diz qual vale."""
        far = north(LAT, LNG, 1900)   # ainda perto dos vizinhos: eles não tiram a dúvida
        split = along(74120035, "RUA 14", (LAT, LNG), 5) + along(74120035, "RUA 14", far, 5)
        got, stats = decide(neighborhood() + split)
        self.assertAlmostEqual(1900, got[74120035].radius, delta=100)
        self.assertEqual(0, stats.doubtful)
        got, _ = decide(neighborhood() + split, along(74120035, "Rua 14", (LAT, LNG), 2))   # o mapa confirma
        self.assertLess(got[74120035].radius, 100)
        most = along(74120035, "RUA 14", (LAT, LNG), 6) + along(74120035, "RUA 14", far, 4)
        self.assertLess(decide(neighborhood() + most)[0][74120035].radius, 100)

    def test_a_street_without_a_name_is_an_area(self):
        got, _ = decide(along(74120020, "RUA SEM DENOMINACAO 3", (LAT, LNG), 9))
        self.assertEqual((AREA, None, "SETOR OESTE"), (got[74120020].kind, got[74120020].street, got[74120020].place))

    def test_nothing_from_nothing(self):
        self.assertEqual({}, decide([])[0])
        self.assertEqual({}, decide([], along(74120020, "Rua 10", (LAT, LNG), 1))[0])   # nenhum CEP da UF para conferir


if __name__ == "__main__":
    unittest.main()
