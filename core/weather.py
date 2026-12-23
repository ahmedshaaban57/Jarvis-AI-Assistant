"""Weather (20 Dec): Ahmed asked "what's the weather tomorrow" and Jarvis said it had no live weather
service. This answers weather questions straight from Open-Meteo (free, no key, about 2 KB a question),
without the model, so it is right and quick. The place is the one he names, or home_city from
config.json (Cairo by default)."""

import datetime as _dt
import json
import re
import urllib.parse
import urllib.request

GEO = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"

ASKED = re.compile(
    r"(?i)\b(weather|temperature (?:outside|today|tomorrow|now)|how (?:hot|cold|warm) (?:is it|will it be)|"
    r"(?:is|will) it (?:going to )?(?:rain|be (?:hot|cold|sunny|windy|rainy))|gaw|ga2w)\b|"
    r"الجو|الطقس|درجة الحرارة|درجه الحراره|(?:هت|حت|ه|ح)مطر")
NOT_ABOUT = re.compile(r"(?i)\b(whether|weather ?(?:station|app|api|data ?set|model)|code|script|python|function|"
                       r"file|project|plugin)\b|```")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
AR_DAYS = {"الاتنين": 0, "الإثنين": 0, "الاثنين": 0, "التلات": 1, "الثلاثاء": 1, "الاربع": 2, "الأربعاء": 2,
           "الاربعاء": 2, "الخميس": 3, "الجمعة": 4, "الجمعه": 4, "السبت": 5, "الحد": 6, "الأحد": 6, "الاحد": 6}
CODES = {0: "clear skies", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy",
         51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
         61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
         71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers",
         81: "showers", 82: "heavy showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorms",
         96: "thunderstorms with hail", 99: "thunderstorms with hail"}
_PLACE = re.compile(r"(?i)\b(?:in|at|for)\s+([A-Za-z][A-Za-z .'-]{1,40}?)(?=\s+(?:today|tomorrow|tonight|now|this|on|next|"
                    r"right|please)\b|[?.!,]|$)|(?:في|ف)\s+([\u0600-\u06ff]{2,20}(?:\s[\u0600-\u06ff]{2,20})?)")
_NOT_PLACE = {"the morning", "the evening", "the afternoon", "the week", "the weekend", "general", "celsius",
              "fahrenheit", "detail", "details", "short", "english", "arabic"}
_cache = {}


def requested(text):
    t = text or ""
    return bool(ASKED.search(t)) and not NOT_ABOUT.search(t) and len(t.split()) <= 30


def place_in(text, home="Cairo"):
    m = _PLACE.search(text or "")
    name = (m.group(1) or m.group(2) or "").strip(" .'-") if m else ""
    if not name or name.lower() in _NOT_PLACE or name.lower().startswith(("the weather", "weather")):
        return home or "Cairo"
    if name in ("الجو", "الطقس", "النهارده", "بكره", "بكرة"):
        return home or "Cairo"
    return name


def day_in(text, today):
    """0 for today, 1 for tomorrow, up to 6 for a weekday he names."""
    t = (text or "").lower()
    if re.search(r"\bafter tomorrow\b|بعد بكره|بعد بكرة", t):
        return 2
    if re.search(r"\b(tomorrow|bokra|bukra)\b|بكره|بكرة", t):
        return 1
    for i, d in enumerate(WEEKDAYS):
        if re.search(rf"\b{d}\b", t):
            return (i - today.weekday()) % 7
    for word, i in AR_DAYS.items():
        if word in t:
            return (i - today.weekday()) % 7
    return 0


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "JarvisStudio"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def locate(name, timeout=6):
    key = name.lower()
    if key in _cache:
        return _cache[key]
    lang = "ar" if re.search(r"[\u0600-\u06ff]", name) else "en"
    data = _get(f"{GEO}?{urllib.parse.urlencode({'name': name, 'count': 1, 'language': lang})}", timeout)
    hit = (data.get("results") or [None])[0]
    if not hit:
        return None
    place = (hit["latitude"], hit["longitude"], hit.get("name") or name)
    _cache[key] = place
    return place


def _num(x):
    return int(round(x)) if isinstance(x, (int, float)) else None


def answer(text, home="Cairo", now=None, timeout=6):
    """A spoken-style weather line, or "" when this isn't a weather question. Raises OSError/ValueError
    when the service can't be reached, so the caller can say so instead of guessing."""
    if not requested(text):
        return ""
    now = now or _dt.date.today()
    where = place_in(text, home)
    spot = locate(where, timeout)
    if not spot:
        return f"I couldn't find a place called {where}. Try the city's name, like \"weather in Alexandria\"."
    lat, lon, name = spot
    day = day_in(text, now)
    q = {"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
         "current": "temperature_2m,weather_code,wind_speed_10m",
         "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}
    data = _get(f"{FORECAST}?{urllib.parse.urlencode(q)}", timeout)
    daily = data.get("daily") or {}
    if day == 0 and data.get("current") and not re.search(r"(?i)\btonight\b|بالليل", text):
        cur = data["current"]
        hi = (daily.get("temperature_2m_max") or [None])[0]
        lo = (daily.get("temperature_2m_min") or [None])[0]
        rain = (daily.get("precipitation_probability_max") or [None])[0]
        line = (f"Right now in {name} it's {_num(cur.get('temperature_2m'))}°C with "
                f"{CODES.get(cur.get('weather_code'), 'mixed weather')}")
        if hi is not None and lo is not None:
            line += f". Today goes from {_num(lo)} to {_num(hi)}°C"
        if rain:
            line += f", with a {_num(rain)}% chance of rain"
        return line + "."
    i = min(day, len(daily.get("time") or [1]) - 1)
    when = "Today" if day == 0 else "Tomorrow" if day == 1 else WEEKDAYS[(now.weekday() + day) % 7].title()
    code = (daily.get("weather_code") or [None] * 7)[i]
    hi = (daily.get("temperature_2m_max") or [None] * 7)[i]
    lo = (daily.get("temperature_2m_min") or [None] * 7)[i]
    rain = (daily.get("precipitation_probability_max") or [None] * 7)[i]
    line = f"{when} in {name}: {CODES.get(code, 'mixed weather')}, {_num(lo)} to {_num(hi)}°C"
    if rain:
        line += f", {_num(rain)}% chance of rain"
    return line + "."
