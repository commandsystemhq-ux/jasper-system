"""get_current_location — resolve this machine's public IP, get its coordinates
via ip-api, then reverse-geocode the coordinates with `geopy` (open-source,
installed straight from GitHub: geopy/geopy) for a clean human address."""
import json
import socket
import urllib.request

from geopy.geocoders import Nominatim


def _public_ip() -> str:
    for url in ("https://api.ipify.org?format=json", "https://ifconfig.me/ip"):
        try:
            raw = urllib.request.urlopen(url, timeout=10).read().decode().strip()
            return json.loads(raw)["ip"] if url.endswith("json") else raw
        except Exception:
            continue
    raise RuntimeError("Could not determine public IP")


def _http_get_json(url: str) -> dict:
    req = urllib.request.Request(
        url, headers={"User-Agent": "jasper-geolocation/1.0 (contact: youssef)"}
    )
    return json.loads(urllib.request.urlopen(req, timeout=10).read().decode())


def _ip_coordinates(ip: str) -> dict:
    try:
        data = _http_get_json(
            "https://ip-api.com/json/"
            f"{ip}?fields=status,country,regionName,city,lat,lon,timezone,isp,org"
        )
        if data.get("status") == "success":
            return data
    except Exception:
        pass
    # Fallback: ipinfo.io (free tier, no key)
    data = _http_get_json(f"https://ipinfo.io/{ip}/json")
    lat, lon = (data.get("loc") or ",").split(",")
    return {
        "lat": float(lat),
        "lon": float(lon),
        "city": data.get("city"),
        "regionName": data.get("region"),
        "country": data.get("country_name"),
        "timezone": data.get("timezone"),
        "isp": (data.get("org") or "").replace("AS", "").strip(),
    }


def get_current_location() -> str:
    """Return this machine's current location (IP, lat/lon, city, address, timezone) as JSON."""
    ip = _public_ip()
    geo = _ip_coordinates(ip)
    result = {
        "ip": ip,
        "latitude": geo.get("lat"),
        "longitude": geo.get("lon"),
        "city": geo.get("city"),
        "region": geo.get("regionName"),
        "country": geo.get("country"),
        "timezone": geo.get("timezone"),
        "isp": geo.get("isp"),
        "hostname": socket.gethostname(),
    }
    try:
        loc = Nominatim(user_agent="jasper-geolocation/1.0").reverse(
            (geo["lat"], geo["lon"]), exactly_one=True
        )
        if loc is not None:
            result["address"] = loc.address
    except Exception as exc:  # keep core result even if enrichment fails
        result["address_error"] = str(exc)
    return json.dumps(result, ensure_ascii=False, indent=2)
