"""Autonomous eBay -> CompSniper -> Discord Deal Hunter for The Cipher.

Targets 2017-present NFL Buy It Now singles that comp at $40-$90 (30-day median)
and can be bought All-In (Price + Shipping + 6% Sales Tax) for >= 15% below comp.
Designed to run on a GitHub Actions schedule within a ~2,000 CompSniper tokens/month budget.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import statistics
import tomllib
import requests

# ---------------------------------------------------------------------------
# Configuration (override via env vars if desired)
# ---------------------------------------------------------------------------
MIN_COMP_USD = float(os.environ.get("MIN_COMP_USD", "40.0"))
MAX_COMP_USD = float(os.environ.get("MAX_COMP_USD", "90.0"))
MIN_DISCOUNT_PCT = float(os.environ.get("MIN_DISCOUNT_PCT", "15.0"))
SALES_TAX_RATE = float(os.environ.get("SALES_TAX_RATE", "0.06"))  # 6% KY sales tax
EBAY_FEE_RATE = 0.1325
OUTBOUND_SHIPPING = 4.50
PSA_GRADING_COST = 47.00
MIN_SLAB_NET_PROFIT = 5.00
BUYER_ZIP = os.environ.get("BUYER_ZIP", "40202")  # Louisville, KY for calculated shipping
EBAY_HEADERS_CTX = f"contextualLocation=country%3DUS%2Czip%3D{BUYER_ZIP}"
DEFAULT_CALC_SHIP = 5.50

DAILY_COMP_CAP = int(os.environ.get("DAILY_COMP_CAP", "50"))      # ~50 cards/day (~62 tokens/day at ~1.25/card)
MAX_COMPS_PER_RUN = int(os.environ.get("MAX_COMPS_PER_RUN", "16")) # 16 per run (2 per query x 8 queries)
MIN_COMP_COUNT = 2
COMP_CACHE_DAYS = int(os.environ.get("COMP_CACHE_DAYS", "30"))    # Re-comp a card+grade after 30 days
MAX_CACHE_ENTRIES = int(os.environ.get("MAX_CACHE_ENTRIES", "1600")) # <=1,600 x 3 runs + broad = <5,000 eBay calls/day

SEARCH_QUERIES = [
    "NFL PSA 10",
    "NFL PSA 9",
    "NFL BGS 9.5",
    "NFL BGS 10",
    "NFL Auto",
    "NFL SP",
    "NFL SSP",
    "NFL Case Hit",
]

STATE_FILE = Path(__file__).parent / "seen_listings.json"

JUNK_TITLE_RE = re.compile(
    r"\b(lot|lots|pick\s+your|you\s+pick|choose\s+your|complete\s+your\s+set|"
    r"break|pyt|pyp|team\s+set|repack|mystery|hot\s+pack|digital|bunt|blitz|huddle|"
    r"custom|reprint|rp|proxy|aceo|empty\s+box|box\s+only|wrapper|checklist|"
    r"base\s+set|1\s+card\s+of|read\s+description)\b",
    re.IGNORECASE,
)
UPSIDE_RE = re.compile(
    r"\b(psa\s*(?:9|10)|bgs\s*(?:9\.5|10)|auto|autograph|rpa|ssp|sp|case\s*hit|downtown|kaboom|color\s*blast|stained\s*glass)\b|/\d+",
    re.IGNORECASE,
)
SPECIFICITY_RE = re.compile(
    r"(/\d+|#\s*\d+|\b\d{1,4}\b(?<!2017)(?<!2018)(?<!2019)(?<!2020)(?<!2021)(?<!2022)(?<!2023)(?<!2024)(?<!2025)(?<!2026)|"
    r"\b(?:silver|holo|disco|wave|ice|cracked|shimmer|scope|pulsar|mojo|tiger|zebra|peacock|snakeskin|camo|"
    r"red|blue|green|orange|purple|pink|gold|black|white|teal|aqua|neon|hyper|laser|velocity|checkerboard|"
    r"auto|autograph|rpa|patch|downtown|kaboom|color\s*blast|stained\s*glass|micro\s*mosaic|explosive)\b)",
    re.IGNORECASE,
)
INSERT_AND_OTHER_SET_WORDS = [
    "draft", "flashback", "emergent", "portals", "prizm break", "fireworks", "hype",
    "prizmatic", "instant impact", "premier jersey", "rookie gear", "variation",
    "select", "mosaic", "optic", "donruss", "rookies & stars", "chronicles",
    "contenders", "illusions", "zenith", "score", "prestige", "absolute",
]
NOISE_RE = re.compile(
    r"\b(?:gem\s*mint|mint|nm-mt|nm|near\s*mint|invest|hot|rare|look|l@@k|read|"
    r"free\s*ship(?:ping)?|ship|fast|ebay|card|cards|football|basketball|baseball|rc|rookie|"
    r"panini|topps|upper\s*deck|nfl|nba|mlb|"
    r"arizona|atlanta|baltimore|buffalo|carolina|chicago|cincinnati|cleveland|dallas|denver|"
    r"detroit|green\s*bay|houston|indianapolis|jacksonville|kansas\s*city|las\s*vegas|los\s*angeles|"
    r"miami|minnesota|new\s*england|new\s*orleans|new\s*york|philadelphia|pittsburgh|san\s*francisco|"
    r"seattle|tampa\s*bay|tennessee|washington|"
    r"cardinals|falcons|ravens|bills|panthers|bears|bengals|browns|cowboys|broncos|lions|"
    r"packers|texans|colts|jaguars|chiefs|raiders|chargers|rams|dolphins|vikings|patriots|"
    r"saints|giants|jets|eagles|steelers|49ers|niners|seahawks|buccaneers|bucs|titans|commanders)\b",
    re.IGNORECASE,
)
GRADE_NOISE_RE = re.compile(r"\b(?:psa|bgs|sgc|cgc)\s*\d+(?:\.\d+)?\??", re.IGNORECASE)


def load_secret(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    secrets_path = Path(__file__).parent / ".streamlit" / "secrets.toml"
    if secrets_path.exists():
        try:
            with open(secrets_path, "rb") as f:
                data = tomllib.load(f)
            return str(data.get(name, "")).strip()
        except Exception:
            pass
    return ""


def is_specific_query(comp_q: str) -> bool:
    """Ensure the query has at least 4 words plus a card #, /#, parallel, or auto (ignoring grade numbers like PSA 10)."""
    no_grade = GRADE_NOISE_RE.sub(" ", comp_q or "")
    return len(comp_q.split()) >= 4 and bool(SPECIFICITY_RE.search(no_grade))


