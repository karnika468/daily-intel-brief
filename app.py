# ============================================================
# DAILY INTEL TERMINAL V2.1 (CONCISE EDITION - NO PASSWORD)
# ============================================================
import io, os, re, sys, json, time, sqlite3, hashlib, calendar
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlparse
from contextlib import contextmanager
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
import streamlit as st
import requests, feedparser, pandas as pd, plotly.express as px
from bs4 import BeautifulSoup
from google import genai
from gtts import gTTS

try:
    import psycopg
    from psycopg.rows import dict_row
    POSTGRES_AVAILABLE = True
except ImportError:
    POSTGRES_AVAILABLE = False

# ============================================================
# CONFIGURATION & UTILITIES
# ============================================================
IST = ZoneInfo("Asia/Kolkata")
COLLECT_ONLY = "--collect" in sys.argv
APP_VERSION = "2.1"
SQLITE_FILE = "daily_intel.db"

def setting(name, default=""):
    if os.environ.get(name): return os.environ[name]
    if COLLECT_ONLY: return default
    try: return st.secrets.get(name, default)
    except Exception: return default

def now(): return datetime.now(IST)
def timestamp(): return int(time.time())

def readable_date(val):
    if not val: return "Date unavailable"
    return datetime.fromtimestamp(int(val), tz=IST).strftime("%d %b %Y • %I:%M %p")

def safe_url(url):
    try:
        p = urlparse(url or "")
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False

def clean_text(text):
    return BeautifulSoup(text or "", "html.parser").get_text(" ", strip=True)

DATABASE_URL = setting("DATABASE_URL")
USE_POSTGRES = bool(DATABASE_URL and POSTGRES_AVAILABLE)

