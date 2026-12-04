"""Forecast grid around the routes, as risk scores for each hour after departure."""

from datetime import datetime
from math import ceil, floor

from .geo import Point
from .risk import score
from .weather import HOUR, get_forecasts

HOURS = 48
MAX_NODES = 150  # also limits weather API usage
SPACINGS = (0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.75, 1, 1.5, 2, 3)  # degrees
REACH = 1.5  # grid cells covered either side of a route
SCALE = 10  # scores are sent as whole tenths


def build_heatmap(path: list[Point], departure: datetime, load_lb: int) -> dict:
    spacing, nodes = corridor_grid(path)
    start = departure.timestamp()
    forecasts = get_forecasts(
        [(row * spacing, col * spacing) for row, col in nodes], start, start + HOURS * HOUR
    )

    layers: dict[str, list[list[int]]] = {"risk": [], "wind": [], "rain": [], "snow": []}
    for hour in range(HOURS + 1):
        frame: dict[str, list[int]] = {name: [] for name in layers}
        for forecast in forecasts:
            now = forecast.at(start + hour * HOUR)
            scores = {
                "wind": score("wind", now.wind, load_lb),
                "rain": score("rain", now.rain),
                "snow": score("snow", now.snow),
            }
            scores["risk"] = max(scores.values())
            for name, value in scores.items():
                frame[name].append(int(value * SCALE))
        for name in layers:
            layers[name].append(frame[name])

    south, west = min(row for row, _ in nodes), min(col for _, col in nodes)
    return {
        "spacing": spacing,
        "south": south * spacing,
        "west": west * spacing,
        "rows": max(row for row, _ in nodes) - south + 1,
        "cols": max(col for _, col in nodes) - west + 1,
        "nodes": [(row - south, col - west) for row, col in nodes],
        "scale": SCALE,
        "layers": layers,
    }


def corridor_grid(path: list[Point]) -> tuple[float, list[tuple[int, int]]]:
    """The finest grid whose nodes near the path stay within MAX_NODES."""
    for spacing in SPACINGS:
        nodes = {
            (row, col)
            for lat, lon in path
            for row in _near(lat / spacing)
            for col in _near(lon / spacing)
        }
        if len(nodes) <= MAX_NODES:
            break
    return spacing, sorted(nodes)


def _near(position: float) -> range:
    return range(ceil(position - REACH), floor(position + REACH) + 1)
