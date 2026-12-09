import streamlit as st
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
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

REGION_FEEDS = {
    "World": [
        "https://semiwiki.com/feed/",
        "https://www.eetasia.com/feed/",
        "https://www.thehindu.com/news/international/feeder/default.rss",
        "http://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "USA": [
        "https://semiwiki.com/feed/",
        "http://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
        "https://techcrunch.com/feed/",
    ],
    "India": [
        "https://www.thehindu.com/sci-tech/technology/feeder/default.rss",
        "https://www.thehindu.com/news/national/feeder/default.rss",
        "https://www.thehindu.com/feeder/default.rss",
    ],
    "Tamil Nadu": [
        "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss",
    ],
}

SEMI_TECH_TERMS = {
    "semiconductor", "chip", "chips", "wafer", "foundry", "fab", "eda",
    "tsmc", "intel", "amd", "nvidia", "qualcomm", "asml", "arm", "risc-v",
    "silicon", "transistor", "packaging", "osat", "post-silicon", "vlsi",
    "asic", "fpga", "microcontroller", "stm32", "esp32", "electronics",
    "hardware", "artificial intelligence", " ai ", "data center", "data centre",
    "5g", "telecom", "isro", "satellite", "ev ", "battery", "manufacturing"
}

POLITICS_TERMS = {
    "government", "govt", "minister", "ministry", "parliament", "congress",
    "senate", "white house", "president", "prime minister", "cm ",
    "chief minister", "election", "elections", "ballot", "bill", "law",
    "legislation", "policy", "sanction", "sanctions", "tariff", "tariffs",
    "geopolitics", "diplomacy", "treaty", "assembly", "governor", "cabinet",
    "protest", "party", "bjp", "dmk", "aiadmk", "supreme court", "high court",
    "ruling", "verdict", "judiciary"
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DailyIntelBrief/1.0)"}


def classify_story(title, summary, body=""):
    text = f" {title.lower()} {summary.lower()} {body[:500].lower()} "
    semi_score = sum(1 for term in SEMI_TECH_TERMS if term in text)
    pol_score = sum(1 for term in POLITICS_TERMS if term in text)

    if semi_score > pol_score and semi_score >= 1:
        return "Semiconductors & Tech"
    if pol_score > semi_score and pol_score >= 1:
        return "Politics & Policy"
    if semi_score >= 1 and semi_score == pol_score:
        return "Semiconductors & Tech"
    return "General & Major Events"


def extract_and_classify(entry_data):
    url = entry_data["link"]
    fallback = entry_data["summary"]
    body = fallback
    try:
        resp = requests.get(url, headers=HEADERS, timeout=3.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        cleaned = " ".join(p for p in paragraphs if len(p) > 40)
        if cleaned:
            body = cleaned[:700]
    except Exception:
        body = fallback

    track = classify_story(entry_data["title"], entry_data["summary"], body)
    return {
        "title": entry_data["title"],
        "link": url,
        "region": entry_data["region"],
        "track": track,
        "content": body,
    }


@st.cache_data(ttl=3600, show_spinner=False)
def gather_intelligence():
    candidates = []
    seen_links = set()
    bucket_counts = {}

    for region, urls in REGION_FEEDS.items():
        for url in urls:
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries[:6]:
                    link = entry.get("link", "")
                    if not link or link in seen_links:
                        continue
                    title = entry.get("title", "Untitled")
                    summary = BeautifulSoup(
                        entry.get("summary", ""), "html.parser"
                    ).get_text(" ", strip=True)[:300]
                    tentative_track = classify_story(title, summary)
                    key = (region, tentative_track)
                    if bucket_counts.get(key, 0) >= 2:
                        continue
                    seen_links.add(link)
                    bucket_counts[key] = bucket_counts.get(key, 0) + 1
                    candidates.append({
                        "title": title,
                        "link": link,
                        "region": region,
                        "summary": summary,
                    })
            except Exception:
                continue

    with ThreadPoolExecutor(max_workers=10) as executor:
        enriched = list(executor.map(extract_and_classify, candidates[:28]))
    return enriched


def get_gemini_client():
    api_key = st.secrets.get("GEMINI_API_KEY")
    if not api_key:
        st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
        st.stop()
    return genai.Client(api_key=api_key)


def synthesize_fast(client, prompt):
    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel.MINIMAL
                )
            ),
        )
        if res.text:
            return res.text
    except Exception as exc:
        st.error(f"Gemini generation failed: {exc}")
        st.stop()


