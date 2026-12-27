"""Координаты через OpenStreetMap Nominatim, расстояние по прямой, ссылка на маршрут."""
import json
import math
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

from .http_client import USER_AGENT

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class Geocoder:
    """Не чаще одного запроса в секунду; ответы, включая «не найдено», хранятся в JSON-файле."""

    def __init__(self, cache_path, delay=1.1):
        self.cache_path = Path(cache_path)
        self.delay = delay
        self._last = 0.0
        self.cache = {}
        if self.cache_path.exists():
            self.cache = json.loads(self.cache_path.read_text(encoding="utf-8"))

    def _request(self, address):
        wait = self._last + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            response = requests.get(
                NOMINATIM_URL,
                params={"q": address, "format": "jsonv2", "limit": 1, "countrycodes": "lv", "addressdetails": 1},
                headers={"User-Agent": USER_AGENT, "Accept-Language": "lv"},
                timeout=30,
            )
        finally:
            self._last = time.monotonic()
        response.raise_for_status()
        return response.json()

    def lookup(self, address):
        """{'lat', 'lon', 'name', 'house_number'} или None, если адрес не найден."""
        key = " ".join(address.lower().split())
        if key not in self.cache:
            found = self._request(address)
            self.cache[key] = {
                "lat": float(found[0]["lat"]),
                "lon": float(found[0]["lon"]),
                "name": found[0]["display_name"],
                "house_number": found[0].get("address", {}).get("house_number"),
            } if found else None
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1), encoding="utf-8")
        return self.cache[key]


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(h))


def transit_url(origin, destination):
    """Маршрут в Google Maps на общественном транспорте."""
    return "https://www.google.com/maps/dir/?" + urlencode(
        {"api": 1, "origin": origin, "destination": destination, "travelmode": "transit"})
