"""Finds three distinct route options between two places.

Valhalla is preferred because it routes for trucks. OSRM (car profile) covers trips longer
than Valhalla's public limit, and Valhalla outages.
"""

import logging
import time
from bisect import bisect_left
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import accumulate, pairwise
from math import cos, radians

import requests
from django.core.cache import cache

from .errors import ServiceError
from .geo import Point, decode_polyline6, distance

log = logging.getLogger(__name__)

VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/"
HEADERS = {"User-Agent": "weather-aware-truck-routing"}

ROUTE_COUNT = 3
VALHALLA_MAX_MI = 930  # the public server rejects anything over 1,500 km
MAX_DETOUR = 1.6  # ignore generated options this much slower than the fastest
METERS_PER_MILE = 1609.344
EMPTY_TRUCK_LB = 35_000  # tractor + trailer, added to the load for bridge weight limits
LB_PER_TONNE = 2204.62

# Interstate junction cities used to vary very long routes.
HUBS: list[Point] = [
    (39.74, -104.99), (35.20, -101.83), (41.26, -95.94), (39.10, -94.58), (38.63, -90.20),
    (35.15, -90.05), (36.16, -86.78), (32.78, -96.80), (35.47, -97.52), (40.76, -111.89),
    (35.08, -106.65), (41.14, -104.82), (44.98, -93.27), (41.60, -93.61), (39.77, -86.16),
    (39.96, -83.00), (33.75, -84.39), (31.76, -106.49), (45.78, -108.50), (46.88, -96.79),
    (43.55, -96.73), (33.45, -112.07), (43.62, -116.21), (30.45, -91.15), (35.96, -83.92),
]  # fmt: skip


@dataclass
class Route:
    points: list[Point]
    # (miles, seconds) of each driving step, as reported by the routing API
    steps: list[tuple[float, float]]
    miles: float = field(init=False)
    seconds: float = field(init=False)

    def __post_init__(self):
        self._step_miles = [0, *accumulate(miles for miles, _ in self.steps)]
        self._step_seconds = [0, *accumulate(seconds for _, seconds in self.steps)]
        self.miles, self.seconds = self._step_miles[-1], self._step_seconds[-1]
        along = [0, *accumulate(distance(a, b) for a, b in pairwise(self.points))]
        scale = self.miles / along[-1] if along[-1] else 1
        self._point_miles = [mile * scale for mile in along]

    def seconds_at(self, mile: float) -> float:
        """Driving time to a mile marker, using the speed of the step it falls in."""
        i, t = _locate(self._step_miles, mile)
        a, b = self._step_seconds[i - 1], self._step_seconds[i]
        return a + (b - a) * t

    def point_at(self, mile: float) -> Point:
        i, t = _locate(self._point_miles, mile)
        a, b = self.points[i - 1], self.points[i]
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t

    def slice(self, start: float, end: float) -> list[Point]:
        """Geometry between two mile markers."""
        first = bisect_left(self._point_miles, start)
        last = bisect_left(self._point_miles, end)
        return [self.point_at(start), *self.points[first:last], self.point_at(end)]


def _locate(marks: list[float], value: float) -> tuple[int, float]:
    """Index of the first mark >= value, and how far value is between it and the previous."""
    i = min(max(bisect_left(marks, value), 1), len(marks) - 1)
    gap = marks[i] - marks[i - 1]
    return i, min(max((value - marks[i - 1]) / gap, 0), 1) if gap else 0


def find_routes(origin: Point, destination: Point, load_lb: int) -> tuple[list[Route], bool]:
    """Up to three routes, fastest first, and whether they respect truck restrictions."""
    key = f"routes:{origin}:{destination}:{load_lb}".replace(" ", "")
    if cached := cache.get(key):
        return cached

    def truck(via: Point | None = None) -> list[Route]:
        return _valhalla(origin, destination, load_lb, via)

    def car(via: Point | None = None) -> list[Route]:
        return _osrm(origin, destination, via)

    truck_aware = distance(origin, destination) < VALHALLA_MAX_MI
    if truck_aware:
        try:
            routes = _three_options(truck, _side_points(origin, destination))
        except ServiceError:
            log.warning("Valhalla unavailable, falling back to OSRM")
            truck_aware = False
            routes = _three_options(car, _side_points(origin, destination))
    else:
        routes = _three_options(car, _hub_points(origin, destination))

    result = routes, truck_aware
    cache.set(key, result, 3600)
    return result