def load_state() -> dict:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if data.get("date") != today:
                data["date"] = today
                data["comps_today"] = 0
            data.setdefault("seen_ids", [])
            # Auto-prune legacy vague cache entries (missing card # / parallel / specificity)
            raw_cc = data.get("comp_cache") or {}
            data["comp_cache"] = {
                k: v for k, v in raw_cc.items()
                if is_specific_query(k.rsplit("|", 1)[0])
            }
            data.setdefault("alerted", {})
            return data
        except Exception:
            pass
    return {"date": today, "comps_today": 0, "seen_ids": [], "comp_cache": {}, "alerted": {}}


def save_state(state: dict) -> None:
    now_dt = datetime.now(timezone.utc)
    # Prune comp_cache entries older than COMP_CACHE_DAYS and cap at MAX_CACHE_ENTRIES
    fresh_cache: dict[str, dict] = {}
    for k, v in (state.get("comp_cache") or {}).items():
        try:
            dt = datetime.strptime(v.get("date", ""), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if (now_dt - dt).days <= COMP_CACHE_DAYS:
                fresh_cache[k] = v
        except Exception:
            continue
    if len(fresh_cache) > MAX_CACHE_ENTRIES:
        sorted_items = sorted(
            fresh_cache.items(),
            key=lambda kv: (kv[1].get("last_hit", ""), kv[1].get("date", "")),
        )
        fresh_cache = dict(sorted_items[-MAX_CACHE_ENTRIES:])
    state["comp_cache"] = fresh_cache
    state["seen_ids"] = (state.get("seen_ids") or [])[-MAX_CACHE_ENTRIES:]
    if len(state.get("alerted") or {}) > MAX_CACHE_ENTRIES:
        keys = list(state["alerted"].keys())[-MAX_CACHE_ENTRIES:]
        state["alerted"] = {k: state["alerted"][k] for k in keys}
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def get_ebay_token(app_id: str, cert_id: str) -> str:
    r = requests.post(
        "https://api.ebay.com/identity/v1/oauth2/token",
        auth=(app_id, cert_id),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def classify_condition(title: str) -> str:
    u = title.upper()
    if re.search(r"\bPSA\b[^\d]{0,18}\b10\b", u):
        return "PSA 10"
    if re.search(r"\bPSA\b[^\d]{0,18}\b9\b(?!\.5)", u):
        return "PSA 9"
    if re.search(r"\b(?:BGS|BECKETT|BVG)\b[^\d]{0,18}\b10\b", u):
        return "BGS 10"
    if re.search(r"\b(?:BGS|BECKETT|BVG)\b[^\d]{0,18}\b9\.5\b", u):
        return "BGS 9.5"
    if re.search(r"\b(?:BGS|BECKETT|BVG)\b[^\d]{0,18}\b9\b(?!\.5)", u):
        return "BGS 9"
    if re.search(r"\bSGC\b[^\d]{0,18}\b10\b", u):
        return "SGC 10"
    if re.search(r"\b(?:PSA|BGS|BECKETT|SGC|CGC)\b[^\d]{0,15}\b\d+(?:\.\d+)?\b", u):
        return "Other Slab"
    return "Raw"


def clean_title_for_comp(title: str, cond: str = "Raw") -> str:
    cleaned = re.sub(r"\b\d+(/\d+)\b", r"\1", title or "")  # 071/150 -> /150 so other copies match
    cleaned = re.sub(r"[^\w\s#/\-]", " ", cleaned)
    cleaned = NOISE_RE.sub(" ", cleaned)
    if cond == "Raw":
        cleaned = GRADE_NOISE_RE.sub(" ", cleaned)
    tokens = [t.lstrip("#") for t in cleaned.split() if len(t) > 1 or t.isdigit()]
    return " ".join(tokens[:10])


def _extract_shipping(it: dict) -> float:
    opts = it.get("shippingOptions") or []
    if not opts:
        return DEFAULT_CALC_SHIP
    try:
        return float(opts[0]["shippingCost"]["value"])
    except (KeyError, TypeError, ValueError):
        return DEFAULT_CALC_SHIP


def fetch_ebay_candidates(token: str, query: str, ask_min: float, ask_max: float) -> list[dict]:
    r = requests.get(
        "https://api.ebay.com/buy/browse/v1/item_summary/search",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "X-EBAY-C-ENDUSERCTX": EBAY_HEADERS_CTX,
        },
        params={
            "q": query,
            "limit": 50,
            "category_ids": "261328",
            "sort": "newlyListed",
            "filter": f"buyingOptions:{{FIXED_PRICE}},price:[{ask_min:.2f}..{ask_max:.2f}],priceCurrency:USD",
        },
        timeout=20,
    )
    if r.status_code != 200:
        print(f"eBay HTTP {r.status_code} for '{query}': {r.text[:150]}")
        return []
    out = []
    for it in r.json().get("itemSummaries", []):
        title = it.get("title", "")
        if JUNK_TITLE_RE.search(title) or not UPSIDE_RE.search(title):
            continue
        yrs = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", title)]
        if yrs and max(yrs) < 2017:
            continue
        try:
            price = float(it["price"]["value"])
        except (KeyError, TypeError, ValueError):
            continue
        ship = _extract_shipping(it)
        all_in = round((price + ship) * (1.0 + SALES_TAX_RATE), 2)
        if all_in > MAX_COMP_USD * (1.0 - MIN_DISCOUNT_PCT / 100.0):
            continue
        cond = classify_condition(title)
        if cond == "Other Slab":
            continue
        comp_q = clean_title_for_comp(title, cond)
        if not is_specific_query(comp_q):
            continue
        out.append(
            {
                "id": it.get("itemId") or it.get("itemWebUrl", ""),
                "title": title,
                "cond": cond,
                "price": price,
                "ship": ship,
                "all_in": all_in,
                "comp_q": comp_q,
                "url": it.get("itemWebUrl", ""),
                "thumb": (it.get("thumbnailImages") or [{}])[0].get("imageUrl") or (it.get("image") or {}).get("imageUrl", ""),
            }
        )
    return out


def search_ebay_for_cached_card(
    token: str,
    comp_q: str,
    target_cond: str,
    max_all_in: float,
    comp_val: float = 0.0,
    raw_max_all_in: float = 0.0,
) -> list[dict]:
    """Search eBay (0 CompSniper tokens) for a cached card+grade (BIN hits, Best Offer, & Raw->PSA 9)."""
    # Query up to comp_val (if known) so Best Offer listings at/near comp are also surfaced
    ceil_usd = max(max_all_in, comp_val) if comp_val > 0 else max_all_in
    ask_max = round(ceil_usd / (1.0 + SALES_TAX_RATE), 2)
    base_q = " ".join(GRADE_NOISE_RE.sub(" ", comp_q).split())
    search_q = base_q if (target_cond == "PSA 9" and raw_max_all_in > 1.0 and len(base_q.split()) >= 3) else comp_q
    r = requests.get(
        "https://api.ebay.com/buy/browse/v1/item_summary/search",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "X-EBAY-C-ENDUSERCTX": EBAY_HEADERS_CTX,
        },
        params={
            "q": search_q,
            "limit": 15,
            "category_ids": "261328",
            "sort": "price",
            "filter": f"buyingOptions:{{FIXED_PRICE}},price:[1.00..{ask_max:.2f}],priceCurrency:USD",
        },
        timeout=15,
    )
    if r.status_code != 200:
        return []
    optional_tags = {"sp", "ssp", "case", "hit", "variation"}
    req_tokens = [tok.lower() for tok in comp_q.split() if len(tok) > 1 and tok.lower() not in optional_tags]
    req_tokens_raw = [tok.lower() for tok in base_q.split() if len(tok) > 1 and tok.lower() not in optional_tags]
    hits = []
    for it in r.json().get("itemSummaries", []):
        title = it.get("title", "")
        t_low = title.lower()
        if JUNK_TITLE_RE.search(title):
            continue
        item_cond = classify_condition(title)
        if item_cond == target_cond:
            active_tokens = req_tokens
        elif target_cond == "PSA 9" and raw_max_all_in > 1.0 and item_cond == "Raw":
            active_tokens = req_tokens_raw
        else:
            continue
        if active_tokens and not all(tok in t_low for tok in active_tokens):
            continue
        if any(w in t_low and not any(w in req for req in active_tokens) for w in INSERT_AND_OTHER_SET_WORDS):
            continue
        try:
            price = float(it["price"]["value"])
        except (KeyError, TypeError, ValueError):
            continue
        ship = _extract_shipping(it)
        all_in = round((price + ship) * (1.0 + SALES_TAX_RATE), 2)
        buy_opts = set(it.get("buyingOptions") or [])
        is_best_offer = "BEST_OFFER" in buy_opts
        if item_cond == "Raw":
            if all_in > raw_max_all_in:
                continue
            deal_type = "RAW_TO_SLAB"
            max_offer = 0.0
        elif all_in <= max_all_in:
            deal_type = "BIN"
            max_offer = 0.0
        elif is_best_offer and comp_val > 0 and all_in <= comp_val:
            max_offer = round((max_all_in / (1.0 + SALES_TAX_RATE)) - ship, 2)
            if max_offer <= 1.0:
                continue
            deal_type = "BEST_OFFER"
        else:
            continue
        hits.append(
            {
                "id": it.get("itemId") or it.get("itemWebUrl", ""),
                "title": title,
                "cond": item_cond,
                "price": price,
                "ship": ship,
                "all_in": all_in,
                "deal_type": deal_type,
                "max_offer": max_offer,
                "comp_q": comp_q,
                "raw_base_q": base_q,
                "url": it.get("itemWebUrl", ""),
                "thumb": (it.get("thumbnailImages") or [{}])[0].get("imageUrl") or (it.get("image") or {}).get("imageUrl", ""),
            }
        )
    return hits


