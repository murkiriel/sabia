"""O bairro do Censo (census_districts.py): os votos dos endereços por quadrado, e o bairro mais votado em volta de um
ponto."""
import random
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import census_districts, geo  # noqa: E402
from sabia.census_districts import CELL, MIN_VOTES, Tally  # noqa: E402
from tests.osm_builder import east, north  # noqa: E402
from tests.test_postal_codes import ANAPOLIS, GYN, LAT, LNG, along, line, rows  # noqa: E402

CEP = 74120020


def votes(*buckets):
    tally = Tally()
    for lines in buckets:
        tally.add(rows(lines))
    return tally.votes()


def at(counted, *points, municipality=GYN):
    found = counted.at([str(municipality)] * len(points), [p[0] for p in points], [p[1] for p in points])
    return [counted.places[n] if n >= 0 else None for n in found.tolist()]


class VotesTest(unittest.TestCase):
    def test_the_most_voted_around_the_point(self):
        counted = votes(along(CEP, "RUA 10", (LAT, LNG), 5) + along(CEP, "RUA 10", (LAT, LNG), 3, place="SETOR SUL")
                        + along(CEP, "RUA 9", north(LAT, LNG, 2000), 9, place="VILA NOVA"))
        self.assertEqual(["SETOR OESTE", "VILA NOVA"], at(counted, (LAT, LNG), north(LAT, LNG, 2000)))

    def test_the_buckets_of_a_state_are_one_count(self):
        """Os CEPs de uma quadra caem em baldes diferentes, e cada balde numera os bairros do seu jeito."""
        counted = votes(along(CEP, "RUA 10", (LAT, LNG), 2, place="VILA NOVA") + along(CEP, "RUA 10", (LAT, LNG), 3),
                        along(CEP, "RUA 9", (LAT, LNG), 2, place="VILA NOVA"))
        self.assertEqual(["VILA NOVA"], at(counted, (LAT, LNG)))
        self.assertEqual([(str(GYN), "VILA NOVA", 4), (str(GYN), "SETOR OESTE", 3)],
                         [(town, counted.places[p], n) for town, p, n in counted.ranked()])

    def test_few_votes_nearby_look_a_little_farther(self):
        near = along(CEP, "RUA 10", (LAT, LNG), MIN_VOTES - 1, step=0, place="PORTAL")
        far = north(LAT, LNG, 300)
        self.assertEqual([None], at(votes(near), (LAT, LNG)), "poucos votos, nenhum bairro")
        self.assertEqual(["SETOR OESTE"], at(votes(near + along(CEP, "RUA 9", far, 9, step=0)), (LAT, LNG)))
        self.assertEqual([None], at(votes(along(CEP, "RUA 9", north(LAT, LNG, 600), 9)), (LAT, LNG)), "longe demais")

    def test_the_neighbor_town_has_no_say(self):
        counted = votes(along(CEP, "RUA 10", (LAT, LNG), 3) + along(CEP, "RUA 10", (LAT, LNG), 9, municipality=ANAPOLIS,
                                                                    place="JUNDIAI"))
        self.assertEqual(["SETOR OESTE"], at(counted, (LAT, LNG)))
        self.assertEqual(["JUNDIAI"], at(counted, (LAT, LNG), municipality=ANAPOLIS))

    def test_only_the_address_with_its_own_point_and_a_name_votes(self):
        counted = votes([line(CEP, "RUA 10", n, (LAT, LNG), level="3") for n in range(9)]
                        + [line(CEP, "RUA 10", n, (LAT, LNG), place="") for n in range(9)])
        self.assertEqual([None], at(counted, (LAT, LNG)))
        self.assertEqual([None], at(Tally().votes(), (LAT, LNG)), "um estado sem endereços")

    def test_names_that_do_not_count(self):
        counted = votes(along(CEP, "RUA 10", (LAT, LNG), 9, place="GOIANIA") + along(CEP, "RUA 10", (LAT, LNG), 3))
        self.assertEqual(["GOIANIA"], at(counted, (LAT, LNG)))
        served = counted.only(lambda town, place: counted.places[place] != "GOIANIA")
        self.assertEqual(["SETOR OESTE"], at(served, (LAT, LNG)))

    def test_the_place_with_most_addresses_of_each_name(self):
        most = east(LAT, LNG, 3000)
        counted = votes(along(CEP, "RUA 10", (LAT, LNG), 2, step=0) + along(CEP, "RUA 9", most, 5, step=0))
        ((lat, lng),) = counted.centers().values()
        self.assertLess(geo.dist_m(lat, lng, *most), 110)

    def test_the_same_as_counting_one_by_one(self):
        rng = random.Random(28)
        lines = [line(CEP + rng.randrange(3), "RUA 1", n, (LAT + rng.uniform(0, 0.012), LNG + rng.uniform(0, 0.012)),
                      place=rng.choice("ABCD")) for n in range(400)]
        points = [(LAT + rng.uniform(-0.003, 0.015), LNG + rng.uniform(-0.003, 0.015)) for _ in range(300)]

        def square(lat, lng):
            return int((lat + 90) // CELL), int((lng + 180) // CELL)

        def slow(lat, lng):
            row, col = square(lat, lng)
            for ring in census_districts.RINGS:
                found = Counter()
                for x in lines:
                    r, c = square(float(x[8]), float(x[9]))
                    if abs(r - row) <= ring and abs(c - col) <= ring:
                        found[x[3]] += 1
                if sum(found.values()) >= MIN_VOTES:
                    return found
            return Counter()

        counted = votes([x for x in lines if x[2] == str(CEP)], [x for x in lines if x[2] != str(CEP)])
        for point, got in zip(points, at(counted, *points)):
            expected = slow(*point)
            self.assertEqual(max(expected.values(), default=None), expected.get(got), point)


if __name__ == "__main__":
    unittest.main()
