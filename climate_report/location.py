"""Turn what the user typed into a named point on the map."""
import json
import math
import re
from dataclasses import dataclass

from .net import fetch

ZIP_CODE = re.compile(r"[0-9]{5}")


class UnknownZIP(ValueError):
    pass


@dataclass
class Site:
    name: str
    lat: float
    lon: float
    address: str = ""

    @property
    def noun(self):
        """The word the report uses for the place ('campus' in the Oakton paper)."""
        n = self.name.lower()
        for words, noun in [
            (("college", "university", "campus", "school"), "campus"),
            (("preserve", "reserve"), "preserve"), (("refuge",), "refuge"),
            (("park",), "park"), (("arboretum",), "arboretum"),
            (("forest", "woods", "grove"), "forest"), (("prairie",), "prairie"),
        ]:
            if any(w in n for w in words):
                return noun
        return "site"

    @property
    def southern(self):
        return self.lat < 0


def miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles (works on numpy arrays for lat2/lon2 via stations.py)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 3958.8 * 2 * math.asin(math.sqrt(a))


def parse_coordinates(text):
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", text)
    if m:
        lat, lon = float(m[1]), float(m[2])
        if abs(lat) <= 90 and abs(lon) <= 180:
            return lat, lon
    return None


def lookup_zip(postal_code):
    """Resolve a five-digit U.S. ZIP code to its representative location."""
    if not ZIP_CODE.fullmatch(postal_code):
        raise ValueError("Enter a five-digit U.S. ZIP code.")
    try:
        body = fetch(f"https://api.zippopotam.us/us/{postal_code}", timeout=15)
    except ConnectionError as exc:
        response = getattr(exc.__cause__, "response", None)
        if response is not None and response.status_code == 404:
            raise UnknownZIP(f"No mapped location was found for ZIP code {postal_code}.") from None
        raise
    try:
        places = json.loads(body)["places"]
        place = places[0]
        city, state = place["place name"], place["state abbreviation"]
        point = float(place["latitude"]), float(place["longitude"])
        if not (-90 <= point[0] <= 90 and -180 <= point[1] <= 180):
            raise ValueError("Invalid ZIP coordinates")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ConnectionError("The ZIP code directory returned an unusable location.") from exc
    return Site(f"{city}, {state} ({postal_code})", *point, f"{city}, {state} {postal_code}, USA")


def geocode(query):
    """Look a place up in OpenStreetMap. Returns up to five Sites."""
    rows = json.loads(fetch("https://nominatim.openstreetmap.org/search",
                            {"q": query, "format": "jsonv2", "limit": 5, "accept-language": "en"}))
    return [Site(r.get("name") or r["display_name"].split(",")[0],
                 float(r["lat"]), float(r["lon"]), r["display_name"]) for r in rows]


def elevations_ft(points):
    """Ground elevation for (lat, lon) points, or None if the service is unavailable."""
    try:
        data = json.loads(fetch("https://api.open-meteo.com/v1/elevation", {
            "latitude": ",".join(f"{p[0]:.4f}" for p in points),
            "longitude": ",".join(f"{p[1]:.4f}" for p in points)}, timeout=20))
        return [e * 3.28084 for e in data["elevation"]]
    except (ConnectionError, KeyError, ValueError, TypeError):
        return None
