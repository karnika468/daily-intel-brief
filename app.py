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

# --- EDITORIAL TYPOGRAPHY & UNDERLINE STYLING ---
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Noto+Sans+Tamil:wght@400;500;600;700&family=Plus+Jakarta+Sans:ital,wght@0,400;0,500;0,600;1,400;1,600&family=Space+Grotesk:wght@500;600;700&display=swap');

        .block-container {
            padding-top: 1.1rem;
            padding-bottom: 3rem;
            padding-left: 0.95rem;
            padding-right: 0.95rem;
            max-width: 720px;
        }

        /* Main Page Title & Major Section Headings -> Fraunces */
        h1, .brief-wrap h2, .brief-wrap h3 {
            font-family: 'Fraunces', 'Noto Sans Tamil', Georgia, serif !important;
            letter-spacing: -0.02em;
            line-height: 1.25;
        }

        .brief-wrap h2, .brief-wrap h3 {
            margin-top: 1.35rem;
            margin-bottom: 0.45rem;
            padding-bottom: 0.25rem;
            border-bottom: 1px solid rgba(148, 163, 184, 0.22);
        }

        /* Subheadings & Section Labels -> Space Grotesk */
        h2, h3, .sub-label {
            font-family: 'Space Grotesk', 'Noto Sans Tamil', sans-serif !important;
            letter-spacing: 0.01em;
        }

        /* Body Copy & Pointers -> Plus Jakarta Sans + Noto Sans Tamil */
        .brief-wrap p, .brief-wrap li, p, li {
            font-family: 'Plus Jakarta Sans', 'Noto Sans Tamil', -apple-system, sans-serif !important;
            font-size: 1.01rem;
            line-height: 1.62;
        }

        .brief-wrap li {
            margin-bottom: 0.5rem;
        }

        /* Top Highlight Callout Box */
        .brief-wrap blockquote {
            border-left: 3px solid #38bdf8;
            background: rgba(56, 189, 248, 0.08);
            padding: 0.6rem 0.85rem;
            margin: 0.45rem 0 0.75rem 0;
            border-radius: 0 8px 8px 0;
            font-weight: 500;
        }

        /* Custom Editorial Underlines for Names, Companies & Places */
        .brief-wrap u {
            text-decoration-line: underline;
            text-decoration-color: #38bdf8;
            text-decoration-thickness: 1.8px;
            text-underline-offset: 3px;
            font-weight: 600;
        }

        /* Italics for Key Metrics, Deadlines & Stakes */
        .brief-wrap em {
            color: #fbbf24;
            font-style: italic;
            font-weight: 500;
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
    "runway", "designer", "brand", "consumer", "couture", "garment
