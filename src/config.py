"""Shared configuration: paths, data sources, regions, indicators.

Every indicator below is downloaded from a real public source (see SOURCES).
Nothing is generated or imputed silently: missing values stay NaN unless
a cleaning step explicitly documents what it does.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
DB_PATH = ROOT / "db" / "urbanpulse.db"
REPORTS_DIR = ROOT / "reports"
FIG = REPORTS_DIR / "figures"
SQL_DIR = ROOT / "sql"

for p in (RAW, PROCESSED, DB_PATH.parent, FIG):
    p.mkdir(parents=True, exist_ok=True)

USER_AGENT = "UrbanPulseKG-student-project/1.0 (data mining course)"

# ---------------------------------------------------------------- sources
SOURCES = {
    "NSC_XLSX": {
        "name": "National Statistical Committee of the Kyrgyz Republic - dynamic series (Excel)",
        "url": "https://www.stat.gov.kg/ru/statistics/download/dynamic/{id}/",
        "format": "xls/xlsx",
        "license": "CC BY-NC-SA 4.0 (stat.gov.kg)",
    },
    "NSC_OPENDATA": {
        "name": "National Statistical Committee of the Kyrgyz Republic - Open Data API (JSON)",
        "url": "https://www.stat.gov.kg/ru/opendata/category/{id}/json",
        "format": "json",
        "license": "CC BY-NC-SA 4.0 (stat.gov.kg)",
    },
    "WORLDBANK": {
        "name": "World Bank - World Development Indicators API v2 (JSON)",
        "url": "https://api.worldbank.org/v2/country/KGZ/indicator/{id}?format=json&date=2000:2025&per_page=200",
        "format": "json",
        "license": "CC BY 4.0",
    },
    "GEOBOUNDARIES": {
        "name": "geoBoundaries gbOpen KGZ ADM1 (GeoJSON, from OpenStreetMap)",
        "url": "https://www.geoboundaries.org/api/current/gbOpen/KGZ/ADM1/",
        "format": "geojson",
        "license": "ODbL 1.0",
    },
}

# ---------------------------------------------------------------- regions
# code, english name, russian name, type, regex on the Russian label
# (labels are normalised: lower case, all whitespace removed)
REGIONS = [
    ("BAT", "Batken oblast", "Баткенская область", "oblast", r"^баткенскаяобласть"),
    ("JAL", "Jalal-Abad oblast", "Джалал-Абадская область", "oblast", r"^джалал-аба[дт]скаяобласть"),
    ("ISS", "Issyk-Kul oblast", "Иссык-Кульская область", "oblast", r"^(иссык|ысык)-кульскаяобласть"),
    ("NAR", "Naryn oblast", "Нарынская область", "oblast", r"^нарынскаяобласть"),
    ("OSO", "Osh oblast", "Ошская область", "oblast", r"^ошскаяобласть"),
    ("TAL", "Talas oblast", "Таласская область", "oblast", r"^таласскаяобласть"),
    ("CHU", "Chui oblast", "Чуйская область", "oblast", r"^чуйскаяобласть"),
    ("BIS", "Bishkek city", "г. Бишкек", "city", r"^г\.бишкек"),
    ("OSC", "Osh city", "г. Ош", "city", r"^г\.ош\d*$"),
    ("KGZ", "Kyrgyz Republic", "Кыргызская Республика", "country", r"^(кыргызскаяреспублика|в[сc]его)"),  # "Вcего" in table 396 has a Latin "c"
]
REGION_CODES = [r[0] for r in REGIONS if r[0] != "KGZ"]

# geoBoundaries ADM1 polygons (ISO 3166-2 code) -> our oblast codes.
# Bishkek and Osh cities have no own polygon in this layer (they lie inside
# Chui / Osh oblast polygons), so the map shows them as points.
GEO_ISO_TO_CODE = {
    "KG-B": "BAT", "KG-J": "JAL", "KG-Y": "ISS", "KG-N": "NAR",
    "KG-O": "OSO", "KG-T": "TAL", "KG-C": "CHU",
}
CITY_POINTS = {"BIS": (42.8746, 74.5698), "OSC": (40.5283, 72.7985)}  # lat, lon

# English labels used by the NSC Open Data JSON (spelling varies between tables)
REGION_EN_PATTERNS = {
    "BAT": r"batken", "JAL": r"ja?lal|djalal", "ISS": r"[iy]s?syk|ysyk",
    "NAR": r"naryn", "OSO": r"osh oblast", "TAL": r"talas", "CHU": r"chu[iy]",
    "BIS": r"bishkek", "OSC": r"osh city", "KGZ": r"kyrgyz republic",
}

# Analysis window. Osh city is reported separately only from 2013
# (before that it was part of Osh oblast), so 2013 is the first comparable year.
YEAR_MIN, YEAR_MAX = 2013, 2024

# ---------------------------------------------------------------- indicators
# Regional indicators from NSC dynamic Excel series: one table, one region per row.
# key: (nsc_dynamic_id, english name, russian name, unit, category)
NSC_REGIONAL = {
    "poverty_rate":        (807,  "Poverty rate", "Уровень бедности", "%", "social"),
    "unemployment_rate":   (799,  "Unemployment rate", "Уровень безработицы", "%", "labour"),
    "grp_per_capita":      (744,  "GRP per capita (current prices)", "ВРП на душу населения", "thous. som", "economy"),
    "grp_total":           (743,  "GRP (current prices)", "Валовой региональный продукт", "mln som", "economy"),
    "avg_wage":            (446,  "Average monthly nominal wage", "Среднемесячная номинальная зарплата", "som", "labour"),
    "population":          (729,  "Resident population, start of year", "Численность постоянного населения на начало года", "thous. people", "demography"),
    "income_ratio":        (1115, "Regional money income vs national average", "Соотношение региональных денежных доходов к среднему по стране", "%", "social"),
    "investment_fixed":    (378,  "Investment in fixed capital", "Инвестиции в основной капитал", "mln som", "economy"),
    "fdi_inflow":          (396,  "Foreign direct investment inflow", "Поступление прямых иностранных инвестиций", "thous. USD", "economy"),
    "retail_turnover":     (1151, "Retail trade turnover", "Оборот розничной торговли", "mln som", "economy"),
    "housing_commissioned": (384, "Housing commissioned", "Ввод в действие жилых домов", "thous. m2", "infrastructure"),
    "crimes":              (821,  "Registered crimes", "Число зарегистрированных преступлений", "cases", "social"),
    "birth_rate":          (1293, "Crude birth rate", "Общий коэффициент рождаемости", "per 1000", "demography"),
    "death_rate":          (1294, "Crude death rate", "Общий коэффициент смертности", "per 1000", "demography"),
    "cpi_regional":        (457,  "Consumer price index (previous year = 100)", "Индекс потребительских цен (к предыдущему году)", "%", "prices"),
    "industrial_output":   (341,  "Industrial output", "Объем промышленной продукции", "mln som", "economy"),
    "hotels_restaurants":  (1156, "Hotel and restaurant services", "Объем услуг гостиниц и ресторанов", "mln som", "economy"),
    "new_jobs":            (934,  "New jobs created", "Число вновь созданных рабочих мест", "units", "labour"),
    "registered_unemployed": (451, "Registered unemployed", "Численность зарегистрированных безработных", "persons", "labour"),
}

# GRP by economic activity: one sheet per region (NSC dynamic series 1228).
NSC_GRP_SECTORS_ID = 1228
GRP_SECTORS = {  # english label prefix in the table -> short key
    "Agriculture": "agri",
    "Mining": "mining",
    "Manufacturing": "manuf",
    "Construction": "constr",
    "Trade": "trade",
    "Accommodation": "hospitality",
    "Transportation": "transport",
    "Information": "ict",
    "Financial": "finance",
    "Public administration": "public_admin",
}

# NSC Open Data JSON categories: used to cross-check the Excel values
# and to add one indicator that only exists there.
NSC_OPENDATA = {
    "poverty_rate_json": (120, "Poverty rate (Open Data API)", "Уровень бедности", "%"),
    "grp_per_capita_json": (28, "GRP per capita (Open Data API)", "ВРП на душу населения", "thous. som"),
    "electricity_access": (5766, "Share of population with access to electricity", "Доля населения с доступом к электроэнергии", "%"),
}

# National context from the World Bank API
WORLDBANK = {
    "remittances_gdp": ("BX.TRF.PWKR.DT.GD.ZS", "Personal remittances received, % of GDP", "%"),
    "inflation_cpi": ("FP.CPI.TOTL.ZG", "Inflation, consumer prices (annual %)", "%"),
    "usd_rate": ("PA.NUS.FCRF", "Official exchange rate, KGS per USD", "KGS/USD"),
    "gdp_growth": ("NY.GDP.MKTP.KD.ZG", "GDP growth (annual %)", "%"),
}