def fetch_compsniper_median(cs_key: str, query: str, target_cond: str) -> tuple[float, int, float, float]:
    r = requests.get(
        "https://api.compsniper.com/v1/scrape",
        params={"keyword": query, "sold": "true", "ebaySite": "ebay.com"},
        headers={"Authorization": f"Bearer {cs_key}"},
        timeout=25,
    )
    if r.status_code != 200:
        print(f"CompSniper HTTP {r.status_code} for '{query}'")
        return 0.0, 0, 0.0, 0.0
    optional_tags = {"sp", "ssp", "case", "hit", "variation"}
    req_tokens = [tok.lower() for tok in query.split() if len(tok) > 1 and tok.lower() not in optional_tags]
    prices = []
    for it in r.json().get("items", []):
        title = str(it.get("title") or "")
        t_low = title.lower()
        if JUNK_TITLE_RE.search(title):
            continue
        if req_tokens and not all(tok in t_low for tok in req_tokens):
            continue
        if any(w in t_low and not any(w in req for req in req_tokens) for w in INSERT_AND_OTHER_SET_WORDS):
            continue
        if classify_condition(title) != target_cond:
            continue
        try:
            p = float(it.get("soldPrice"))
            if p > 0:
                prices.append(p)
        except (TypeError, ValueError):
            continue
    if len(prices) < MIN_COMP_COUNT:
        return 0.0, len(prices), 0.0, 0.0
    return float(statistics.median(prices)), len(prices), float(min(prices)), float(max(prices))


