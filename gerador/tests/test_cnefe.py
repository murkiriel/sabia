"""O número das casas pelo CNEFE do IBGE (SE1, docs/ENDERECOS.md): a leitura do arquivo da UF, a escada de números por
rua e lado (um degrau a cada STEP números, quebrada onde dois números seguidos ficam a mais de GAP_M ou onde a cidade
tem, no mesmo nome, um número entre os dois) e a rua de cada endereço, pelo nome (street_names) e pelo traçado: a de
mesmo nome e tipo ao lado, a de mesmo nome e tipo mais perto, a parecida ao lado. A rua do CNEFE que o pacote não tem
fica de fora (SE1c: como registro novo, sem traçado, dobrava o pacote de GO e passava na frente da rodovia na busca
"br-153 anapolis")."""
import csv
import io
import sys
import tempfile
import unittest
import zipfile
from array import array
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import cnefe, geo, search  # noqa: E402
from sabia.osm_reader import Way  # noqa: E402
from sabia.records import Item  # noqa: E402
from sabia.search import ladder_position  # noqa: E402
from tests.osm_builder import east  # noqa: E402

GYN = "5208707"
ANAPOLIS = "5201108"
HEAD = ["COD_UNICO_ENDERECO", "COD_UF", "COD_MUNICIPIO", "NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR",
        "NUM_ENDERECO", "DSC_MODIFICADOR", "LATITUDE", "LONGITUDE", "NV_GEO_COORD"]


def flat(rungs):
    """Os degraus como o banco guarda: 5 inteiros por degrau."""
    return [v if k < 3 else round(v * 100_000) for r in rungs for k, v in enumerate(r)]


def _zip(path, rows):
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\n")
    w.writerow(HEAD)
    w.writerows(rows)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("52_GO.csv", out.getvalue().encode("utf-8"))
    return path


def _row(mun, kind, title, name, number, lat, lng, level="1"):
    return ["1", mun[:2], mun, kind, title, name, str(number), "", f"{lat:.6f}", f"{lng:.6f}", level]


class Ladder(unittest.TestCase):
    def test_a_rung_every_step_numbers_on_each_side_and_the_last_one(self):
        # números ímpares de 1 a 99 e pares de 2 a 40 ao longo de 1 km para leste
        addrs = [(n, *east(-16.70, -49.25, n * 10.0)) for n in list(range(1, 100, 2)) + list(range(2, 41, 2))]
        rungs = cnefe.ladder(addrs)
        self.assertEqual(20, cnefe.STEP)
        self.assertEqual([1, 21, 41, 61, 81, 99], [r[2] for r in rungs if r[0] == 1])
        self.assertEqual([2, 22, 40], [r[2] for r in rungs if r[0] == 0])
        self.assertEqual({0}, {r[1] for r in rungs}, "one piece per side")

    def test_the_same_name_far_away_is_another_piece(self):
        here = [(n, *east(-16.70, -49.25, n * 10.0)) for n in (1, 3, 5)]
        there = [(n, *east(-16.70, -49.20, n * 10.0)) for n in (7, 9)]
        rungs = cnefe.ladder(here + there)
        self.assertEqual(300.0, cnefe.GAP_M)
        self.assertEqual([(1, 0, 1), (1, 0, 5), (1, 1, 7), (1, 1, 9)], [r[:3] for r in rungs])

    def test_a_number_that_repeats_is_where_most_of_its_addresses_are(self):
        """O 12 da ponta de cá é um prédio (três endereços) e o da ponta de lá, uma casa que vem depois no arquivo: a
        escada fica com o prédio. No empate, o primeiro do arquivo."""
        building = [(12, *east(-16.70, -49.25, metres)) for metres in (100.0, 101.0, 102.0)]
        house = (12, *east(-16.70, -49.25, 900.0))
        self.assertEqual([building[0]], [r[2:] for r in cnefe.ladder(building + [house])])
        self.assertEqual([building[0]], [r[2:] for r in cnefe.ladder([house] + building)])
        self.assertEqual([house], [r[2:] for r in cnefe.ladder([house, building[0]])])

    def test_a_number_of_the_same_name_elsewhere_in_town_breaks_the_ladder(self):
        """1, 3, 9 e 13 nesta rua; o 7 é de outra de mesmo nome. Interpolar de 3 a 9 poria o 7 aqui."""
        addrs = [(n, *east(-16.70, -49.25, n * 10.0)) for n in (1, 3, 9, 13)]
        rungs = cnefe.ladder(addrs, ((), (7,)))
        self.assertEqual([(1, 0, 1), (1, 0, 3), (1, 1, 9), (1, 1, 13)], [r[:3] for r in rungs])
        self.assertIsNone(ladder_position(flat(rungs), 7))
        self.assertIsNotNone(ladder_position(flat(rungs), 11))

    def test_what_is_not_between_two_numbers_does_not_break_it(self):
        """Os números da própria rua, os de antes e de depois dela e os do outro lado não dizem nada."""
        addrs = [(n, *east(-16.70, -49.25, n * 10.0)) for n in (3, 9, 11)]
        self.assertEqual(cnefe.ladder(addrs), cnefe.ladder(addrs, ((4, 6, 10), (1, 3, 9, 11, 13))))


