DEFAULT_PLACE = "Melaka, Malaysia"

STATE_PLACES = [
    "Johor, Malaysia",
    "Kedah, Malaysia",
    "Kelantan, Malaysia",
    "Melaka, Malaysia",
    "Negeri Sembilan, Malaysia",
    "Pahang, Malaysia",
    "Perak, Malaysia",
    "Perlis, Malaysia",
    "Pulau Pinang, Malaysia",
    "Sabah, Malaysia",
    "Sarawak, Malaysia",
    "Selangor, Malaysia",
    "Terengganu, Malaysia",
]

FEDERAL_TERRITORY_PLACES = [
    "Kuala Lumpur, Malaysia",
    "Labuan, Malaysia",
    "Putrajaya, Malaysia",
]

COUNTRY_PLACES = ["Malaysia"]

PLACE_GROUPS = [
    {"label": "States", "places": STATE_PLACES},
    {"label": "Federal Territories", "places": FEDERAL_TERRITORY_PLACES},
    {"label": "Whole Country", "places": COUNTRY_PLACES},
]

REGION_PLACES = STATE_PLACES + FEDERAL_TERRITORY_PLACES
ALL_AVAILABLE_PLACES = REGION_PLACES + COUNTRY_PLACES