st.title("📡 Daily Intel Brief")
st.caption(f"{datetime.now().strftime('%A, %d %b %Y')} • ECE, Policy & Systems View")

with st.spinner("Reading articles across World, USA, India & Tamil Nadu..."):
    articles = gather_intelligence()

view = st.pills(
    "Navigate",
    ["✨ Daily Brief", "🔗 Cross-Sector Map", "📰 Regional Feed"],
    default="✨ Daily Brief",
    label_visibility="collapsed",
) or "✨ Daily Brief"

st.divider()

if view == "✨ Daily Brief":
    st.subheader("Coherent Daily Synthesis")
    st.caption("Full-article explanations—no headline spam.")

    if st.button("Generate Today's Full Brief", type="primary", use_container_width=True):
        client = get_gemini_client()
        corpus = "\n\n".join([
            f"[{a['track']} | {a['region']}] {a['title']}\n{a['content']}"
            for a in articles
        ])

        prompt = f"""
        Write a concise, coherent narrative brief for an ECE student in Tamil Nadu based ONLY on these articles.
        Do NOT list raw headlines. Explain what happened, why, and its impact in clear paragraphs.

        Use these 4 sections:
        1. **Semiconductors, Silicon & Core Tech (Priority):** Fabs, chips, EDA, hardware supply chains, and major tech moves.
        2. **Politics & Geopolitics (World, USA, India, Tamil Nadu):** Policy, trade, and governance shifts.
        3. **General & Major Civic Events:** Notable deaths, major public incidents, landmark rulings, or major civic/cultural news (skip gossip).
        4. **One-Minute Executive Takeaway:** 3 sentences tying the main shift together.

        Articles:
        {corpus}
        """
        with st.spinner("Synthesizing with Gemini 3.5 Flash-Lite..."):
            st.session_state["daily_brief"] = synthesize_fast(client, prompt)

    if "daily_brief" in st.session_state:
        st.markdown(st.session_state["daily_brief"])
    else:
        st.info("Tap **Generate Today's Full Brief** above to synthesize today's articles.")

elif view == "🔗 Cross-Sector Map":
    st.subheader("Cross-Sector Connection Map")
    st.caption("Tracing ripple effects across Finance, Politics, Tech & Fashion.")

    if st.button("Map Today's Connections", type="primary", use_container_width=True):
        client = get_gemini_client()
        corpus = "\n\n".join([
            f"[{a['track']} | {a['region']}] {a['title']}\n{a['content'][:500]}"
            for a in articles
        ])

        prompt = f"""
        Trace 3 concrete causal chains connecting **Finance ↔ Politics ↔ Technology (especially Semiconductors) ↔ Fashion/Consumer Culture** from today's articles.
        Explain downstream supply-chain, market, hardware, or consumer/fashion effects logically without inventing facts.

        Articles:
        {corpus}
        """
        with st.spinner("Mapping connections with Gemini 3.5 Flash-Lite..."):
            st.session_state["sector_map"] = synthesize_fast(client, prompt)

    if "sector_map" in st.session_state:
        st.markdown(st.session_state["sector_map"])
    else:
        st.info("Tap **Map Today's Connections** to see cross-sector links.")

elif view == "📰 Regional Feed":
    region_filter = st.pills(
        "Region",
        ["All", "World", "USA", "India", "Tamil Nadu"],
        default="All",
    ) or "All"

    track_filter = st.pills(
        "Track",
        ["All", "Semiconductors & Tech", "Politics & Policy", "General & Major Events"],
        default="All",
    ) or "All"

    filtered = [
        a for a in articles
        if (region_filter == "All" or a["region"] == region_filter)
        and (track_filter == "All" or a["track"] == track_filter)
    ]

    st.caption(f"Showing {len(filtered)} extracted stories")
    if not filtered:
        st.info(f"No {track_filter} stories found for {region_filter} in this batch. Switch Track to All to see all stories for {region_filter}.")
    for item in filtered:
        with st.expander(f"[{item['region']} • {item['track']}] {item['title']}"):
            st.write(item["content"] + ("..." if len(item["content"]) >= 700 else ""))
            st.markdown(f"[Read original source]({item['link']})")