class Read(unittest.TestCase):
    def read(self, rows, each=None):
        with tempfile.TemporaryDirectory() as tmp:
            return list(cnefe.read(_zip(Path(tmp) / "52_GO.zip", rows), each))

    def test_the_numbered_addresses_with_their_own_point_one_town_per_bucket(self):
        got = self.read([
            _row(GYN, "RUA", "", "9", 1, -16.70, -49.25),
            _row(ANAPOLIS, "RUA", "", "9", 7, -16.33, -48.95),
            _row(GYN, "RUA", "", "9", 3, -16.7001, -49.25),
            _row(GYN, "AVENIDA", "DEPUTADO", "JAMEL CECILIO", 120, -16.71, -49.24),
            _row(GYN, "RUA", "", "9", 0, -16.70, -49.25),               # sem número
            _row(GYN, "RUA", "", "9", 81773876, -16.70, -49.25),        # não é número de casa
            _row(GYN, "RUA", "", "9", 5, -16.70, -49.25, level="4"),     # ponto estimado pelo setor
        ])
        self.assertEqual({(int(GYN),), (int(ANAPOLIS),)}, {tuple(set(a.municipality.tolist())) for a in got})
        goiania = next(a for a in got if a.municipality[0] == int(GYN))
        self.assertEqual(["RUA 9", "RUA 9", "AVENIDA DEPUTADO JAMEL CECILIO"],
                         [goiania.names[n] for n in goiania.street])
        self.assertEqual([1, 3, 120], goiania.number.tolist())
        self.assertEqual(search.MAX_HOUSE_NUMBER, cnefe.MAX_NUMBER)
        self.assertEqual([-16.70, -16.7001, -16.71], goiania.lat.tolist())
        self.assertEqual([-49.25, -49.25, -49.24], goiania.lng.tolist())

    def test_a_file_without_numbered_addresses(self):
        self.assertEqual([], self.read([_row(GYN, "RUA", "", "9", 0, -16.70, -49.25)]))

    def test_every_line_of_the_file_is_handed_over(self):
        """O CEP sai da mesma leitura: toda linha, também a sem número ou de ponto estimado, com todas as colunas."""
        seen = []
        rows = [_row(GYN, "RUA", "", "9", n, -16.70, -49.25, level)
                for n, level in ((1, "1"), (0, "1"), (5, "6"))]
        with tempfile.TemporaryDirectory() as tmp:
            buckets = cnefe.read(_zip(Path(tmp) / "52_GO.zip", rows), lambda r: seen.append(dict(r)))
            self.assertEqual([1], [len(a.number) for a in buckets])
        self.assertEqual(["1", "0", "5"], [r["NUM_ENDERECO"] for r in seen])
        self.assertEqual(set(HEAD), set(seen[0]))

    def test_the_lines_are_handed_over_even_with_no_street_to_put_them_on(self):
        seen = []
        rows = [_row(GYN, "RUA", "", "9", n, -16.70, -49.25) for n in (0, 1, 3)]
        with tempfile.TemporaryDirectory() as tmp:
            count = cnefe.add({"GO": []}, cnefe.read(_zip(Path(tmp) / "52_GO.zip", rows), seen.append), [], "GO")
        self.assertEqual(3, len(seen))
        self.assertEqual((2, 0, 0, 2), (count.addresses, count.beside, count.beyond, count.left_out))


