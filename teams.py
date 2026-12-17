"""Team list for the scoreboard team-name reader (team_ocr.py): the 3-letter code the game prints -> full name.

The reader snaps what it sees on the HUD to one of these codes, so a code the game uses that is not here is
still reported (as the raw letters) but has no full name. Add rows freely; codes are upper case.
"""

TEAMS = {
    # England
    "ARS": "Arsenal", "AVL": "Aston Villa", "BOU": "Bournemouth", "BRE": "Brentford", "BHA": "Brighton",
    "BUR": "Burnley", "CHE": "Chelsea", "CRY": "Crystal Palace", "EVE": "Everton", "FUL": "Fulham",
    "LIV": "Liverpool", "LUT": "Luton Town", "MCI": "Manchester City", "MUN": "Manchester United",
    "NEW": "Newcastle United", "NFO": "Nottingham Forest", "SHU": "Sheffield United", "TOT": "Tottenham Hotspur",
    "WHU": "West Ham United", "WOL": "Wolverhampton", "LEI": "Leicester City", "LEE": "Leeds United",
    "SOU": "Southampton", "IPS": "Ipswich Town", "SUN": "Sunderland", "WAT": "Watford", "NOR": "Norwich City",
    # Spain
    "RMA": "Real Madrid", "BAR": "Barcelona", "ATM": "Atletico Madrid", "SEV": "Sevilla", "VAL": "Valencia",
    "BET": "Real Betis", "VIL": "Villarreal", "RSO": "Real Sociedad", "ATH": "Athletic Club", "GET": "Getafe",
    "OSA": "Osasuna", "CEL": "Celta Vigo", "ALA": "Alaves", "ALM": "Almeria", "CAD": "Cadiz", "GRA": "Granada",
    "GIR": "Girona", "MLL": "Mallorca", "RAY": "Rayo Vallecano", "LPA": "Las Palmas",
    # Italy
    "JUV": "Juventus", "INT": "Inter", "MIL": "AC Milan", "NAP": "Napoli", "ROM": "Roma", "LAZ": "Lazio",
    "ATA": "Atalanta", "FIO": "Fiorentina", "BOL": "Bologna", "TOR": "Torino", "UDI": "Udinese", "SAS": "Sassuolo",
    "GEN": "Genoa", "CAG": "Cagliari", "LEC": "Lecce", "EMP": "Empoli", "VER": "Verona", "SAL": "Salernitana",
    "FRO": "Frosinone", "CRE": "Cremonese", "SPE": "Spezia", "PAR": "Parma", "COM": "Como", "VEN": "Venezia",
    # Germany
    "BAY": "Bayern Munich", "BVB": "Borussia Dortmund", "LEV": "Bayer Leverkusen", "RBL": "RB Leipzig",
    "SGE": "Eintracht Frankfurt", "STU": "VfB Stuttgart", "WOB": "VfL Wolfsburg", "BMG": "Gladbach",
    "FRE": "SC Freiburg", "HOF": "Hoffenheim", "MAI": "Mainz", "UNB": "Union Berlin", "KOL": "FC Koln",
    "AUG": "Augsburg", "BOC": "Bochum", "HEI": "Heidenheim", "BRM": "Werder Bremen", "DAR": "Darmstadt",
    # France
    "PSG": "Paris Saint-Germain", "MAR": "Marseille", "LYO": "Lyon", "MON": "Monaco", "LIL": "Lille",
    "REN": "Rennes", "NIC": "Nice", "LEN": "Lens", "REI": "Reims", "TOU": "Toulouse", "STR": "Strasbourg",
    "NAN": "Nantes", "MET": "Metz", "LEH": "Le Havre", "ANG": "Angers", "AUX": "Auxerre", "CLE": "Clermont",
    # Rest of Europe
    "AJA": "Ajax", "PSV": "PSV Eindhoven", "FEY": "Feyenoord", "POR": "Porto", "BEN": "Benfica", "SPO": "Sporting CP",
    "RAN": "Rangers", "CLT": "Celtic", "GAL": "Galatasaray", "FEN": "Fenerbahce", "BES": "Besiktas",
    "BRU": "Club Brugge", "AND": "Anderlecht", "OLY": "Olympiacos", "PAO": "Panathinaikos", "SHA": "Shakhtar",
    "RBS": "RB Salzburg", "DZG": "Dinamo Zagreb", "RSB": "Red Star Belgrade", "BOD": "Bodo/Glimt",
    "CPH": "FC Copenhagen", "YBE": "Young Boys", "SLA": "Slavia Prague", "SPA": "Sparta Prague", "CFR": "CFR Cluj",
    # Americas / rest of world
    "BOJ": "Boca Juniors", "RIV": "River Plate", "FLA": "Flamengo", "PAL": "Palmeiras", "SAN": "Santos",
    "LAG": "LA Galaxy", "LAF": "LAFC", "MIA": "Inter Miami", "NYC": "New York City FC", "ATL": "Atlanta United",
    "AHL": "Al Hilal", "ANS": "Al Nassr", "AIT": "Al Ittihad", "AAH": "Al Ahli",
    # Nations
    "ENG": "England", "FRA": "France", "GER": "Germany", "ESP": "Spain", "ITA": "Italy", "NED": "Netherlands",
    "BEL": "Belgium", "BRA": "Brazil", "ARG": "Argentina", "URU": "Uruguay", "CRO": "Croatia", "DEN": "Denmark",
    "SUI": "Switzerland", "SWE": "Sweden", "NGA": "Nigeria", "GHA": "Ghana", "SEN": "Senegal", "MOR": "Morocco",
    "EGY": "Egypt", "USA": "United States", "MEX": "Mexico", "JPN": "Japan", "KOR": "South Korea", "AUS": "Australia",
    "POL": "Poland", "SCO": "Scotland", "WAL": "Wales", "IRL": "Ireland", "TUR": "Turkey", "COL": "Colombia",
}
