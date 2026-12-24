"""Settings and league registry. To add a league, add one entry to LEAGUES."""

import os
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

DATA_DIR = BASE / "data"
CACHE_DIR = BASE / "cache"

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5000"))
CORS_ORIGINS = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
ADMIN_KEY = os.getenv("ADMIN_KEY", "")          # empty = admin route disabled
MONGODB_URI = os.getenv("MONGODB_URI", "")      # empty = picks are stored in a local JSON file
SYNC_HOURS = float(os.getenv("SYNC_HOURS", "6"))

# fd = football-data.co.uk code. "names" maps ESPN names to football-data names;
# names that already match (ignoring accents and FC/AFC etc.) need no entry.
LEAGUES = {
    "epl": {
        "name": "Premier League", "country": "England", "espn": "eng.1", "fd": "E0", "teams": 20,
        "top": 4, "releg": 3,
        "names": {
            "Manchester United": "Man United", "Manchester City": "Man City",
            "Newcastle United": "Newcastle", "West Ham United": "West Ham",
            "Tottenham Hotspur": "Tottenham", "Wolverhampton Wanderers": "Wolves",
            "Brighton & Hove Albion": "Brighton", "Nottingham Forest": "Nott'm Forest",
            "Leeds United": "Leeds", "Hull City": "Hull", "Coventry City": "Coventry",
            "Ipswich Town": "Ipswich", "Leicester City": "Leicester", "Luton Town": "Luton",
            "Norwich City": "Norwich", "Cardiff City": "Cardiff", "Swansea City": "Swansea",
            "Stoke City": "Stoke", "Huddersfield Town": "Huddersfield", "Birmingham City": "Birmingham",
            "West Bromwich Albion": "West Brom", "Queens Park Rangers": "QPR", "Derby County": "Derby",
            "Blackburn Rovers": "Blackburn",
        },
    },
    "laliga": {
        "name": "La Liga", "country": "Spain", "espn": "esp.1", "fd": "SP1", "teams": 20,
        "top": 4, "releg": 3,
        "names": {
            "Atlético Madrid": "Ath Madrid", "Athletic Club": "Ath Bilbao", "Real Betis": "Betis",
            "Real Sociedad": "Sociedad", "Espanyol": "Espanol", "Rayo Vallecano": "Vallecano",
            "Racing Santander": "Santander", "Deportivo": "La Coruna", "Deportivo La Coruña": "La Coruna",
            "Celta Vigo": "Celta", "Real Valladolid": "Valladolid", "Real Oviedo": "Oviedo",
            "Sporting Gijón": "Sp Gijon",
        },
    },
    "seriea": {
        "name": "Serie A", "country": "Italy", "espn": "ita.1", "fd": "I1", "teams": 20,
        "top": 4, "releg": 3,
        "names": {"Internazionale": "Inter", "AC Milan": "Milan", "AS Roma": "Roma",
                  "Hellas Verona": "Verona"},
    },
    "bundesliga": {
        "name": "Bundesliga", "country": "Germany", "espn": "ger.1", "fd": "D1", "teams": 18,
        "top": 4, "releg": 2,
        "names": {
            "Borussia Dortmund": "Dortmund", "Bayer Leverkusen": "Leverkusen",
            "Eintracht Frankfurt": "Ein Frankfurt", "VfL Wolfsburg": "Wolfsburg", "SC Freiburg": "Freiburg",
            "Borussia Mönchengladbach": "M'gladbach", "VfB Stuttgart": "Stuttgart",
            "TSG Hoffenheim": "Hoffenheim", "Hamburg SV": "Hamburg", "Hamburger SV": "Hamburg",
            "Hertha Berlin": "Hertha", "FC Cologne": "FC Koln", "1. FC Köln": "FC Koln",
            "VfL Bochum": "Bochum", "SV Elversberg": "Elversberg", "SC Paderborn 07": "Paderborn",
            "1. FC Union Berlin": "Union Berlin", "1. FC Heidenheim 1846": "Heidenheim",
            "Hannover 96": "Hannover", "Darmstadt 98": "Darmstadt", "Arminia Bielefeld": "Bielefeld",
            "Fortuna Düsseldorf": "Fortuna Dusseldorf", "FC Nuremberg": "Nurnberg", "Mainz 05": "Mainz",
        },
    },
    "ligue1": {
        "name": "Ligue 1", "country": "France", "espn": "fra.1", "fd": "F1", "teams": 18,
        "top": 3, "releg": 2,
        "names": {"Paris Saint-Germain": "Paris SG", "AS Monaco": "Monaco", "Stade Rennais": "Rennes",
                  "AJ Auxerre": "Auxerre", "Le Havre AC": "Le Havre", "Saint-Étienne": "St Etienne",
                  "Stade de Reims": "Reims"},
    },
}
DEFAULT_LEAGUE = "epl"


def _simple(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = [w for w in plain.replace(".", " ").split() if w not in {"fc", "afc", "sc", "sv", "cf", "ac", "1"}]
    return " ".join(words)


def team_name(name: str, league: str, known=()) -> str:
    """Convert a live-feed team name to the name used in the results data."""
    mapped = LEAGUES[league]["names"].get(name, name)
    if mapped in known or not known:
        return mapped
    by_simple = {_simple(k): k for k in known}
    return by_simple.get(_simple(mapped), mapped)