def _three_options(fetch: Callable[..., list[Route]], vias: Iterator[Point]) -> list[Route]:
    """Take the API's own alternatives, then detour through `vias` until there are three."""
    routes = fetch()[:ROUTE_COUNT]
    fastest = min(route.seconds for route in routes)
    for via in vias:
        if len(routes) >= ROUTE_COUNT:
            break
        try:
            candidate = fetch(via)[0]
        except ServiceError:
            continue
        if candidate.seconds < fastest * MAX_DETOUR and all(
            _overlap(candidate, route) < 0.85 for route in routes
        ):
            routes.append(candidate)
    return sorted(routes, key=lambda route: route.seconds)


def _side_points(a: Point, b: Point) -> Iterator[Point]:
    """Points either side of the midpoint, offset by a share of the trip length."""
    shrink = cos(radians((a[0] + b[0]) / 2))
    north, east = b[0] - a[0], (b[1] - a[1]) * shrink
    for offset in (0.15, -0.15, 0.25, -0.25):
        yield (
            (a[0] + b[0]) / 2 + east * offset,
            (a[1] + b[1]) / 2 - north * offset / shrink,
        )


def _hub_points(a: Point, b: Point) -> Iterator[Point]:
    """Hubs well inside the trip, smallest detour first."""
    inside = [hub for hub in HUBS if min(distance(a, hub), distance(hub, b)) > 300]
    yield from sorted(inside, key=lambda hub: distance(a, hub) + distance(hub, b))[:8]


def _overlap(a: Route, b: Route) -> float:
    """Share of route `a` that runs along route `b`."""
    cell = min(max(a.miles / 5000, 0.002), 0.02)  # degrees

    def to_cell(point: Point) -> tuple[int, int]:
        return round(point[0] / cell), round(point[1] / cell)

    covered = {
        (y + dy, x + dx)
        for y, x in {to_cell(b.point_at(b.miles * i / 2000)) for i in range(2001)}
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
    }
    samples = [to_cell(a.point_at(a.miles * i / 200)) for i in range(201)]
    return sum(sample in covered for sample in samples) / len(samples)


def _valhalla(a: Point, b: Point, load_lb: int, via: Point | None) -> list[Route]:
    locations = [{"lat": lat, "lon": lon} for lat, lon in (a, b)]
    if via:
        # Pass through a main road near the point, without stopping or turning back.
        locations.insert(
            1,
            {
                "lat": via[0],
                "lon": via[1],
                "type": "through",
                "radius": 8000,
                "search_filter": {"min_road_class": "primary"},
            },
        )
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {
            "truck": {"weight": round((load_lb + EMPTY_TRUCK_LB) / LB_PER_TONNE, 1)}
        },
        "units": "miles",
        "alternates": 0 if via else ROUTE_COUNT - 1,
    }
    data = _request("POST", VALHALLA_URL, json=body)
    trips = [data["trip"], *(alt["trip"] for alt in data.get("alternates", []))]
    return [
        Route(
            points=[p for leg in trip["legs"] for p in decode_polyline6(leg["shape"])],
            steps=[
                (step["length"], step["time"]) for leg in trip["legs"] for step in leg["maneuvers"]
            ],
        )
        for trip in trips
    ]


def _osrm(a: Point, b: Point, via: Point | None) -> list[Route]:
    stops = [a, via, b] if via else [a, b]
    data = _request(
        "GET",
        OSRM_URL + ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in stops),
        params={
            "alternatives": "false" if via else ROUTE_COUNT,
            "overview": "full",
            "geometries": "polyline6",
            "steps": "true",
        },
    )
    return [
        Route(
            points=decode_polyline6(route["geometry"]),
            steps=[
                (step["distance"] / METERS_PER_MILE, step["duration"])
                for leg in route["legs"]
                for step in leg["steps"]
            ],
        )
        for route in data["routes"]
    ]


def _request(method: str, url: str, **kwargs) -> dict:
    """Call a routing API, waiting once if its one-request-per-second limit is hit."""
    for attempt in range(2):
        try:
            response = requests.request(method, url, headers=HEADERS, timeout=30, **kwargs)
            if response.status_code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as error:
            log.warning("Routing request failed: %s", error)
            break
    raise ServiceError("No drivable route was found, or the routing service is unavailable.")
