"""Place search, via Photon (OpenStreetMap data)."""

import requests
from django.core.cache import cache

from .errors import ServiceError

PHOTON_URL = "https://photon.komoot.io/api/"
NORTH_AMERICA = "-168,14,-52,72"


def search(query: str) -> list[dict]:
    key = "geo:" + query.lower().encode().hex()
    if (cached := cache.get(key)) is not None:
        return cached
    try:
        response = requests.get(
            PHOTON_URL,
            params={"q": query, "limit": 5, "lang": "en", "bbox": NORTH_AMERICA},
            headers={"User-Agent": "weather-aware-truck-routing"},
            timeout=10,
        )
        response.raise_for_status()
        features = response.json()["features"]
    except requests.RequestException as error:
        raise ServiceError("Place search is unavailable. Please try again.") from error

    places = {}
    for feature in features:
        info = feature["properties"]
        street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
        parts = (info.get("name"), street, info.get("city"), info.get("state"))
        label = ", ".join(dict.fromkeys(filter(None, parts)))
        lon, lat = feature["geometry"]["coordinates"]
        places.setdefault(label, {"label": label, "lat": lat, "lon": lon})
    result = list(places.values())
    cache.set(key, result, 24 * 3600)
    return result
