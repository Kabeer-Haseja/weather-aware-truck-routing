from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone

from planner.errors import ServiceError
from planner.heatmap import HOURS, MAX_NODES, corridor_grid
from planner.routing import Route
from planner.weather import HOUR, Forecast


def calm(points, start, end):
    hours = int((end - start) // HOUR) + 3
    zeros = [0.0] * hours
    return [Forecast(int(start // HOUR) * HOUR, zeros, zeros, zeros, zeros) for _ in points]


ROUTES = [
    Route(points=[(40, -100), (40, -98)], steps=[(106, hours * HOUR)]) for hours in (2, 2.5, 3)
]


class ApiTests(SimpleTestCase):
    def body(self, **changes):
        return {
            "origin_lat": 40, "origin_lon": -100, "destination_lat": 40, "destination_lon": -98,
            "departure": timezone.now().isoformat(), "load_lb": 42000, "interval_miles": 25,
            **changes,
        }  # fmt: skip

    def post(self, path, body):
        return self.client.post(path, body, content_type="application/json")

    @patch("planner.planning.get_forecasts", calm)
    @patch("planner.planning.find_routes", lambda *_: (ROUTES, True))
    def test_plan(self):
        data = self.post("/api/plan", self.body()).json()
        self.assertEqual([r["name"] for r in data["routes"]], ["A", "B", "C"])
        self.assertEqual(data["recommended"], "A")
        self.assertEqual([c["mile"] for c in data["routes"][0]["checkpoints"]],
                         [0, 25, 50, 75, 100, 106])  # fmt: skip

    def test_plan_rejects_bad_input(self):
        past = (timezone.now() - timedelta(days=1)).isoformat()
        for change in (
            {"interval_miles": 30}, {"load_lb": -1}, {"departure": past}, {"origin_lat": "x"},
            {"destination_lon": -100},
        ):  # fmt: skip
            with self.subTest(change):
                self.assertEqual(self.post("/api/plan", self.body(**change)).status_code, 400)

    def test_upstream_failure_is_reported(self):
        with patch("planner.planning.find_routes", side_effect=ServiceError("Down")):
            response = self.post("/api/plan", self.body())
        self.assertEqual((response.status_code, response.json()), (503, {"error": "Down"}))

    @patch("planner.heatmap.get_forecasts", calm)
    def test_heatmap_covers_48_hours(self):
        data = self.post("/api/heatmap", self.body(path=[[40, -100], [40, -98]])).json()
        for frames in data["layers"].values():
            self.assertEqual(len(frames), HOURS + 1)
            self.assertEqual(len(frames[0]), len(data["nodes"]))

    def test_heatmap_grid_stays_within_budget_coast_to_coast(self):
        path = [(34 + i / 60, -118 + i * 44 / 400) for i in range(400)]
        self.assertLessEqual(len(corridor_grid(path)[1]), MAX_NODES)
