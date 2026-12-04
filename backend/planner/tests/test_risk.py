from django.test import SimpleTestCase

from planner.risk import Risk, classify, classify_all, score

L, M, H, S, N = Risk


class ClassifyTests(SimpleTestCase):
    def check(self, condition, cases, load=0):
        for value, expected in cases:
            with self.subTest(condition=condition, value=value, load=load):
                self.assertEqual(classify(condition, value, load), expected)

    def test_wind_bands(self):
        self.check("wind", [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H),
                            (45, S), (54.9, S), (55, N), (80, N)])  # fmt: skip

    def test_rain_bands(self):
        self.check("rain", [(0, L), (0.09, L), (0.10, M), (0.25, H), (0.50, S), (1.0, S),
                            (1.01, N)])  # fmt: skip

    def test_snow_bands(self):
        self.check("snow", [(0.4, L), (0.5, M), (1.0, H), (2.0, S), (3.0, S), (3.1, N)])

    def test_severe_wind_stops_loads_over_30000(self):
        self.check("wind", [(45, S), (54, S)], load=30_000)
        self.check("wind", [(44, H), (45, N), (54, N)], load=30_001)

    def test_high_wind_is_severe_for_loads_over_40000(self):
        self.check("wind", [(35, H), (44, H)], load=40_000)
        self.check("wind", [(34, M), (35, S), (44, S), (45, N)], load=40_001)

    def test_load_does_not_change_rain_or_snow(self):
        self.check("rain", [(0.3, H)], load=50_000)
        self.check("snow", [(1.5, H)], load=50_000)

    def test_worst_condition_wins(self):
        self.assertEqual(classify_all(wind=10, rain=0.3, snow=0.6, load_lb=0), H)


class ScoreTests(SimpleTestCase):
    def test_whole_part_always_matches_the_level(self):
        for load in (0, 35_000, 45_000):
            for condition, top in (("wind", 70), ("rain", 1.4), ("snow", 4)):
                for i in range(141):
                    value = top * i / 140
                    with self.subTest(condition=condition, value=value, load=load):
                        self.assertEqual(
                            int(score(condition, value, load)), classify(condition, value, load)
                        )
