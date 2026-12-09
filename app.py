import streamlit as st
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

st.set_page_config(
    page_title="Daily Intel Brief",
    page_icon="📡",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
    <style>
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 3rem;
            padding-left: 0.9rem;
            padding-right: 0.9rem;
            max-width: 680px;
        }
        p, li {
            font-size: 1.02rem;
            line-height: 1.55;
        }
    </style>
""", unsafe_allow_html=True)

FEEDS = {
    "Semiconductors & Tech": {
        "World": [
            "https://semiwiki.com/feed/",
            "https://www.eetasia.com/feed/",
            "https://techcrunch.com/feed/",
        ],
        "USA": [
            "https://semiwiki.com/feed/",
            "https://www.theverge.com/rss/index.xml",
        ],
        "India": [
            "https://www.thehindu.com/sci-tech/technology/feeder/default.rss",
            "https://www.eetasia.com/feed/",
        ],
        "Tamil Nadu": [
            "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss",
        ],
    },
    "Politics & Policy": {
        "World": [
            "https://www.thehindu.com/news/international/feeder/default.rss",
            "http://feeds.bbci.co.uk/news/world/rss.xml",
        ],
        "USA": [
            "http://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
        ],
        "India": [
            "https://www.thehindu.com/news/national/feeder/default.rss",
        ],
        "Tamil Nadu": [
            "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss",
        ],
    },
    "General & Major Events": {
        "World": [
            "http://feeds.bbci.co.uk/news/rss.xml",
        ],
        "USA": [
            "http://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
        ],
        "India": [
            "https://www.thehindu.com/feeder/default.rss",
        ],
        "Tamil Nadu": [
            "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss",
        ],
    },
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DailyIntelBrief/1.0)"}

def extract_article_text(entry_data):
    url = entry_data["link"]
    fallback = entry_data["summary"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=6)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        cleaned = " ".join(p for p in paragraphs if len(p) > 40)
        body = cleaned[:1800] if cleaned else fallback
    except Exception:
        body = fallback
    return {
        "title": entry_data["title"],
        "link": url,
        "region": entry_data["region"],
        "track": entry_data["track"],
        "content": body
    }

@st.cache_data(ttl=3600, show_spinner=False)
def gather_intelligence():
    raw_entries = []
    seen_links = set()

    for track, regions in FEEDS.items():
        for region, urls in regions.items():
            limit = 4 if track == "Semiconductors & Tech" else 3
            for url in urls:
                try:
                    feed = feedparser.parse(url)
                    for entry in feed.entries[:limit]:
                        link = entry.get("link", "")
                        if link and link not in seen_links:
                            seen_links.add(link)
                            raw_entries.append({
                                "title": entry.get("title", "Untitled"),
                                "link": link,
                                "region": region,
                                "track": track,
                                "summary": BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)[:500]
                            })
                except Exception:
                    continue

    with ThreadPoolExecutor(max_workers=8) as executor:
        enriched = list(executor.map(extract_article_text, raw_entries[:28]))
    return enriched

def get_gemini_client():
    api_key = st.secrets.get("GEMINI_API_KEY")
    if not api_key:
        st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
        st.stop()
    return genai.Client(api_key=api_key)
def generate_with_fallback(client, prompt):
    for model_name in ["gemini-3.8-flash", "gemini-3.5-flash-lite"]:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=prompt
            )
            return res.text
        except Exception:
            continue
    st.warning("Gemini servers are temporarily busy. Please tap the button again in a moment.")
    st.stop()
st.title("📡 Daily Intel Brief")
st.caption(f"{datetime.now().strftime('%A, %d %b %Y')} • ECE, Policy & Systems View")

with st.spinner("Reading articles across World, USA, India & Tamil Nadu..."):
    articles = gather_intelligence()

view = st.pills(
    "Navigate",
    ["✨ Daily Brief", "🔗 Cross-Sector Map", "📰 Regional Feed"],
    default="✨ Daily Brief",
    label_visibility="collapsed"
)

st.divider()

if view == "✨ Daily Brief":
    st.subheader("Coherent Daily Synthesis")
    st.caption("Full-article explanations—no headline spam.")

    if st.button("Generate Today's Full Brief", type="primary", use_container_width=True):
        client = get_gemini_client()
        corpus = "\n\n".join([
            f"[{a['track']} | {a['region']}] {a['title']}\nContent: {a['content']}"
            for a in articles
        ])

        prompt = f"""
        You are an analytical intelligence briefer writing for an Electronics & Communication Engineering (ECE) student in Tamil Nadu, India.
        Based ONLY on the article texts below, write a clear, coherent narrative explanation of what actually happened today.
        Do NOT list raw headlines. Explain the cause, event, and real-world consequence in plain, well-structured paragraphs.

        Organize strictly into these 4 sections:
        1. **Semiconductors, Silicon & Core Tech (Priority):** Fab expansions, chip architecture, EDA, supply chain shifts, and major tech moves.
        2. **Politics & Geopolitics (World, USA, India, Tamil Nadu):** Key policy decisions, trade rules, and governance shifts across all 4 regions.
        3. **General & Major Civic Events:** Notable deaths, major public incidents, landmark rulings, or significant cultural/civic developments (skip trivial gossip).
        4. **One-Minute Executive Takeaway:** 3 sentences tying today's biggest shift together.

        Articles:
        {corpus}
        """
        def get_gemini_client():
            api_key = st.secrets.get("GEMINI_API_KEY")
            if not api_key:
                st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
                st.stop()
            return genai.Client(api_key=api_key)
            
def generate_with_fallback(client, prompt):
    for model_name in ["gemini-3.8-flash", "gemini-3.5-flash-lite"]:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=prompt
            )
            return res.text
        except Exception:
            continue
    st.warning("Gemini servers are temporarily busy. Please tap the button again in a moment.")
    st.stop()
    with st.spinner("Synthesizing articles..."):
       st.session_state["daily_brief"] = generate_with_fallback(client, prompt)
    if "daily_brief" in st.session_state:
        st.markdown(st.session_state["daily_brief"])
    elif view == "🔗 Cross-Sector Map":
        st.subheader("Cross-Sector Connection Map")
        st.caption("Tracing ripple effects across Finance, Politics, Tech & Fashion.")
    else:
        st.info("Tap **Generate Today's Full Brief** above to synthesize today's articles into a cohesive narrative.")

    if st.button("Map Today's Connections", type="primary", use_container_width=True):
        client = get_gemini_client()
        corpus = "\n\n".join([
            f"[{a['track']} | {a['region']}] {a['title']}\nContent: {a['content'][:900]}"
            for a in articles
        ])

        prompt = f"""
        Analyze today's news articles and map out the hidden and direct causal connections between:
        **Finance ↔ Politics ↔ Technology (especially Semiconductors) ↔ Fashion/Consumer Culture**.

        Explain 3 to 4 concrete chain reactions visible in today's news (for example: how a political tariff or subsidy shifts semiconductor supply chains, moves capital/finance markets, and alters consumer hardware, wearables, luxury manufacturing, or retail/fashion demand).
        If a direct link to fashion/retail isn't explicit in today's batch, trace the downstream consumer/material/supply-chain impact logically without inventing fake news.

        Articles:
        {corpus}
        """
        with st.spinner("Mapping system interconnections..."):
            st.session_state["sector_map"] = generate_with_fallback(client, prompt)

    if "sector_map" in st.session_state:
        st.markdown(st.session_state["sector_map"])
    elif view == "📰 Regional Feed":
       region_filter = st.pills(
        "Region",
        ["All", "World", "USA", "India", "Tamil Nadu"],
        default="All"
        )
       track_filter = st.pills(
        "Track",
        ["All", "Semiconductors & Tech", "Politics & Policy", "General & Major Events"],
        default="All"
        )

       filtered = [
        a for a in articles
        if (region_filter == "All" or a["region"] == region_filter)
        and (track_filter == "All" or a["track"] == track_filter)
        ]

       st.caption(f"Showing {len(filtered)} extracted stories")
       for item in filtered:
         with st.expander(f"[{item['region']}] {item['title']}"):
            st.caption(f"Category: {item['track']}")
            st.write(item["content"][:750] + ("..." if len(item["content"]) > 750 else ""))
            st.markdown(f"[Read original source]({item['link']})")
    else:
        st.info("Tap **Map Today's Connections** to see how today's policy, chip, and market moves intersect.")
