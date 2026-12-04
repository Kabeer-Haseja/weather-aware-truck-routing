"""Hourly forecasts from Open-Meteo."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import ServiceError
from .geo import Point

HOUR = 3600
DAY = 24 * HOUR
BATCH_SIZE = 100
CACHE_SECONDS = 15 * 60


@dataclass(frozen=True)
class Conditions:
    wind: float  # mph, sustained
    gust: float  # mph
    rain: float  # in/hr
    snow: float  # in/hr


@dataclass(frozen=True)
class Forecast:
    start: int  # unix time of the first hour
    wind: list[float]
    gust: list[float]
    rain: list[float]
    snow: list[float]

    def at(self, timestamp: float) -> Conditions:
        hours = (timestamp - self.start) / HOUR
        i, t = int(hours), hours % 1
        # Wind is a reading on the hour, so interpolate. Rain and snow are totals for the hour
        # *ending* at their timestamp, so the total covering 14:20 is stored under 15:00.
        return Conditions(
            wind=self.wind[i] + (self.wind[i + 1] - self.wind[i]) * t,
            gust=self.gust[i] + (self.gust[i + 1] - self.gust[i]) * t,
            rain=self.rain[i + 1],
            snow=self.snow[i + 1],
        )


def get_forecasts(points: list[Point], start: float, end: float) -> list[Forecast]:
    """A forecast per point covering start..end. Points under a mile apart share one."""
    # Whole days, so nudging the departure time reuses cached forecasts.
    first = int(start // DAY) * DAY
    last = (int(end // DAY) + 1) * DAY

    cells = [(round(lat, 2), round(lon, 2)) for lat, lon in points]
    keys = {cell: f"wx:{cell[0]}:{cell[1]}:{first}:{last}" for cell in cells}
    cached = cache.get_many(keys.values())
    forecasts = {cell: cached[key] for cell, key in keys.items() if key in cached}

    missing = [cell for cell in keys if cell not in forecasts]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(
            lambda cells: _fetch(cells, first, last), batched(missing, BATCH_SIZE)
        ):
            forecasts.update(batch)
            cache.set_many({keys[c]: f for c, f in batch.items()}, CACHE_SECONDS)
    return [forecasts[cell] for cell in cells]


def _fetch(cells: tuple[Point, ...], first: int, last: int) -> dict[Point, Forecast]:
    params = {
        "latitude": ",".join(str(lat) for lat, _ in cells),
        "longitude": ",".join(str(lon) for _, lon in cells),
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": _iso_hour(first),
        "end_hour": _iso_hour(last),
    }
    host = "api.open-meteo.com"
    if settings.OPEN_METEO_API_KEY:
        host = "customer-api.open-meteo.com"
        params["apikey"] = settings.OPEN_METEO_API_KEY
    try:
        response = requests.get(f"https://{host}/v1/forecast", params=params, timeout=30)
        if response.status_code == 429:
            raise ServiceError("The weather service is busy. Please try again in a minute.")
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as error:
        raise ServiceError("The weather service is unavailable. Please try again.") from error

    places = data if isinstance(data, list) else [data]
    return {cell: _parse(place["hourly"]) for cell, place in zip(cells, places, strict=True)}


def _parse(hourly: dict) -> Forecast:
    # A gap must never read as calm weather.
    if any(value is None for series in hourly.values() for value in series):
        raise ServiceError("The forecast does not cover this whole trip yet.")
    return Forecast(
        start=hourly["time"][0],
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        rain=[a + b for a, b in zip(hourly["rain"], hourly["showers"], strict=True)],
        snow=hourly["snowfall"],
    )


def _iso_hour(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M")
