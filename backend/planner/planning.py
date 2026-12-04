"""Turns routes into a weather-checked trip plan with a recommendation."""

from dataclasses import dataclass
from datetime import UTC, datetime

from .geo import Point, simplify
from .risk import Risk, classify_all
from .routing import Route, find_routes
from .weather import Conditions, get_forecasts

INTERVALS = (10, 25, 50)
# Keeps one plan within the weather API's free per-minute allowance.
MAX_CHECKPOINTS = 400


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: Point
    eta: float  # unix time
    start: float  # this checkpoint's weather stands for the miles from start to end
    end: float
    weather: Conditions
    risk: Risk


@dataclass(frozen=True)
class AssessedRoute:
    name: str
    route: Route
    checkpoints: list[Checkpoint]

    def miles_at(self, risk: Risk) -> float:
        return sum(c.end - c.start for c in self.checkpoints if c.risk == risk)

    @property
    def average_risk(self) -> float:
        """Mean risk level (0 Low to 4 No Travel), weighted by miles."""
        return sum(c.risk * (c.end - c.start) for c in self.checkpoints) / self.route.miles

    @property
    def max_risk(self) -> Risk:
        return max(c.risk for c in self.checkpoints)

    @property
    def rank(self) -> tuple[int, int, float, float]:
        """Lower is better. Rounding lets near-identical weather fall through to travel time,
        so a driver is never sent hours out of the way for a trivial difference."""
        return (
            round(self.miles_at(Risk.SEVERE)),
            round(self.miles_at(Risk.HIGH)),
            round(self.average_risk, 1),
            self.route.seconds,
        )


def checkpoint_miles(total: float, interval: float) -> list[float]:
    """Every `interval` miles from the origin, plus the destination."""
    count = int(total // interval)
    miles = [i * interval for i in range(count + 1)]
    return miles if miles[-1] == total else [*miles, total]


def build_plan(
    origin: Point, destination: Point, departure: datetime, load_lb: int, interval: int
) -> dict:
    routes, truck_aware = find_routes(origin, destination, load_lb)
    interval_used = next(
        (
            i
            for i in INTERVALS
            if i >= interval and sum(r.miles / i for r in routes) <= MAX_CHECKPOINTS
        ),
        INTERVALS[-1],
    )
    assessed = assess(routes, departure.timestamp(), load_lb, interval_used)
    best, reason = recommend(assessed)
    return {
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "interval_miles": interval_used,
        "truck_aware": truck_aware,
        "recommended": best.name if best else None,
        "reason": reason,
        "routes": [_route_json(route) for route in assessed],
        "corridor": [
            (round(lat, 3), round(lon, 3)) for route in routes for lat, lon in _trace(route)
        ],
    }


def assess(
    routes: list[Route], departure: float, load_lb: int, interval: float
) -> list[AssessedRoute]:
    stops = [(route, mile) for route in routes for mile in checkpoint_miles(route.miles, interval)]
    forecasts = get_forecasts(
        [route.point_at(mile) for route, mile in stops],
        departure,
        departure + max(route.seconds for route in routes),
    )
    forecast_for = {
        (id(route), mile): forecast
        for (route, mile), forecast in zip(stops, forecasts, strict=True)
    }

    assessed = []
    for name, route in zip("ABC", routes):
        miles = checkpoint_miles(route.miles, interval)
        # Each checkpoint speaks for the road halfway to its neighbours.
        edges = [0, *((a + b) / 2 for a, b in zip(miles, miles[1:])), route.miles]
        checkpoints = []
        for i, mile in enumerate(miles):
            eta = departure + route.seconds_at(mile)
            weather = forecast_for[id(route), mile].at(eta)
            checkpoints.append(
                Checkpoint(
                    mile=mile,
                    point=route.point_at(mile),
                    eta=eta,
                    start=edges[i],
                    end=edges[i + 1],
                    weather=weather,
                    risk=classify_all(weather.wind, weather.rain, weather.snow, load_lb),
                )
            )
        assessed.append(AssessedRoute(name, route, checkpoints))
    return assessed


def recommend(routes: list[AssessedRoute]) -> tuple[AssessedRoute | None, str]:
    """The best route and why. A route that meets No Travel weather is never recommended."""
    open_routes = sorted(
        (route for route in routes if route.max_risk < Risk.NO_TRAVEL),
        key=lambda route: route.rank,
    )
    if not open_routes:
        return None, "Every route meets No Travel weather. Delay this trip or change the load."

    best = open_routes[0]
    fastest = min(routes, key=lambda route: route.route.seconds)
    if len(routes) == 1:
        reason = "The only route available."
    elif len(open_routes) == 1:
        reason = "The only route that avoids No Travel weather."
    else:
        # Explain why it beats the fastest route or, if it is the fastest, the runner-up.
        reason = _compare(best, open_routes[1] if best is fastest else fastest)

    extra = round((best.route.seconds - fastest.route.seconds) / 60)
    if extra > 0:
        reason += f" Takes {_duration(extra)} longer than the fastest route."
    return best, reason


def _compare(best: AssessedRoute, other: AssessedRoute) -> str:
    if other.max_risk == Risk.NO_TRAVEL:
        return f"Route {other.name} is faster but meets No Travel weather."
    (severe, high, average, _), theirs = best.rank, other.rank
    if severe != theirs[0]:
        return f"{severe} Severe miles, against {theirs[0]} on Route {other.name}."
    if high != theirs[1]:
        return f"{high} High miles, against {theirs[1]} on Route {other.name}."
    if average != theirs[2]:
        return f"Average risk {average}, against {theirs[2]} on Route {other.name}."
    return "Shortest travel time, with weather risk as low as any other route."


def _duration(minutes: int) -> str:
    hours, minutes = divmod(minutes, 60)
    return f"{hours} hr {minutes} min" if hours else f"{minutes} min"


def _route_json(assessed: AssessedRoute) -> dict:
    route = assessed.route
    return {
        "name": assessed.name,
        "miles": round(route.miles, 1),
        "seconds": round(route.seconds),
        "arrival": _iso(assessed.checkpoints[-1].eta),
        "max_risk": assessed.max_risk,
        "average_risk": round(assessed.average_risk, 2),
        "miles_by_risk": [round(assessed.miles_at(risk), 1) for risk in Risk],
        "checkpoints": [
            {
                "mile": round(c.mile, 1),
                "lat": round(c.point[0], 5),
                "lon": round(c.point[1], 5),
                "eta": _iso(c.eta),
                "wind": round(c.weather.wind, 1),
                "gust": round(c.weather.gust, 1),
                "rain": round(c.weather.rain, 2),
                "snow": round(c.weather.snow, 2),
                "risk": c.risk,
            }
            for c in assessed.checkpoints
        ],
        "segments": _segments(assessed),
    }


def _trace(route: Route) -> list[Point]:
    """Evenly spaced points along the route, for the heatmap corridor."""
    count = min(max(int(route.miles / 3), 2), 300)
    return [route.point_at(route.miles * i / count) for i in range(count + 1)]


def _segments(assessed: AssessedRoute) -> list[dict]:
    """Route geometry split wherever the risk level changes, as [lon, lat] for the map."""
    runs: list[list] = []
    for c in assessed.checkpoints:
        if runs and runs[-1][0] == c.risk:
            runs[-1][2] = c.end
        else:
            runs.append([c.risk, c.start, c.end])
    return [
        {
            "risk": risk,
            "line": [
                (round(lon, 5), round(lat, 5))
                for lat, lon in simplify(assessed.route.slice(start, end))
            ],
        }
        for risk, start, end in runs
    ]


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(round(timestamp), UTC).isoformat()