# ============================================================
# THEME & PAGE CONFIG
# ============================================================
if not COLLECT_ONLY:
    st.set_page_config(page_title="Daily Intel Terminal", page_icon="📡", layout="centered", initial_sidebar_state="collapsed")
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:wght@600;700&family=Noto+Sans+Tamil:wght@400;600&family=Plus+Jakarta+Sans:wght@400;600&family=Space+Grotesk:wght@600;700&display=swap');
    .stApp {
        background: radial-gradient(circle at 12% 0%, rgba(30,86,160,0.35), transparent 45%), radial-gradient(circle at 90% 8%, rgba(14,116,144,0.20), transparent 40%), linear-gradient(180deg, #071120, #091629, #060d18);
        color: #e8eef7;
    }
    [data-testid="stHeader"] { background: rgba(7,17,32,0.75); backdrop-filter: blur(12px); }
    [data-testid="stSidebar"] { background: #091629; }
    .block-container { max-width: 800px; padding: 4rem 1rem; }
    h1 { font-family: 'Fraunces', 'Noto Sans Tamil', serif !important; color: #f4f8ff !important; letter-spacing: -0.03em; }
    h2,h3,h4 { font-family: 'Space Grotesk', 'Noto Sans Tamil', sans-serif !important; color: #dbeafe !important; }
    p,li,label,.stMarkdown { font-family: 'Plus Jakarta Sans', 'Noto Sans Tamil', sans-serif !important; color: #e2e8f0; line-height: 1.65; }
    blockquote { background: rgba(14,165,233,0.12); border-left: 3px solid #38bdf8 !important; padding: 12px 16px !important; border-radius: 0 12px 12px 0; }
    [data-testid="stMetric"] { background: linear-gradient(135deg, rgba(18,42,73,0.95), rgba(11,27,48,0.95)); border: 1px solid rgba(56,189,248,0.20); border-radius: 16px; padding: 12px; }
    [data-testid="stMetricValue"] { color: #7dd3fc; font-family: 'Space Grotesk', sans-serif; }
    [data-testid="stExpander"], [data-testid="stForm"] { background: rgba(13,29,52,0.75); border: 1px solid rgba(56,189,248,0.18); border-radius: 14px; }
    .stButton>button { border-radius: 12px; min-height: 42px; font-weight: 600; }
    .stButton>button[kind="primary"] { background: linear-gradient(120deg, #0284c7, #2563eb); border: none; color: white; }
    a { color: #7dd3fc !important; }
    .terminal-banner { background: linear-gradient(130deg, rgba(14,116,144,0.20), rgba(37,99,235,0.15)); padding: 18px; border-radius: 18px; border: 1px solid rgba(56,189,248,0.24); margin-bottom: 12px; }
    .terminal-label { color: #7dd3fc; font-family: 'Space Grotesk', sans-serif; letter-spacing: 2px; font-size: 12px; font-weight: 700; }
    .terminal-subtitle { color: #94a3b8; font-size: 13px; margin-top: 6px; }
    </style>
    """, unsafe_allow_html=True)

# ============================================================
# DOMAINS, CLASSIFICATION & RULES
# ============================================================
ICONS = {"Politics": "🏛️", "Technology": "💻", "Entertainment": "🎬", "Fashion": "👗", "Business": "💰", "Science": "🌐"}
COLORS = {"Politics": "#818cf8", "Technology": "#38bdf8", "Entertainment": "#c084fc", "Fashion": "#f472b6", "Business": "#34d399", "Science": "#fbbf24"}
REGIONS = ["World", "USA", "India", "Tamil Nadu"]
DEFAULT_WEIGHTS = {"Politics": 90, "Technology": 100, "Entertainment": 75, "Fashion": 70, "Business": 80, "Science": 60}

RULES = {
    "Politics": {
        "Indian Politics": "modi|bjp|rahul gandhi|lok sabha|rajya sabha",
        "Tamil Nadu Politics": "dmk|aiadmk|stalin|திமுக|அதிமுக|ஸ்டாலின்",
        "US Politics": "white house|us president|senate|us congress",
        "European Politics": "european parliament|european commission",
        "Geopolitics": "geopolitics|diplomacy|sanctions|foreign policy",
        "Elections": "election|elections|voting|polls|தேர்தல்",
        "Wars and Conflicts": "war|ceasefire|conflict|invasion|airstrike",
        "Judiciary": "supreme court|high court|judgment|verdict",
        "Government Policy": "government|minister|legislation|policy|அரசு",
        "International Organizations": "united nations|nato|brics|g20|european union",
        "Defense": "defence|defense|navy|air force|military",
        "Infrastructure": "infrastructure|metro rail|public transport",
        "Education Policy": "education policy|school education|ugc",
        "Political History": "independence movement|constitution"
    },
    "Technology": {
        "Semiconductors": "semiconductor|semiconductors|chip|chips|tsmc|asml|intel|nvidia|amd|qualcomm|wafer|foundry|fab|transistor|lithography",
        "VLSI and ASIC": "vlsi|asic|eda|verilog|rtl|chip design",
        "Embedded Systems": "embedded systems|stm32|esp32|arduino|microcontroller",
        "FPGA": "fpga|xilinx|programmable logic",
        "Electronics Manufacturing": "osat|electronics manufacturing|advanced packaging|meity",
        "Artificial Intelligence": "artificial intelligence|ai|openai|chatgpt|gemini|anthropic|llm",
        "Machine Learning": "machine learning|deep learning|neural network",
        "Consumer Electronics": "smartphone|iphone|android|laptop|tablet|headphones",
        "Computer Architecture": "risc-v|cpu|gpu|processor|accelerator",
        "Telecommunications": "5g|6g|telecom|wireless|broadband",
        "Robotics": "robot|robotics|humanoid|automation",
        "Space Technology": "isro|nasa|spacex|satellite|rocket|chandrayaan",
        "Electric Vehicles": "electric vehicle|ev|tesla|battery",
        "Software": "software|operating system|linux|windows",
        "Big Tech": "apple|google|microsoft|amazon|meta",
        "Cybersecurity News": "cybersecurity|data breach|privacy|security update",
        "Quantum Technology": "quantum computing|quantum technology",
        "Startups": "startup|startups|venture capital",
        "Engineering Research": "ieee|engineering research|research paper",
        "Tamil Nadu Industry": "sriperumbudur|hosur|tamil nadu electronics"
    },
    "Entertainment": {
        "Kollywood": "kollywood|tamil cinema|tamil film|rajinikanth|kamal haasan|சினிமா|திரைப்படம்",
        "Bollywood": "bollywood|hindi cinema|shah rukh khan",
        "Hollywood": "hollywood|warner bros|marvel studios",
        "Tollywood": "tollywood|telugu cinema|telugu film",
        "Malayalam Cinema": "mollywood|malayalam cinema|malayalam film",
        "International Cinema": "international cinema|world cinema",
        "OTT and Streaming": "netflix|prime video|hotstar|ott|streaming",
        "Box Office": "box office|box-office|opening weekend",
        "Upcoming Movies": "movie|film|trailer|teaser|cinema",
        "Music": "music|concert|album|singer|இசை",
        "Celebrities": "celebrity|actor|actress|நடிகர்|நடிகை",
        "Awards": "oscars|grammy|academy awards|cannes",
        "Anime": "anime|manga|crunchyroll",
        "Gaming": "gaming|video game|playstation|xbox|nintendo",
        "Television": "television|tv series|reality show",
        "Books": "novel|literature|book release",
        "Pop Culture": "pop culture|viral trend"
    },
    "Fashion": {
        "Luxury Fashion": "gucci|prada|dior|chanel|louis vuitton|hermes|lvmh|kering",
        "Streetwear": "streetwear|street style|off-white",
        "Sneakers": "sneaker|sneakers|nike|adidas|air jordan",
        "Fashion Weeks": "fashion week|runway|couture|fashion show",
        "Menswear": "menswear|men's fashion|mens fashion|tailoring",
        "Womenswear": "womenswear|women's fashion|gown",
        "Watches": "rolex|wristwatch|luxury watch|patek philippe",
        "Fragrances": "fragrance|perfume|cologne",
        "Beauty and Grooming": "skincare|cosmetics|grooming|makeup",
        "Accessories": "handbag|jewellery|jewelry|sunglasses",
        "Indian Fashion": "saree|lehenga|indian fashion|sabyasachi",
        "Fashion Business": "fashion|apparel|textile|garment|designer",
        "Sustainable Fashion": "sustainable fashion|ethical fashion",
        "Celebrity Fashion": "red carpet|celebrity fashion",
        "Fashion Technology": "digital fashion|smart clothing"
    },
    "Business": {
        "Indian Economy": "indian economy|rbi|reserve bank of india",
        "US Economy": "federal reserve|us economy",
        "Stock Markets": "stock market|nifty|sensex|nasdaq|shares",
        "Global Economy": "gdp|inflation|recession|economic growth",
        "Trade and Tariffs": "tariff|tariffs|trade war|supply chain",
        "Corporate Finance": "earnings|revenue|merger|acquisition",
        "Banking": "banking|interest rate|monetary policy",
        "Government Budgets": "budget|taxation|fiscal deficit",
        "Manufacturing": "manufacturing|industrial output",
        "Investments": "investment|investor|fdi"
    },
    "Science": {
        "Scientific Discoveries": "scientists|discovery|breakthrough",
        "Climate": "climate|global warming|emissions",
        "Energy": "renewable energy|solar energy|nuclear fusion",
        "Psychology": "psychology|mental health",
        "Neuroscience": "neuroscience|brain|cognition",
        "Materials Science": "graphene|superconductor|materials science",
        "History": "archaeology|ancient civilization",
        "Astronomy": "galaxy|black hole|universe|telescope",
        "Environment": "environment|biodiversity|conservation",
        "Major Events": "earthquake|cyclone|flood|natural disaster",
        "Education": "university|college|student"
    }
}

COMPILED_RULES = []
for dom, sub_dict in RULES.items():
    for sub, raw in sub_dict.items():
        patterns = []
        for term in raw.split("|"):
            term = term.strip()
            expr = re.escape(term) if any(ord(c) > 127 for c in term) else rf"(?<!\w){re.escape(term)}(?!\w)"
            patterns.append(re.compile(expr, re.I))
        COMPILED_RULES.append((dom, sub, patterns))

def classify(title, summary, fallback):
    best_dom, best_sub, best_score = fallback, "General", 1
    for dom, sub, patterns in COMPILED_RULES:
        score = 1 if dom == fallback else 0
        for pat in patterns:
            if pat.search(title): score += 4
            elif pat.search(summary): score += 1
        if score > best_score:
            best_dom, best_sub, best_score = dom, sub, score
    return best_dom, best_sub

# ============================================================
# RSS FEED SOURCES
# ============================================================
SOURCES = []
def add_src(name, url, domain, region="World", lang="en"):
    SOURCES.append({"name": name, "url": url, "domain": domain, "region": region, "lang": lang})

def add_google_src(name, query, domain, region="World", lang="en"):
    gl = "IN" if region in ("India", "Tamil Nadu") else "US"
    params = {"q": f"({query}) when:7d", "hl": f"{lang}-{gl}", "gl": gl, "ceid": f"{gl}:{lang}"}
    add_src(name, "https://news.google.com/rss/search?" + urlencode(params), domain, region, lang)

DIRECT_FEEDS = [
    ("Semiconductor Engineering", "https://semiengineering.com/feed/", "Technology", "World"),
    ("SemiWiki", "https://semiwiki.com/feed/", "Technology", "World"),
    ("EE Times Asia", "https://www.eetasia.com/feed/", "Technology", "World"),
    ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss", "Technology", "USA"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "Technology", "USA"),
    ("arXiv Hardware", "https://rss.arxiv.org/rss/cs.AR", "Technology", "World"),
    ("Hacker News", "https://news.ycombinator.com/rss", "Technology", "USA"),
    ("TechCrunch", "https://techcrunch.com/feed/", "Technology", "World"),
    ("The Verge", "https://www.theverge.com/rss/index.xml", "Technology", "World"),
    ("Engadget", "https://www.engadget.com/rss.xml", "Technology", "World"),
    ("BusinessLine Tech", "https://www.thehindubusinessline.com/info-tech/feeder/default.rss", "Technology", "India"),
    ("The Hindu Tech", "https://www.thehindu.com/sci-tech/feeder/default.rss", "Technology", "India"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "Politics", "World"),
    ("Guardian World", "https://www.theguardian.com/world/rss", "Politics", "World"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "Politics", "World"),
    ("DW", "https://rss.dw.com/rdf/rss-en-all", "Politics", "World"),
    ("NPR World", "https://feeds.npr.org/1004/rss.xml", "Politics", "World"),
    ("NPR US", "https://feeds.npr.org/1001/rss.xml", "Politics", "USA"),
    ("The Hindu National", "https://www.thehindu.com/news/national/feeder/default.rss", "Politics", "India"),
    ("PIB India", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1", "Politics", "India"),
    ("The Hindu TN", "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss", "Politics", "Tamil Nadu"),
    ("The Hindu Chennai", "https://www.thehindu.com/news/cities/chennai/feeder/default.rss", "Politics", "Tamil Nadu"),
    ("Variety", "https://variety.com/feed/", "Entertainment", "World"),
    ("Deadline", "https://deadline.com/feed/", "Entertainment", "World"),
    ("Billboard", "https://www.billboard.com/feed/", "Entertainment", "World"),
    ("The Hindu Cinema", "https://www.thehindu.com/entertainment/feeder/default.rss", "Entertainment", "India"),
    ("Business of Fashion", "https://www.businessoffashion.com/feed", "Fashion", "World"),
    ("Fashionista", "https://fashionista.com/.rss/full/", "Fashion", "World"),
    ("Hypebeast", "https://hypebeast.com/feed", "Fashion", "World"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "Business", "World"),
    ("BusinessLine Economy", "https://www.thehindubusinessline.com/economy/feeder/default.rss", "Business", "India"),
    ("Business Standard", "https://www.business-standard.com/rss/economy-policy-102.rss", "Business", "India"),
    ("ScienceDaily", "https://www.sciencedaily.com/rss/all.xml", "Science", "World")
]
for f in DIRECT_FEEDS: add_src(*f)

GOOGLE_FEEDS = [
    ("TN Electronics", '"Tamil Nadu" (semiconductor OR electronics OR OSAT)', "Technology", "Tamil Nadu"),
    ("India Semiconductor Radar", "India (semiconductor OR OSAT OR MeitY)", "Technology", "India"),
    ("ECE Research Radar", "VLSI OR FPGA OR embedded systems", "Technology", "World"),
    ("AI Radar", "artificial intelligence OR OpenAI OR Gemini", "Technology", "World"),
    ("Space Radar", "ISRO OR NASA OR SpaceX", "Technology", "World"),
    ("Tamil Cinema", "Kollywood OR Tamil cinema", "Entertainment", "Tamil Nadu"),
    ("Bollywood Radar", "Bollywood OR Hindi cinema", "Entertainment", "India"),
    ("OTT Radar", "Netflix OR OTT releases OR Prime Video", "Entertainment", "India"),
    ("Gaming Radar", "video game release OR gaming industry", "Entertainment", "World"),
    ("Luxury Fashion", "luxury fashion OR Gucci OR Dior", "Fashion", "World"),
    ("Sneaker Releases", "sneaker releases OR streetwear", "Fashion", "World"),
    ("Watches Radar", "luxury watches OR Rolex", "Fashion", "World"),
    ("Indian Economy Radar", "India economy OR RBI OR GDP", "Business", "India"),
    ("US Economy Radar", "US economy OR Federal Reserve OR tariffs", "Business", "USA")
]
for gf in GOOGLE_FEEDS: add_google_src(*gf)
add_google_src("Tamil Vernacular News", "தமிழ்நாடு", "Politics", "Tamil Nadu", "ta")
add_google_src("Tamil Cinema News", "தமிழ் சினிமா OR திரைப்படம்", "Entertainment", "Tamil Nadu", "ta")

# ============================================================
# DATABASE ENGINE
# ============================================================
def sql_format(q): return q.replace("?", "%s") if USE_POSTGRES else q

@contextmanager
def database():
    if USE_POSTGRES:
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=15, sslmode="require", prepare_threshold=None)
    else:
        conn = sqlite3.connect(SQLITE_FILE, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def db(query, params=(), fetch=False):
    with database() as conn:
        cur = conn.cursor()
        cur.execute(sql_format(query), params)
        if fetch: return [dict(r) for r in cur.fetchall()]

def bulk(query, rows):
    if not rows: return
    with database() as conn:
        cur = conn.cursor()
        cur.executemany(sql_format(query), rows)

def initialize_db():
    id_t = "BIGSERIAL PRIMARY KEY" if USE_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        f"CREATE TABLE IF NOT EXISTS dit_articles (id {id_t}, url TEXT UNIQUE NOT NULL, title TEXT NOT NULL, summary TEXT, domain TEXT, subdomain TEXT, region TEXT, outlet TEXT, lang TEXT, published_at BIGINT, collected_at BIGINT)",
        f"CREATE TABLE IF NOT EXISTS dit_events (id {id_t}, title TEXT UNIQUE NOT NULL, domain TEXT, subdomain TEXT, event_date TEXT, description TEXT, reference_url TEXT, keywords TEXT, created_at BIGINT)",
        "CREATE TABLE IF NOT EXISTS dit_bookmarks (article_id BIGINT PRIMARY KEY, created_at BIGINT)",
        "CREATE TABLE IF NOT EXISTS dit_watchlist (keyword TEXT PRIMARY KEY, created_at BIGINT)",
        "CREATE TABLE IF NOT EXISTS dit_preferences (pref_key TEXT PRIMARY KEY, pref_value TEXT)",
        "CREATE TABLE IF NOT EXISTS dit_history (article_id BIGINT PRIMARY KEY, viewed_at BIGINT)",
        f"CREATE TABLE IF NOT EXISTS dit_briefs (id {id_t}, cache_key TEXT UNIQUE NOT NULL, brief_type TEXT, language TEXT, timeframe TEXT, content TEXT, source_snapshot TEXT, created_at BIGINT)",
        "CREATE TABLE IF NOT EXISTS dit_feed_health (outlet TEXT PRIMARY KEY, status TEXT, article_count INTEGER, checked_at BIGINT)",
        "CREATE INDEX IF NOT EXISTS dit_article_date_idx ON dit_articles(published_at)",
        "CREATE INDEX IF NOT EXISTS dit_article_domain_idx ON dit_articles(domain, subdomain)"
    ]
    with database() as conn:
        cur = conn.cursor()
        for stmt in statements: cur.execute(stmt)
        if USE_POSTGRES:
            for tbl in ["dit_articles", "dit_events", "dit_bookmarks", "dit_watchlist", "dit_preferences", "dit_history", "dit_briefs", "dit_feed_health"]:
                cur.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")

HISTORICAL_EVENTS = [
    ("Indian Independence", "Politics", "Indian Politics", "1947-08-15", "India became independent from British rule.", "Indian_Independence_Act_1947", "Indian independence,British India"),
    ("Indian Constitution Takes Effect", "Politics", "Indian Politics", "1950-01-26", "India became a republic when its Constitution took effect.", "Constitution_of_India", "Indian Constitution,Republic Day"),
    ("Formation of the United Nations", "Politics", "International Organizations", "1945-10-24", "The UN Charter entered into force.", "United_Nations", "United Nations,UN Charter"),
    ("Formation of NATO", "Politics", "International Organizations", "1949-04-04", "The North Atlantic Treaty was signed.", "North_Atlantic_Treaty", "NATO,North Atlantic Treaty"),
    ("Fall of the Berlin Wall", "Politics", "Geopolitics", "1989-11-09", "The opening of the Berlin Wall marked a Cold War turning point.", "Fall_of_the_Berlin_Wall", "Berlin Wall,Cold War"),
    ("Dissolution of the Soviet Union", "Politics", "Geopolitics", "1991-12-26", "The Soviet Union formally ceased to exist.", "Dissolution_of_the_Soviet_Union", "Soviet Union,USSR"),
    ("Sputnik 1 Launch", "Technology", "Space Technology", "1957-10-04", "The first artificial Earth satellite was launched.", "Sputnik_1", "Sputnik,satellite"),
    ("Apollo 11 Moon Landing", "Technology", "Space Technology", "1969-07-20", "Apollo 11 achieved the first crewed lunar landing.", "Apollo_11", "Apollo 11,Moon landing"),
    ("Intel 4004 Introduction", "Technology", "Semiconductors", "1971-11-15", "Intel introduced its first commercial microprocessor.", "Intel_4004", "Intel 4004,microprocessor"),
    ("First iPhone Announcement", "Technology", "Consumer Electronics", "2007-01-09", "Apple introduced the original iPhone.", "IPhone_(1st_generation)", "iPhone,Apple"),
    ("AlphaGo Defeats Lee Sedol", "Technology", "Artificial Intelligence", "2016-03-15", "AlphaGo won its historic Go match 4-1.", "AlphaGo_versus_Lee_Sedol", "AlphaGo,DeepMind"),
    ("India Semiconductor Programme", "Technology", "Semiconductors", "2021-12-15", "India approved ₹76,000 cr incentive scheme for semiconductor fabs & OSAT.", "Semiconductor_industry_in_India", "India Semiconductor Mission,OSAT"),
    ("US CHIPS and Science Act", "Technology", "Semiconductors", "2022-08-09", "US enacted legislation funding domestic semiconductor manufacturing.", "CHIPS_and_Science_Act", "CHIPS Act,semiconductor"),
    ("ChatGPT Public Launch", "Technology", "Artificial Intelligence", "2022-11-30", "OpenAI introduced ChatGPT publicly.", "ChatGPT", "ChatGPT,OpenAI"),
    ("Chandrayaan-3 Moon Landing", "Technology", "Space Technology", "2023-08-23", "India achieved soft landing near lunar south pole.", "Chandrayaan-3", "Chandrayaan,ISRO"),
    ("EU AI Act Enters into Force", "Technology", "Artificial Intelligence", "2024-08-01", "The EU AI Act came into force.", "Artificial_Intelligence_Act", "AI Act,regulation"),
    ("Release of Alam Ara", "Entertainment", "Bollywood", "1931-03-14", "India's first sound motion picture released.", "Alam_Ara", "Indian cinema,Alam Ara"),
    ("First YouTube Video", "Entertainment", "OTT and Streaming", "2005-04-23", "First video uploaded to YouTube.", "Me_at_the_zoo", "YouTube,video"),
    ("Dior New Look Collection", "Fashion", "Luxury Fashion", "1947-02-12", "Christian Dior presented his revolutionary first collection.", "New_Look_(fashion)", "Christian Dior,New Look"),
    ("Indian Economic Liberalisation", "Business", "Indian Economy", "1991-07-24", "Major reforms opened up the Indian economy.", "Economic_liberalisation_in_India", "Indian economy,liberalisation"),
    ("Introduction of GST in India", "Business", "Indian Economy", "2017-07-01", "India implemented nationwide Goods and Services Tax.", "Goods_and_Services_Tax_(India)", "GST,taxation"),
    ("James Webb Space Telescope Launch", "Science", "Astronomy", "2021-12-25", "JWST launched into orbit.", "James_Webb_Space_Telescope", "James Webb,JWST")
]

def seed_events():
    records = [(t, d, sub, day, desc, f"https://en.wikipedia.org/wiki/{w}", kw, timestamp()) for t, d, sub, day, desc, w, kw in HISTORICAL_EVENTS]
    bulk("INSERT INTO dit_events(title, domain, subdomain, event_date, description, reference_url, keywords, created_at) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(title) DO NOTHING", records)

def get_events(): return db("SELECT * FROM dit_events ORDER BY event_date DESC", fetch=True)

# ============================================================
# NEWS INGESTION & SEARCH
# ============================================================
def fetch_feed(src):
    items = []
    try:
        res = requests.get(src["url"], timeout=(5, 15), headers={"User-Agent": "DailyIntelTerminal/2.1"})
        res.raise_for_status()
        feed = feedparser.parse(res.content)
        for entry in feed.entries[:12]:
            title = clean_text(entry.get("title", ""))
            url = entry.get("link", "").strip()
            if not title or not safe_url(url): continue
            summary = clean_text(entry.get("summary", ""))[:550]
            domain, subdomain = classify(title, summary, src["domain"])
            published = entry.get("published_parsed")
            published_at = int(calendar.timegm(published)) if published else None
            pub = entry.get("source", {}).get("title") or src["name"]
            items.append((url, title, summary, domain, subdomain, src["region"], pub, src["lang"], published_at, timestamp()))
        return src["name"], ("OK" if items else "Empty feed"), items
    except Exception as e:
        return src["name"], type(e).__name__, []

def collect_news():
    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch_feed, SOURCES))
    unique, health = {}, []
    for outlet, status, items in results:
        health.append((outlet, status, len(items), timestamp()))
        for it in items: unique.setdefault(it[0], it)
    bulk("""
        INSERT INTO dit_articles(url, title, summary, domain, subdomain, region, outlet, lang, published_at, collected_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(url) DO UPDATE SET title = excluded.title, summary = excluded.summary, domain = excluded.domain, subdomain = excluded.subdomain, published_at = COALESCE(excluded.published_at, dit_articles.published_at)
    """, list(unique.values()))
    bulk("""
        INSERT INTO dit_feed_health(outlet, status, article_count, checked_at) VALUES (?,?,?,?)
        ON CONFLICT(outlet) DO UPDATE SET status = excluded.status, article_count = excluded.article_count, checked_at = excluded.checked_at
    """, health)
    return {"articles": len(unique), "working": sum(s == "OK" for _, s, _ in results), "total": len(results), "updated": timestamp()}

def get_articles(days=None, domain="All", subdomain="All", region="All", search="", start=None, end=None, limit=2000):
    conds, params = [], []
    if start and end:
        first = datetime.combine(start, datetime.min.time(), tzinfo=IST)
        last = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=IST)
        conds.append("published_at >= ? AND published_at < ?")
        params.extend([int(first.timestamp()), int(last.timestamp())])
    elif days is not None:
        first = now().replace(hour=0, minute=0, second=0, microsecond=0) if days == 1 else now() - timedelta(days=days)
        conds.append("published_at >= ? AND published_at <= ?")
        params.extend([int(first.timestamp()), timestamp()])
    for col, val in [("domain", domain), ("subdomain", subdomain), ("region", region)]:
        if val != "All":
            conds.append(f"{col} = ?")
            params.append(val)
    if search.strip():
        term = f"%{search.strip().lower()}%"
        conds.append("(LOWER(title) LIKE ? OR LOWER(summary) LIKE ? OR LOWER(outlet) LIKE ? OR LOWER(subdomain) LIKE ?)")
        params.extend([term] * 4)
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    params.append(limit)
    return db(f"SELECT * FROM dit_articles {where} ORDER BY COALESCE(published_at, collected_at) DESC LIMIT ?", tuple(params), fetch=True)

def related_articles(keywords):
    terms = [w.strip().lower() for w in keywords.split(",") if w.strip()][:12]
    if not terms: return []
    conds, params = [], []
    for t in terms:
        conds.append("(LOWER(title) LIKE ? OR LOWER(summary) LIKE ?)")
        params.extend([f"%{t}%", f"%{t}%"])
    return db(f"SELECT * FROM dit_articles WHERE {' OR '.join(conds)} ORDER BY COALESCE(published_at, collected_at) DESC LIMIT 50", tuple(params), fetch=True)

# ============================================================
# PERSONALIZATION & CLUSTERING
# ============================================================
def get_preferences():
    return {r["pref_key"]: json.loads(r["pref_value"]) for r in db("SELECT * FROM dit_preferences", fetch=True)}

def save_preference(k, v):
    db("INSERT INTO dit_preferences(pref_key, pref_value) VALUES (?,?) ON CONFLICT(pref_key) DO UPDATE SET pref_value = excluded.pref_value", (k, json.dumps(v, ensure_ascii=False)))

def rank_articles(items, pref, watch):
    w = pref.get("weights", DEFAULT_WEIGHTS)
    regs = pref.get("regions", REGIONS)
    interests = pref.get("interests", [])
    out = []
    for orig in items:
        a = orig.copy()
        score = w.get(a["domain"], 50) * 0.35
        age = max(0, (timestamp() - (a["published_at"] or a["collected_at"])) / 3600)
        score += 25 / (1 + age / 24)
        if a["region"] in regs: score += 10
        if a["subdomain"] in interests: score += 15
        text = f"{a['title']} {a['summary'] or ''}".casefold()
        if any(k.casefold() in text for k in watch): score += 15
        a["score"] = score
        out.append(a)
    return sorted(out, key=lambda x: x["score"], reverse=True)

def cluster_articles(items):
    clusters = []
    for a in items:
        t = a["title"].casefold()
        m = next((c for c in clusters if c["domain"] == a["domain"] and SequenceMatcher(None, t, c["title"].casefold()).ratio() >= 0.84), None)
        if m: m["sources"].append(a)
        else:
            c = a.copy()
            c["sources"] = [a]
            clusters.append(c)
    return clusters

# ============================================================
# GEMINI AI & AUDIO
# ============================================================
def generate_text(prompt):
    key = setting("GEMINI_API_KEY")
    if not key: raise RuntimeError("Add GEMINI_API_KEY in Streamlit Secrets.")
    client = genai.Client(api_key=key)
    models = [setting("GEMINI_MODEL")] if setting("GEMINI_MODEL") else []
    try:
        for m in client.models.list():
            n = (m.name or "").replace("models/", "")
            acts = getattr(m, "supported_actions", []) or []
            if "flash" in n and "generateContent" in acts and not any(x in n for x in ["image", "audio", "live", "tts"]):
                models.append(n)
    except Exception: pass
    models = list(dict.fromkeys(models))[:4]
    if not models: raise RuntimeError("No available Gemini model found. Check GEMINI_API_KEY.")
    for mod in models:
        try:
            res = client.models.generate_content(model=mod, contents=prompt)
            if res.text: return res.text, mod
        except Exception as e:
            if "429" in str(e): raise RuntimeError("Gemini quota reached. Try again later.") from None
            continue
    raise RuntimeError("Gemini is temporarily unavailable.")

def build_corpus(items):
    clusters = cluster_articles(items[:150])
    buckets = {d: [] for d in RULES}
    for it in clusters:
        if it["domain"] in buckets: buckets[it["domain"]].append(it)
    selected = []
    while len(selected) < 30:
        added = False
        for d in buckets:
            if buckets[d]: selected.append(buckets[d].pop(0)); added = True
            if len(selected) >= 30: break
        if not added: break
    lines, snap = [], []
    for i, it in enumerate(selected, 1):
        lines.append(f"[{i}] {it['domain']} | {it['subdomain']} | {it['region']} | {it['outlet']}\nDate: {readable_date(it['published_at'])}\nHeadline: {it['title']}\nDetails: {(it['summary'] or '')[:450]}")
        snap.append({"number": i, "title": it["title"], "url": it["url"], "outlet": it["outlet"], "sources": [{"title": s["title"], "url": s["url"], "outlet": s["outlet"]} for s in it["sources"]]})
    return "\n\n".join(lines), snap

def generate_brief(items, lang, mode, timeframe, detail):
    corpus, snap = build_corpus(items)
    if not corpus: raise RuntimeError("No articles available for this selection.")
    modes = {
        "Narrative Brief": "Create an editorial briefing with sections: Semiconductors & Tech, Politics, Business, Entertainment, Fashion, Science. Cite sources like [1].",
        "Podcast": "Create a conversational 220-300 word podcast transcript. No markdown, URLs, or brackets.",
        "Cross-Sector Map": "Identify supported relationships between politics, business, semiconductors, entertainment and fashion. Cite sources."
    }
    prompt = f"Editorial assistant for an ECE student in Tamil Nadu. Language: {lang}, Timeframe: {timeframe}, Detail: {detail}. Use natural Tamil when selected. Preserve engineering acronyms. Use ONLY reference data.\n{modes[mode]}\nREFERENCE:\n{corpus}"
    ckey = hashlib.sha256((prompt + json.dumps(snap, ensure_ascii=False)).encode()).hexdigest()
    cached = db("SELECT content, source_snapshot FROM dit_briefs WHERE cache_key = ?", (ckey,), fetch=True)
    if cached: return {"text": cached[0]["content"], "snapshot": json.loads(cached[0]["source_snapshot"]), "model": "Saved briefing", "corpus": corpus}
    text, model = generate_text(prompt)
    db("INSERT INTO dit_briefs(cache_key, brief_type, language, timeframe, content, source_snapshot, created_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(cache_key) DO NOTHING", (ckey, mode, lang, timeframe, text, json.dumps(snap, ensure_ascii=False), timestamp()))
    return {"text": text, "snapshot": snap, "model": model, "corpus": corpus}

def generate_audio(text, lang):
    clean = re.sub(r"[*_#>`\[\]]", "", text)
    buf = io.BytesIO()
    gTTS(text=clean, lang="ta" if lang == "Tamil" else "en", tld="co.in", slow=False, timeout=20).write_to_fp(buf)
    return buf.getvalue()

# ============================================================
# BACKGROUND CRON / APP SETUP
# ============================================================
if COLLECT_ONLY:
    if not USE_POSTGRES: raise RuntimeError("Background collection requires DATABASE_URL and psycopg.")
    initialize_db(); seed_events()
    res = collect_news(); print(json.dumps(res, indent=2))
    if not res["working"]: raise RuntimeError("All feeds failed.")
    sys.exit(0)

@st.cache_resource
def setup():
    initialize_db()
    seed_events()
    return True

try:
    setup()
except Exception as error:
    clean_err = re.sub(r':([^:@]+)@', ':***@', str(error))
    st.error("Database connection failed.")
    st.code(f"Error Type: {type(error).__name__}\nDetails: {clean_err}")
    st.write(f"PostgreSQL active: `{USE_POSTGRES}` | Driver installed: `{POSTGRES_AVAILABLE}` | URL set: `{bool(DATABASE_URL)}`")
    st.stop()

@st.cache_data(ttl=3600, show_spinner=False)
def refresh_news(): return collect_news()

try:
    with st.spinner("Synchronizing intelligence feeds..."): collection = refresh_news()
except Exception:
    collection = None
    st.warning("Live feed refresh unavailable. Showing local archives.")

SHARED_PERSONAL_DATA = str(setting("SHARED_PERSONAL_DATA", "false")).lower() == "true"
if "preferences" not in st.session_state: st.session_state.preferences = get_preferences() if SHARED_PERSONAL_DATA else {}
if "watchlist" not in st.session_state: st.session_state.watchlist = [r["keyword"] for r in db("SELECT keyword FROM dit_watchlist", fetch=True)] if SHARED_PERSONAL_DATA else []
if "bookmarks" not in st.session_state: st.session_state.bookmarks = {r["article_id"] for r in db("SELECT article_id FROM dit_bookmarks", fetch=True)} if SHARED_PERSONAL_DATA else set()
if "history" not in st.session_state: st.session_state.history = [r["article_id"] for r in db("SELECT article_id FROM dit_history ORDER BY viewed_at DESC", fetch=True)] if SHARED_PERSONAL_DATA else []

pref = st.session_state.preferences
watchlist = st.session_state.watchlist
bookmarks = st.session_state.bookmarks
history = st.session_state.history
stats = db("SELECT (SELECT COUNT(*) FROM dit_articles) AS articles, (SELECT COUNT(*) FROM dit_events) AS events, (SELECT COUNT(*) FROM dit_briefs) AS briefs", fetch=True)[0]

# ============================================================
# UI HELPERS
# ============================================================
def follow(kw):
    kw = kw.strip()
    if kw and kw not in watchlist:
        watchlist.append(kw)
        if SHARED_PERSONAL_DATA: db("INSERT INTO dit_watchlist(keyword, created_at) VALUES (?,?) ON CONFLICT(keyword) DO NOTHING", (kw, timestamp()))

def article_card(item, prefix):
    icon = ICONS.get(item["domain"], "📰")
    aid = item["id"]
    saved = aid in bookmarks
    with st.container(border=True):
        st.caption(f"{icon} {item['domain']} • {item['subdomain']} • {item['region']}")
        st.subheader(item["title"])
        st.caption(f"{item['outlet']} • {readable_date(item['published_at'])}")
        if item.get("summary"): st.write(item["summary"][:350] + ("..." if len(item["summary"]) > 350 else ""))
        c1, c2, c3 = st.columns([3, 1, 1])
        if safe_url(item["url"]): c1.link_button("Read ↗", item["url"], use_container_width=True)
        if c2.button("🔖" if saved else "♡", key=f"{prefix}_s_{aid}", use_container_width=True):
            if saved:
                bookmarks.discard(aid)
                if SHARED_PERSONAL_DATA: db("DELETE FROM dit_bookmarks WHERE article_id = ?", (aid,))
            else:
                bookmarks.add(aid)
                if SHARED_PERSONAL_DATA: db("INSERT INTO dit_bookmarks(article_id, created_at) VALUES (?,?) ON CONFLICT(article_id) DO NOTHING", (aid, timestamp()))
            st.rerun()
        if c3.button("✓", key=f"{prefix}_r_{aid}", help="Mark as read", use_container_width=True):
            if aid in history: history.remove(aid)
            history.insert(0, aid)
            if SHARED_PERSONAL_DATA: db("INSERT INTO dit_history(article_id, viewed_at) VALUES (?,?) ON CONFLICT(article_id) DO UPDATE SET viewed_at = excluded.viewed_at", (aid, timestamp()))
            st.toast("Marked as read")

def article_list(items, prefix, size=10):
    if not items: return st.info("No matching reports found.")
    pages = (len(items) + size - 1) // size
    p = st.selectbox("Page", range(1, pages + 1), key=f"{prefix}_page") if pages > 1 else 1
    start = (p - 1) * size
    for it in items[start:start + size]: article_card(it, prefix)

def articles_by_ids(ids):
    ids = list(ids)[:500]
    if not ids: return []
    rows = db(f"SELECT * FROM dit_articles WHERE id IN ({','.join('?' for _ in ids)})", tuple(ids), fetch=True)
    lookup = {r["id"]: r for r in rows}
    return [lookup[i] for i in ids if i in lookup]

# ============================================================
# MAIN NAVIGATION & TIMEFRAME
# ============================================================
st.title("📡 Daily Intel Terminal")
st.caption(f"{now().strftime('%A, %d %B %Y')} • Personal Intelligence & Knowledge")
st.markdown('<div class="terminal-banner"><div class="terminal-label">DISCOVER • UNDERSTAND • CONNECT</div><div class="terminal-subtitle">Technology · Politics · Entertainment · Fashion · Business · Science</div></div>', unsafe_allow_html=True)

NAV = ["🏠 Dashboard", "📰 News Explorer", "✨ Narrative Brief", "🎧 Podcast", "📚 Knowledge Vault", "📅 Event Timeline", "🔗 Cross-Sector Map", "🔍 Deep Search", "⭐ Watchlist", "🔖 Bookmarks", "🕒 Reading History", "🗃️ Brief Archive", "📊 Analytics", "⚙️ Preferences", "🛠️ System"]
view = st.selectbox("Navigation", NAV, label_visibility="collapsed")

timeframe = st.pills("Time Horizon", ["Today", "7 Days", "30 Days", "90 Days", "1 Year", "Archive", "Custom"], default="Today", label_visibility="collapsed") or "Today"
TIME_MAP = {"Today": 1, "7 Days": 7, "30 Days": 30, "90 Days": 90, "1 Year": 365, "Archive": None, "Custom": None}
filters = {"days": TIME_MAP[timeframe]}
timeframe_label = timeframe

if timeframe == "Custom":
    c1, c2 = st.columns(2)
    start = c1.date_input("Start Date", value=now().date() - timedelta(days=30))
    end = c2.date_input("End Date", value=now().date())
    if start > end: st.warning("Invalid date range."); st.stop()
    filters["start"], filters["end"] = start, end
    timeframe_label = f"{start} to {end}"

with st.sidebar:
    st.title("📡 Terminal")
    st.caption(f"Version {APP_VERSION}")
    st.metric("Articles", f"{stats['articles']:,}")
    st.metric("Events", stats["events"])
    st.metric("Watchlist", len(watchlist))
    st.metric("Saved Briefs", stats["briefs"])
    st.caption("Supabase PostgreSQL" if USE_POSTGRES else "Local SQLite")

articles = get_articles(**filters)
ranked = rank_articles(articles, pref, watchlist)
st.divider()

# ============================================================
# VIEWS
# ============================================================
if view == "🏠 Dashboard":
    h = now().hour
    greet = "Good Morning" if h < 12 else "Good Afternoon" if h < 17 else "Good Evening"
    st.subheader(f"{greet}, {pref.get('username', '')}".strip(", "))
    c1, c2, c3 = st.columns(3)
    c1.metric("Stories", len(articles)); c2.metric("Events", stats["events"]); c3.metric("Saved", len(bookmarks))
    if collection: st.caption(f"🟢 {collection['working']} active feeds • {readable_date(collection['updated'])}")
    st.subheader("🔥 Top Developments")
    if not ranked: st.info("No stories available. Try 7 Days or Archive.")
    for cl in cluster_articles(ranked[:80])[:5]:
        article_card(cl, "home")
        if len(cl["sources"]) > 1:
            with st.expander("Additional Coverage"):
                for s in cl["sources"][1:]:
                    if safe_url(s["url"]): st.link_button(s["outlet"], s["url"])
    st.divider()
    st.subheader("Explore Your Domains")
    for d, ic in ICONS.items():
        matches = [it for it in ranked if it["domain"] == d]
        with st.expander(f"{ic} {d} • {len(matches)} stories"):
            for m in matches[:5]:
                st.write(m["title"])
                if safe_url(m["url"]): st.link_button("Read Source ↗", m["url"])

elif view == "📰 News Explorer":
    st.subheader("News Explorer")
    domain = st.selectbox("Domain", ["All"] + list(RULES))
    subs = list(RULES[domain]) if domain != "All" else sorted({s for r in RULES.values() for s in r})
    subdomain = st.selectbox("Subdomain", ["All"] + subs + ["General"])
    region = st.pills("Region", ["All"] + REGIONS, default="All") or "All"
    search = st.text_input("Search", placeholder="TSMC, elections, Kollywood, Gucci...")
    sort_by = st.radio("Sort", ["Latest", "Personalized"], horizontal=True)
    items = get_articles(**filters, domain=domain, subdomain=subdomain, region=region, search=search)
    if sort_by == "Personalized": items = rank_articles(items, pref, watchlist)
    st.caption(f"{len(items)} reports loaded")
    article_list(items, "explorer")

elif view in ["✨ Narrative Brief", "🎧 Podcast", "🔗 Cross-Sector Map"]:
    mode = {"✨ Narrative Brief": "Narrative Brief", "🎧 Podcast": "Podcast", "🔗 Cross-Sector Map": "Cross-Sector Map"}[view]
    st.subheader(mode)
    lang = st.pills("Language", ["English", "Tamil"], default=pref.get("language", "English")) or "English"
    detail = st.selectbox("Detail Level", ["Quick", "Standard", "Detailed", "Comprehensive"], index=1)
    doms = st.multiselect("Domains", list(RULES), default=list(RULES))
    regs = st.multiselect("Regions", REGIONS, default=REGIONS)
    cand = [it for it in ranked if it["domain"] in doms and it["region"] in regs]
    st.caption(f"{len(cand)} candidate stories")
    key = "ai_" + hashlib.sha256(json.dumps([mode, lang, detail, timeframe_label, [i["id"] for i in cand[:100]]]).encode()).hexdigest()
    if st.button(f"Generate {mode}", type="primary", use_container_width=True):
        try:
            with st.spinner("Synthesizing intelligence..."):
                res = generate_brief(cand, lang, mode, timeframe_label, detail)
                if mode == "Podcast":
                    try: res["audio"] = generate_audio(res["text"], lang)
                    except Exception: st.warning("Audio unavailable. Transcript ready.")
                st.session_state[key] = res
        except Exception as e: st.warning(str(e))
    res = st.session_state.get(key)
    if res:
        st.caption(f"AI-generated • {res['model']}")
        if mode == "Podcast" and res.get("audio"):
            st.audio(res["audio"], format="audio/mp3")
            st.download_button("Download Audio", res["audio"], file_name="brief.mp3")
        st.markdown(res["text"])
        with st.expander("📚 Source Index"):
            for s in res["snapshot"]: st.write(f"[{s['number']}] {s['title']} ({s['outlet']})")
        st.download_button("Download Brief", res["text"], file_name="brief.md")
        st.subheader("💬 Ask a Follow-Up")
        with st.form(f"qa_{key}"):
            q = st.text_input("Question")
            if st.form_submit_button("Ask") and q.strip():
                try:
                    ans, _ = generate_text(f"Answer in {lang}. Reference only: {res['corpus']}\nQuestion: {q}")
                    st.markdown(ans)
                except Exception as e: st.warning(str(e))

elif view == "📚 Knowledge Vault":
    st.subheader("Knowledge Vault")
    t1, t2 = st.tabs(["📚 Historical Database", "🌐 Wikipedia Discovery"])
    with t1:
        events = get_events()
        d_filter = st.selectbox("Domain", ["All"] + list(RULES))
        if d_filter != "All": events = [e for e in events if e["domain"] == d_filter]
        search_ev = st.text_input("Search Events", placeholder="AI, independence, semiconductor...")
        if search_ev: events = [e for e in events if search_ev.casefold() in f"{e['title']} {e['description']} {e['keywords']}".casefold()]
        st.caption(f"{len(events)} historical events")
        if events:
            ev = st.selectbox("Select Event", events, format_func=lambda x: f"{x['event_date']} — {x['title']}")
            st.subheader(ev["title"])
            st.caption(f"{ev['domain']} → {ev['subdomain']} • {ev['event_date']}")
            st.write(ev["description"])
            if safe_url(ev["reference_url"]): st.link_button("Wikipedia ↗", ev["reference_url"])
            if st.button("⭐ Follow Topic"): follow((ev["keywords"] or ev["title"]).split(",")[0]); st.rerun()
            st.divider()
            st.subheader("Related Contemporary News")
            article_list(related_articles(ev["keywords"] or ev["title"]), f"ev_{ev['id']}", size=5)
    with t2:
        topic = st.text_input("Topic Search", placeholder="History of semiconductors")
        w_lang = st.radio("Language", ["English", "Tamil"], horizontal=True)
        if st.button("Search Wikipedia") and topic.strip():
            try:
                code = "ta" if w_lang == "Tamil" else "en"
                res = requests.get(f"https://{code}.wikipedia.org/w/api.php", params={"action": "query", "generator": "search", "gsrsearch": topic, "gsrlimit": 5, "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exchars": 800, "inprop": "url", "format": "json", "formatversion": 2}, timeout=10)
                st.session_state.wiki = res.json().get("query", {}).get("pages", [])
            except Exception: st.warning("Wikipedia API unavailable.")
        for p in st.session_state.get("wiki", []):
            with st.container(border=True):
                st.subheader(p["title"])
                st.write(p.get("extract", "No extract"))
                if safe_url(p.get("fullurl")): st.link_button("Read Wikipedia ↗", p["fullurl"])

elif view == "📅 Event Timeline":
    st.subheader("Historical Event Timeline")
    dom = st.selectbox("Domain", ["All"] + list(RULES))
    years = st.slider("Years", 1900, now().year, (1940, now().year))
    events = [e for e in get_events() if years[0] <= int(e["event_date"][:4]) <= years[1] and (dom == "All" or e["domain"] == dom)]
    if events:
        fig = px.scatter(pd.DataFrame(events), x="event_date", y="domain", color="domain", hover_name="title", color_discrete_map=COLORS, template="plotly_dark")
        fig.update_layout(height=350, showlegend=False, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, use_container_width=True)
        for ev in events:
            with st.expander(f"{ev['event_date']} — {ev['title']}"):
                st.write(ev["description"])
                if safe_url(ev["reference_url"]): st.link_button("Reference", ev["reference_url"])

elif view == "🔍 Deep Search":
    st.subheader("Deep Search")
    q = st.text_input("Query", placeholder="NVIDIA, elections, Rolex...")
    if q.strip():
        art_m = get_articles(**filters, search=q)
        ev_m = [e for e in get_events() if q.casefold() in f"{e['title']} {e['description']} {e['keywords']}".casefold()]
        t1, t2 = st.tabs([f"News ({len(art_m)})", f"History ({len(ev_m)})"])
        with t1: article_list(art_m, "ds")
        with t2:
            for e in ev_m:
                with st.expander(e["title"]): st.write(e["description"])

elif view == "⭐ Watchlist":
    st.subheader("Your Watchlist")
    with st.form("wf", clear_on_submit=True):
        kw = st.text_input("Follow Topic", placeholder="TSMC, ISRO, VLSI...")
        if st.form_submit_button("⭐ Follow") and kw.strip(): follow(kw); st.rerun()
    for idx, kw in enumerate(watchlist):
        matches = get_articles(**filters, search=kw, limit=50)
        with st.expander(f"⭐ {kw} ({len(matches)} stories)"):
            if st.button("Unfollow", key=f"unf_{idx}"):
                watchlist.remove(kw)
                if SHARED_PERSONAL_DATA: db("DELETE FROM dit_watchlist WHERE keyword = ?", (kw,))
                st.rerun()
            article_list(matches, f"w_{idx}", size=5)

elif view == "🔖 Bookmarks":
    st.subheader("Saved Articles")
    article_list(articles_by_ids(bookmarks), "bm")

elif view == "🕒 Reading History":
    st.subheader("Reading History")
    if history and st.button("Clear History"):
        history.clear()
        if SHARED_PERSONAL_DATA: db("DELETE FROM dit_history")
        st.rerun()
    article_list(articles_by_ids(history), "hist")

elif view == "🗃️ Brief Archive":
    st.subheader("Briefing Archive")
    for br in db("SELECT * FROM dit_briefs ORDER BY created_at DESC LIMIT 50", fetch=True):
        with st.expander(f"{br['brief_type']} • {br['language']} • {readable_date(br['created_at'])}"):
            st.markdown(br["content"])

elif view == "📊 Analytics":
    st.subheader("Intelligence Analytics")
    if articles:
        df = pd.DataFrame(articles)
        st.plotly_chart(px.pie(df["domain"].value_counts().reset_index(), names="domain", values="count", color="domain", color_discrete_map=COLORS, hole=0.5, template="plotly_dark"), use_container_width=True)
        st.bar_chart(df["subdomain"].value_counts().head(10))
        st.bar_chart(df["region"].value_counts())

elif view == "⚙️ Preferences":
    st.subheader("Personalize Your Terminal")
    with st.form("pref_form"):
        uname = st.text_input("Name", value=pref.get("username", ""))
        weights = {d: st.slider(f"{ICONS[d]} {d}", 0, 100, int(pref.get("weights", DEFAULT_WEIGHTS).get(d, 50)), 5) for d in RULES}
        fav_subs = st.multiselect("Favorite Subdomains", sorted({s for r in RULES.values() for s in r}), default=pref.get("interests", ["Semiconductors", "Artificial Intelligence", "Geopolitics"]))
        pref_regs = st.multiselect("Regions", REGIONS, default=pref.get("regions", REGIONS))
        p_lang = st.radio("Language", ["English", "Tamil"], index=1 if pref.get("language") == "Tamil" else 0, horizontal=True)
        if st.form_submit_button("Save Preferences", type="primary"):
            data = {"username": uname, "weights": weights, "regions": pref_regs, "interests": fav_subs, "language": p_lang}
            st.session_state.preferences = data
            if SHARED_PERSONAL_DATA:
                for k, v in data.items(): save_preference(k, v)
            st.success("Preferences saved.")

elif view == "🛠️ System":
    st.subheader("System Status")
    st.success("Supabase PostgreSQL connected." if USE_POSTGRES else "Local SQLite storage active.")
    st.write(f"Gemini API: {'✅ Configured' if setting('GEMINI_API_KEY') else '❌ Missing'}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Articles", f"{stats['articles']:,}"); c2.metric("Feeds", len(SOURCES)); c3.metric("Events", stats["events"])
    st.subheader("RSS Feed Health")
    health_logs = db("SELECT outlet, status, article_count, checked_at FROM dit_feed_health ORDER BY checked_at DESC", fetch=True)
    if health_logs:
        hdf = pd.DataFrame(health_logs)
        hdf["checked_at"] = hdf["checked_at"].apply(readable_date)
        st.dataframe(hdf, hide_index=True, use_container_width=True)

st.divider()
st.caption("📡 Daily Intel Terminal V2.1 • Personal News & Knowledge Intelligence")