def send_discord_alert(
    webhook_url: str,
    cand: dict,
    comp_val: float,
    comp_cnt: int,
    disc_pct: float,
    est_net: float,
    comp_min: float = 0.0,
    comp_max: float = 0.0,
    is_drop: bool = False,
    psa10_comp: float = 0.0,
) -> None:
    deal_type = cand.get("deal_type", "BIN")
    sold_q = requests.utils.quote(f"{cand['comp_q']} {cand['cond']}".strip())
    sold_url = f"https://www.ebay.com/sch/i.html?_nkw={sold_q}&LH_Sold=1&LH_Complete=1&_sop=13"
    range_txt = f" | ${comp_min:.0f}–${comp_max:.0f}" if comp_max > 0 else ""

    if deal_type == "RAW_TO_SLAB":
        base_q = cand.get("raw_base_q") or cand["comp_q"]
        psa9_sold_url = f"https://www.ebay.com/sch/i.html?_nkw={requests.utils.quote(f'{base_q} PSA 9')}&LH_Sold=1&LH_Complete=1&_sop=13"
        psa10_sold_url = f"https://www.ebay.com/sch/i.html?_nkw={requests.utils.quote(f'{base_q} PSA 10')}&LH_Sold=1&LH_Complete=1&_sop=13"
        total_in = cand["all_in"] + PSA_GRADING_COST
        roi_pct = (est_net / total_in * 100.0) if total_in > 0 else 0.0
        p10_txt = f"\nPSA 10 Upside: **${psa10_comp:.2f}**" if psa10_comp > 0 else ""
        embed = {
            "title": f"💎 RAW→PSA 9 (+${est_net:.2f} Floor) — {cand['title'][:155]}",
            "url": cand["url"],
            "color": 0x06B6D4,
            "fields": [
                {"name": "Raw All-In + $47 Grade", "value": f"**${cand['all_in']:.2f}** raw + **$47.00** = **${total_in:.2f}**", "inline": True},
                {"name": "PSA 9 Floor (30d)", "value": f"**${comp_val:.2f}** ({comp_cnt} comps{range_txt}){p10_txt}", "inline": True},
                {"name": "PSA 9 Floor Net", "value": f"**+${est_net:.2f}** ({roi_pct:.1f}% ROI)", "inline": True},
                {"name": "Verify Links", "value": f"`{base_q}`\n[View Raw Listing ↗]({cand['url']}) • [PSA 9 Comps ↗]({psa9_sold_url}) • [PSA 10 Comps ↗]({psa10_sold_url})", "inline": False},
            ],
            "footer": {"text": "The Cipher • Autonomous Heist Hunter (Raw→PSA 9 Floor)"},
        }
    else:
        if deal_type == "BEST_OFFER":
            title_prefix = f"🤝 BEST OFFER (Offer ≤ ${cand['max_offer']:.2f})"
            color = 0x3B82F6
            allin_lbl = f"Listed **${cand['all_in']:.2f}** (${cand['price']:.2f} + ${cand['ship']:.2f} ship)\nTarget All-In ≤ **${cand['max_offer'] + cand['ship']:.2f}** + tax"
        else:
            drop_tag = " 📉 PRICE DROP" if is_drop else ""
            title_prefix = f"🔥 {disc_pct:.1f}% OFF{drop_tag}"
            color = 0xF59E0B if (disc_pct >= 25.0 or est_net >= 15.0) else 0x10B981
            allin_lbl = f"**${cand['all_in']:.2f}** (${cand['price']:.2f} + ${cand['ship']:.2f} ship)"

        roi_pct = (est_net / cand["all_in"] * 100.0) if cand["all_in"] > 0 else 0.0
        embed = {
            "title": f"{title_prefix} — {cand['title'][:170]}",
            "url": cand["url"],
            "color": color,
            "fields": [
                {"name": "All-In (w/ 6% Tax)", "value": allin_lbl, "inline": True},
                {"name": f"30d {cand['cond']} Median", "value": f"**${comp_val:.2f}** ({comp_cnt} comps{range_txt})", "inline": True},
                {"name": "Est. Net Profit (eBay)", "value": f"**+${est_net:.2f}** ({roi_pct:.1f}% ROI)", "inline": True},
                {"name": "Comp Query & Verify", "value": f"`{cand['comp_q']}`\n[View Listing ↗]({cand['url']}) • [Verify Sold Comps ↗]({sold_url})", "inline": False},
            ],
            "footer": {"text": "The Cipher • Autonomous Heist Hunter"},
        }
    if cand.get("thumb"):
        embed["thumbnail"] = {"url": cand["thumb"]}
    r = requests.post(webhook_url, json={"embeds": [embed]}, timeout=15)
    if r.status_code >= 300:
        print(f"Discord webhook HTTP {r.status_code}: {r.text[:150]}")


