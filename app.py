import io
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import feedparser
import streamlit as st
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from gtts import gTTS

st.set_page_config(
    page_title="Daily Intel Terminal",
    page_icon="📡",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# --- DEEP BLUE EDITORIAL THEME, TYPOGRAPHY & UNDERLINE STYLING ---
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Noto+Sans+Tamil:wght@400;500;600;700&family=Plus+Jakarta+Sans:ital,wght@0,400;0,500;0,600;1,400;1,600&family=Space+Grotesk:wght@500;600;700&display=swap');

        /* Deep Navy / Slate-Blue Background */
        .stApp {
            background:
                radial-gradient(circle at 15% 0%, rgba(30, 86, 160, 0.36) 0%, transparent 48%),
                radial-gradient(circle at 88% 8%, rgba(14, 116, 144, 0.22) 0%, transparent 42%),
                linear-gradient(180deg, #071120 0%, #091629 55%, #060d18 100%);
            color: #e8eef7;
        }

        [data-testid="stHeader"] {
            background: rgba(7, 17, 32, 0.72);
            backdrop-filter: blur(8px);
        }

        .block-container {
            padding-top: 1.15rem;
            padding-bottom: 3rem;
            padding-left: 0.95rem;
            padding-right: 0.95rem;
            max-width: 720px;
            background: rgba(11, 24, 43, 0.78);
            border: 1px solid rgba(56, 189, 248, 0.16);
            border-radius: 16px;
            box-shadow: 0 18px 44px rgba(2, 8, 20, 0.55);
        }

        /* Main Page Title & Major Section Headings -> Fraunces */
        h1, .brief-wrap h2, .brief-wrap h3 {
            font-family: 'Fraunces', 'Noto Sans Tamil', Georgia, serif !important;
            color: #f4f8ff !important;
            letter-spacing: -0.02em;
            line-height: 1.25;
        }

        .brief-wrap h2, .brief-wrap h3 {
            margin-top: 1.35rem;
            margin-bottom: 0.45rem;
            padding-bottom: 0.25rem;
            border-bottom: 1px solid rgba(56, 189, 248, 0.24);
        }

        /* Subheadings & Section Labels -> Space Grotesk */
        h2, h3, .sub-label {
            font-family: 'Space Grotesk', 'Noto Sans Tamil', sans-serif !important;
            color: #dbeafe !important;
            letter-spacing: 0.01em;
        }

        /* Body Copy & Pointers -> Plus Jakarta Sans + Noto Sans Tamil */
        .brief-wrap p, .brief-wrap li, p, li, .stCaption, label, .stMarkdown {
            font-family: 'Plus Jakarta Sans', 'Noto Sans Tamil', -apple-system, sans-serif !important;
            color: #e2e8f0;
        }

        .brief-wrap p, .brief-wrap li, p, li {
            font-size: 1.01rem;
            line-height: 1.62;
        }

        .brief-wrap li {
            margin-bottom: 0.5rem;
        }

        /* Top Highlight Callout Box */
        .brief-wrap blockquote {
            border-left: 3px solid #38bdf8;
            background: rgba(14, 165, 233, 0.12);
            padding: 0.65rem 0.9rem;
            margin: 0.5rem 0 0.8rem 0;
            border-radius: 0 10px 10px 0;
            color: #f0f9ff;
            font-weight: 500;
        }

        /* Custom Editorial Underlines for Names, Companies & Places */
        .brief-wrap u {
            text-decoration-line: underline;
            text-decoration-color: #38bdf8;
            text-decoration-thickness: 2px;
            text-underline-offset: 3px;
            color: #e0f2fe;
            font-weight: 600;
        }

        /* Italics for Key Metrics, Deadlines & Stakes */
        .brief-wrap em {
            color: #fbbf24;
            font-style: italic;
            font-weight: 500;
        }

        [data-testid="stExpander"] {
            background: rgba(13, 29, 52, 0.82);
            border: 1px solid rgba(56, 189, 248, 0.18);
            border-radius: 10px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- MULTI-LAYER SOURCE ARCHITECTURE ---
SOURCES = [
    # 1. Semiconductors, Silicon & Primary Engineering Research
    {"url": "https://semiengineering.com/feed/", "region": "World", "default_track": "Semiconductors & Tech", "primary": True, "lang": "en", "outlet": "Semiconductor Engineering"},
    {"url": "https://semiwiki.com/feed/", "region": "World", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "SemiWiki"},
    {"url": "https://www.eetasia.com/feed/", "region": "World", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "EE Times Asia"},
    {"url": "https://spectrum.ieee.org/feeds/feed.rss", "region": "USA", "default_track": "Semiconductors & Tech", "primary": True, "lang": "en", "outlet": "IEEE Spectrum"},
    {"url": "https://feeds.arstechnica.com/arstechnica/index", "region": "USA", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "Ars Technica"},
    {"url": "https://rss.arxiv.org/rss/cs.AR", "region": "World", "default_track": "Semiconductors & Tech", "primary": True, "lang": "en", "outlet": "arXiv Hardware (cs.AR)"},
    {"url": "https://news.ycombinator.com/rss", "region": "USA", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "Hacker News"},
    {"url": "https://www.thehindubusinessline.com/info-tech/feeder/default.rss", "region": "India", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "BusinessLine Tech"},

    # 2. World & Geopolitics
    {"url": "https://feeds.bbci.co.uk/news/world/rss.xml", "region": "World", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "BBC World"},
    {"url": "https://www.theguardian.com/world/rss", "region": "World", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "The Guardian World"},
    {"url": "https://www.aljazeera.com/xml/rss/all.xml", "region": "World", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "Al Jazeera"},
    {"url": "https://rss.dw.com/rdf/rss-en-all", "region": "World", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "DW (Germany/EU)"},
    {"url": "https://feeds.npr.org/1004/rss.xml", "region": "World", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "NPR World"},

    # 3. USA & Executive Finance Wires
    {"url": "https://feeds.npr.org/1001/rss.xml", "region": "USA", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "NPR National"},
    {"url": "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml", "region": "USA", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "BBC US & Canada"},
    {"url": "https://www.theguardian.com/us-news/rss", "region": "USA", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Guardian US"},
    {"url": "https://news.google.com/rss/search?q=when:48h+(US+economy+OR+tariffs+OR+semiconductors+OR+White+House)&hl=en-US&gl=US&ceid=US:en", "region": "USA", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "US Policy & Markets Wire"},

    # 4. India & Primary Government Releases
    {"url": "https://www.thehindu.com/news/national/feeder/default.rss", "region": "India", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "The Hindu National"},
    {"url": "https://www.thehindu.com/sci-tech/feeder/default.rss", "region": "India", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "The Hindu Sci-Tech"},
    {"url": "https://www.thehindubusinessline.com/economy/feeder/default.rss", "region": "India", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "BusinessLine Economy"},
    {"url": "https://www.business-standard.com/rss/economy-policy-102.rss", "region": "India", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "Business Standard"},
    {"url": "https://theprint.in/category/economy/feed/", "region": "India", "default_track": "Politics & Policy", "primary": False, "lang": "en", "outlet": "ThePrint Economy"},
    {"url": "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1", "region": "India", "default_track": "Politics & Policy", "primary": True, "lang": "en", "outlet": "PIB India (Official)"},

    # 5. Tamil Nadu (North-to-South + Industry + Vernacular Tamil)
    {"url": "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss", "region": "Tamil Nadu", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Hindu TN"},
    {"url": "https://www.thehindu.com/news/cities/chennai/feeder/default.rss", "region": "Tamil Nadu", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Hindu Chennai"},
    {"url": "https://www.thehindu.com/news/cities/Coimbatore/feeder/default.rss", "region": "Tamil Nadu", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Hindu Coimbatore"},
    {"url": "https://www.thehindu.com/news/cities/Madurai/feeder/default.rss", "region": "Tamil Nadu", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Hindu Madurai"},
    {"url": "https://www.thehindu.com/news/cities/Tiruchirapalli/feeder/default.rss", "region": "Tamil Nadu", "default_track": "General & Major Events", "primary": False, "lang": "en", "outlet": "The Hindu Trichy"},
    {"url": "https://news.google.com/rss/search?q=when:48h+%22Tamil+Nadu%22+(semiconductor+OR+electronics+OR+manufacturing+OR+investment+OR+OSAT)&hl=en-IN&gl=IN&ceid=IN:en", "region": "Tamil Nadu", "default_track": "Semiconductors & Tech", "primary": False, "lang": "en", "outlet": "TN Industry Radar"},
    {"url": "https://news.google.com/rss/search?q=when:24h+%E0%AE%A4%E0%AE%AE%E0%AE%BF%E0%AE%B4%E0%AF%8D%E0%AE%A8%E0%AE%BE%E0%AE%9F%E0%AF%81&hl=ta&gl=IN&ceid=IN:ta", "region": "Tamil Nadu", "default_track": "Politics & Policy", "primary": False, "lang": "ta", "outlet": "Tamil Vernacular Press"},

    # 6. Culture, Fashion Business & Consumer Radar
    {"url": "https://www.businessoffashion.com/feed", "region": "World", "default_track": "Culture & Retail", "primary": False, "lang": "en", "outlet": "Business of Fashion"},
    {"url": "https://www.thehindu.com/life-and-style/fashion/feeder/default.rss", "region": "India", "default_track": "Culture & Retail", "primary": False, "lang": "en", "outlet": "The Hindu Fashion"},
]

SEMI_TERMS = {
    "semiconductor", "chip", "chips", "wafer", "foundry", "fab", "eda",
    "tsmc", "intel", "amd", "nvidia", "qualcomm", "asml", "arm", "risc-v",
    "silicon", "transistor", "packaging", "osat", "post-silicon", "vlsi",
    "asic", "fpga", "microcontroller", "stm32", "esp32", "electronics",
    "hardware", "artificial intelligence", " ai ", "data center", "data centre",
    "5g", "telecom", "isro", "satellite", "ev ", "battery", "lithography",
    "processor", "accelerator", "hbm", "meity", "pli"
}

POLITICS_TERMS = {
    "government", "govt", "minister", "ministry", "parliament", "congress",
    "senate", "white house", "president", "prime minister", "cm ",
    "chief minister", "election", "elections", "bill", "law", "legislation",
    "policy", "sanction", "sanctions", "tariff", "tariffs", "geopolitics",
    "diplomacy", "treaty", "assembly", "governor", "cabinet", "protest",
    "party", "bjp", "dmk", "aiadmk", "supreme court", "high court",
    "ruling", "verdict", "rbi", "gdp", "inflation", "trade", "budget"
}

CULTURE_TERMS = {
    "fashion", "luxury", "apparel", "textile", "retail", "lvmh", "kering",
    "runway", "designer", "brand", "consumer", "couture", "garment", "wearable"
}

WILDCARD_TERMS = {
    "breakthrough", "biotech", "crispr", "quantum", "fusion", "materials",
    "climate", "grid", "neuroscience", "psychology", "economics", "discovery"
}

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "as", "is", "are", "was", "were", "be", "from",
    "after", "over", "new", "says", "said", "amid", "into", "about", "more"
}

MEMORY_FILE = "intel_memory.json"

# Multi-model free-tier chain (avoids relying on a single model endpoint)
MODEL_CHAIN = [
    ("gemini-3.5-flash-lite", types.ThinkingLevel.MINIMAL),
    ("gemini-3.1-flash-lite", None),
    ("gemini-3.8-flash", types.ThinkingLevel.LOW),
    ("gemini-4-hydrogen", types.ThinkingLevel.LOW),
]


def tokenize_title(title):
    words = re.findall(r"[a-z0-9]+", title.lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def classify_story(title, summary, default_track, lang="en"):
    if lang == "ta":
        return "Politics & Policy"
    if default_track == "Culture & Retail":
        return "Culture & Retail"

    text = f" {title.lower()} {summary.lower()} "
    semi_score = sum(1 for t in SEMI_TERMS if t in text)
    pol_score = sum(1 for t in POLITICS_TERMS if t in text)
    cult_score = sum(1 for t in CULTURE_TERMS if t in text)
    wild_score = sum(1 for t in WILDCARD_TERMS if t in text)

    if semi_score >= 1 and semi_score >= pol_score:
        return "Semiconductors & Tech"
    if cult_score >= 1 and cult_score > pol_score:
        return "Culture & Retail"
    if pol_score >= 1:
        return "Politics & Policy"
    if wild_score >= 1:
        return "Wildcard & Cross-Disciplinary"
    return "General & Major Events"


def cluster_articles(articles):
    clusters = []
    for art in articles:
        tokens = tokenize_title(art["title"])
        matched_cluster = None
        if tokens:
            for cl in clusters:
                union = tokens | cl["tokens"]
                if union and (len(tokens & cl["tokens"]) / len(union)) >= 0.48:
                    matched_cluster = cl
                    break
        if matched_cluster:
            if art["outlet"] not in matched_cluster["outlets"]:
                matched_cluster["outlets"].append(art["outlet"])
            if len(art["content"]) > len(matched_cluster["content"]):
                matched_cluster["content"] = art["content"]
            if art["primary"]:
                matched_cluster["primary"] = True
        else:
            clusters.append({
                "title": art["title"],
                "link": art["link"],
                "region": art["region"],
                "track": art["track"],
                "content": art["content"],
                "outlets": [art["outlet"]],
                "primary": art["primary"],
                "lang": art["lang"],
                "tokens": tokens,
            })

    for idx, cl in enumerate(clusters, start=1):
        cl["id"] = idx
        del cl["tokens"]
    return clusters


def select_synthesis_slice(clusters, max_per_region=8, max_total=32):
    """Balanced slice for Gemini prompts while keeping all clusters in Regional Feed."""
    region_counts = {"World": 0, "USA": 0, "India": 0, "Tamil Nadu": 0}
    chosen = []
    for cl in clusters:
        reg = cl["region"]
        if region_counts.get(reg, 0) < max_per_region:
            chosen.append(cl)
            region_counts[reg] = region_counts.get(reg, 0) + 1
        if len(chosen) >= max_total:
            break
    return chosen


def load_yesterday_memory():
    if not os.path.exists(MEMORY_FILE):
        return []
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        today_str = datetime.now().strftime("%Y-%m-%d")
        if data.get("date") != today_str:
            return data.get("headlines", [])
        return data.get("prior_headlines", [])
    except Exception:
        return []


def save_today_memory(clusters):
    today_str = datetime.now().strftime("%Y-%m-%d")
    current_headlines = [c["title"] for c in clusters[:12]]
    prior = []
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if existing.get("date") == today_str:
                prior = existing.get("prior_headlines", [])
            else:
                prior = existing.get("headlines", [])
        except Exception:
            prior = []
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {"date": today_str, "headlines": current_headlines, "prior_headlines": prior},
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception:
        pass


def fetch_single_feed(src):
    items = []
    try:
        feed = feedparser.parse(src["url"])
        for entry in feed.entries[:4]:
            link = entry.get("link", "")
            title = entry.get("title", "").strip()
            if not link or not title:
                continue
            summary = BeautifulSoup(
                entry.get("summary", ""), "html.parser"
            ).get_text(" ", strip=True)[:550]
            track = classify_story(title, summary, src["default_track"], src["lang"])
            items.append({
                "title": title,
                "link": link,
                "region": src["region"],
                "track": track,
                "content": summary if summary else title,
                "outlet": src["outlet"],
                "primary": src["primary"],
                "lang": src["lang"],
            })
    except Exception:
        pass
    return items


@st.cache_data(ttl=3600, show_spinner=False)
def gather_daily_clusters():
    with ThreadPoolExecutor(max_workers=12) as executor:
        results = list(executor.map(fetch_single_feed, SOURCES))

    flat = [item for sublist in results for item in sublist]
    clustered = cluster_articles(flat)

    by_region = {"World": [], "USA": [], "India": [], "Tamil Nadu": []}
    for cl in clustered:
        by_region.setdefault(cl["region"], []).append(cl)

    interleaved = []
    max_len = max((len(v) for v in by_region.values()), default=0)
    for i in range(max_len):
        for reg in ("World", "USA", "India", "Tamil Nadu"):
            if i < len(by_region[reg]):
                interleaved.append(by_region[reg][i])

    for idx, cl in enumerate(interleaved, start=1):
        cl["id"] = idx
    return interleaved


@st.cache_data(ttl=7200, show_spinner=False)
def gather_horizon_clusters(horizon_code):
    queries = [
        ("Semiconductors & Tech", "World", f"when:{horizon_code}+(semiconductor+OR+TSMC+OR+Intel+OR+ASML+OR+chip+fab)"),
        ("Semiconductors & Tech", "India", f"when:{horizon_code}+India+(semiconductor+OR+electronics+manufacturing+OR+OSAT+OR+MeitY)"),
        ("Semiconductors & Tech", "Tamil Nadu", f"when:{horizon_code}+%22Tamil+Nadu%22+(semiconductor+OR+electronics+OR+manufacturing+OR+investment)"),
        ("Politics & Policy", "World", f"when:{horizon_code}+(geopolitics+OR+tariffs+OR+global+economy+OR+trade+war)"),
        ("Politics & Policy", "USA", f"when:{horizon_code}+US+(policy+OR+economy+OR+CHIPS+Act+OR+tariff)"),
        ("Politics & Policy", "India", f"when:{horizon_code}+India+(economy+OR+RBI+OR+policy+OR+parliament+OR+trade)"),
        ("Politics & Policy", "Tamil Nadu", f"when:{horizon_code}+%22Tamil+Nadu%22+(government+OR+policy+OR+budget+OR+infrastructure)"),
        ("Culture & Retail", "World", f"when:{horizon_code}+(luxury+fashion+OR+global+retail+supply+chain+OR+LVMH)"),
    ]
    horizon_sources = []
    for track, region, q in queries:
        gl = "IN" if region in ("India", "Tamil Nadu") else "US"
        ceid = "IN:en" if gl == "IN" else "US:en"
        horizon_sources.append({
            "url": f"https://news.google.com/rss/search?q={q}&hl=en-{gl}&gl={gl}&ceid={ceid}",
            "region": region,
            "default_track": track,
            "primary": False,
            "lang": "en",
            "outlet": f"Archive ({horizon_code})",
        })

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(fetch_single_feed, horizon_sources))

    flat = [item for sublist in results for item in sublist]
    clustered = cluster_articles(flat)
    for idx, cl in enumerate(clustered, start=1):
        cl["id"] = idx
    return clustered


def get_gemini_client():
    api_key = st.secrets.get("GEMINI_API_KEY")
    if not api_key:
        st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
        st.stop()
    return genai.Client(api_key=api_key)


def synthesize_with_fallback(client, prompt):
    errors = []
    for model_name, think_level in MODEL_CHAIN:
        cfg = (
            types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level=think_level)
            )
            if think_level is not None
            else types.GenerateContentConfig()
        )
        for attempt in range(2):
            try:
                res = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=cfg,
                )
                if res.text:
                    return res.text, model_name
            except Exception as exc:
                err_str = str(exc)
                errors.append(f"{model_name} (try {attempt + 1}): {err_str[:120]}")
                if ("503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str) and attempt == 0:
                    time.sleep(1.0)
                    continue
                break
    st.error("All fallback models failed:\n" + "\n".join(errors))
    st.stop()


def build_numbered_corpus(clusters):
    slice_clusters = select_synthesis_slice(clusters, max_per_region=8, max_total=32)
    lines = []
    for c in slice_clusters:
        badges = []
        if c["primary"]:
            badges.append("PRIMARY SOURCE")
        if c["lang"] == "ta":
            badges.append("TAMIL-TO-ENGLISH")
        badge_str = f" [{' | '.join(badges)}]" if badges else ""
        outlets_str = ", ".join(c["outlets"])
        lines.append(
            f"[{c['id']}] ({c['region']} | {c['track']} | Covered by: {outlets_str}){badge_str}\n"
            f"Headline: {c['title']}\n"
            f"Details: {c['content'][:480]}"
        )
    return "\n\n".join(lines)


def generate_audio_bytes(script_text, lang_code):
    """Generates natural-cadence MP3 audio from conversational spoken script."""
    clean_text = re.sub(r"<[^>]+>", "", script_text)
    clean_text = re.sub(r"[*_#>`\[\]]", "", clean_text)
    mp3_fp = io.BytesIO()
    if lang_code == "Tamil":
        tts = gTTS(text=clean_text, lang="ta", slow=False)
    else:
        tts = gTTS(text=clean_text, lang="en", tld="co.in", slow=False)
    tts.write_to_fp(mp3_fp)
    mp3_fp.seek(0)
    return mp3_fp.read()


# --- HEADER & TOP CONTROLS ---
st.title("📡 Daily Intel Terminal")
st.caption(f"{datetime.now().strftime('%A, %d %b %Y')} • Multi-Horizon ECE, Policy & Systems View")

timeframe = st.pills(
    "Time Horizon",
    ["Today", "Past Week (7d)", "Past Month (30d)", "Past Year (1y)"],
    default="Today",
    label_visibility="collapsed",
) or "Today"

horizon_map = {
    "Today": "today",
    "Past Week (7d)": "7d",
    "Past Month (30d)": "30d",
    "Past Year (1y)": "1y",
}
selected_code = horizon_map[timeframe]

with st.spinner(f"Scanning & clustering {timeframe.lower()} intelligence across ~30 sources..."):
    if selected_code == "today":
        clusters = gather_daily_clusters()
        prior_headlines = load_yesterday_memory()
        save_today_memory(clusters)
    else:
        clusters = gather_horizon_clusters(selected_code)
        prior_headlines = []

view = st.pills(
    "Navigate",
    ["✨ Narrative Brief", "🔗 Cross-Sector Map", "📰 Regional Feed"],
    default="✨ Narrative Brief",
    label_visibility="collapsed",
) or "✨ Narrative Brief"

st.divider()

# --- VIEW 1: SCANNABLE VISUAL BRIEF + TRANSLATION + PODCAST AUDIO ---
if view == "✨ Narrative Brief":
    col1, col2 = st.columns([1, 1])
    with col1:
        lang_choice = st.pills(
            "Language",
            ["English", "Tamil"],
            default="English",
            key="brief_lang_selector",
        ) or "English"
    with col2:
        format_choice = st.pills(
            "Format",
            ["📄 Visual Highlights", "🎧 Podcast Audio"],
            default="📄 Visual Highlights",
            key="brief_format_selector",
        ) or "📄 Visual Highlights"

    model_key = f"brief_model_{selected_code}"

    # --- MODE A: SCANNABLE VISUAL HIGHLIGHTS ---
    if format_choice == "📄 Visual Highlights":
        if st.button(f"Generate {timeframe} Brief ({lang_choice})", type="primary", use_container_width=True):
            client = get_gemini_client()
            corpus = build_numbered_corpus(clusters)

            memory_instruction = ""
            if selected_code == "today" and prior_headlines:
                prior_block = "\n".join(f"- {h}" for h in prior_headlines)
                memory_instruction = f"""
                CROSS-DAY MEMORY (Yesterday's Top Events):
                {prior_block}
                When covering an ongoing story from yesterday's list, start the pointer with **[DEVELOPING]** and state what changed today. Start brand-new stories with **[NEW TODAY]**.
                """

            horizon_guidance = (
                "Focus on today's concrete developments, cause, and immediate impact."
                if selected_code == "today"
                else f"Synthesize the major structural arcs, turning points, and cumulative trends across the {timeframe.lower()}."
            )

            lang_instruction = (
                "Write the entire response in clear, natural Tamil (தமிழ்), keeping standard engineering acronyms (OSAT, EUV, RISC-V, VLSI, RBI, GDP) in English script so they remain easy to scan."
                if lang_choice == "Tamil"
                else "Write in crisp, analytical English."
            )

            prompt = f"""
            You are an editorial intelligence briefer writing for an ECE student in Tamil Nadu, India.
            Based ONLY on the numbered event clusters below, create a highly scannable visual briefing. {horizon_guidance}
            {lang_instruction}

            STRICT FORMATTING & VISUAL HIERARCHY RULES (NO LONG BLOCKY PARAGRAPHS):
            1. Do NOT write walls of text or dense paragraphs.
            2. Under each of the 5 section headings (`### ...`), start immediately with a **1-sentence Top Highlight** formatted as a Markdown blockquote (`> ...`).
            3. Below the blockquote, write 2 to 4 crisp, 1-to-2 line bullet pointers (`* ...`).
            4. Wrap key **names, companies, institutions, and places** in HTML underline tags: `<u>TSMC</u>`, `<u>Sriperumbudur</u>`, `<u>MeitY</u>`, `<u>Berlin</u>`.
            5. Wrap critical **numbers, timelines, specs, and core stakes** in single-asterisk italics: *$4B capex*, *2nm GAA*, *30% tariff hike*, *Q3 2027*.
            6. Translate and synthesize any [TAMIL-TO-ENGLISH] stories seamlessly.
            7. Treat [PRIMARY SOURCE] items (PIB, IEEE, arXiv, SemiEngineering) as authoritative ground truth.
            8. Cite sources inline at the end of pointers using the bracketed ID and primary outlet name, e.g. ([1] SemiWiki).

            {memory_instruction}

            Use strictly these 5 section headings:
            ### 1. Semiconductors, Silicon & Core Engineering
            ### 2. Politics, Policy & Geopolitics (World, USA, India, Tamil Nadu)
            ### 3. Civic Shifts & Culture / Retail Signals
            ### 4. Out-of-Bubble / Wildcard Signal
            ### 5. Executive Takeaway

            Numbered Event Clusters:
            {corpus}
            """
            with st.spinner(f"Building scannable {lang_choice} brief..."):
                text_out, used_model = synthesize_with_fallback(client, prompt)
                st.session_state[f"brief_{selected_code}_{lang_choice}"] = text_out
                st.session_state[model_key] = used_model

        active_key = f"brief_{selected_code}_{lang_choice}"
        other_lang = "Tamil" if lang_choice == "English" else "English"
        other_key = f"brief_{selected_code}_{other_lang}"

        if active_key not in st.session_state and other_key in st.session_state:
            client = get_gemini_client()
            trans_prompt = f"""
            Translate the following intelligence briefing into natural, editorial {lang_choice}.
            CRITICAL: Preserve all Markdown headings (`###`), blockquotes (`>`), bullet points (`*`), HTML underline tags (`<u>...</u>`), italics (`*...*`), and source citations (`([1] ...)`).
            Keep standard semiconductor/tech acronyms (OSAT, EUV, RISC-V, VLSI, RBI, GDP) in English script.

            Content to translate:
            {st.session_state[other_key]}
            """
            with st.spinner(f"Translating existing brief into {lang_choice}..."):
                translated_text, _ = synthesize_with_fallback(client, trans_prompt)
                st.session_state[active_key] = translated_text

        if active_key in st.session_state:
            if model_key in st.session_state:
                st.caption(f"Synthesized via `{st.session_state[model_key]}` • <u>Underlined</u> = Entities • *Italics* = Key Metrics")
            st.markdown(f"<div class='brief-wrap'>{st.session_state[active_key]}</div>", unsafe_allow_html=True)

            with st.expander("📚 Verifiable Source Index (Tap to verify citations)"):
                for c in select_synthesis_slice(clusters, max_per_region=8, max_total=32):
                    outlets_str = ", ".join(c["outlets"])
                    st.markdown(f"**[{c['id']}]** [{c['title']}]({c['link']}) — *{outlets_str} ({c['region']})*")

            st.divider()
            st.markdown("**💬 Ask a Follow-Up Question**")
            followup_q = st.text_input(
                "Ask anything about these events",
                placeholder="e.g., How does this affect OSAT/electronics manufacturing in Tamil Nadu?",
                key=f"qa_input_{selected_code}_{lang_choice}",
                label_visibility="collapsed",
            )
            if followup_q:
                client = get_gemini_client()
                corpus = build_numbered_corpus(clusters)
                qa_prompt = f"""
                Answer the user's question concisely in {lang_choice} using ONLY the numbered event clusters below.
                Use bullet pointers, <u>underline</u> names/places, *italicize* key numbers/stakes, and cite source IDs inline like ([2] BusinessLine Economy).

                Question: {followup_q}

                Corpus:
                {corpus}
                """
                with st.spinner("Checking sources..."):
                    answer, _ = synthesize_with_fallback(client, qa_prompt)
                st.markdown(f"<div class='brief-wrap'>{answer}</div>", unsafe_allow_html=True)
        else:
            st.info(f"Tap **Generate {timeframe} Brief ({lang_choice})** above for a highlighted, underlined visual rundown.")

    # --- MODE B: CONVERSATIONAL PODCAST AUDIO BRIEF ---
    else:
        st.caption("Natural, conversational spoken briefing—written like a sharp host catching you up over coffee, not a robotic readout.")
        audio_script_key = f"audio_script_{selected_code}_{lang_choice}"
        audio_bytes_key = f"audio_bytes_{selected_code}_{lang_choice}"

        if st.button(f"🎙️ Generate {timeframe} Podcast Audio ({lang_choice})", type="primary", use_container_width=True):
            client = get_gemini_client()
            corpus = build_numbered_corpus(clusters)

            spoken_lang_rule = (
                "Write in natural, conversational spoken Tamil (தமிழ்) as a thoughtful tech & policy host speaking to a listener. Keep English tech terms like OSAT, TSMC, EUV, or RISC-V natural in speech."
                if lang_choice == "Tamil"
                else "Write in warm, sharp, conversational English like a smart tech & geopolitics podcast host catching a friend up over coffee."
            )

            audio_prompt = f"""
            Write a 220-to-260 word conversational spoken audio briefing covering the most important developments from the {timeframe.lower()} corpus below.
            {spoken_lang_rule}

            STRICT SPOKEN-AUDIO RULES:
            - Do NOT read bullet points or sound like a news ticker. Use smooth narrative transitions ("Here's why that matters for Tamil Nadu...", "Meanwhile, on the silicon front...").
            - Use natural contractions and short, breathable sentences.
            - Include ZERO markdown symbols, ZERO HTML tags, ZERO URLs, and ZERO bracketed citation numbers like [1].
            - Cover: (1) the top semiconductor/engineering shift, (2) the biggest World/USA/India/Tamil Nadu policy or economic move, and (3) one sharp closing takeaway.

            Event Clusters:
            {corpus}
            """
            with st.spinner(f"Writing conversational {lang_choice} script & rendering voice..."):
                script_out, used_model = synthesize_with_fallback(client, audio_prompt)
                st.session_state[audio_script_key] = script_out
                st.session_state[model_key] = used_model
                try:
                    st.session_state[audio_bytes_key] = generate_audio_bytes(script_out, lang_choice)
                except Exception as tts_err:
                    st.warning(f"Audio voice synthesis temporarily unavailable ({tts_err}), showing conversational transcript below.")

        if audio_script_key in st.session_state:
            if audio_bytes_key in st.session_state:
                st.audio(st.session_state[audio_bytes_key], format="audio/mp3")
            with st.expander("📝 Read Conversational Transcript", expanded=True):
                st.write(st.session_state[audio_script_key])
        else:
            st.info(f"Tap **Generate {timeframe} Podcast Audio ({lang_choice})** to listen to a natural spoken briefing.")

# --- VIEW 2: CROSS-SECTOR CONNECTION MAP ---
elif view == "🔗 Cross-Sector Map":
    st.subheader(f"{timeframe} Cross-Sector Map")
    st.caption("Causal chains linking Finance ↔ Politics ↔ Semiconductors/Tech ↔ Fashion/Culture.")

    map_lang = st.pills(
        "Map Language",
        ["English", "Tamil"],
        default="English",
        key="map_lang_selector",
    ) or "English"

    map_key = f"map_{selected_code}_{map_lang}"
    if st.button(f"Map {timeframe} Connections ({map_lang})", type="primary", use_container_width=True):
        client = get_gemini_client()
        corpus = build_numbered_corpus(clusters)

        prompt = f"""
        Map 3 to 4 concrete causal chain reactions visible in the {timeframe.lower()} corpus across:
        **Finance ↔ Politics ↔ Technology (especially Semiconductors) ↔ Fashion/Consumer Culture**.
        Write in {map_lang}.
        Format each chain with a bold chain title (`### Chain 1: ...`), a 1-sentence blockquote (`> ...`) summarizing the ripple effect, and 2–3 crisp bullet pointers.
        Use `<u>...</u>` underlines for companies/places/people and `*...*` italics for key figures/stakes. Cite source numbers inline like ([3] Business of Fashion).

        Corpus:
        {corpus}
        """
        with st.spinner("Tracing causal links across fallback models..."):
            st.session_state[map_key], _ = synthesize_with_fallback(client, prompt)

    if map_key in st.session_state:
        st.markdown(f"<div class='brief-wrap'>{st.session_state[map_key]}</div>", unsafe_allow_html=True)
    else:
        st.info(f"Tap **Map {timeframe} Connections ({map_lang})** to trace ripple effects across sectors.")

# --- VIEW 3: REGIONAL & TRACK EXPLORER (UNLIMITED BROWSE) ---
elif view == "📰 Regional Feed":
    region_filter = st.pills(
        "Region",
        ["All", "World", "USA", "India", "Tamil Nadu"],
        default="All",
    ) or "All"

    track_filter = st.pills(
        "Track",
        [
            "All",
            "Semiconductors & Tech",
            "Politics & Policy",
            "General & Major Events",
            "Culture & Retail",
            "Wildcard & Cross-Disciplinary",
        ],
        default="All",
    ) or "All"

    filtered = [
        c for c in clusters
        if (region_filter == "All" or c["region"] == region_filter)
        and (track_filter == "All" or c["track"] == track_filter)
    ]

    st.caption(f"Showing all {len(filtered)} clustered events ({timeframe}) — no artificial cap on browsing.")
    if not filtered:
        st.info(f"No {track_filter} clusters found for {region_filter} in {timeframe}. Switch Track to **All** to view all stories for {region_filter}.")
    for item in filtered:
        badge = " • ⭐ Primary" if item["primary"] else ""
        ta_tag = " • 🌐 Tamil" if item["lang"] == "ta" else ""
        with st.expander(f"[{item['id']}] [{item['region']} • {item['track']}{badge}{ta_tag}] {item['title']}"):
            st.caption(f"Covered by: {', '.join(item['outlets'])}")
            st.write(item["content"])
            st.markdown(f"[Open primary article]({item['link']})")
