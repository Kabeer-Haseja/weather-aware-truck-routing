from unittest.mock import patch

from django.test import SimpleTestCase

from planner.geo import distance
from planner.planning import AssessedRoute, Checkpoint, assess, checkpoint_miles, recommend
from planner.risk import Risk
from planner.routing import Route
from planner.weather import HOUR, Conditions, Forecast

L, M, H, S, N = Risk
CALM = Conditions(0, 0, 0, 0)


def route(miles=100, hours=2.0):
    return Route(points=[(40, -100), (40, -98)], steps=[(miles, hours * HOUR)])


def assessed(name, hours, *risks):
    """A 100-mile route with one equal-length checkpoint per risk."""
    size = 100 / len(risks)
    return AssessedRoute(
        name,
        route(hours=hours),
        [
            Checkpoint(i * size, (40, -100), 0, i * size, (i + 1) * size, CALM, risk)
            for i, risk in enumerate(risks)
        ],
    )


class RecommendTests(SimpleTestCase):
    def best(self, *routes):
        route, reason = recommend(list(routes))
        return route and route.name, reason

    def test_severe_miles_outrank_everything_else(self):
        name, reason = self.best(assessed("A", 1, L, S), assessed("B", 3, H, H))
        self.assertEqual(name, "B")
        self.assertIn("2 hr 0 min longer", reason)

    def test_then_high_miles(self):
        self.assertEqual(self.best(assessed("A", 1, L, H), assessed("B", 3, M, M))[0], "B")

    def test_then_average_risk(self):
        self.assertEqual(self.best(assessed("A", 1, M, M), assessed("B", 3, L, M))[0], "B")

    def test_then_travel_time(self):
        self.assertEqual(self.best(assessed("A", 2, L, M), assessed("B", 1, M, L))[0], "B")

    def test_trivial_risk_difference_does_not_beat_time(self):
        slightly_worse = assessed("A", 1, *[L] * 24, M)  # average 0.04
        self.assertEqual(self.best(slightly_worse, assessed("B", 3, L))[0], "A")

    def test_no_travel_route_is_never_recommended(self):
        self.assertEqual(self.best(assessed("A", 1, *[L] * 9, N), assessed("B", 3, S))[0], "B")

    def test_reason_compares_with_the_faster_route_it_beat(self):
        calm = [assessed("B", 2, L), assessed("C", 3, L)]
        name, reason = self.best(assessed("A", 1, N), *calm)
        self.assertEqual(name, "B")
        self.assertIn("Route A is faster but meets No Travel weather", reason)
        self.assertIn(
            "0 Severe miles, against 100 on Route A", self.best(assessed("A", 1, S), *calm)[1]
        )

    def test_reason_for_the_fastest_route(self):
        reason = self.best(assessed("A", 1, L), assessed("B", 2, L))[1]
        self.assertEqual(
            reason, "Shortest travel time, with weather risk as low as any other route."
        )

    def test_no_recommendation_when_every_route_is_blocked(self):
        self.assertIsNone(self.best(assessed("A", 1, N), assessed("B", 2, L, N))[0])


class CheckpointTests(SimpleTestCase):
    def test_spacing_includes_origin_and_destination(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(checkpoint_miles(50, 25), [0, 25, 50])
        self.assertEqual(checkpoint_miles(8, 10), [0, 8])

    def test_weather_is_read_at_each_eta(self):
        # Calm for the first hour, then 50 mph wind.
        forecast = Forecast(0, [0, 0, 50, 50], [0] * 4, [0] * 4, [0] * 4)
        with patch("planner.planning.get_forecasts", lambda points, *_: [forecast] * len(points)):
            [result] = assess([route(miles=100, hours=2)], 0, 0, 50)
        self.assertEqual([c.eta for c in result.checkpoints], [0, HOUR, 2 * HOUR])
        self.assertEqual([c.risk for c in result.checkpoints], [L, L, S])
        self.assertEqual([result.miles_at(risk) for risk in (L, S)], [75, 25])


class RouteTests(SimpleTestCase):
    def test_eta_follows_the_speed_of_each_step(self):
        trip = Route(points=[(40, -100), (40, -98)], steps=[(10, 1800), (60, 3600)])
        self.assertEqual(trip.seconds_at(5), 900)
        self.assertEqual(trip.seconds_at(40), 3600)
        self.assertEqual(trip.seconds_at(70), 5400)

    def test_slice_covers_exactly_the_requested_miles(self):
        trip = route()
        line = trip.slice(20, 60)
        share = distance(line[0], line[-1]) / distance(*trip.points)
        self.assertAlmostEqual(share, 0.4, places=2)


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_and_rain_uses_the_hour_being_driven(self):
        forecast = Forecast(0, [10, 20, 20], [0] * 3, [0.1, 0.2, 0.3], [0] * 3)
        now = forecast.at(0.5 * HOUR)
        self.assertEqual((now.wind, now.rain), (15, 0.2))
        self.assertEqual(forecast.at(HOUR).rain, 0.3)
