"""Home stadium of each team (Statz / ESPN abbreviation): coordinates and roof, for the weather flag.

roof: "dome" (never flagged), "retractable" (may be closed: shown as weather?) or "open".
shortcut: neutral-site and international games use the home team's stadium (no venue in Polymarket or
Statz); add a per-game override if that matters.
"""

STADIUMS: dict[str, tuple[float, float, str]] = {
    "ARI": (33.5276, -112.2626, "retractable"),  # State Farm Stadium
    "ATL": (33.7554, -84.4008, "retractable"),   # Mercedes-Benz Stadium
    "BAL": (39.2780, -76.6227, "open"),          # M&T Bank Stadium
    "BUF": (42.7738, -78.7870, "open"),          # Highmark Stadium (new, 2026)
    "CAR": (35.2258, -80.8528, "open"),          # Bank of America Stadium
    "CHI": (41.8623, -87.6167, "open"),          # Soldier Field
    "CIN": (39.0955, -84.5161, "open"),          # Paycor Stadium
    "CLE": (41.5061, -81.6995, "open"),          # Huntington Bank Field
    "DAL": (32.7473, -97.0945, "retractable"),   # AT&T Stadium
    "DEN": (39.7439, -105.0201, "open"),         # Empower Field at Mile High
    "DET": (42.3400, -83.0456, "dome"),          # Ford Field
    "GB": (44.5013, -88.0622, "open"),           # Lambeau Field
    "HOU": (29.6847, -95.4107, "retractable"),   # NRG Stadium
    "IND": (39.7601, -86.1639, "retractable"),   # Lucas Oil Stadium
    "JAX": (30.3239, -81.6373, "open"),          # EverBank Stadium
    "KC": (39.0489, -94.4839, "open"),           # GEHA Field at Arrowhead
    "LV": (36.0909, -115.1833, "dome"),          # Allegiant Stadium
    "LAC": (33.9535, -118.3392, "dome"),         # SoFi Stadium (fixed roof)
    "LAR": (33.9535, -118.3392, "dome"),         # SoFi Stadium (fixed roof)
    "MIA": (25.9580, -80.2389, "open"),          # Hard Rock Stadium
    "MIN": (44.9737, -93.2577, "dome"),          # U.S. Bank Stadium
    "NE": (42.0909, -71.2643, "open"),           # Gillette Stadium
    "NO": (29.9511, -90.0812, "dome"),           # Caesars Superdome
    "NYG": (40.8135, -74.0745, "open"),          # MetLife Stadium
    "NYJ": (40.8135, -74.0745, "open"),          # MetLife Stadium
    "PHI": (39.9008, -75.1675, "open"),          # Lincoln Financial Field
    "PIT": (40.4468, -80.0158, "open"),          # Acrisure Stadium
    "SF": (37.4030, -121.9700, "open"),          # Levi's Stadium
    "SEA": (47.5952, -122.3316, "open"),         # Lumen Field
    "TB": (27.9759, -82.5033, "open"),           # Raymond James Stadium
    "TEN": (36.1665, -86.7713, "open"),          # Nissan Stadium
    "WSH": (38.9078, -76.8645, "open"),          # Northwest Stadium
}