def main() -> None:
    app_id = load_secret("EBAY_APP_ID")
    cert_id = load_secret("EBAY_CERT_ID")
    cs_key = load_secret("COMPSNIPER_API_KEY")
    webhook_url = load_secret("DISCORD_WEBHOOK_URL")

    if not app_id or not cert_id or not cs_key:
        print("Missing EBAY_APP_ID, EBAY_CERT_ID, or COMPSNIPER_API_KEY.")
        return

    state = load_state()
    if state["comps_today"] >= DAILY_COMP_CAP:
        print(f"Daily CompSniper cap reached ({state['comps_today']}/{DAILY_COMP_CAP}). Skipping run.")
        return

    tax_mult = 1.0 + SALES_TAX_RATE
    ask_min = round((MIN_COMP_USD * 0.35) / tax_mult, 2)
    ask_max = round((MAX_COMP_USD * (1.0 - MIN_DISCOUNT_PCT / 100.0)) / tax_mult, 2)

    token = get_ebay_token(app_id, cert_id)
    comp_cache = state.get("comp_cache", {})
    alerted = state.get("alerted", {})
    seen_set = set(state.get("seen_ids", []))
    today = state["date"]

    # 1. Targeted eBay check of EVERY card in comp_cache (0 CompSniper tokens)
    cache_items = list(comp_cache.items())
    psa10_by_base = {}
    for k10, v10 in cache_items:
        if k10.endswith("|PSA 10"):
            b10 = " ".join(GRADE_NOISE_RE.sub(" ", k10.rsplit("|", 1)[0]).split()).lower()
            if b10:
                psa10_by_base[b10] = float(v10.get("comp", 0.0))
    cache_hits = 0
    if cache_items:
        def _check_one(item_pair):
            ckey_, cinfo_ = item_pair
            parts_ = ckey_.rsplit("|", 1)
            if len(parts_) != 2:
                return []
            cq_, cond_ = parts_
            comp_v = float(cinfo_.get("comp", 0.0))
            comp_c = int(cinfo_.get("cnt", 0))
            comp_min_ = float(cinfo_.get("min", 0.0))
            comp_max_ = float(cinfo_.get("max", 0.0))
            if comp_v < MIN_COMP_USD or comp_v > MAX_COMP_USD:
                return []
            max_buy_ = round(comp_v * (1.0 - MIN_DISCOUNT_PCT / 100.0), 2)
            raw_max_ = (
                round((comp_v * (1.0 - EBAY_FEE_RATE)) - OUTBOUND_SHIPPING - PSA_GRADING_COST - MIN_SLAB_NET_PROFIT, 2)
                if cond_ == "PSA 9" else 0.0
            )
            found_ = search_ebay_for_cached_card(token, cq_, cond_, max_buy_, comp_val=comp_v, raw_max_all_in=raw_max_)
            return [(f, comp_v, comp_c, comp_min_, comp_max_, max_buy_) for f in found_]

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(_check_one, pair) for pair in cache_items]
            for fut in as_completed(futs):
                try:
                    for cand, comp_val, comp_cnt, c_min, c_max, max_buy_ in fut.result():
                        deal_type = cand.get("deal_type", "BIN")
                        is_bo = deal_type == "BEST_OFFER"
                        is_r2s = deal_type == "RAW_TO_SLAB"
                        disc_pct = ((comp_val - cand["all_in"]) / comp_val) * 100.0
                        if not is_bo and not is_r2s and disc_pct < MIN_DISCOUNT_PCT:
                            continue
                        prev_alert = alerted.get(cand["id"])
                        if prev_alert is not None and cand["all_in"] >= float(prev_alert):
                            continue
                        is_drop = prev_alert is not None and cand["all_in"] < float(prev_alert)
                        alerted[cand["id"]] = cand["all_in"]
                        if is_r2s:
                            est_net = (comp_val * (1.0 - EBAY_FEE_RATE)) - OUTBOUND_SHIPPING - PSA_GRADING_COST - cand["all_in"]
                            psa10_up = psa10_by_base.get((cand.get("raw_base_q") or "").lower(), 0.0)
                            tag_lbl = f"RAW->PSA 9 +${est_net:.2f}"
                        else:
                            psa10_up = 0.0
                            ckey_hit = f"{cand['comp_q'].lower()}|{cand['cond']}"
                            if not is_bo and ckey_hit in comp_cache:
                                prev_cached_allin = comp_cache[ckey_hit].get("last_all_in")
                                if prev_cached_allin is not None and cand["all_in"] < float(prev_cached_allin):
                                    is_drop = True
                                comp_cache[ckey_hit]["prev_all_in"] = prev_cached_allin
                                comp_cache[ckey_hit]["last_all_in"] = round(cand["all_in"], 2)
                                comp_cache[ckey_hit]["last_hit"] = today
                            buy_basis = max_buy_ if is_bo else cand["all_in"]
                            est_net = (comp_val * (1.0 - EBAY_FEE_RATE)) - OUTBOUND_SHIPPING - buy_basis
                            tag_lbl = "BEST OFFER" if is_bo else f"{disc_pct:.1f}% off"
                        cache_hits += 1
                        print(f"CACHE HIT ({tag_lbl}, 0 tokens): {cand['title']} | All-In ${cand['all_in']:.2f} vs Cached Comp ${comp_val:.2f}")
                        if webhook_url:
                            send_discord_alert(webhook_url, cand, comp_val, comp_cnt, disc_pct, est_net, c_min, c_max, is_drop, psa10_up)
                except Exception:
                    continue

    # 2. Free eBay scan (0 CompSniper tokens) across all 8 queries for new unseen cards
    buckets: list[list[dict]] = []
    seen_ebay_this_run: set[str] = set()
    for q in SEARCH_QUERIES:
        q_new = []
        for cand in fetch_ebay_candidates(token, q, ask_min, ask_max):
            cid = cand["id"]
            if not cid or cid in seen_ebay_this_run:
                continue
            seen_ebay_this_run.add(cid)
            ckey = f"{cand['comp_q'].lower()}|{cand['cond']}"
            if ckey not in comp_cache and cid not in seen_set:
                q_new.append(cand)
        buckets.append(q_new)

    # 3. Round-robin unseen cards for fresh CompSniper checks
    start_q = (state["comps_today"] // max(MAX_COMPS_PER_RUN, 1)) % len(buckets)
    rotated = buckets[start_q:] + buckets[:start_q]
    candidates: list[dict] = []
    max_len = max((len(b) for b in rotated), default=0)
    for idx_b in range(max_len):
        for b in rotated:
            if idx_b < len(b):
                candidates.append(b[idx_b])

    print(f"Checked {len(cache_items)} cached cards on eBay (0 tokens) | Found {len(candidates)} new eBay candidates.")
    checked = 0
    hits = 0
    for cand in candidates:
        if checked >= MAX_COMPS_PER_RUN or state["comps_today"] >= DAILY_COMP_CAP:
            break
        state["seen_ids"].append(cand["id"])
        state["comps_today"] += 1
        checked += 1

        comp_val, comp_cnt, comp_min, comp_max = fetch_compsniper_median(cs_key, cand["comp_q"], cand["cond"])
        ckey = f"{cand['comp_q'].lower()}|{cand['cond']}"
        comp_cache[ckey] = {
            "comp": round(comp_val, 2),
            "min": round(comp_min, 2),
            "max": round(comp_max, 2),
            "cnt": comp_cnt,
            "ship": round(cand["ship"], 2),
            "url": cand["url"],
            "date": today,
            "last_hit": "",
        }
        print(f"  [{checked}] '{cand['comp_q']}' ({cand['cond']}): {comp_cnt} comps, median ${comp_val:.2f} vs All-In ${cand['all_in']:.2f}")
        if comp_val < MIN_COMP_USD or comp_val > MAX_COMP_USD:
            continue
        disc_pct = ((comp_val - cand["all_in"]) / comp_val) * 100.0
        if disc_pct < MIN_DISCOUNT_PCT:
            continue

        comp_cache[ckey]["last_hit"] = today
        comp_cache[ckey]["last_all_in"] = round(cand["all_in"], 2)
        alerted[cand["id"]] = cand["all_in"]
        est_net = (comp_val * (1.0 - EBAY_FEE_RATE)) - OUTBOUND_SHIPPING - cand["all_in"]
        hits += 1
        print(f"HIT ({disc_pct:.1f}% off): {cand['title']} | All-In ${cand['all_in']:.2f} vs Comp ${comp_val:.2f}")
        if webhook_url:
            send_discord_alert(webhook_url, cand, comp_val, comp_cnt, disc_pct, est_net, comp_min, comp_max)

    save_state(state)
    print(f"Run complete: {len(comp_cache)} cached cards | {cache_hits} free cache hits | {checked} new comped ({state['comps_today']}/{DAILY_COMP_CAP} today), {hits} new deals alerted.")


if __name__ == "__main__":
    main()