def street(name, lat, lng, metres, ways, aliases=(), municipality=GYN):
    """Uma rua do pacote que vai `metres` metros para leste a partir do ponto; o traçado entra em `ways`."""
    end = east(lat, lng, metres)
    ways.append(Way(name, "residential", "", array("q", [1, 2]), array("d", [lat, end[0]]), array("d", [lng, end[1]])))
    return Item("street", "highway=residential", name, municipality, *east(lat, lng, metres / 2), ways=[len(ways) - 1],
                aliases=list(aliases))


def addresses(*rows):
    """Um balde: (logradouro, número, lat, lng) em Goiânia."""
    names = sorted({r[0] for r in rows})
    return cnefe.Addresses(np.full(len(rows), int(GYN), "<i4"), np.array([names.index(r[0]) for r in rows], "<i4"),
                           np.array([r[1] for r in rows], "<i8"), np.array([r[2] for r in rows]),
                           np.array([r[3] for r in rows]), names)


def houses(name, numbers, lat, lng, start=0.0, step=10.0):
    """Casas a cada `step` metros para leste a partir de `start`, na ordem dos números."""
    return [(name, n, *east(lat, lng, start + k * step)) for k, n in enumerate(numbers)]


class Add(unittest.TestCase):
    LAT, LNG = -16.70, -49.25
    NORTH = 1 / 111_320.0     # um metro, em graus de latitude

    def add(self, streets, ways, *rows):
        return cnefe.add({"GO": streets}, [addresses(*rows)], ways, "GO")

    def numbers(self, item):
        return [r[2] for r in item.numbers]

    def test_each_address_goes_to_the_street_of_its_name_beside_it(self):
        """A mesma "Rua 9" em dois bairros a 500 m: cada casa fica na que passa na frente dela. O ponto central das ruas
        não conta: a de cima é comprida, e o começo dela fica mais perto do centro da outra."""
        ways = []
        long = street("Rua 9", self.LAT, self.LNG, 2_000.0, ways)
        other = street("Rua 9", self.LAT - 500 * self.NORTH, self.LNG, 100.0, ways)
        count = self.add([long, other], ways, *houses("RUA 9", (1, 3, 5), self.LAT + 8 * self.NORTH, self.LNG),
                         *houses("RUA 9", (101, 103), self.LAT - 508 * self.NORTH, self.LNG))
        self.assertEqual([1, 5], self.numbers(long))
        self.assertEqual([101, 103], self.numbers(other))
        self.assertEqual((5, 5, 0, 2, 0), (count.addresses, count.beside, count.beyond, count.streets, count.left_out))

    def test_at_the_corner_the_name_decides(self):
        """A casa da esquina fica mais perto da outra rua; o nome diz de qual ela é."""
        ways = []
        nine = street("Rua 9", self.LAT, self.LNG, 200.0, ways)
        ten = street("Rua 10", self.LAT - 30 * self.NORTH, self.LNG, 200.0, ways)
        self.add([nine, ten], ways, ("RUA DEZ", 2, self.LAT - 5 * self.NORTH, self.LNG))
        self.assertEqual(([], [2]), (self.numbers(nine), self.numbers(ten)))

    def test_the_same_name_wins_over_an_alike_one_and_the_kind_unties(self):
        ways = []
        alike = street("Rua Luís Alves", self.LAT, self.LNG, 200.0, ways)
        same = street("Rua Luiz Alves", self.LAT - 50 * self.NORTH, self.LNG, 200.0, ways)
        avenue = street("Avenida Brasil", self.LAT, self.LNG, 200.0, ways)
        brasil = street("Rua Brasil", self.LAT - 50 * self.NORTH, self.LNG, 200.0, ways)
        self.add([alike, same, avenue, brasil], ways, ("RUA LUIZ ALVES", 10, self.LAT - 5 * self.NORTH, self.LNG),
                 ("RUA BRASIL", 20, self.LAT - 5 * self.NORTH, self.LNG))
        self.assertEqual([[], [10], [], [20]], [self.numbers(s) for s in (alike, same, avenue, brasil)])

    def test_an_alike_name_only_counts_beside_the_street(self):
        """"Marechal Castelo Branco" e "Marechal Humberto Castelo Branco": a 8 m, é ela; a 200 m, não há prova."""
        for metres, expected in ((8, [10]), (200, [])):
            ways = []
            avenue = street("Avenida Marechal Humberto Castelo Branco", self.LAT, self.LNG, 300.0, ways)
            count = self.add([avenue], ways, ("AVENIDA MARECHAL CASTELO BRANCO", 10, self.LAT - metres * self.NORTH,
                                              self.LNG))
            self.assertEqual(expected, self.numbers(avenue), metres)
            self.assertEqual(1 - len(expected), count.left_out)

    def test_every_spelling_makes_one_ladder(self):
        """"RUA 9", "R 9" e "RUA NOVE" na mesma rua: uma escada só, com os números em ordem, e não três pedaços que se
        atravessam."""
        ways = []
        nine = street("Rua 9", self.LAT, self.LNG, 600.0, ways)
        rows = []
        for k, n in enumerate(range(1, 100, 2)):
            rows.append((("RUA 9", "R 9", "RUA NOVE")[k % 3], n, *east(self.LAT, self.LNG, n * 6.0)))
        self.add([nine], ways, *rows)
        self.assertEqual([(1, 0, n) for n in (1, 21, 41, 61, 81, 99)], [r[:3] for r in nine.numbers])

    def test_another_name_of_the_street_is_its_name(self):
        ways = []
        vargas = street("Avenida Getúlio Vargas", self.LAT, self.LNG, 300.0, ways, aliases=["Rua da Estação"])
        self.add([vargas], ways, ("RUA DA ESTACAO", 10, self.LAT, self.LNG))
        self.assertEqual([10], self.numbers(vargas))

    def test_a_side_street_of_the_same_name_is_another_street(self):
        """A "Travessa 7" que o mapa não tem, ao lado da Rua 7: os números dela não entram na rua."""
        ways = []
        seven = street("Rua 7", self.LAT, self.LNG, 400.0, ways)
        count = self.add([seven], ways, *houses("RUA 7", (2, 12, 22), self.LAT, self.LNG, step=50.0),
                         *houses("TRAVESSA 7", (4, 14, 24, 34), self.LAT - 40 * self.NORTH, self.LNG))
        self.assertEqual([2, 22], self.numbers(seven))
        self.assertEqual((3, 0, 4), (count.beside, count.beyond, count.left_out))

    def test_what_falls_on_a_lane_of_the_road_is_the_road(self):
        """Os endereços da "Rodovia Presidente Dutra" ficam ao lado da pista lateral e a 400 m da principal."""
        ways = []
        road = street("Rodovia Presidente Dutra", self.LAT + 400 * self.NORTH, self.LNG, 200.0, ways)
        lane = street("Rodovia Presidente Dutra (Pista Lateral)", self.LAT, self.LNG, 200.0, ways)
        self.add([road, lane], ways, *houses("RODOVIA PRESIDENTE DUTRA", (142, 200), self.LAT, self.LNG))
        self.assertEqual(([142, 200], []), (self.numbers(road), self.numbers(lane)))

    def test_a_lane_keeps_what_names_it_and_what_has_no_road_on_the_map(self):
        ways = []
        road = street("Avenida Brasil", self.LAT + 400 * self.NORTH, self.LNG, 200.0, ways)
        lane = street("Avenida Brasil (Marginal)", self.LAT, self.LNG, 200.0, ways)
        alone = street("Avenida Goiás (Marginal)", self.LAT - 400 * self.NORTH, self.LNG, 200.0, ways)
        self.add([road, lane, alone], ways, ("AVENIDA BRASIL MARGINAL", 2, self.LAT, self.LNG),
                 ("AVENIDA GOIAS", 4, self.LAT - 400 * self.NORTH, self.LNG))
        self.assertEqual(([], [2], [4]), tuple(self.numbers(s) for s in (road, lane, alone)))

    def test_the_same_name_and_kind_farther_wins_over_the_one_beside(self):
        """A "RUA BRASIL" na esquina da "Avenida Brasil", com a Rua Brasil do mapa a 200 m: é da rua. Sem ela ao
        alcance, fica com a avenida ao lado, que é melhor que número nenhum."""
        for metres, expected in ((200, ([], [10])), (400, ([10], []))):
            ways = []
            avenue = street("Avenida Brasil", self.LAT, self.LNG, 200.0, ways)
            road = street("Rua Brasil", self.LAT - metres * self.NORTH, self.LNG, 200.0, ways)
            count = self.add([avenue, road], ways, ("RUA BRASIL", 10, self.LAT - 8 * self.NORTH, self.LNG))
            self.assertEqual(expected, (self.numbers(avenue), self.numbers(road)), metres)
            self.assertEqual((1, 0) if expected[0] else (0, 1), (count.beside, count.beyond), metres)

    def test_the_numbers_of_another_street_of_the_name_break_the_ladder(self):
        """Duas "Rua 9" na cidade, e um "21" que o mapa não tem onde pôr, longe das duas: entre o 1 e o 41 desta não se
        interpola nem o dele nem o que está na outra."""
        ways = []
        here = street("Rua 9", self.LAT, self.LNG, 400.0, ways)
        there = street("Rua 9", self.LAT - 3_000 * self.NORTH, self.LNG, 400.0, ways)
        count = self.add([here, there], ways,
                         *(("RUA 9", n, *east(self.LAT, self.LNG, n * 5.0)) for n in (1, 41, 61)),
                         *(("RUA 9", n, *east(self.LAT - 3_000 * self.NORTH, self.LNG, n * 5.0)) for n in (51, 53)),
                         ("RUA 9", 21, self.LAT - 1_500 * self.NORTH, self.LNG))
        self.assertEqual([(1, 0, 1), (1, 1, 41), (1, 2, 61)], [r[:3] for r in here.numbers])
        self.assertEqual([51, 53], self.numbers(there))
        self.assertEqual((5, 0, 1), (count.beside, count.beyond, count.left_out))
        for number in (21, 51):
            self.assertIsNone(ladder_position(flat(here.numbers), number), number)

    def test_the_numbers_of_another_name_do_not_break_it(self):
        """"Avenida 9" e "Travessa 9" são outras numerações: não dizem nada sobre a Rua 9."""
        ways = []
        nine = street("Rua 9", self.LAT, self.LNG, 400.0, ways)
        self.add([nine], ways, *(("RUA 9", n, *east(self.LAT, self.LNG, n * 5.0)) for n in (1, 41)),
                 ("AVENIDA 9", 21, self.LAT - 900 * self.NORTH, self.LNG),
                 ("TRAVESSA 9", 23, self.LAT - 900 * self.NORTH, self.LNG))
        self.assertEqual([(1, 0, 1), (1, 0, 41)], [r[:3] for r in nine.numbers])

    def test_the_other_names_of_the_street_break_it_too(self):
        """A avenida com o nome antigo "Rua da Estação": um endereço de um dos nomes, em outro canto da cidade, com um
        número entre os dois quebra a escada."""
        ways = []
        vargas = street("Avenida Getúlio Vargas", self.LAT, self.LNG, 300.0, ways, aliases=["Rua da Estação"])
        self.add([vargas], ways, ("AVENIDA GETULIO VARGAS", 10, self.LAT, self.LNG),
                 ("AVENIDA GETULIO VARGAS", 30, *east(self.LAT, self.LNG, 100.0)),
                 ("RUA DA ESTACAO", 40, *east(self.LAT, self.LNG, 150.0)),
                 ("RUA DA ESTACAO", 20, self.LAT - 900 * self.NORTH, self.LNG))
        self.assertEqual([(0, 0, 10), (0, 1, 30), (0, 1, 40)], [r[:3] for r in vargas.numbers])

    def test_another_name_that_is_the_name_of_another_street_does_not_break_it(self):
        """A Avenida Alexandre de Moura, em São Luís, tem no mapa o nome alternativo "Avenida Guaxenduba", que é o de
        outra avenida da cidade, com um 262. Quem procura o 262 da primeira o acha entre o 260 e o 264; quem procura o
        da outra a acha pelo nome."""
        ways = []
        south = self.LAT - 1_700 * self.NORTH
        moura = street("Avenida Alexandre de Moura", self.LAT, self.LNG, 300.0, ways, aliases=["Avenida Guaxenduba"])
        other = street("Avenida Guaxenduba", south, self.LNG, 300.0, ways)
        self.add([moura, other], ways, *houses("AVENIDA ALEXANDRE DE MOURA", (260, 264), self.LAT, self.LNG),
                 *houses("AVENIDA GUAXENDUBA", (262, 268), south, self.LNG))
        self.assertEqual([(0, 0, 260), (0, 0, 264)], [r[:3] for r in moura.numbers])
        self.assertIsNotNone(ladder_position(flat(moura.numbers), 262))
        self.assertEqual([262, 268], self.numbers(other))

    def test_where_two_streets_of_the_name_meet_the_first_one_takes_it(self):
        ways = []
        first = street("Rua Tiradentes", self.LAT, self.LNG, 100.0, ways)
        second = street("Rua Tiradentes", self.LAT, east(self.LAT, self.LNG, 100.0)[1], 100.0, ways)
        meet = east(self.LAT, self.LNG, 100.0)
        for streets in ([first, second], [second, first]):
            for item in streets:
                item.numbers = type(item.numbers)()
            self.add(streets, ways, ("RUA TIRADENTES", 5, meet[0] - 100 * self.NORTH, meet[1]))
            self.assertEqual(([5], []), tuple(self.numbers(s) for s in streets))

    def test_the_avenue_the_map_only_half_traces_keeps_its_first_numbers(self):
        """Avenida Cleto Nunes, em Vitória (coordenadas do CNEFE e do mapa): o 296 fica ao lado do traçado e o 108, a
        uns 100 m dele. A trava "avenida cleto nunes 110 vitoria" depende de os dois ficarem numa escada só."""
        ways = [Way("Avenida Cleto Nunes", "primary", "", array("q", [1, 2, 3, 4, 5]),
                    array("d", [-20.32033, -20.32028, -20.32024, -20.32009, -20.32002]),
                    array("d", [-40.34050, -40.34103, -40.34125, -40.34230, -40.34280]))]
        avenue = Item("street", "highway=primary", "Avenida Cleto Nunes", GYN, -20.32017, -40.34178, ways=[0])
        self.add([avenue], ways, ("AVENIDA CLETO NUNES", 108, -20.321178, -40.341251),
                 ("AVENIDA CLETO NUNES", 296, -20.319503, -40.343186),
                 ("AVENIDA CLETO NUNES", 344, -20.319776, -40.343076))
        lat, lng = ladder_position(flat(avenue.numbers), 110)
        self.assertLess(geo.dist_m(lat, lng, -20.321178, -40.341251), 10.0)

    def test_what_the_map_does_not_trace_continues_the_ladder_of_the_street(self):
        """O mapa só tem o começo da rua: a numeração segue pelas casas do resto, a até 300 m do traçado, numa escada
        só. O 41, que ninguém tem, sai entre o último número da parte traçada e o primeiro da outra."""
        ways = []
        item = street("Rua Tiradentes", self.LAT, self.LNG, 200.0, ways)
        count = self.add([item], ways, *(("RUA TIRADENTES", n, *east(self.LAT, self.LNG, metres)) for n, metres in
                                         ((1, 0.0), (21, 200.0), (61, 400.0), (81, 490.0), (101, 510.0))))
        self.assertEqual([(1, 0, n) for n in (1, 21, 61, 81)], [r[:3] for r in item.numbers])
        self.assertEqual((2, 2, 1), (count.beside, count.beyond, count.left_out))
        self.assertAlmostEqual(east(self.LAT, self.LNG, 300.0)[1], ladder_position(flat(item.numbers), 41)[1], 4)

    def test_the_limit_of_what_is_left_depends_on_the_name(self):
        """"Rua 9" se repete de bairro em bairro: a 200 m do traçado já é outra. Um nome próprio vale até 300 m."""
        self.assertEqual((150.0, 300.0), (cnefe.GENERIC_M, cnefe.MATCH_M))
        for name, metres, found in (("Rua 9", 140, 1), ("Rua 9", 160, 0), ("Rua Tiradentes", 290, 1),
                                    ("Rua Tiradentes", 310, 0)):
            ways = []
            item = street(name, self.LAT, self.LNG, 100.0, ways)
            self.add([item], ways, (name.upper(), 5, self.LAT - metres * self.NORTH, self.LNG))
            self.assertEqual(found, len(item.numbers), (name, metres))

    def test_what_is_left_needs_the_same_kind_and_goes_to_the_nearest(self):
        """A "RUA GOIAS" a 200 m da avenida de mesmo nome não é dela. Entre duas ruas de mesmo nome, cada casa fica na
        mais perto dela."""
        ways = []
        avenue = street("Avenida Goiás", self.LAT, self.LNG, 100.0, ways)
        first = street("Rua Goiás", self.LAT - 900 * self.NORTH, self.LNG, 100.0, ways)
        second = street("Rua Goiás", self.LAT - 1_300 * self.NORTH, self.LNG, 100.0, ways)
        count = self.add([avenue, first, second], ways, *(("RUA GOIAS", n, self.LAT - metres * self.NORTH, self.LNG)
                                                          for n, metres in ((60, 200), (40, 1_050), (50, 1_150))))
        self.assertEqual([[], [40], [50]], [self.numbers(s) for s in (avenue, first, second)])
        self.assertEqual((0, 2, 1), (count.beside, count.beyond, count.left_out))

    def test_a_street_the_map_does_not_have_stays_out(self):
        ways = []
        nine = street("Rua 9", self.LAT, self.LNG, 200.0, ways)
        items = {"GO": [nine, Item("poi", "amenity=fuel", "Posto 10", GYN, self.LAT, self.LNG)]}
        count = cnefe.add(items, [addresses(("RUA 10", 2, self.LAT, self.LNG))], ways, "GO")
        self.assertEqual((1, 0), (count.left_out, count.streets))
        self.assertEqual(2, len(items["GO"]), "no new street")

    def test_a_street_of_another_town_is_not_it(self):
        ways = []
        across = street("Rua 9", self.LAT, self.LNG, 200.0, ways, municipality=ANAPOLIS)
        self.assertEqual(1, self.add([across], ways, ("RUA 9", 2, self.LAT, self.LNG)).left_out)

    def test_the_answer_does_not_depend_on_how_many_are_compared_at_a_time(self):
        def run():
            ways = []
            streets = [street(f"Rua {n}", self.LAT - n * 40 * self.NORTH, self.LNG, 400.0, ways) for n in range(1, 9)]
            streets += [street("Rua Goiás", self.LAT + metres * self.NORTH, self.LNG, 400.0, ways)
                        for metres in (0, 400)]
            self.add(streets, ways, *(row for n in range(1, 9)
                                      for row in houses(f"RUA {n}", range(n, n + 40, 2), self.LAT - n * 40 * self.NORTH,
                                                        self.LNG)),
                     *(row for metres in (100, 300)      # mais longe que NEAR_M: 20 casas para cada "Rua Goiás"
                       for row in houses("RUA GOIAS", range(2, 42, 2), self.LAT + metres * self.NORTH, self.LNG)))
            return [list(s.numbers) for s in streets]
        whole = run()
        with mock.patch.object(cnefe, "CHUNK", 7):
            self.assertEqual(whole, run())
        self.assertTrue(all(whole))


class SourceFile(unittest.TestCase):
    """O arquivo de cada UF em data/raw, a conferência do zip e o crédito do IBGE (SE1c)."""

    def test_the_name_the_check_and_the_credit(self):
        from sabia import config, sources
        self.assertEqual("cnefe_52_GO.zip", sources.cnefe_name("GO"))
        with tempfile.TemporaryDirectory() as tmp:
            good = _zip(Path(tmp) / "a.zip", [_row(GYN, "RUA", "", "9", 1, -16.7, -49.25)])
            bad = Path(tmp) / "b.zip"
            bad.write_bytes(b"<html>erro</html>")
            empty = Path(tmp) / "c.zip"
            with zipfile.ZipFile(empty, "w") as z:
                z.writestr("leia.txt", "x")
            self.assertIsNone(sources.cnefe_problem(good))
            self.assertIn("não é zip", sources.cnefe_problem(bad) or "")
            self.assertEqual("zip sem CSV", sources.cnefe_problem(empty))
        self.assertIn("números das casas: IBGE (CNEFE, Censo 2022)", config.ATTRIBUTION)


if __name__ == "__main__":
    unittest.main()
