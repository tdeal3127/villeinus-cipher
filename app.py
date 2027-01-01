import base64
import hmac
import os
from pathlib import Path
import re
import time
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components

# ---------------------------------------------------------------------------
# Page Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="The Cypher | Ville-In-Us Cards",
    page_icon="🟣",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Ville-In-Us Cards Brand Theme ("The Underground Vault" - Crimson & Violet)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:ital,wght@1,700&family=Metal+Mania&family=Orbitron:wght@800;900&display=swap');

    /* Main Underground Vault Background with Subtle Radial Crimson/Purple Glow */
    .stApp {
        background:
            radial-gradient(circle at 50% 10%, rgba(255, 29, 88, 0.14) 0%, rgba(147, 51, 234, 0.14) 32%, rgba(9, 9, 14, 0.98) 70%),
            #09090e !important;
        color: #f8fafc;
    }

    /* Sidebar Styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0d0b14 0%, #120f1d 100%) !important;
        border-right: 1px solid rgba(168, 85, 247, 0.25);
    }

    /* Underground Vault Pill Badge */
    .vault-pill {
        display: inline-block;
        padding: 5px 16px;
        border-radius: 9999px;
        background: rgba(20, 18, 32, 0.9);
        border: 1px solid rgba(168, 85, 247, 0.35);
        color: #cbd5e1;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.16em;
        text-transform: uppercase;
        margin-bottom: 10px;
        box-shadow: 0 0 18px rgba(168, 85, 247, 0.15);
    }

    /* Brand Gradient Hero Title (Matches VILLE-IN-US CARDS Logo Font & Colors) */
    .brand-hero-title {
        display: inline-block;
        font-family: 'Orbitron', 'Russo One', 'Arial Black', sans-serif !important;
        font-size: clamp(1.9rem, 3.6vw, 2.75rem);
        font-weight: 900 !important;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        background: linear-gradient(180deg, #e11d48 12%, #9333ea 52%, #be123c 92%);
        -webkit-background-clip: text;
        background-clip: text;
        -webkit-text-fill-color: transparent;
        -webkit-text-stroke: 1.5px #c084fc;
        paint-order: stroke fill;
        filter: drop-shadow(0 0 12px rgba(168, 85, 247, 0.55)) drop-shadow(0 0 24px rgba(225, 29, 72, 0.3));
        margin: 2px 0 8px 0;
        line-height: 1.2;
    }

    .brand-subtitle {
        color: #94a3b8;
        font-size: 0.95rem;
        margin-bottom: 1.2rem;
    }

    /* Metadata Status Strip */
    .comp-metadata-bar {
        background: rgba(19, 19, 29, 0.88);
        border: 1px solid rgba(168, 85, 247, 0.3);
        border-left: 4px solid #e11d74;
        border-radius: 10px;
        padding: 12px 18px;
        margin-bottom: 18px;
        font-size: 0.92rem;
        color: #e2e8f0;
    }

    /* Vault Container Cards (Path A, Path B, Path C) */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(19, 19, 28, 0.92) !important;
        border: 1px solid rgba(168, 85, 247, 0.28) !important;
        border-radius: 14px !important;
        box-shadow: 0 8px 30px rgba(0, 0, 0, 0.45), 0 0 20px rgba(147, 51, 234, 0.08) !important;
        padding: 6px !important;
    }

    /* Metric Value Typography */
    div[data-testid="stMetricValue"] {
        font-weight: 800 !important;
        color: #ffffff !important;
    }

    div[data-testid="stMetricLabel"] {
        text-transform: uppercase;
        letter-spacing: 0.05em;
        font-size: 0.75rem !important;
        color: #a1a1aa !important;
    }

    /* Tier 2 Clickable Expander Styling - High-Visibility Neon Border */
    details[data-testid="stExpander"] {
        background: linear-gradient(90deg, rgba(255, 30, 86, 0.10) 0%, rgba(168, 85, 247, 0.14) 100%) !important;
        border: 1px solid rgba(192, 38, 211, 0.45) !important;
        border-radius: 10px !important;
        margin-top: 10px !important;
    }

    details[data-testid="stExpander"] summary {
        font-weight: 700 !important;
        color: #f5d0fe !important;
    }

    details[data-testid="stExpander"] summary:hover {
        color: #ffffff !important;
    }

    /* Ensure Dark Inputs/Selectboxes/Text on Mobile & Cloud */
    header[data-testid="stHeader"] {
        background: transparent !important;
    }
    div[data-baseweb="select"] > div,
    div[data-baseweb="input"] > div,
    textarea {
        background-color: #13131d !important;
        color: #f8fafc !important;
        border-color: rgba(168, 85, 247, 0.35) !important;
    }
    p, li, label, span {
        color: #f1f5f9;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Fixed Friction Constants from PROJECT_SPEC.md
EBAY_FEE_RATE = 0.1325          # 13.25% eBay Final Value Fee (default)
OUTBOUND_SHIPPING = 4.50        # $4.50 Ground Advantage bubble mailer + supplies
PSA_GRADING_COST = 47.00        # $39.99 Value tier + ~$7.01 amortized shipping/prep

PLATFORM_FEE_RATES = {
    "eBay": 0.1325,
    "TikTok Shop": 0.0800,
    "Whatnot": 0.1090,
    "MySlabs": 0.0490,
    "In-Person / Cash": 0.0000,
    "Custom": None,
}


def get_active_platform_fee() -> tuple[str, float]:
    """Return (platform_name, fee_rate_decimal) from session state, defaulting to eBay 13.25%."""
    platform = st.session_state.get("sell_platform", "eBay")
    preset = PLATFORM_FEE_RATES.get(platform)
    if preset is None:
        custom_pct = float(st.session_state.get("custom_fee_pct", 13.25))
        return "Custom", max(0.0, min(50.0, custom_pct)) / 100.0
    return platform, preset


DEFAULT_GRADING_TIERS = {
    "PSA": {
        "Value ($39.99 | Max $500 | 90-100 bd | Open)": {
            "short": "Value", "base": 39.99, "ship_ins": 7.01, "turnaround": "90-100 bd", "status": "Open",
        },
        "Value Bulk (Paused | Check PSA)": {
            "short": "Value Bulk", "base": 24.99, "ship_ins": 5.01, "turnaround": "Paused", "status": "Paused",
        },
        "Standard ($59.99 | Max $1,000 | 70-80 bd | Open)": {
            "short": "Standard", "base": 59.99, "ship_ins": 10.01, "turnaround": "70-80 bd", "status": "Open",
        },
        "Priority ($79.99 | Max $1,500 | 50-60 bd | Open)": {
            "short": "Priority", "base": 79.99, "ship_ins": 12.01, "turnaround": "50-60 bd", "status": "Open",
        },
        "Express ($199.00 | Max $2,500 | 20-30 bd | Open)": {
            "short": "Express", "base": 199.00, "ship_ins": 20.00, "turnaround": "20-30 bd", "status": "Open",
        },
        "Super Express ($349.00 | Max $5,000 | 10-15 bd | Open)": {
            "short": "Super Express", "base": 349.00, "ship_ins": 30.00, "turnaround": "10-15 bd", "status": "Open",
        },
        "Premier ($599.00 | Max $10,000 | 7-10 bd | Open)": {
            "short": "Premier", "base": 599.00, "ship_ins": 40.00, "turnaround": "7-10 bd", "status": "Open",
        },
        "Custom": {
            "short": "Custom", "base": 39.99, "ship_ins": 7.01, "turnaround": "Custom", "status": "Open",
        },
    },
    "BGS": {
        "Base — No Subgrades ($14.95 | 90+ bd | Check Availability)": {
            "short": "Base (No Subs)", "base": 14.95, "ship_ins": 7.05, "turnaround": "90+ bd", "status": "Check Availability",
        },
        "Base — With Subgrades ($17.95 | 90+ bd | Check Availability)": {
            "short": "Base (+Subs)", "base": 17.95, "ship_ins": 7.05, "turnaround": "90+ bd", "status": "Check Availability",
        },
        "Standard ($34.95 | 45 bd | Subgrades | Check Availability)": {
            "short": "Standard", "base": 34.95, "ship_ins": 8.05, "turnaround": "45 bd", "status": "Check Availability",
        },
        "Express ($79.95 | 15 bd | Subgrades | Open)": {
            "short": "Express", "base": 79.95, "ship_ins": 12.05, "turnaround": "15 bd", "status": "Open",
        },
        "Priority ($124.95 | 5 bd | Subgrades | Check Availability)": {
            "short": "Priority", "base": 124.95, "ship_ins": 15.05, "turnaround": "5 bd", "status": "Check Availability",
        },
        "Custom": {
            "short": "Custom", "base": 34.95, "ship_ins": 8.05, "turnaround": "Custom", "status": "Open",
        },
    },
}


@st.cache_data(ttl=3600, show_spinner=False)
def check_grading_live_sync() -> dict[str, bool]:
    """Attempt lightweight live check of PSA and BGS pricing pages; return availability of live fetch."""
    urls = {"PSA": "https://www.psacard.com/pricing", "BGS": "https://www.beckett.com/grading"}
    status_map: dict[str, bool] = {}
    for company, url in urls.items():
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=4)
            status_map[company] = r.status_code == 200 and "Just a moment" not in r.text
        except Exception:
            status_map[company] = False
    return status_map


def get_active_grading_details() -> dict:
    """Return active grading company, tier details, and all-in cost from session state."""
    company = st.session_state.get("grading_company", "PSA")
    tiers = DEFAULT_GRADING_TIERS.get(company, DEFAULT_GRADING_TIERS["PSA"])
    default_key = next(iter(tiers.keys()))
    tier_key = st.session_state.get("psa_tier", default_key)
    if tier_key not in tiers:
        tier_key = default_key
    info = tiers[tier_key]
    base_fee = float(st.session_state.get("psa_custom_base", info["base"])) if tier_key == "Custom" else float(info["base"])
    ship_ins = float(st.session_state.get("psa_ship_ins", info["ship_ins"]))
    base_fee = max(0.0, base_fee)
    ship_ins = max(0.0, ship_ins)
    return {
        "company": company,
        "tier_key": tier_key,
        "short": info["short"],
        "base": base_fee,
        "ship_ins": ship_ins,
        "total": round(base_fee + ship_ins, 2),
        "turnaround": info["turnaround"],
        "status": info["status"],
    }


def get_active_psa_grading_cost() -> tuple[str, float, float, float]:
    """Return (short_tier_name, base_fee, ship_ins, total_all_in_cost) from session state."""
    d = get_active_grading_details()
    return d["short"], d["base"], d["ship_ins"], d["total"]


def get_company_grading_cost(company: str) -> tuple[str, float, float, float]:
    """Return (short_tier_name, base_fee, ship_ins, total_all_in_cost) for a specific grader ('PSA' or 'BGS')."""
    d = get_active_grading_details()
    if d["company"] == company:
        return d["short"], d["base"], d["ship_ins"], d["total"]
    if company == "BGS":
        info = DEFAULT_GRADING_TIERS["BGS"]["Express ($79.95 | 15 bd | Subgrades | Open)"]
        return info["short"], float(info["base"]), float(info["ship_ins"]), round(float(info["base"]) + float(info["ship_ins"]), 2)
    info = DEFAULT_GRADING_TIERS["PSA"]["Value ($39.99 | Max $500 | 90-100 bd | Open)"]
    return info["short"], float(info["base"]), float(info["ship_ins"]), round(float(info["base"]) + float(info["ship_ins"]), 2)

LOGO_PATH = (
    Path(__file__).parent / "logo.png"
    if (Path(__file__).parent / "logo.png").exists()
    else Path(__file__).parent / "assets" / "logo.png"
)

_ZOOM_CAM_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: transparent; color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; overflow: hidden; }
  .cam-wrap { max-width: 420px; margin: 0 auto; background: #0f111a; border: 1px solid rgba(168, 85, 247, 0.45); border-radius: 12px; padding: 10px; }
  .viewport { position: relative; width: 100%; height: 360px; background: #05060a; border-radius: 8px; overflow: hidden; touch-action: none; display: flex; align-items: center; justify-content: center; }
  video { width: 100%; height: 100%; object-fit: cover; transform-origin: center center; transition: transform 0.05s linear; }
  .top-status-bar { display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 6px; min-height: 24px; }
  .hud-badge { background: rgba(147, 51, 234, 0.16); border: 1px solid rgba(192, 132, 252, 0.5); color: #e9d5ff; font-size: 12px; font-weight: 700; padding: 3px 10px; border-radius: 999px; }
  .tilt-badge { background: rgba(15, 17, 26, 0.85); border: 1px solid rgba(148, 163, 184, 0.45); color: #e2e8f0; font-size: 11px; font-weight: 700; padding: 3px 10px; border-radius: 999px; display: none; }
  .tilt-badge.is-level { border-color: #4ade80; color: #4ade80; }
  .tilt-badge.is-tilted { border-color: #fbbf24; color: #fbbf24; }
  .guide-frame { position: absolute; height: 82%; aspect-ratio: 5 / 7; border: 2px dashed rgba(34, 211, 238, 0.85); border-radius: 6px; box-shadow: 0 0 0 9999px rgba(5, 6, 10, 0.22); pointer-events: none; z-index: 2; display: none; }
  .guide-cross-h { position: absolute; left: 0; right: 0; top: 50%; height: 1px; background: rgba(34, 211, 238, 0.35); }
  .guide-cross-v { position: absolute; top: 0; bottom: 0; left: 50%; width: 1px; background: rgba(34, 211, 238, 0.35); }
  .controls { margin-top: 10px; display: flex; flex-direction: column; gap: 8px; }
  .preset-row { display: flex; align-items: center; gap: 6px; }
  .preset-btn { flex: 1; background: #1a1c29; color: #e2e8f0; border: 1px solid rgba(148, 163, 184, 0.35); border-radius: 6px; padding: 6px 0; font-size: 12px; font-weight: 700; cursor: pointer; }
  .preset-btn.active { background: #7e22ce; border-color: #c084fc; color: #ffffff; }
  .slider-row { display: flex; align-items: center; gap: 8px; font-size: 12px; color: #cbd5e1; }
  input[type="range"] { flex: 1; accent-color: #a855f7; }
  .snap-btn { width: 100%; background: linear-gradient(90deg, #9333ea, #7e22ce); color: #ffffff; border: 1px solid #c084fc; border-radius: 8px; padding: 10px 14px; font-size: 14px; font-weight: 700; cursor: pointer; }
  .snap-btn:active { opacity: 0.85; }
  .status { font-size: 12px; color: #94a3b8; text-align: center; min-height: 16px; }
  .err { color: #fca5a5; }
</style>
</head>
<body>
<div class="cam-wrap" id="wrap">
  <div class="top-status-bar">
    <div class="hud-badge" id="hud">1.0x</div>
    <div class="tilt-badge" id="tiltBadge">Level: --</div>
  </div>
  <div class="viewport" id="viewport">
    <video id="video" autoplay playsinline muted></video>
    <div class="guide-frame" id="guideFrame"><div class="guide-cross-h"></div><div class="guide-cross-v"></div></div>
  </div>
  <div class="controls">
    <div class="preset-row" id="presets">
      <button class="preset-btn active" data-z="1">1x</button>
      <button class="preset-btn" data-z="2">2x</button>
      <button class="preset-btn" data-z="3">3x</button>
      <button class="preset-btn" data-z="5">5x</button>
    </div>
    <div class="slider-row">
      <span>Zoom</span>
      <input type="range" id="zoomSlider" min="1" max="5" step="0.1" value="1" />
      <span id="zoomVal">1.0x</span>
    </div>
    <button class="snap-btn" id="snapBtn">📸 Snap Photo</button>
    <div class="status" id="status">Pinch screen or use slider to zoom</div>
  </div>
</div>
<script>
(function () {
  function sendMsg(type, payload) { window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, payload || {}), "*"); }
  function setHeight() { sendMsg("streamlit:setFrameHeight", { height: document.getElementById("wrap").offsetHeight + 16 }); }
  var video = document.getElementById("video"), viewport = document.getElementById("viewport"), hud = document.getElementById("hud");
  var guideFrame = document.getElementById("guideFrame"), tiltBadge = document.getElementById("tiltBadge");
  var slider = document.getElementById("zoomSlider"), zoomVal = document.getElementById("zoomVal"), statusEl = document.getElementById("status"), snapBtn = document.getElementById("snapBtn");
  var presetBtns = Array.prototype.slice.call(document.querySelectorAll(".preset-btn"));
  var stream = null, track = null, hwZoomSupported = false, minZ = 1.0, maxZ = 5.0, curZ = 1.0, pinchStartDist = null, pinchStartZoom = 1.0;

  function updatePresetHighlight(z) {
    presetBtns.forEach(function (b) { b.classList.toggle("active", Math.abs(parseFloat(b.getAttribute("data-z")) - z) < 0.15); });
  }
  function applyZoom(z) {
    curZ = Math.max(minZ, Math.min(maxZ, z));
    slider.value = curZ.toFixed(1);
    zoomVal.textContent = curZ.toFixed(1) + "x";
    hud.textContent = curZ.toFixed(1) + "x" + (hwZoomSupported ? " (Optical/HW)" : " (Digital)");
    updatePresetHighlight(curZ);
    if (hwZoomSupported && track) {
      video.style.transform = "scale(1)";
      track.applyConstraints({ advanced: [{ zoom: curZ }] }).catch(function () { hwZoomSupported = false; video.style.transform = "scale(" + curZ + ")"; });
    } else {
      video.style.transform = "scale(" + curZ + ")";
    }
  }
  async function startCamera() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false });
      video.srcObject = stream;
      track = stream.getVideoTracks()[0] || null;
      if (track && typeof track.getCapabilities === "function") {
        var caps = track.getCapabilities();
        if (caps && caps.zoom && typeof caps.zoom.max === "number" && caps.zoom.max > 1) {
          hwZoomSupported = true;
          minZ = Math.max(1.0, caps.zoom.min || 1.0);
          maxZ = Math.min(10.0, caps.zoom.max);
          slider.min = minZ.toFixed(1); slider.max = maxZ.toFixed(1);
          slider.step = (caps.zoom.step && caps.zoom.step > 0) ? caps.zoom.step : 0.1;
        }
      }
      applyZoom(1.0); setHeight();
    } catch (err) {
      statusEl.textContent = "Camera error: " + (err && err.message ? err.message : "permission denied");
      statusEl.classList.add("err"); setHeight();
    }
  }
  function stopCamera() { if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; track = null; } }
  presetBtns.forEach(function (btn) { btn.addEventListener("click", function () { applyZoom(parseFloat(btn.getAttribute("data-z"))); }); });
  slider.addEventListener("input", function () { applyZoom(parseFloat(slider.value)); });
  function touchDist(t1, t2) { var dx = t1.clientX - t2.clientX, dy = t1.clientY - t2.clientY; return Math.sqrt(dx * dx + dy * dy); }
  viewport.addEventListener("touchstart", function (e) { if (e.touches.length === 2) { pinchStartDist = touchDist(e.touches[0], e.touches[1]); pinchStartZoom = curZ; } }, { passive: false });
  viewport.addEventListener("touchmove", function (e) { if (e.touches.length === 2 && pinchStartDist) { e.preventDefault(); applyZoom(pinchStartZoom * (touchDist(e.touches[0], e.touches[1]) / pinchStartDist)); } }, { passive: false });
  viewport.addEventListener("touchend", function (e) { if (e.touches.length < 2) { pinchStartDist = null; } });
  snapBtn.addEventListener("click", function () {
    if (!video.videoWidth || !video.videoHeight) return;
    var vw = video.videoWidth, vh = video.videoHeight, canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
    canvas.width = vw; canvas.height = vh;
    if (hwZoomSupported) { ctx.drawImage(video, 0, 0, vw, vh); }
    else { var cropW = vw / curZ, cropH = vh / curZ; ctx.drawImage(video, (vw - cropW) / 2, (vh - cropH) / 2, cropW, cropH, 0, 0, vw, vh); }
    statusEl.textContent = "✅ Photo snapped at " + curZ.toFixed(1) + "x! Processing...";
    sendMsg("streamlit:setComponentValue", { value: canvas.toDataURL("image/jpeg", 0.92) });
  });
  window.addEventListener("message", function (event) {
    if (event.data && event.data.type === "streamlit:render") {
      var args = event.data.args || {};
      var showGuide = !!args.levelGuide;
      guideFrame.style.display = showGuide ? "block" : "none";
      tiltBadge.style.display = showGuide ? "block" : "none";
      setHeight();
    }
  });
  window.addEventListener("deviceorientation", function (e) {
    if (tiltBadge.style.display === "none") return;
    if (e.beta === null && e.gamma === null) return;
    var fb = Math.abs(e.beta || 0);
    var lr = Math.abs(e.gamma || 0);
    var isLevel = (fb <= 2.5 && lr <= 2.5);
    tiltBadge.className = "tilt-badge " + (isLevel ? "is-level" : "is-tilted");
    tiltBadge.textContent = isLevel ? "LEVEL ✓" : ("Tilt " + lr.toFixed(1) + "° / " + fb.toFixed(1) + "°");
  });
  window.addEventListener("pagehide", stopCamera);
  window.addEventListener("beforeunload", stopCamera);
  sendMsg("streamlit:componentReady", { apiVersion: 1 });
  startCamera();
})();
</script>
</body>
</html>"""


def _init_zoom_camera_component():
    import tempfile
    for base_dir in (Path(__file__).parent / "components" / "zoom_camera", Path(tempfile.gettempdir()) / "cypher_zoom_camera"):
        try:
            base_dir.mkdir(parents=True, exist_ok=True)
            idx = base_dir / "index.html"
            if not idx.exists() or idx.read_text(encoding="utf-8") != _ZOOM_CAM_HTML:
                idx.write_text(_ZOOM_CAM_HTML, encoding="utf-8")
            return components.declare_component("zoom_camera", path=str(base_dir))
        except Exception:
            continue
    return None


_zoom_camera_component = _init_zoom_camera_component()


def zoom_camera_input(key: str, level_guide: bool = False) -> bytes | None:
    """Render the pinch-to-zoom rear camera component and return JPEG bytes when snapped."""
    if _zoom_camera_component is None:
        return None
    data_url = _zoom_camera_component(key=key, levelGuide=level_guide, default=None)
    if not data_url or not isinstance(data_url, str) or "," not in data_url:
        return None
    last_key = f"_last_zcam_{key}"
    if st.session_state.get(last_key) == data_url:
        return None
    st.session_state[last_key] = data_url
    try:
        return base64.b64decode(data_url.split(",", 1)[1])
    except Exception:
        return None

# ---------------------------------------------------------------------------
# Sandbox 30-Day Settled Sales Data (Panini Prizm True Silver Autos)
# ---------------------------------------------------------------------------
SANDBOX_CARDS = {
    "2023 Panini Prizm Bijan Robinson True Silver Auto #305": {
        "Raw": [145.00, 152.50, 160.00, 165.00, 168.00, 170.00, 172.50, 175.00, 178.00, 180.00, 185.00, 190.00, 195.00, 210.00],
        "PSA 10": [380.00, 395.00, 410.00, 425.00, 440.00, 465.00],
        "PSA 9": [195.00, 205.00, 210.00, 215.00, 220.00, 225.00, 235.00, 240.00],
        "BGS 9.5": [265.00, 275.00, 285.00, 290.00, 310.00],
        "SGC 10": [290.00, 305.00, 315.00, 325.00],
    },
    "2022 Panini Prizm Drake London True Silver Auto #309": {
        "Raw": [85.00, 90.00, 92.50, 95.00, 98.00, 100.00, 105.00, 108.00, 110.00, 115.00, 120.00, 125.00],
        "PSA 10": [240.00, 255.00, 265.00, 275.00, 285.00, 300.00, 310.00],
        "PSA 9": [125.00, 130.00, 135.00, 140.00, 145.00, 150.00, 155.00],
        "BGS 9.5": [175.00, 185.00, 190.00, 200.00],
        "SGC 10": [195.00, 205.00, 215.00, 225.00],
    },
    "2024 Panini Prizm Michael Penix Jr. True Silver Auto #341": {
        "Raw": [165.00, 175.00, 180.00, 185.00, 190.00, 195.00, 200.00, 205.00, 210.00, 220.00, 225.00, 235.00, 245.00],
        "PSA 10": [430.00, 450.00, 465.00, 480.00, 500.00, 525.00],
        "PSA 9": [220.00, 230.00, 240.00, 245.00, 255.00, 265.00],
        "BGS 9.5": [310.00, 325.00, 340.00, 355.00],
        "SGC 10": [340.00, 355.00, 370.00, 385.00],
    },
    "2021 Panini Prizm Kyle Pitts True Silver Auto #334": {
        "Raw": [58.00, 62.00, 65.00, 68.00, 70.00, 72.00, 75.00, 78.00, 80.00, 85.00, 90.00],
        "PSA 10": [165.00, 175.00, 180.00, 185.00, 195.00, 205.00],
        "PSA 9": [85.00, 88.00, 92.00, 95.00, 100.00, 105.00, 110.00],
        "BGS 9.5": [120.00, 125.00, 132.00, 140.00],
        "SGC 10": [130.00, 138.00, 145.00, 150.00],
    },
}


# ---------------------------------------------------------------------------
# Core Valuation & Friction Helper Functions
# ---------------------------------------------------------------------------
def compute_comp_stats(sales_list: list[float]) -> dict:
    """Calculate count, 30-day median, 30-day mean (average), 25th-percentile floor, high, and low."""
    if not sales_list:
        return {"count": 0, "median": 0.0, "mean": 0.0, "floor_25": 0.0, "high": 0.0, "low": 0.0}
    series = pd.Series(sales_list, dtype=float)
    return {
        "count": int(series.count()),
        "median": float(series.median()),
        "mean": float(series.mean()),
        "floor_25": float(series.quantile(0.25)),
        "high": float(series.max()),
        "low": float(series.min()),
    }


def evaluate_standard_path(
    median_price: float,
    floor_price: float,
    target_roi_decimal: float,
    include_grading: bool = False,
    fee_rate: float | None = None,
    grading_cost_override: float | None = None,
) -> dict:
    """
    Evaluate Path A (Raw-to-Raw), Path B (Raw-to-PSA 10 / BGS 9.5), or Path C (Slab-to-Slab).
    Formula from Spec:
      Net Payout = (30-Day Median * (1 - fee_rate)) - 4.50 [- grading_cost if Path B]
      Max All-In Buy Price = Net Payout / (1 + Target ROI)
    """
    if not include_grading:
        grading_cost = 0.0
    elif grading_cost_override is not None:
        grading_cost = grading_cost_override
    else:
        grading_cost = get_active_psa_grading_cost()[3]
    active_fee = get_active_platform_fee()[1] if fee_rate is None else fee_rate

    # Primary Median Valuation Math
    ebay_fee_median = median_price * active_fee
    net_payout_median = (median_price * (1.0 - active_fee)) - OUTBOUND_SHIPPING - grading_cost
    max_buy_price = net_payout_median / (1.0 + target_roi_decimal)
    expected_profit_at_max_buy = net_payout_median - max_buy_price

    # Downside Stress Test (25th-Percentile Floor) Math
    ebay_fee_floor = floor_price * active_fee
    net_payout_floor = (floor_price * (1.0 - active_fee)) - OUTBOUND_SHIPPING - grading_cost
    floor_stress_profit_loss = net_payout_floor - max_buy_price

    return {
        "median": median_price,
        "floor_25": floor_price,
        "ebay_fee_median": ebay_fee_median,
        "shipping_cost": OUTBOUND_SHIPPING,
        "grading_cost": grading_cost,
        "net_payout": net_payout_median,
        "max_buy": max_buy_price,
        "expected_profit": expected_profit_at_max_buy,
        "ebay_fee_floor": ebay_fee_floor,
        "net_payout_floor": net_payout_floor,
        "floor_profit_loss": floor_stress_profit_loss,
    }


def evaluate_psa9_bailout(
    psa9_median: float,
    path_b_max_buy: float,
    fee_rate: float | None = None,
    grading_cost_override: float | None = None,
) -> dict:
    """
    9-Grade Bailout Check (Path B only — PSA 9 or BGS 9):
      Deduct platform fees, $4.50 mailer, and grading cost from 30-day 9-grade Median.
      Display exact Net Profit/Loss if bought at Path B Max Buy and graded a 9,
      plus zero-risk breakeven buy cap (= 9-grade Net Payout).
    """
    active_fee = get_active_platform_fee()[1] if fee_rate is None else fee_rate
    active_grading = get_active_psa_grading_cost()[3] if grading_cost_override is None else grading_cost_override
    ebay_fee_psa9 = psa9_median * active_fee
    psa9_net_payout = (psa9_median * (1.0 - active_fee)) - OUTBOUND_SHIPPING - active_grading
    bailout_profit_loss = psa9_net_payout - path_b_max_buy
    breakeven_buy_cap = psa9_net_payout

    return {
        "psa9_median": psa9_median,
        "ebay_fee_psa9": ebay_fee_psa9,
        "grading_cost": active_grading,
        "psa9_net_payout": psa9_net_payout,
        "bailout_profit_loss": bailout_profit_loss,
        "breakeven_buy_cap": breakeven_buy_cap,
    }


def parse_price_list(raw_text: str) -> list[float]:
    """Parse comma, space, or newline separated dollar prices into a float list."""
    cleaned = raw_text.replace("$", "")
    matches = re.findall(r"\d+(?:\.\d+)?", cleaned)
    return [float(m) for m in matches if float(m) > 0]


def get_secret_key(env_name: str) -> str:
    """Read an API key from environment variable or Streamlit secrets without hardcoding in source."""
    val = os.environ.get(env_name, "").strip()
    if val:
        return val
    try:
        return str(st.secrets.get(env_name, "")).strip()
    except Exception:
        return ""

JUNK_TITLE_PATTERNS = re.compile(
    r"\b(lot\s+of|card\s+lot|player\s+lot|team\s+lot|box\s+break|case\s+break|"
    r"pick\s+your|you\s+pick|u\s+pick|digital\s+card|reprint|custom\s+card|novelty)\b",
    re.IGNORECASE,
)

INSERT_AND_OTHER_SET_WORDS = [
    "draft",
    "flashback",
    "emergent",
    "portals",
    "prizm break",
    "fireworks",
    "hype",
    "prizmatic",
    "instant impact",
    "premier jersey",
    "rookie gear",
    "variation",
    "select",
    "mosaic",
    "optic",
    "donruss",
    "rookies & stars",
    "rookies and stars",
    "chronicles",
    "contenders",
    "illusions",
    "zenith",
    "score",
    "prestige",
    "absolute",
]

AUTO_PATTERN = re.compile(r"\b(auto|autograph|autographs|signed|on-card\s+auto|au)\b", re.IGNORECASE)


def classify_sale_condition(item: dict) -> str:
    """Classify a sale record from The Card API into Raw, PSA 10, PSA 9, BGS 9.5, SGC 10, or Other Slab."""
    grader = str(item.get("grader") or "").strip().upper()
    grade_raw = str(item.get("grade") or "").strip()
    title = str(item.get("title") or "").upper()

    if grade_raw.endswith(".0"):
        grade_raw = grade_raw[:-2]

    if grader == "PSA" and grade_raw == "10":
        return "PSA 10"
    if grader == "PSA" and grade_raw == "9":
        return "PSA 9"
    if grader in ("BGS", "BVG", "BECKETT") and grade_raw == "9.5":
        return "BGS 9.5"
    if grader in ("BGS", "BVG", "BECKETT") and grade_raw == "9":
        return "BGS 9"
    if grader == "SGC" and grade_raw == "10":
        return "SGC 10"
    if grader and grade_raw:
        return f"{grader} {grade_raw}"

    # Fallback title inspection (handles emojis/words between grader & grade, e.g. 'PSA 💎 MINT 10')
    if re.search(r"\bPSA\b[^\d]{0,18}\b10\b", title):
        return "PSA 10"
    if re.search(r"\bPSA\b[^\d]{0,18}\b9\b(?!\.5)", title):
        return "PSA 9"
    if re.search(r"\b(?:BGS|BECKETT|BVG)\b[^\d]{0,18}\b9\.5\b", title):
        return "BGS 9.5"
    if re.search(r"\b(?:BGS|BECKETT|BVG)\b[^\d]{0,18}\b9\b(?!\.5)", title):
        return "BGS 9"
    if re.search(r"\bSGC\b[^\d]{0,18}\b10\b", title):
        return "SGC 10"
    if re.search(r"\b(?:PSA|BGS|BECKETT|SGC|CGC)\b[^\d]{0,15}\b\d+(?:\.\d+)?\b", title):
        return "Other Slab"

    return "Raw"


@st.cache_data(ttl=1800, show_spinner=False)
def _raw_cardapi_sales(query_clean: str, api_key: str, limit: int) -> dict:
    """Cached raw HTTP call to The Card API so toggling UI filters uses 0 extra quota."""
    resp = requests.get(
        "https://thecardapi.com/api/v1/market/sales",
        params={"q": query_clean, "limit": limit},
        headers={"x-market-api-key": api_key.strip(), "accept": "application/json"},
        timeout=15,
    )
    if resp.status_code != 200:
        return {"ok": False, "error": f"API returned HTTP {resp.status_code}: {resp.text[:200]}", "payload": {}}
    return {"ok": True, "error": "", "payload": resp.json()}


def fetch_live_cardapi_comps(
    query_str: str,
    api_key: str,
    exclude_inserts: bool = True,
    auto_filter: str = "All",
    include_best_offer_ask: bool = True,
    limit: int = 100,
) -> dict:
    """Query The Card API (/api/v1/market/sales) and return structured records with photos."""
    records: list[dict] = []

    if not query_str.strip():
        return {"ok": False, "error": "Enter a card search query.", "records": records, "total_matched": 0}

    try:
        raw_res = _raw_cardapi_sales(query_str.strip().lower(), api_key.strip(), limit)
        if not raw_res["ok"]:
            return {
                "ok": False,
                "error": raw_res["error"],
                "records": records,
                "total_matched": 0,
            }

        payload = raw_res["payload"]
        raw_items = payload.get("data", [])
        total_matched = (payload.get("pagination") or {}).get("total", len(raw_items))

        # Parse required search tokens so every word typed must appear in the listing title
        raw_tokens = [t.strip().lower() for t in query_str.split() if t.strip()]
        required_tokens = [t.lstrip("#") for t in raw_tokens if not t.startswith("-")]
        excluded_tokens = [t[1:] for t in raw_tokens if t.startswith("-") and len(t) > 1]

        for item in raw_items:
            title = str(item.get("title") or "")
            title_lower = title.lower()
            if JUNK_TITLE_PATTERNS.search(title):
                continue
            if any(ex in title_lower for ex in excluded_tokens):
                continue

            # Auto-block inserts, variations, and other sets unless the user searched for them
            if exclude_inserts:
                blocked_by_insert = False
                for w in INSERT_AND_OTHER_SET_WORDS:
                    if w in title_lower and not any(w in req for req in required_tokens):
                        blocked_by_insert = True
                        break
                if blocked_by_insert:
                    continue

            # Check Auto vs Non-Auto filter (both title regex and structured features list)
            features_list = [str(f).lower() for f in (item.get("features") or [])]
            is_auto = bool(AUTO_PATTERN.search(title)) or any("auto" in f for f in features_list)
            if auto_filter == "Non-Auto Only" and is_auto:
                continue
            if auto_filter == "Autographs Only" and not is_auto:
                continue

            if not all(tok in title_lower for tok in required_tokens):
                continue

            price_val = item.get("price") if item.get("price") is not None else item.get("price_usd")
            listing_type_raw = str(item.get("listing_type") or "")
            if price_val is None and include_best_offer_ask and listing_type_raw == "best_offer":
                price_val = item.get("original_price")

            try:
                price = float(price_val)
            except (TypeError, ValueError):
                continue
            if price <= 0:
                continue

            cond = classify_sale_condition(item)
            ship_val = item.get("shipping_price")
            ship_price = float(ship_val) if ship_val is not None else 0.0
            img_url = str(item.get("thumbnail_url") or item.get("image_url") or "")

            type_label = listing_type_raw.replace("_", " ").title()
            if listing_type_raw == "best_offer" and item.get("price") is None:
                type_label = "Best Offer (Ask)"

            records.append(
                {
                    "Include": True,
                    "Photo": img_url,
                    "Condition": cond,
                    "Sold Price ($)": price,
                    "Sale Date": str(item.get("sale_date") or ""),
                    "Card #": str(item.get("card_number") or ""),
                    "Type": type_label,
                    "Source": f"TheCardAPI ({item.get('platform') or 'eBay'})",
                    "Listing Title": title,
                    "Link": str(item.get("listing_url") or ""),
                    "_item_id": str(item.get("id") or title),
                }
            )

        return {
            "ok": True,
            "error": "",
            "records": records,
            "total_matched": total_matched,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "records": records,
            "total_matched": 0,
        }


@st.cache_data(ttl=1800, show_spinner=False)
def _raw_compsniper_house(slug: str, query_clean: str, api_key: str) -> list[dict]:
    """Cached raw HTTP call per CompSniper graded auction house so UI filter toggles cost 0 credits."""
    resp = requests.get(
        f"https://api.compsniper.com/v1/{slug}/sold",
        params={"keyword": query_clean},
        headers={"Authorization": f"Bearer {api_key.strip()}", "Accept": "application/json"},
        timeout=20,
    )
    if resp.status_code != 200:
        return []
    return resp.json().get("items", [])


def fetch_live_graded_auctions(
    query_str: str,
    api_key: str,
    exclude_inserts: bool = True,
    auto_filter: str = "All",
) -> dict:
    """Query CompSniper Graded Card Auction Houses (Goldin, Fanatics Collect, MySlabs, Pristine)."""
    records: list[dict] = []
    if not query_str.strip() or not api_key.strip():
        return {"ok": False, "error": "", "records": records}

    q_clean = query_str.strip().lower()
    raw_tokens = [t.strip().lower() for t in query_str.split() if t.strip()]
    required_tokens = [t.lstrip("#") for t in raw_tokens if not t.startswith("-")]
    excluded_tokens = [t[1:] for t in raw_tokens if t.startswith("-") and len(t) > 1]

    houses = [
        ("goldin", "Goldin Auctions"),
        ("fanatics", "Fanatics Collect"),
        ("myslabs", "MySlabs"),
        ("pristine", "Pristine Auction"),
    ]
    for slug, label in houses:
        try:
            items = _raw_compsniper_house(slug, q_clean, api_key.strip())
            for item in items:
                title = str(item.get("title") or "")
                title_lower = title.lower()
                if JUNK_TITLE_PATTERNS.search(title):
                    continue
                if any(ex in title_lower for ex in excluded_tokens):
                    continue
                if exclude_inserts:
                    if any(w in title_lower and not any(w in req for req in required_tokens) for w in INSERT_AND_OTHER_SET_WORDS):
                        continue
                is_auto = bool(AUTO_PATTERN.search(title))
                if auto_filter == "Non-Auto Only" and is_auto:
                    continue
                if auto_filter == "Autographs Only" and not is_auto:
                    continue
                if not all(tok in title_lower for tok in required_tokens):
                    continue

                try:
                    price = float(item.get("price") or 0)
                except (TypeError, ValueError):
                    continue
                if price <= 0:
                    continue

                grader = str(item.get("gradingService") or "").upper()
                grade = str(item.get("grade") or "")
                cond = classify_sale_condition({"title": title, "grader": grader, "grade": grade})
                sold_at = str(item.get("soldAt") or "")[:10]
                cert_num = str(item.get("certNumber") or "")
                card_num_match = re.search(r"#\s*([A-Za-z0-9-]+)", title)
                card_num = card_num_match.group(1) if card_num_match else (f"Cert #{cert_num}" if cert_num else "")

                records.append(
                    {
                        "Include": True,
                        "Photo": str(item.get("imageUrl") or ""),
                        "Condition": cond,
                        "Sold Price ($)": price,
                        "Sale Date": sold_at,
                        "Card #": card_num,
                        "Type": str(item.get("saleType") or "Auction"),
                        "Source": label,
                        "Listing Title": title,
                        "Link": str(item.get("url") or (f"https://www.psacard.com/cert/{cert_num}" if cert_num else "")),
                        "_item_id": f"{slug}_{item.get('saleId') or title}",
                    }
                )
        except Exception:
            continue

    return {"ok": True, "error": "", "records": records}


@st.cache_data(ttl=900, show_spinner=False)
def lookup_psa_cert(cert_num: str, psa_token: str, cs_key: str) -> dict:
    """Build official PSA Cert link and cross-check recent marketplace sales for that Cert #."""
    clean_cert = re.sub(r"\D", "", cert_num or "")
    if not clean_cert:
        return {"ok": False, "error": "Enter a numeric PSA Cert #."}

    psa_data = None
    psa_msg = ""

    market_hits: list[dict] = []
    if cs_key.strip():
        try:
            r_eb = requests.get(
                "https://api.compsniper.com/v1/scrape",
                params={"keyword": f"PSA {clean_cert}", "sold": "true", "ebaySite": "ebay.com"},
                headers={"Authorization": f"Bearer {cs_key.strip()}"},
                timeout=15,
            )
            if r_eb.status_code == 200:
                for it in r_eb.json().get("items", [])[:3]:
                    market_hits.append(
                        {
                            "title": it.get("title"),
                            "price": it.get("soldPrice"),
                            "date": it.get("endedAt"),
                            "source": "eBay Sold",
                            "image": it.get("thumbnailUrl"),
                        }
                    )
        except Exception:
            pass

    return {
        "ok": True,
        "cert": clean_cert,
        "psa_data": psa_data,
        "psa_msg": psa_msg,
        "market_hits": market_hits,
        "cert_url": f"https://www.psacard.com/cert/{clean_cert}",
    }


@st.cache_data(ttl=1800, show_spinner=False)
def _raw_compsniper_scrape(query_clean: str, api_key: str) -> dict:
    """Cached raw HTTP call to CompSniper /v1/scrape so toggling UI filters uses 0 extra credits."""
    url = "https://api.compsniper.com/v1/scrape"
    params = {"keyword": query_clean, "sold": "true", "ebaySite": "ebay.com"}
    headers = {"Authorization": f"Bearer {api_key.strip()}", "Accept": "application/json"}

    resp = None
    for attempt in range(3):
        resp = requests.get(url, params=params, headers=headers, timeout=25)
        if resp.status_code in (429, 503) and attempt < 2:
            retry_wait = int(resp.headers.get("Retry-After", "2") or 2)
            time.sleep(min(retry_wait, 5))
            continue
        break

    if resp is None or resp.status_code != 200:
        code = resp.status_code if resp is not None else "N/A"
        body = resp.text[:200] if resp is not None else ""
        return {"ok": False, "error": f"CompSniper HTTP {code}: {body}", "payload": {}}
    return {"ok": True, "error": "", "payload": resp.json()}


def fetch_live_compsniper_comps(
    query_str: str,
    api_key: str,
    exclude_inserts: bool = True,
    auto_filter: str = "All",
    include_best_offer: bool = True,
) -> dict:
    """Query CompSniper API (/v1/scrape?sold=true) for up to 240 sold eBay comps with true Best Offer prices."""
    records: list[dict] = []
    if not query_str.strip():
        return {"ok": False, "error": "Enter a card search query.", "records": records, "total_matched": 0}
    if not api_key.strip():
        return {"ok": False, "error": "Missing COMPSNIPER_API_KEY in secrets/environment.", "records": records, "total_matched": 0}

    try:
        raw_res = _raw_compsniper_scrape(query_str.strip().lower(), api_key.strip())
        if not raw_res["ok"]:
            return {"ok": False, "error": raw_res["error"], "records": records, "total_matched": 0}

        payload = raw_res["payload"]
        raw_items = payload.get("items", [])
        total_matched = payload.get("totalResults") or payload.get("totalItems") or len(raw_items)

        raw_tokens = [t.strip().lower() for t in query_str.split() if t.strip()]
        required_tokens = [t.lstrip("#") for t in raw_tokens if not t.startswith("-")]
        excluded_tokens = [t[1:] for t in raw_tokens if t.startswith("-") and len(t) > 1]

        for item in raw_items:
            title = str(item.get("title") or "")
            title_lower = title.lower()
            if JUNK_TITLE_PATTERNS.search(title):
                continue
            if any(ex in title_lower for ex in excluded_tokens):
                continue

            if exclude_inserts:
                blocked_by_insert = False
                for w in INSERT_AND_OTHER_SET_WORDS:
                    if w in title_lower and not any(w in req for req in required_tokens):
                        blocked_by_insert = True
                        break
                if blocked_by_insert:
                    continue

            is_auto = bool(AUTO_PATTERN.search(title))
            if auto_filter == "Non-Auto Only" and is_auto:
                continue
            if auto_filter == "Autographs Only" and not is_auto:
                continue

            if not all(tok in title_lower for tok in required_tokens):
                continue

            try:
                price = float(item.get("soldPrice") or 0)
            except (TypeError, ValueError):
                continue
            if price <= 0:
                continue

            cond = classify_sale_condition({"title": title})
            img_url = str(item.get("thumbnailUrl") or item.get("fullResThumbnailUrl") or "")

            buy_fmt = str(item.get("buyingFormat") or "")
            if item.get("bestOfferAccepted"):
                if not include_best_offer:
                    continue
                type_label = "Best Offer (Accepted)"
            elif buy_fmt == "auction":
                type_label = f"Auction ({item.get('bidCount') or 0} bids)"
            elif buy_fmt == "buyItNow":
                type_label = "Buy It Now"
            else:
                type_label = "Sold"

            card_num_match = re.search(r"#\s*([A-Za-z0-9-]+)", title)
            card_num = card_num_match.group(1) if card_num_match else ""

            records.append(
                {
                    "Include": True,
                    "Photo": img_url,
                    "Condition": cond,
                    "Sold Price ($)": price,
                    "Sale Date": str(item.get("endedAt") or ""),
                    "Card #": card_num,
                    "Type": type_label,
                    "Source": "CompSniper (eBay)",
                    "Listing Title": title,
                    "Link": str(item.get("url") or ""),
                    "_item_id": str(item.get("itemId") or title),
                }
            )

        return {
            "ok": True,
            "error": "",
            "records": records,
            "total_matched": total_matched,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "records": records,
            "total_matched": 0,
        }


@st.cache_data(ttl=6600, show_spinner=False)
def get_ebay_token(app_id: str, cert_id: str) -> str:
    """OAuth client-credentials token for eBay Browse API (valid ~2h)."""
    import base64

    cred = base64.b64encode(f"{app_id}:{cert_id}".encode()).decode()
    r = requests.post(
        "https://api.ebay.com/identity/v1/oauth2/token",
        headers={"Authorization": f"Basic {cred}", "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"eBay auth failed (HTTP {r.status_code}). Check EBAY_APP_ID / EBAY_CERT_ID secrets.")
    return r.json()["access_token"]


@st.cache_data(ttl=300, show_spinner=False)
def fetch_ebay_active_listings(
    query: str,
    app_id: str,
    cert_id: str,
    sort: str,
    buy_type: str,
    min_price: float | None = None,
    max_price: float | None = None,
    limit: int = 100,
) -> dict:
    """Active eBay listings via the Browse API (asking prices, not sold)."""
    if not query.strip():
        return {"ok": False, "error": "Enter a search.", "records": []}
    if not app_id or not cert_id:
        return {"ok": False, "error": "Missing EBAY_APP_ID / EBAY_CERT_ID in secrets.", "records": []}
    try:
        token = get_ebay_token(app_id, cert_id)
        params = {"q": query.strip(), "limit": min(200, max(1, int(limit))), "category_ids": "261328"}
        if sort.startswith("Price"):
            params["sort"] = "price"
        elif sort == "Newly Listed":
            params["sort"] = "newlyListed"
        elif sort == "Ending Soonest":
            params["sort"] = "endingSoonest"
        filters = []
        if buy_type == "Buy It Now only":
            filters.append("buyingOptions:{FIXED_PRICE}")
        elif buy_type == "Auction only":
            filters.append("buyingOptions:{AUCTION}")
        if min_price is not None or max_price is not None:
            lo_ = f"{max(0.0, float(min_price)):.2f}" if min_price is not None else "0"
            hi_ = f"{float(max_price):.2f}" if max_price is not None else ""
            filters.append(f"price:[{lo_}..{hi_}],priceCurrency:USD")
        if filters:
            params["filter"] = ",".join(filters)
        r = requests.get(
            "https://api.ebay.com/buy/browse/v1/item_summary/search",
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
                "X-EBAY-C-ENDUSERCTX": "contextualLocation=country%3DUS%2Czip%3D40202",
            },
            params=params,
            timeout=20,
        )
        if r.status_code != 200:
            return {"ok": False, "error": f"eBay Browse HTTP {r.status_code}: {r.text[:150]}", "records": []}
        records = []
        for it in r.json().get("itemSummaries", []):
            try:
                price = float(it["price"]["value"])
            except (KeyError, TypeError, ValueError):
                continue
            ship = None
            opts = it.get("shippingOptions") or []
            if opts:
                try:
                    ship = float(opts[0]["shippingCost"]["value"])
                except (KeyError, TypeError, ValueError):
                    ship = None
            records.append(
                {
                    "Photo": (it.get("thumbnailImages") or [{}])[0].get("imageUrl") or (it.get("image") or {}).get("imageUrl", ""),
                    "Price ($)": price,
                    "Ship ($)": ship,
                    "Type": "/".join(it.get("buyingOptions") or []),
                    "Title": it.get("title", ""),
                    "Link": it.get("itemWebUrl", ""),
                }
            )
        return {"ok": True, "error": "", "records": records}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "records": []}


# ---------------------------------------------------------------------------
# Restricted Underground Vault PIN Gate (Server-side secret in VAULT_PIN)
# ---------------------------------------------------------------------------
def _make_vault_token(pin: str, ttl_sec: int = 600) -> str:
    """Create a 10-minute HMAC-signed token for this device's browser session."""
    import hashlib

    exp = int(time.time()) + ttl_sec
    sig = hmac.new(pin.encode("utf-8"), str(exp).encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    return f"{exp}_{sig}"


def _verify_vault_token(token: str, pin: str) -> bool:
    """Verify the 10-minute device token has not expired or been tampered with."""
    import hashlib

    if not token or not pin or "_" not in token:
        return False
    try:
        exp_str, sig = token.split("_", 1)
        exp = int(exp_str)
    except ValueError:
        return False
    if time.time() > exp:
        return False
    expected = hmac.new(pin.encode("utf-8"), str(exp).encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    return hmac.compare_digest(sig, expected)


if "vault_unlocked" not in st.session_state:
    st.session_state.vault_unlocked = False

_vt_param = st.query_params.get("vt", "")
if not st.session_state.vault_unlocked and _vt_param:
    _v_pin = get_secret_key("VAULT_PIN")
    if _verify_vault_token(_vt_param, _v_pin):
        st.session_state.vault_unlocked = True
    else:
        st.query_params.pop("vt", None)

if not st.session_state.vault_unlocked:
    _, col_gate, _ = st.columns([1, 1.3, 1])
    with col_gate:
        st.write("")
        st.write("")
        with st.container(border=True):
            if LOGO_PATH.exists():
                st.image(str(LOGO_PATH), width="stretch")
            st.markdown(
                """
                <div style="text-align:center; padding: 6px 0 10px 0;">
                    <span class="vault-pill">RESTRICTED VAULT ACCESS</span>
                    <div style="margin: 6px auto 8px auto; max-width: 340px;"><img src="data:image/png;base64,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" alt="THE CYPHER" style="width:100%; max-width:340px; height:auto; display:block; margin:0 auto;" /></div>
                    <p style="color:#94a3b8; font-size:0.9rem; margin-top:4px;">
                        Authorized Ville-Ins Only. Enter 4-Digit Vault PIN:
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            entered_pin = st.text_input(
                "Vault Access PIN",
                type="password",
                max_chars=4,
                placeholder="••••",
                label_visibility="collapsed",
            )
            import streamlit.components.v1 as components

            components.html(
                """
                <script>
                (function() {
                    try {
                        const doc = window.parent.document;
                        function applyNumericPin() {
                            doc.querySelectorAll('input[type="password"]').forEach((el) => {
                                el.setAttribute('inputmode', 'numeric');
                                el.setAttribute('pattern', '[0-9]*');
                                el.setAttribute('autocomplete', 'one-time-code');
                                el.style.textAlign = 'center';
                                el.style.fontSize = '1.35rem';
                                el.style.letterSpacing = '0.45em';
                            });
                        }
                        applyNumericPin();
                        setTimeout(applyNumericPin, 150);
                        setTimeout(applyNumericPin, 500);
                    } catch (e) {}
                })();
                </script>
                """,
                height=0,
                width=0,
            )
            unlock_clicked = st.button("🔓 UNLOCK THE CYPHER", width="stretch", type="primary")
            if unlock_clicked or entered_pin:
                vault_pin = get_secret_key("VAULT_PIN")
                if not vault_pin:
                    st.error("🚨 Vault PIN is not configured in server secrets (`VAULT_PIN`).")
                elif hmac.compare_digest(entered_pin.strip(), vault_pin):
                    st.session_state.vault_unlocked = True
                    st.query_params["vt"] = _make_vault_token(vault_pin, ttl_sec=600)
                    st.rerun()
                else:
                    st.error("🚨 ACCESS DENIED — Invalid Vault PIN.")
    st.stop()


# ---------------------------------------------------------------------------
# Sidebar Controls — Brand Logo & Numbered Navigation Sections
# ---------------------------------------------------------------------------
if "target_roi_pct" not in st.session_state:
    st.session_state.target_roi_pct = 10
if "anchor_mode" not in st.session_state:
    st.session_state.anchor_mode = "30-Day Median (Spec Default)"
if "nav_section" not in st.session_state:
    st.session_state.nav_section = "Stream Calculator"
if "sales_submode" not in st.session_state:
    st.session_state.sales_submode = "Live Sold Comps"
if "sell_platform" not in st.session_state:
    st.session_state.sell_platform = "eBay"
if "custom_fee_pct" not in st.session_state:
    st.session_state.custom_fee_pct = 13.25
if "grading_company" not in st.session_state:
    st.session_state.grading_company = "PSA"
if "psa_tier" not in st.session_state:
    st.session_state.psa_tier = next(iter(DEFAULT_GRADING_TIERS["PSA"].keys()))
if "psa_ship_ins" not in st.session_state:
    st.session_state.psa_ship_ins = 7.01
if "psa_custom_base" not in st.session_state:
    st.session_state.psa_custom_base = 39.99
if "heist_watchlist_rows" not in st.session_state:
    st.session_state.heist_watchlist_rows = [
        {
            "id": 1,
            "enabled": True,
            "query": "2023 Prizm Bijan Robinson Silver 305",
            "auto": "Non-Auto Only",
            "grades": "All",
            "buy_type": "All",
        }
    ]
if "heist_next_row_id" not in st.session_state:
    st.session_state.heist_next_row_id = 2


def _add_watchlist_row() -> None:
    if len(st.session_state.heist_watchlist_rows) < 8:
        rid = int(st.session_state.heist_next_row_id)
        st.session_state.heist_next_row_id = rid + 1
        st.session_state.heist_watchlist_rows.append(
            {
                "id": rid,
                "enabled": True,
                "query": "",
                "auto": "Non-Auto Only",
                "grades": "All",
                "buy_type": "All",
            }
        )


def _remove_watchlist_row(rid: int) -> None:
    rows = st.session_state.heist_watchlist_rows
    if len(rows) > 1:
        st.session_state.heist_watchlist_rows = [r for r in rows if r["id"] != rid]


def _on_grading_company_change() -> None:
    tiers = DEFAULT_GRADING_TIERS.get(st.session_state.grading_company, DEFAULT_GRADING_TIERS["PSA"])
    first_key = next(iter(tiers.keys()))
    st.session_state.psa_tier = first_key
    info = tiers[first_key]
    st.session_state.psa_ship_ins = float(info["ship_ins"])
    st.session_state.psa_custom_base = float(info["base"])


def _on_psa_tier_change() -> None:
    tiers = DEFAULT_GRADING_TIERS.get(st.session_state.grading_company, DEFAULT_GRADING_TIERS["PSA"])
    first_key = next(iter(tiers.keys()))
    info = tiers.get(st.session_state.psa_tier, tiers[first_key])
    st.session_state.psa_ship_ins = float(info["ship_ins"])
    if st.session_state.psa_tier != "Custom":
        st.session_state.psa_custom_base = float(info["base"])


def _step_roi(delta: int) -> None:
    st.session_state.target_roi_pct = max(1, min(100, st.session_state.target_roi_pct + delta))


target_roi_pct = int(st.session_state.target_roi_pct)
target_roi_decimal = target_roi_pct / 100.0
anchor_key = "mean" if "Average" in st.session_state.anchor_mode else "median"
anchor_label = "Average" if anchor_key == "mean" else "Median"
active_platform_name, active_fee_rate = get_active_platform_fee()
psa_tier_short, psa_base_fee, psa_ship_ins, psa_total_cost = get_active_psa_grading_cost()

with st.sidebar:
    if LOGO_PATH.exists():
        st.image(str(LOGO_PATH), width="stretch")
    else:
        st.title("🟣 THE CYPHER")

    st.caption("THE UNDERGROUND VAULT • COMP & HEIST CALCULATOR")
    st.divider()

    nav = st.session_state.nav_section

    st.subheader("1. Stream Calculator")
    st.button(
        "🧮 Stream Calculator",
        key="nav_stream_calc",
        type="primary" if nav == "Stream Calculator" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Stream Calculator"}),
    )

    st.divider()
    st.subheader("2. Heist Cache")
    st.button(
        "📋 Heist Cache (1,600 List)",
        key="nav_heist_cache",
        type="primary" if nav == "Heist Cache" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Heist Cache"}),
    )

    st.divider()
    st.subheader("3. Heist Protocol")
    st.button(
        "Plan a Heist",
        key="nav_heist",
        type="primary" if nav == "Heist Protocol" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Heist Protocol"}),
    )

    st.divider()
    st.subheader("4. PSA Cert # Slab Scanner")
    psa_cert_input = st.text_input(
        "Verify PSA Cert # (e.g. 100855050)",
        placeholder="Enter 8-9 digit Cert #...",
        help="Opens the official PSA Cert page and cross-searches recent eBay/Auction sales for that exact slab.",
    )
    if psa_cert_input.strip():
        cert_res = lookup_psa_cert(
            psa_cert_input.strip(),
            "",
            get_secret_key("COMPSNIPER_API_KEY"),
        )
        if not cert_res["ok"]:
            st.warning(cert_res["error"])
        else:
            st.markdown(f"🔗 **[Open Official PSA Cert #{cert_res['cert']} Page ↗]({cert_res['cert_url']})**")
            if cert_res["market_hits"]:
                for mh in cert_res["market_hits"]:
                    st.caption(f"💰 **{mh['source']}:** \\${mh['price']} ({mh['date']}) — {mh['title']}")

    st.divider()
    st.subheader("5. Centering Checker")
    st.button(
        "📐 Centering Checker",
        key="nav_centering",
        type="primary" if nav == "Centering Checker" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Centering Checker"}),
    )

    st.divider()
    st.subheader("6. Sales Data")
    st.button(
        "📊 Sales Data",
        key="nav_sales",
        type="primary" if nav == "Sales Data" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Sales Data"}),
    )
    if nav == "Sales Data":
        st.radio(
            "Sales Data Source",
            options=["Live Sold Comps", "Manual / Paste Comps"],
            key="sales_submode",
            label_visibility="collapsed",
        )

    st.divider()
    st.subheader("7. Targets")
    st.button(
        "Buy Targets",
        key="nav_targets",
        type="primary" if nav == "Targets" else "secondary",
        use_container_width=True,
        on_click=lambda: st.session_state.update({"nav_section": "Targets"}),
    )

    centering_open = nav == "Centering Checker"
    heist_cache_open = nav == "Heist Cache"
    stream_calc_open = nav == "Stream Calculator"
    if nav == "Sales Data":
        data_mode = st.session_state.sales_submode
    elif nav == "Targets":
        data_mode = "eBay Live Listings (Buy Side)"
    elif nav == "Heist Protocol":
        data_mode = "Deal Finder"
    else:
        data_mode = "Live Sold Comps"


# ---------------------------------------------------------------------------
# Main Header & Input Section (Matches villeinuscards.com Aesthetic)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div style="text-align: center;">
        <span class="vault-pill">THE UNDERGROUND VAULT • LOUISVILLE, KY • COMP &amp; HEIST CALCULATOR</span>
        <div style="margin: 6px auto 10px auto; max-width: 480px;">
            <img src="data:image/png;base64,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" alt="THE CYPHER" style="width:100%; max-width:460px; height:auto; display:block;" />
        </div>
        <div style="max-width: 480px; text-align: center; margin: 2px auto 14px auto;">
            <div style="font-family:'Orbitron','Chakra Petch',sans-serif; font-size:1.05rem; font-weight:800; letter-spacing:0.06em; color:#f8fafc; text-transform:uppercase; text-shadow:0 0 12px rgba(147,51,234,0.45);">
                The Master Key to the Market
            </div>
            <div style="font-family:'Chakra Petch',sans-serif; font-size:0.96rem; font-weight:700; letter-spacing:0.08em; color:#c084fc; text-transform:uppercase; margin-top:3px;">
                Decode the Data. Execute the Heist.
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Shared Comp + Listing Helpers (used by Comps, Buy Side & Deal Finder modes)
# ---------------------------------------------------------------------------
def gather_merged_comps(
    query: str,
    cs_key: str,
    tca_key: str,
    exclude_inserts: bool,
    auto_filter: str,
    include_bo: bool,
    include_auctions: bool,
) -> tuple[list[dict], list[str]]:
    """Merge CompSniper (eBay) + graded auction houses + The Card API, de-duplicated by item id."""
    merged: list[dict] = []
    seen: set[str] = set()
    errors: list[str] = []

    def _add(recs: list[dict]) -> None:
        for r in recs:
            item_id = r.get("_item_id") or r["Listing Title"]
            if item_id not in seen:
                seen.add(item_id)
                merged.append(r)

    cs_res = fetch_live_compsniper_comps(
        query, cs_key, exclude_inserts=exclude_inserts, auto_filter=auto_filter, include_best_offer=include_bo
    )
    if cs_res["ok"]:
        _add(cs_res["records"])
    elif cs_res["error"]:
        errors.append(f"CompSniper: {cs_res['error']}")

    if include_auctions:
        auc_res = fetch_live_graded_auctions(query, cs_key, exclude_inserts=exclude_inserts, auto_filter=auto_filter)
        if auc_res["ok"]:
            _add(auc_res["records"])

    tca_res = fetch_live_cardapi_comps(
        query,
        tca_key,
        exclude_inserts=exclude_inserts,
        auto_filter=auto_filter,
        include_best_offer_ask=include_bo,
        limit=100,
    )
    if tca_res["ok"]:
        _add(tca_res["records"])
    elif tca_res["error"]:
        errors.append(f"The Card API: {tca_res['error']}")

    merged.sort(key=lambda r: r.get("Sale Date", ""), reverse=True)
    return merged, errors


def clean_title_for_comp(title: str) -> str:
    """Strip hype/emoji/grading-guess noise from an eBay title so CompSniper gets a clean card query."""
    cleaned = re.sub(r"[^\w\s#/\-]", " ", title or "")
    noise_re = re.compile(
        r"\b(?:psa\s*\d+(?:\.\d+)?\??|bgs\s*\d+(?:\.\d+)?|sgc\s*\d+(?:\.\d+)?|cgc\s*\d+(?:\.\d+)?|"
        r"gem\s*mint|mint|nm-mt|nm|near\s*mint|invest|hot|rare|ssp|sp|case\s*hit|look|l@@k|read|"
        r"free\s*ship(?:ping)?|ship|fast|ebay|card|cards|football|basketball|baseball|rc|rookie|"
        r"panini|topps|upper\s*deck|nfl|nba|mlb)\b",
        re.IGNORECASE,
    )
    cleaned = noise_re.sub(" ", cleaned)
    tokens = [t.lstrip("#") for t in cleaned.split() if len(t) > 1 or t.isdigit()]
    return " ".join(tokens[:8])


def title_passes_filters(title: str, query: str, exclude_inserts: bool, auto_filter: str) -> bool:
    """Same relevance rules used on sold comps, applied to active listing titles."""
    t = title.lower()
    if JUNK_TITLE_PATTERNS.search(title):
        return False
    raw_tokens = [x.strip().lower() for x in query.split() if x.strip()]
    required = [x.lstrip("#") for x in raw_tokens if not x.startswith("-")]
    excluded = [x[1:] for x in raw_tokens if x.startswith("-") and len(x) > 1]
    if any(ex in t for ex in excluded):
        return False
    if not all(tok in t for tok in required):
        return False
    if exclude_inserts:
        for w in INSERT_AND_OTHER_SET_WORDS:
            if w in t and not any(w in req for req in required):
                return False
    is_auto = bool(AUTO_PATTERN.search(title))
    if auto_filter == "Non-Auto Only" and is_auto:
        return False
    if auto_filter == "Autographs Only" and not is_auto:
        return False
    return True


def compute_ceilings(sales: dict, cond: str) -> dict:
    """Max all-in buy ceilings for a listing of a given grade, always including both PSA (10/9) and BGS (9.5/9) on Raw."""
    if cond == "Raw":
        raw = compute_comp_stats(sales.get("Raw", []))
        p10 = compute_comp_stats(sales.get("PSA 10", []))
        p9 = compute_comp_stats(sales.get("PSA 9", []))
        b95 = compute_comp_stats(sales.get("BGS 9.5", []))
        b9 = compute_comp_stats(sales.get("BGS 9", []))

        psa_cost = get_company_grading_cost("PSA")[3]
        bgs_cost = get_company_grading_cost("BGS")[3]

        a = evaluate_standard_path(raw[anchor_key], raw["floor_25"], target_roi_decimal, include_grading=False)
        b_psa = evaluate_standard_path(p10[anchor_key], p10["floor_25"], target_roi_decimal, include_grading=True, grading_cost_override=psa_cost)
        b_bgs = evaluate_standard_path(b95[anchor_key], b95["floor_25"], target_roi_decimal, include_grading=True, grading_cost_override=bgs_cost)

        cap_psa9 = evaluate_psa9_bailout(p9[anchor_key], b_psa["max_buy"], grading_cost_override=psa_cost)["breakeven_buy_cap"] if (p9["count"] and p10["count"]) else None
        cap_bgs9 = evaluate_psa9_bailout(b9[anchor_key], b_bgs["max_buy"], grading_cost_override=bgs_cost)["breakeven_buy_cap"] if (b9["count"] and b95["count"]) else None

        return {
            "A": a["max_buy"] if raw["count"] else None,
            "B": b_psa["max_buy"] if p10["count"] else None,
            "cap9": cap_psa9,
            "B_bgs": b_bgs["max_buy"] if b95["count"] else None,
            "cap_bgs9": cap_bgs9,
            "n": raw["count"],
            "n_b": p10["count"],
        }
    st_ = compute_comp_stats(sales.get(cond, []))
    c = evaluate_standard_path(st_[anchor_key], st_["floor_25"], target_roi_decimal, include_grading=False)
    return {"A": c["max_buy"] if st_["count"] else None, "B": None, "cap9": None, "B_bgs": None, "cap_bgs9": None, "n": st_["count"], "n_b": 0}


def score_deal_rows(listings: list[dict], sales: dict, query: str) -> list[dict]:
    """Score already-fetched listings against 30-day comps using current ROI, anchor, platform fee & grading tiers (0 API tokens)."""
    ceil_cache: dict[str, dict] = {}
    rows: list[dict] = []
    for l in listings:
        cond = classify_sale_condition({"title": l["Title"]})
        if cond not in ceil_cache:
            ceil_cache[cond] = compute_ceilings(sales, cond)
        c = ceil_cache[cond]
        total = l["Price ($)"] + (l["Ship ($)"] or 0.0)
        ceil_a, ceil_b, cap9 = c["A"], c["B"], c.get("cap9")
        ceil_bgs, cap_bgs9 = c.get("B_bgs"), c.get("cap_bgs9")
        thin = " ⚠️ thin comps" if (c["n"] < 3 and c["A"] is not None) else ""
        if ceil_a is None and ceil_b is None and ceil_bgs is None:
            verdict = "⚠️ No comps"
            room = None
        elif cond == "Raw":
            # Path B is only "safe" if a 9 outcome still breaks even (your bailout rule).
            safe_psa = min(ceil_b, cap9) if (ceil_b is not None and cap9 is not None) else None
            safe_bgs = min(ceil_bgs, cap_bgs9) if (ceil_bgs is not None and cap_bgs9 is not None) else None
            if ceil_a is not None and total <= ceil_a:
                verdict = "✅ Path A Deal" + thin
            elif safe_psa is not None and total <= safe_psa:
                verdict = "🎯 Path B PSA Deal (PSA 9 safe)" + thin
            elif safe_bgs is not None and total <= safe_bgs:
                verdict = "🎯 Path B BGS Deal (BGS 9 safe)" + thin
            elif (ceil_b is not None and total <= ceil_b) or (ceil_bgs is not None and total <= ceil_bgs):
                verdict = "🎲 Path B — needs PSA 10 / BGS 9.5"
            else:
                verdict = "❌ Over ceiling"
            safe_ceils = [x for x in (ceil_a, safe_psa, safe_bgs) if x is not None]
            top_ceils = [x for x in (ceil_b, ceil_bgs) if x is not None]
            best_ceil = max(safe_ceils) if safe_ceils else (max(top_ceils) if top_ceils else None)
            room = (best_ceil - total) if best_ceil is not None else None
        else:
            verdict = ("✅ Slab Deal" + thin) if total <= ceil_a else "❌ Over ceiling"
            room = ceil_a - total
        rows.append(
            {
                "Photo": l["Photo"],
                "Verdict": verdict,
                "Grade": cond,
                "All-In ($)": round(total, 2),
                "Price ($)": l["Price ($)"],
                "Ship ($)": l["Ship ($)"],
                "Ceiling A/Slab ($)": None if ceil_a is None else round(ceil_a, 2),
                "Ceiling B ($)": None if ceil_b is None else round(ceil_b, 2),
                "PSA 9 Safe Cap ($)": None if cap9 is None else round(cap9, 2),
                "BGS 9.5 Ceiling ($)": None if ceil_bgs is None else round(ceil_bgs, 2),
                "BGS 9 Safe Cap ($)": None if cap_bgs9 is None else round(cap_bgs9, 2),
                "Room ($)": None if room is None else round(room, 2),
                "Type": l["Type"],
                "Search": query,
                "Title": l["Title"],
                "Link": l["Link"],
            }
        )
    return rows


def build_deal_rows(
    query: str,
    exclude_inserts: bool,
    auto_filter: str,
    include_bo: bool,
    include_auctions: bool,
    sort: str,
    buy_type: str,
) -> dict:
    """Check active eBay listings first (free 5,000/day); only pull CompSniper comps if matching listings exist."""
    el = fetch_ebay_active_listings(
        query, get_secret_key("EBAY_APP_ID"), get_secret_key("EBAY_CERT_ID"), sort, buy_type
    )
    if not el["ok"]:
        return {"ok": False, "error": el["error"], "rows": [], "listings": [], "sales": {}, "errors": []}

    filtered_listings = [
        l for l in el["records"] if title_passes_filters(l["Title"], query, exclude_inserts, auto_filter)
    ]
    if not filtered_listings:
        return {"ok": True, "error": "", "rows": [], "listings": [], "sales": {}, "errors": []}

    cs_key = get_secret_key("COMPSNIPER_API_KEY")
    tca_key = get_secret_key("THECARDAPI_KEY")
    recs, errors = gather_merged_comps(query, cs_key, tca_key, exclude_inserts, auto_filter, include_bo, include_auctions)
    sales: dict[str, list[float]] = {}
    for r in recs:
        if r.get("Include", True):
            sales.setdefault(r["Condition"], []).append(float(r["Sold Price ($)"]))

    rows = score_deal_rows(filtered_listings, sales, query)
    return {"ok": True, "error": "", "rows": rows, "listings": filtered_listings, "sales": sales, "errors": errors}


DEAL_TABLE_CONFIG = {
    "Photo": st.column_config.ImageColumn("Card Photo", width="small"),
    "All-In ($)": st.column_config.NumberColumn("All-In (Price+Ship)", format="$%.2f"),
    "Price ($)": st.column_config.NumberColumn("Price", format="$%.2f"),
    "Ship ($)": st.column_config.NumberColumn("Shipping", format="$%.2f"),
    "Ceiling A/Slab ($)": st.column_config.NumberColumn("Max Buy (Path A / Slab)", format="$%.2f"),
    "Ceiling B ($)": st.column_config.NumberColumn("Max Buy (PSA 10)", format="$%.2f"),
    "PSA 9 Safe Cap ($)": st.column_config.NumberColumn("PSA 9 Safe Cap", format="$%.2f"),
    "BGS 9.5 Ceiling ($)": st.column_config.NumberColumn("Max Buy (BGS 9.5)", format="$%.2f"),
    "BGS 9 Safe Cap ($)": st.column_config.NumberColumn("BGS 9 Safe Cap", format="$%.2f"),
    "Room ($)": st.column_config.NumberColumn("Room Under Ceiling", format="$%.2f"),
    "Link": st.column_config.LinkColumn("eBay Listing", display_text="View ↗"),
    "Title": st.column_config.TextColumn("Title", width="large"),
}


def render_marketplace_links(query: str) -> None:
    """1-click external search links for active asking prices on COMC, Mercari, Fanatics Collect, and MySlabs."""
    from urllib.parse import quote_plus

    q_clean = query.strip()
    if not q_clean:
        return
    enc = quote_plus(q_clean)
    st.caption("🌐 **1-Click Cross-Check Active Listings:**")
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.link_button("COMC ↗", f"https://www.comc.com/Cards,sr,={enc}", use_container_width=True)
    with m2:
        st.link_button("Mercari ↗", f"https://www.mercari.com/search/?keyword={enc}", use_container_width=True)
    with m3:
        st.link_button("Fanatics Collect ↗", f"https://www.fanaticscollect.com/marketplace?q={enc}", use_container_width=True)
    with m4:
        st.link_button("MySlabs ↗", f"https://www.myslabs.com/search/all/?q={enc}", use_container_width=True)


def identify_card_from_photo(front_bytes: bytes, back_bytes: bytes | None, api_key: str) -> dict:
    """Use Gemini 2.5 Flash Vision API to identify card details and build a concise CompSniper search string."""
    import json

    parts = [
        {
            "text": (
                "You are a sports & trading card expert. Inspect the card image(s) (front, and optional back for card #) "
                "and return ONLY valid JSON with these exact keys:\n"
                '{"search_query": "<concise search: Year Brand/Set Player Parallel CardNumber, e.g. 2023 Prizm Bijan Robinson Silver 305>", '
                '"condition": "<one of: Raw, PSA 10, PSA 9, BGS 9.5, SGC 10>", '
                '"is_auto": <true or false>, '
                '"cert_number": "<numeric slab cert number if graded and visible, else empty string>", '
                '"notes": "<1 short sentence describing what you see, including parallel/serial/auto cues>"}\n'
                "Keep search_query short (5-7 words max, no punctuation like #). Only include 'Silver' or another parallel if clearly visible."
            )
        },
        {
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(front_bytes).decode("ascii"),
            }
        },
    ]
    if back_bytes:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(back_bytes).decode("ascii"),
                }
            }
        )

    try:
        resp = None
        for model_name in ("gemini-3-flash-preview", "gemini-flash-latest"):
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key.strip()}",
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                },
                timeout=30,
            )
            if resp.status_code == 200:
                break
        if resp is None or resp.status_code != 200:
            code = resp.status_code if resp is not None else "N/A"
            body = resp.text[:200] if resp is not None else ""
            return {"ok": False, "error": f"Gemini API HTTP {code}: {body}"}
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        return {"ok": True, "data": parsed}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def render_card_scanner(
    target_query_key: str,
    target_grade_key: str | None = None,
    target_auto_key: str | None = None,
) -> None:
    """Phone camera / photo upload card & slab scanner with confirm-before-comping safeguard."""
    scan_state_key = f"scan_res_{target_query_key}"
    confirm_input_key = f"scan_confirm_{target_query_key}"

    with st.expander("📷 Scan Card or Slab (Phone Camera / Photo)", expanded=False):
        gem_key = get_secret_key("GEMINI_API_KEY")
        if not gem_key:
            st.info(
                "🔑 **Add a free `GEMINI_API_KEY` to Secrets to enable Photo Scanning:**\n\n"
                "1. Grab a free API key at **https://aistudio.google.com/apikey**\n"
                "2. Add `GEMINI_API_KEY = \"your_key_here\"` to `.streamlit/secrets.toml` (and Streamlit Cloud → Settings → Secrets)."
            )
            return

        src_mode = st.radio(
            "Photo Source",
            ["Web Camera (Live Viewfinder)", "Upload Saved Photo(s)"],
            horizontal=True,
            key=f"scan_src_{target_query_key}",
            help="'Web Camera' stays inside the browser so your phone won't drop the tab. 'Upload Saved Photo(s)' lets you pick existing gallery photos/screenshots.",
        )
        front_bytes = None
        back_bytes = None
        front_store_key = f"cam_front_bytes_{target_query_key}"
        back_store_key = f"cam_back_bytes_{target_query_key}"
        scan_ver_key = f"scan_ver_{target_query_key}"
        if scan_ver_key not in st.session_state:
            st.session_state[scan_ver_key] = 0
        sv = st.session_state[scan_ver_key]

        if src_mode == "Upload Saved Photo(s)":
            uc1, uc2 = st.columns(2)
            with uc1:
                up_f = st.file_uploader("Front of Card / Slab", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], key=f"up_f_{target_query_key}_{sv}")
                if up_f is not None:
                    st.session_state[front_store_key] = up_f.getvalue()
            with uc2:
                up_b = st.file_uploader("Optional: Back of Card (for Card #)", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], key=f"up_b_{target_query_key}_{sv}")
                if up_b is not None:
                    st.session_state[back_store_key] = up_b.getvalue()
        else:
            cam_on = st.toggle(
                "📸 Start Rear Camera",
                value=False,
                key=f"cam_on_{target_query_key}",
                help="Keeps your phone's camera OFF until you turn this on.",
            )
            if not cam_on:
                st.caption("Camera is **OFF**. Flip **📸 Start Rear Camera** on when you're ready to snap.")
            else:
                cam_side = st.radio(
                    "Which Side? (Uses 1 camera at a time so Front & Back never conflict)",
                    ["1. Snap Front", "2. Snap Back (Optional)"],
                    horizontal=True,
                    key=f"cam_side_{target_query_key}",
                )
                if _zoom_camera_component is not None:
                    st.caption("📸 **Pinch screen or use 1x–5x slider to zoom, then tap Snap Photo!**")
                    if cam_side == "1. Snap Front":
                        cam_f_bytes = zoom_camera_input(key=f"zcam_f_{target_query_key}_{st.session_state.get(scan_ver_key, 0)}")
                        if cam_f_bytes is not None:
                            st.session_state[front_store_key] = cam_f_bytes
                    else:
                        cam_b_bytes = zoom_camera_input(key=f"zcam_b_{target_query_key}_{st.session_state.get(scan_ver_key, 0)}")
                        if cam_b_bytes is not None:
                            st.session_state[back_store_key] = cam_b_bytes
                else:
                    try:
                        from streamlit_back_camera_input import back_camera_input

                        use_rear_cam = True
                    except ImportError:
                        back_camera_input = None
                        use_rear_cam = False

                    if use_rear_cam:
                        st.caption("📸 **Tap anywhere on the rear-camera preview below to snap the photo!**")
                        sv_ = st.session_state.get(scan_ver_key, 0)
                        if cam_side == "1. Snap Front":
                            cam_f = back_camera_input(height=420, width=360, key=f"rcam_f_{target_query_key}_{sv_}")
                            if cam_f is not None:
                                st.session_state[front_store_key] = cam_f.getvalue()
                        else:
                            cam_b = back_camera_input(height=420, width=360, key=f"rcam_b_{target_query_key}_{sv_}")
                            if cam_b is not None:
                                st.session_state[back_store_key] = cam_b.getvalue()
                    else:
                        if cam_side == "1. Snap Front":
                            cam_f = st.camera_input("Snap Front of Card (or Slab Label)", key=f"cam_f_{target_query_key}")
                            if cam_f is not None:
                                st.session_state[front_store_key] = cam_f.getvalue()
                        else:
                            cam_b = st.camera_input("Snap Back of Card (for Card #)", key=f"cam_b_{target_query_key}")
                            if cam_b is not None:
                                st.session_state[back_store_key] = cam_b.getvalue()

        front_bytes = st.session_state.get(front_store_key)
        back_bytes = st.session_state.get(back_store_key)

        if front_bytes is not None or back_bytes is not None:
            pv1, pv2, pv3 = st.columns([1, 1, 1])
            with pv1:
                if front_bytes is not None:
                    st.caption("✅ **Front Attached**")
                    st.image(front_bytes, width=130)
            with pv2:
                if back_bytes is not None:
                    st.caption("✅ **Back Attached**")
                    st.image(back_bytes, width=130)
            with pv3:
                if st.button("🗑️ Clear Photos", key=f"scan_clr_{target_query_key}"):
                    st.session_state.pop(front_store_key, None)
                    st.session_state.pop(back_store_key, None)
                    st.session_state[scan_ver_key] = st.session_state.get(scan_ver_key, 0) + 1
                    st.rerun()

        if front_bytes is not None and st.button("🔍 Identify Card from Photo", key=f"scan_go_{target_query_key}", type="primary"):
            with st.spinner("Reading card details with Vision AI..."):
                res = identify_card_from_photo(front_bytes, back_bytes, gem_key)
            if res["ok"]:
                st.session_state[scan_state_key] = res["data"]
                st.session_state[confirm_input_key] = str(res["data"].get("search_query") or "")
            else:
                st.error(res["error"])

        if scan_state_key in st.session_state:
            d = st.session_state[scan_state_key]
            cond_det = str(d.get("condition") or "Raw")
            if cond_det not in ("Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10"):
                cond_det = "Raw"
            auto_det = "Autographs Only" if d.get("is_auto") else "Non-Auto Only"
            cert_det = str(d.get("cert_number") or "").strip()

            st.success(f"**Detected:** `{cond_det}` | `{auto_det}`" + (f" | Cert `#{cert_det}`" if cert_det else "") + f"\n\n_{d.get('notes', '')}_")
            confirmed_q = st.text_input("Confirm or Tweak Search Before Running Comps", key=confirm_input_key)

            def _apply_scan() -> None:
                upd = {target_query_key: st.session_state.get(confirm_input_key, "").strip()}
                if target_grade_key:
                    upd[target_grade_key] = cond_det
                if target_auto_key:
                    upd[target_auto_key] = auto_det
                st.session_state.update(upd)

            st.button(
                "✅ Use This Search & Pull Comps",
                key=f"scan_apply_{target_query_key}",
                type="primary",
                on_click=_apply_scan,
            )


live_records: list[dict] = []

# ---------------------------------------------------------------------------
# Custom Ville-In-Us Branded SVG Section Headers (Replaces Generic Emojis)
# ---------------------------------------------------------------------------
SVG_GRAD_DEFS = """
<defs>
    <linearGradient id="viuIconGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#c81e3a" />
        <stop offset="55%" stop-color="#7e22ce" />
        <stop offset="100%" stop-color="#4c1d95" />
    </linearGradient>
</defs>
"""

ICON_TIER1 = f"""
<svg width="28" height="28" viewBox="0 0 36 36" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
    {SVG_GRAD_DEFS}
    <polygon points="8,2 28,2 34,8 34,28 28,34 8,34 2,28 2,8" fill="#09070f" stroke="#9333ea" stroke-width="2.5"/>
    <polygon points="10,6 26,6 30,10 30,26 26,30 10,30 6,26 6,10" fill="url(#viuIconGrad)" stroke="#d8b4fe" stroke-width="1.2"/>
    <circle cx="18" cy="18" r="5" fill="#09070f" stroke="#f43f5e" stroke-width="2"/>
    <line x1="18" y1="8" x2="18" y2="13" stroke="#f8fafc" stroke-width="2"/>
    <line x1="18" y1="23" x2="18" y2="28" stroke="#f8fafc" stroke-width="2"/>
    <line x1="8" y1="18" x2="13" y2="18" stroke="#f8fafc" stroke-width="2"/>
    <line x1="23" y1="18" x2="28" y2="18" stroke="#f8fafc" stroke-width="2"/>
</svg>
"""

ICON_PATH_A = f"""
<svg width="34" height="34" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
    {SVG_GRAD_DEFS}
    <!-- Beveled Villain Shield Frame -->
    <polygon points="3,5 37,5 33,35 7,35" fill="#09070f" stroke="#8b3dff" stroke-width="3" stroke-linejoin="miter"/>
    <polygon points="3,5 37,5 33,35 7,35" fill="none" stroke="#d8b4fe" stroke-width="1" stroke-linejoin="miter"/>
    <!-- Raw Card Silhouette + Sharp Heist Flip Slash Arrows -->
    <rect x="12" y="9" width="16" height="22" rx="1" fill="url(#viuIconGrad)" stroke="#e9d5ff" stroke-width="1.3"/>
    <path d="M 8,17 L 15,11 L 15,15 L 25,15 L 25,18 L 12,18 Z" fill="#ffffff"/>
    <path d="M 32,23 L 25,29 L 25,25 L 15,25 L 15,22 L 28,22 Z" fill="#f43f5e"/>
</svg>
"""

ICON_PATH_B = f"""
<svg width="34" height="34" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
    {SVG_GRAD_DEFS}
    <!-- Beveled Villain Shield Frame -->
    <polygon points="3,5 37,5 33,35 7,35" fill="#09070f" stroke="#8b3dff" stroke-width="3" stroke-linejoin="miter"/>
    <polygon points="3,5 37,5 33,35 7,35" fill="none" stroke="#d8b4fe" stroke-width="1" stroke-linejoin="miter"/>
    <!-- Graded Slab Silhouette with Top Flip Label & "10" -->
    <rect x="10" y="7" width="20" height="26" rx="1.5" fill="url(#viuIconGrad)" stroke="#e9d5ff" stroke-width="1.4"/>
    <rect x="12" y="9" width="16" height="5" fill="#09070f" stroke="#f43f5e" stroke-width="1"/>
    <text x="20" y="27" text-anchor="middle" font-family="'Orbitron', 'Arial Black', sans-serif" font-size="11" font-weight="900" fill="#ffffff" stroke="#d8b4fe" stroke-width="0.4">10</text>
</svg>
"""

ICON_BAILOUT_9 = f"""
<svg width="30" height="30" viewBox="0 0 38 38" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
    {SVG_GRAD_DEFS}
    <!-- Angular Vault Armor Shield -->
    <polygon points="19,2 34,8 31,25 19,36 7,25 4,8" fill="#09070f" stroke="#8b3dff" stroke-width="3" stroke-linejoin="miter"/>
    <polygon points="19,5 31,10 28,24 19,33 10,24 7,10" fill="url(#viuIconGrad)" stroke="#e9d5ff" stroke-width="1.2" stroke-linejoin="miter"/>
    <text x="19" y="24" text-anchor="middle" font-family="'Orbitron', 'Arial Black', sans-serif" font-size="14" font-weight="900" fill="#ffffff">9</text>
</svg>
"""

ICON_PATH_C = f"""
<svg width="34" height="34" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
    {SVG_GRAD_DEFS}
    <polygon points="3,5 37,5 33,35 7,35" fill="#09070f" stroke="#8b3dff" stroke-width="3" stroke-linejoin="miter"/>
    <polygon points="3,5 37,5 33,35 7,35" fill="none" stroke="#d8b4fe" stroke-width="1" stroke-linejoin="miter"/>
    <rect x="9" y="9" width="15" height="21" rx="1" fill="#2e1065" stroke="#c084fc" stroke-width="1.2"/>
    <rect x="16" y="7" width="15" height="21" rx="1" fill="url(#viuIconGrad)" stroke="#ffffff" stroke-width="1.3"/>
    <rect x="18" y="9" width="11" height="4" fill="#09070f" stroke="#f43f5e" stroke-width="0.9"/>
</svg>
"""


def brand_heading(icon_svg: str, title_text: str, size_rem: float = 1.28, icon_px: int = 34) -> str:
    b64_svg = base64.b64encode(icon_svg.strip().encode("utf-8")).decode("ascii")
    return (
        f'<div style="display:flex; align-items:center; gap:12px; margin: 2px 0 6px 0;">'
        f'<img src="data:image/svg+xml;base64,{b64_svg}" width="{icon_px}" height="{icon_px}" style="flex-shrink:0; display:block;" />'
        f'<span style="font-family:\'Orbitron\',\'Chakra Petch\',sans-serif; font-size:{size_rem}rem; '
        f'font-weight:900; letter-spacing:0.05em; color:#f8fafc; text-transform:uppercase;">'
        f'{title_text}</span></div>'
    )


# Select Card & Listing Condition
if not centering_open and not heist_cache_open and not stream_calc_open and data_mode == "Live Sold Comps":
    if "comps_query" not in st.session_state:
        st.session_state.comps_query = ""

    render_card_scanner("comps_query", target_auto_key="comps_auto")

    qc1, qc2 = st.columns([3.4, 1.1])
    with qc1:
        selected_card_title = st.text_input(
            "Search Any Card (Include Card # like '305' for Exact Base/Parallel Match)",
            placeholder="e.g. 2023 Prizm Bijan Robinson Silver 305",
            key="comps_query",
            help="Tip: Keep keywords short (year + set + player + parallel + card #) so cheap inserts don't mix in. Starts blank to save API tokens.",
        )
    with qc2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button(
            "⚡ Bijan Silver #305",
            key="load_bijan_comps",
            use_container_width=True,
            on_click=lambda: st.session_state.update({"comps_query": "2023 Prizm Bijan Robinson Silver 305"}),
        )
    detected_condition = "Raw"

    fcol1, fcol2, fcol3, fcol4, fcol5 = st.columns([1.1, 1.0, 1.2, 1.0, 1.3])
    with fcol1:
        auto_filter_mode = st.selectbox(
            "Autograph Filter",
            options=["Non-Auto Only", "Autographs Only", "All"],
            index=0,
            key="comps_auto",
            help="Separates True Silver Non-Autos from True Silver Autographs that share the same card #.",
        )
    with fcol2:
        comps_grade_filter = st.selectbox(
            "Grade Filter",
            options=["All", "Raw Only", "Slabs Only"],
            index=0,
            help="Filter the sales table to Raw only, Slabs only, or All.",
        )
    with fcol3:
        exclude_inserts_flag = st.checkbox(
            "Block Inserts & Other Sets",
            value=True,
            help="Automatically filters out Flashback, Emergent, Variation, Relic/Jersey, Select, Mosaic, and Draft Picks.",
        )
    with fcol4:
        include_bo_flag = st.checkbox(
            "Include Best Offer",
            value=True,
            help="CompSniper returns the actual accepted Best Offer price; The Card API uses the listed ask when hidden.",
        )
    with fcol5:
        include_auctions_flag = st.checkbox(
            "Include Graded Auctions",
            value=False,
            help="Off by default to save CompSniper credits (1 call vs 5 calls). Turn ON to add Goldin, Fanatics, MySlabs & Pristine.",
        )

    card_sales_data = {"Raw": [], "PSA 10": [], "PSA 9": [], "BGS 9.5": [], "SGC 10": []}

    if not selected_card_title.strip():
        st.info("🔎 Enter a card above and press **Enter** (or click **⚡ Bijan Silver #305**) to pull live comps. Blank by default so opening the app uses zero API tokens.")
    else:
        cs_key = get_secret_key("COMPSNIPER_API_KEY")
        tca_key = get_secret_key("THECARDAPI_KEY")

        with st.spinner(f"Pulling live verified sold comps & card photos for '{selected_card_title}'..."):
            merged_records, errors = gather_merged_comps(
                selected_card_title,
                cs_key,
                tca_key,
                exclude_inserts_flag,
                auto_filter_mode,
                include_bo_flag,
                include_auctions_flag,
            )
        live_records = merged_records
        if comps_grade_filter == "Raw Only":
            live_records = [r for r in live_records if r.get("Condition") == "Raw"]
        elif comps_grade_filter == "Slabs Only":
            live_records = [r for r in live_records if r.get("Condition") != "Raw"]

        if errors and not live_records:
            st.error(" | ".join(errors))
        elif not live_records:
            st.warning("No matching sales found with the current filters. Try broadening your search or toggling the Autograph Filter.")
        else:
            if errors:
                st.caption(f"⚠️ Partial source warning: {' | '.join(errors)}")

            # Placeholder above the photo/filter section so 30-Day Comp Summary renders on top
            # while still reflecting live checkbox/grade edits from st.data_editor below.
            summary_placeholder = st.container()

            with st.expander(
                f"🖼️ Visual Card Photos & Comp Filter ({len(live_records)} Verified Sales Matched — Uncheck Any Wrong Card)",
                expanded=True,
            ):
                # Visual Card Photo Strip (Top 6 Sales with Images)
                photo_records = [r for r in live_records if r.get("Photo")][:6]
                if photo_records:
                    st.caption("📸 **Recent Sold Card Photos (Visual Verification):**")
                    pcols = st.columns(len(photo_records))
                    for idx, rec in enumerate(photo_records):
                        with pcols[idx]:
                            st.image(rec["Photo"], width="stretch")
                            st.markdown(
                                f"<div style='font-size:0.76rem; line-height:1.25; text-align:center;'>"
                                f"<b style='color:#4ade80;'>\\${rec['Sold Price ($)']:,.2f}</b> &bull; "
                                f"<span style='color:#c084fc;font-weight:700;'>{rec['Condition']}</span><br/>"
                                f"<span style='color:#94a3b8;'>{rec['Sale Date']} ({rec.get('Source', '')})</span></div>",
                                unsafe_allow_html=True,
                            )

                st.caption("☑️ **Uncheck `Include` on any outlier, or click `Grade` to re-assign a mislabeled card:**")
                display_records = [{k: v for k, v in r.items() if k != "_item_id"} for r in live_records]
                df_editor = pd.DataFrame(display_records)
                edited_df = st.data_editor(
                    df_editor,
                    width="stretch",
                    hide_index=True,
                    disabled=["Photo", "Sold Price ($)", "Sale Date", "Card #", "Source", "Type", "Listing Title", "Link"],
                    column_config={
                        "Include": st.column_config.CheckboxColumn("Include ✅", default=True),
                        "Photo": st.column_config.ImageColumn("Card Photo", width="small"),
                        "Condition": st.column_config.SelectboxColumn(
                            "Grade (Editable)",
                            options=["Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10", "Other Slab"],
                            required=True,
                        ),
                        "Sold Price ($)": st.column_config.NumberColumn("Sold Price", format="$%.2f"),
                        "Sale Date": st.column_config.TextColumn("Date Sold"),
                        "Card #": st.column_config.TextColumn("Card #"),
                        "Source": st.column_config.TextColumn("API Source"),
                        "Type": st.column_config.TextColumn("Sale Type"),
                        "Listing Title": st.column_config.TextColumn("Listing Title", width="large"),
                        "Link": st.column_config.LinkColumn("eBay Listing", display_text="View ↗"),
                    },
                    key=f"comp_editor_v3_{data_mode}_{selected_card_title}_{auto_filter_mode}_{exclude_inserts_flag}_{include_bo_flag}",
                )

                for _, row in edited_df.iterrows():
                    if row["Include"] and row["Condition"] in card_sales_data:
                        card_sales_data[row["Condition"]].append(float(row["Sold Price ($)"]))

                r_c = len(card_sales_data["Raw"])
                r_avg = pd.Series(card_sales_data["Raw"], dtype=float).mean() if r_c else 0.0
                r_med = pd.Series(card_sales_data["Raw"], dtype=float).median() if r_c else 0.0
                p10_c = len(card_sales_data["PSA 10"])
                p10_avg = pd.Series(card_sales_data["PSA 10"], dtype=float).mean() if p10_c else 0.0
                p10_med = pd.Series(card_sales_data["PSA 10"], dtype=float).median() if p10_c else 0.0
                st.info(
                    f"📊 **Live Checked Selection Stats:** "
                    f"**Raw ({r_c} checked):** Average `${r_avg:,.2f}` | Median `${r_med:,.2f}` &nbsp;&bull;&nbsp; "
                    f"**PSA 10 ({p10_c} checked):** Average `${p10_avg:,.2f}` | Median `${p10_med:,.2f}`"
                )

            with summary_placeholder:
                st.markdown(
                    brand_heading(ICON_TIER1, "30-Day Comp Summary (Checked Sales)", size_rem=1.22, icon_px=28),
                    unsafe_allow_html=True,
                )
                summary_rows = []
                for cond_name in ["Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10"]:
                    vals = card_sales_data.get(cond_name, [])
                    if vals:
                        s_ = compute_comp_stats(vals)
                        summary_rows.append(
                            {
                                "Grade": cond_name,
                                "Sales": s_["count"],
                                "30-Day High": s_["high"],
                                "Average": s_["mean"],
                                "Median": s_["median"],
                                "25th-Pct Floor": s_["floor_25"],
                                "30-Day Low": s_["low"],
                            }
                        )
                if summary_rows:
                    st.dataframe(
                        pd.DataFrame(summary_rows),
                        width="stretch",
                        hide_index=True,
                        column_config={
                            k: st.column_config.NumberColumn(k, format="$%.2f")
                            for k in ["30-Day High", "Average", "Median", "25th-Pct Floor", "30-Day Low"]
                        },
                    )
                    st.caption(
                        "💡 Valuation, Path A / Path B buy ceilings and the PSA 9 bailout live under "
                        "**eBay Live Listings (Buy Side)** in the sidebar."
                    )

elif not centering_open and not heist_cache_open and not stream_calc_open and data_mode == "Manual / Paste Comps":
    # Manual / Paste Comps Mode so user can use the tool immediately before eBay API arrives
    col_card, col_cond = st.columns([2.2, 1])
    with col_card:
        selected_card_title = st.text_input(
            "Card Title / Listing Name",
            value="2023 Panini Prizm Bijan Robinson True Silver Auto #305",
        )
    with col_cond:
        detected_condition = st.selectbox(
            "Listing Condition (Auto-Routes Evaluation Path)",
            options=["Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10"],
            index=0,
        )

    st.markdown("##### Paste 30-Day Settled Sold Prices (comma or space separated)")
    if detected_condition == "Raw":
        mcol1, mcol2, mcol3 = st.columns(3)
        with mcol1:
            raw_input_str = st.text_area(
                "30-Day Raw Sold Prices ($)",
                value="155, 165, 170, 175, 180, 185, 195",
                height=90,
            )
        with mcol2:
            psa10_input_str = st.text_area(
                "30-Day PSA 10 Sold Prices ($)",
                value="390, 410, 425, 440, 460",
                height=90,
            )
        with mcol3:
            psa9_input_str = st.text_area(
                "30-Day PSA 9 Sold Prices ($)",
                value="200, 210, 215, 225, 235",
                height=90,
            )
        card_sales_data = {
            "Raw": parse_price_list(raw_input_str),
            "PSA 10": parse_price_list(psa10_input_str),
            "PSA 9": parse_price_list(psa9_input_str),
        }
    else:
        slab_input_str = st.text_area(
            f"30-Day {detected_condition} Sold Prices ($)",
            value="390, 410, 425, 440, 460",
            height=90,
        )
        card_sales_data = {
            detected_condition: parse_price_list(slab_input_str),
        }

def render_tier1(card_sales_data: dict, detected_condition: str, selected_card_title: str) -> None:
    # ---------------------------------------------------------------------------
    # TIER 1 — Default Clean Snapshot (Always Visible)
    # ---------------------------------------------------------------------------
    st.markdown(
        brand_heading(ICON_TIER1, "Heist Snapshot", size_rem=1.22, icon_px=28),
        unsafe_allow_html=True,
    )

    if detected_condition == "Raw":
        raw_stats = compute_comp_stats(card_sales_data.get("Raw", []))
        psa10_stats = compute_comp_stats(card_sales_data.get("PSA 10", []))
        psa9_stats = compute_comp_stats(card_sales_data.get("PSA 9", []))
        bgs95_stats = compute_comp_stats(card_sales_data.get("BGS 9.5", []))
        bgs9_stats = compute_comp_stats(card_sales_data.get("BGS 9", []))

        psa_s, psa_b_fee, psa_s_fee, psa_all_in = get_company_grading_cost("PSA")
        bgs_s, bgs_b_fee, bgs_s_fee, bgs_all_in = get_company_grading_cost("BGS")

        # Header Metadata Banner
        st.markdown(
            f"""
            <div class="comp-metadata-bar">
                <b>TARGET CARD:</b> {selected_card_title}<br>
                <b>DETECTED CONDITION:</b> <span style="color:#f43f5e;font-weight:700;">RAW (UN-GRADED)</span> &nbsp;&bull;&nbsp;
                <b>30-DAY LIQUIDITY:</b> <span style="color:#c084fc;font-weight:700;">{raw_stats['count']} raw | {psa10_stats['count']} PSA 10 | {psa9_stats['count']} PSA 9 | {bgs95_stats['count']} BGS 9.5 | {bgs9_stats['count']} BGS 9</span> &nbsp;&bull;&nbsp;
                <b>TARGET ROI:</b> <span style="color:#4ade80;font-weight:700;">{target_roi_pct}%</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        path_a = evaluate_standard_path(
            median_price=raw_stats[anchor_key],
            floor_price=raw_stats["floor_25"],
            target_roi_decimal=target_roi_decimal,
            include_grading=False,
        )
        path_b = evaluate_standard_path(
            median_price=psa10_stats[anchor_key],
            floor_price=psa10_stats["floor_25"],
            target_roi_decimal=target_roi_decimal,
            include_grading=True,
            grading_cost_override=psa_all_in,
        )
        bailout_9 = evaluate_psa9_bailout(
            psa9_median=psa9_stats[anchor_key],
            path_b_max_buy=path_b["max_buy"],
            grading_cost_override=psa_all_in,
        )
        path_b_bgs = evaluate_standard_path(
            median_price=bgs95_stats[anchor_key],
            floor_price=bgs95_stats["floor_25"],
            target_roi_decimal=target_roi_decimal,
            include_grading=True,
            grading_cost_override=bgs_all_in,
        )
        bailout_bgs9 = evaluate_psa9_bailout(
            psa9_median=bgs9_stats[anchor_key],
            path_b_max_buy=path_b_bgs["max_buy"],
            grading_cost_override=bgs_all_in,
        )

        col_path_a, col_path_b = st.columns(2)

        # --- PATH A SUMMARY BLOCK ---
        with col_path_a:
            with st.container(border=True):
                st.markdown(
                    brand_heading(ICON_PATH_A, "PATH A — RAW-TO-RAW FLIP"),
                    unsafe_allow_html=True,
                )
                st.caption("Buy Raw -> Sell Raw (Bypasses $47 PSA grading fee)")

                m1, m2 = st.columns(2)
                m1.metric(f"30-Day Raw {anchor_label}", f"${path_a['median']:,.2f}")
                m2.metric("25th-Pct Conservative Floor", f"${path_a['floor_25']:,.2f}")

                m3, m4 = st.columns(2)
                m3.metric("Net Payout (After Fees/Ship)", f"${path_a['net_payout']:,.2f}")
                m4.metric(
                    f"Max All-In Buy ({target_roi_pct}% ROI)",
                    f"${path_a['max_buy']:,.2f}",
                    delta=f"+${path_a['expected_profit']:,.2f} Est. Net Profit",
                )

                # TIER 2 — Clickable Arithmetic Breakdown (Path A)
                with st.expander("➕ Click to Open Tier 2 — Arithmetic Breakdown & Floor Stress Test (Path A)"):
                    st.markdown("#### 0. 30-Day Raw Sales Range (High / Average / Median / Floor / Low)")
                    st.markdown(
                        f"""
                        - **30-Day High Sale:** **\\${raw_stats['high']:,.2f}**
                        - **30-Day Average (Mean):** **\\${raw_stats['mean']:,.2f}**
                        - **30-Day Median (Middle Sale):** **\\${raw_stats['median']:,.2f}** ({raw_stats['count']} sales)
                        - **25th-Percentile Conservative Floor:** **\\${path_a['floor_25']:,.2f}**
                        - **30-Day Low Sale:** **\\${raw_stats['low']:,.2f}**
                        """
                    )
                    st.markdown("#### 1. Net Payout & Max Buy Price Math")
                    st.markdown(
                        f"""
                        - **30-Day Raw {anchor_label} Anchor:** \\${path_a['median']:,.2f} ({raw_stats['count']} sales)
                        - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%):** -\\${path_a['ebay_fee_median']:,.2f}
                        - **Less Outbound Bubble Mailer & Supplies:** -\\${path_a['shipping_cost']:,.2f}
                        - **Equals Net Payout:** **\\${path_a['net_payout']:,.2f}**
                        - **ROI Divisor (`1 + {target_roi_decimal:.2f}`):** \\${path_a['net_payout']:,.2f} / {1 + target_roi_decimal:.2f} = **\\${path_a['max_buy']:,.2f} Max All-In Buy**
                        """
                    )
                    st.markdown("#### 2. 25th-Percentile Floor Stress Test")
                    floor_status = "PROFIT" if path_a["floor_profit_loss"] >= 0 else "LOSS"
                    st.markdown(
                        f"""
                        *If you buy at the Max All-In Buy (\\${path_a['max_buy']:,.2f}) and are forced to exit at the 25th-percentile floor (\\${path_a['floor_25']:,.2f}):*
                        - **Floor Sale Price:** \\${path_a['floor_25']:,.2f}
                        - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%) & Shipping (\\$4.50):** -\\${path_a['ebay_fee_floor'] + path_a['shipping_cost']:,.2f}
                        - **Floor Net Payout:** \\${path_a['net_payout_floor']:,.2f}
                        - **Worst-Case Net {floor_status}:** **\\${path_a['floor_profit_loss']:+,.2f}**
                        """
                    )

        # --- PATH B SUMMARY BLOCK ---
        with col_path_b:
            with st.container(border=True):
                st.markdown(
                    brand_heading(ICON_PATH_B, "PATH B — RAW-TO-GRADE (PSA 10 / BGS 9.5)"),
                    unsafe_allow_html=True,
                )
                st.caption(f"PSA ({psa_s} ${psa_all_in:.2f} all-in) & BGS ({bgs_s} ${bgs_all_in:.2f} all-in) shown side-by-side")

                b1, b2 = st.columns(2)
                b1.metric(f"30-Day PSA 10 {anchor_label}", f"${path_b['median']:,.2f}")
                b2.metric(f"Max All-In Buy PSA 10 ({target_roi_pct}% ROI)", f"${path_b['max_buy']:,.2f}", delta=f"+${path_b['expected_profit']:,.2f} Est. Profit")

                bg1, bg2 = st.columns(2)
                bg1.metric(f"30-Day BGS 9.5 {anchor_label}", f"${path_b_bgs['median']:,.2f}")
                bg2.metric(f"Max All-In Buy BGS 9.5 ({target_roi_pct}% ROI)", f"${path_b_bgs['max_buy']:,.2f}", delta=f"+${path_b_bgs['expected_profit']:,.2f} Est. Profit")

                st.divider()
                st.markdown(
                    brand_heading(ICON_BAILOUT_9, "PSA 9 / BGS 9 BAILOUT FLOOR", size_rem=1.08, icon_px=30),
                    unsafe_allow_html=True,
                )
                bail_col1, bail_col2 = st.columns(2)
                bail_col1.metric(f"PSA 9 {anchor_label} | Safe Cap", f"${bailout_9['psa9_median']:,.2f} | ${bailout_9['breakeven_buy_cap']:,.2f}")
                bail_col2.metric(f"BGS 9 {anchor_label} | Safe Cap", f"${bailout_bgs9['psa9_median']:,.2f} | ${bailout_bgs9['breakeven_buy_cap']:,.2f}")

                # TIER 2 — Clickable Arithmetic Breakdown (Path B)
                with st.expander("➕ Click to Open Tier 2 — Arithmetic Breakdown & Floor Stress Test (Path B)"):
                    st.markdown("#### 0. 30-Day Graded Sales Range (PSA 10 & PSA 9 High / Avg / Median / Low)")
                    st.markdown(
                        f"""
                        - **PSA 10 ({psa10_stats['count']} sales):** High **\\${psa10_stats['high']:,.2f}** &nbsp;|&nbsp; Avg **\\${psa10_stats['mean']:,.2f}** &nbsp;|&nbsp; Median **\\${psa10_stats['median']:,.2f}** &nbsp;|&nbsp; 25th-Pct Floor **\\${path_b['floor_25']:,.2f}** &nbsp;|&nbsp; Low **\\${psa10_stats['low']:,.2f}**
                        - **PSA 9 ({psa9_stats['count']} sales):** High **\\${psa9_stats['high']:,.2f}** &nbsp;|&nbsp; Avg **\\${psa9_stats['mean']:,.2f}** &nbsp;|&nbsp; Median **\\${psa9_stats['median']:,.2f}** &nbsp;|&nbsp; 25th-Pct Floor **\\${psa9_stats['floor_25']:,.2f}** &nbsp;|&nbsp; Low **\\${psa9_stats['low']:,.2f}**
                        """
                    )
                    st.markdown("#### 1. PSA 10 Net Payout & Max Buy Price Math")
                    st.markdown(
                        f"""
                        - **30-Day PSA 10 {anchor_label} Anchor:** \\${path_b['median']:,.2f} ({psa10_stats['count']} sales)
                        - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%):** -\\${path_b['ebay_fee_median']:,.2f}
                        - **Less Outbound Bubble Mailer & Supplies:** -\\${path_b['shipping_cost']:,.2f}
                        - **Less PSA All-In Grading Cost:** -\\${path_b['grading_cost']:,.2f} (\\${psa_base_fee:,.2f} {psa_tier_short} + \\${psa_ship_ins:,.2f} insured ship/prep)
                        - **Equals Net Payout:** **\\${path_b['net_payout']:,.2f}**
                        - **ROI Divisor (`1 + {target_roi_decimal:.2f}`):** \\${path_b['net_payout']:,.2f} / {1 + target_roi_decimal:.2f} = **\\${path_b['max_buy']:,.2f} Max All-In Buy**
                        """
                    )
                    st.markdown("#### 2. PSA 9 Bailout Arithmetic")
                    st.markdown(
                        f"""
                        - **30-Day PSA 9 Median:** \\${bailout_9['psa9_median']:,.2f} ({psa9_stats['count']} sales)
                        - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%):** -\\${bailout_9['ebay_fee_psa9']:,.2f}
                        - **Less Mailer (\\${OUTBOUND_SHIPPING:.2f}) & PSA Grading (\\${bailout_9['grading_cost']:,.2f}):** -\\${OUTBOUND_SHIPPING + bailout_9['grading_cost']:,.2f}
                        - **PSA 9 Net Payout (Zero-Risk Breakeven Buy Cap):** **\\${bailout_9['breakeven_buy_cap']:,.2f}**
                        - **Net Result if Bought at Path B Max Buy (\\${path_b['max_buy']:,.2f}):** **\\${bailout_9['bailout_profit_loss']:+,.2f}**
                        """
                    )
                    st.markdown("#### 3. 25th-Percentile PSA 10 Floor Stress Test")
                    floor_b_status = "PROFIT" if path_b["floor_profit_loss"] >= 0 else "LOSS"
                    st.markdown(
                        f"""
                        *If you buy at Path B Max Buy (\\${path_b['max_buy']:,.2f}), hit a PSA 10, and are forced to exit at the 25th-percentile PSA 10 floor (\\${path_b['floor_25']:,.2f}):*
                        - **PSA 10 Floor Net Payout:** \\${path_b['net_payout_floor']:,.2f}
                        - **Worst-Case PSA 10 Net {floor_b_status}:** **\\${path_b['floor_profit_loss']:+,.2f}**
                        """
                    )

    else:
        # --- PATH C — ANY-GRADE SLAB-TO-SLAB FLIP ---
        slab_sales = card_sales_data.get(detected_condition, [])
        slab_stats = compute_comp_stats(slab_sales)

        st.markdown(
            f"""
            <div class="comp-metadata-bar">
                <b>TARGET CARD:</b> {selected_card_title}<br>
                <b>DETECTED CONDITION / GRADE:</b> <span style="color:#f43f5e;font-weight:700;">{detected_condition} (GRADED SLAB)</span> &nbsp;&bull;&nbsp;
                <b>30-DAY LIQUIDITY:</b> <span style="color:#c084fc;font-weight:700;">{slab_stats['count']} {detected_condition} sales</span> &nbsp;&bull;&nbsp;
                <b>TARGET ROI:</b> <span style="color:#4ade80;font-weight:700;">{target_roi_pct}%</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        path_c = evaluate_standard_path(
            median_price=slab_stats[anchor_key],
            floor_price=slab_stats["floor_25"],
            target_roi_decimal=target_roi_decimal,
            include_grading=False,
        )

        with st.container(border=True):
            st.markdown(
                brand_heading(ICON_PATH_C, f"PATH C — SLAB-TO-SLAB FLIP ({detected_condition})"),
                unsafe_allow_html=True,
            )
            st.caption(f"Buy {detected_condition} Slab -> Sell {detected_condition} Slab (Grading cost bypassed: $0.00)")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric(f"30-Day {detected_condition} {anchor_label}", f"${path_c['median']:,.2f}")
            c2.metric("25th-Pct Conservative Floor", f"${path_c['floor_25']:,.2f}")
            c3.metric("Net Payout (After Fees/Ship)", f"${path_c['net_payout']:,.2f}")
            c4.metric(
                f"Max All-In Buy ({target_roi_pct}% ROI)",
                f"${path_c['max_buy']:,.2f}",
                delta=f"+${path_c['expected_profit']:,.2f} Est. Net Profit",
            )

            # TIER 2 — Clickable Arithmetic Breakdown (Path C)
            with st.expander(f"➕ Click to Open Tier 2 — Arithmetic Breakdown & Floor Stress Test (Path C: {detected_condition})"):
                st.markdown(f"#### 0. 30-Day {detected_condition} Sales Range (High / Average / Median / Floor / Low)")
                st.markdown(
                    f"""
                    - **30-Day High Sale:** **\\${slab_stats['high']:,.2f}**
                    - **30-Day Average (Mean):** **\\${slab_stats['mean']:,.2f}**
                    - **30-Day Median (Middle Sale):** **\\${slab_stats['median']:,.2f}** ({slab_stats['count']} sales)
                    - **25th-Percentile Conservative Floor:** **\\${path_c['floor_25']:,.2f}**
                    - **30-Day Low Sale:** **\\${slab_stats['low']:,.2f}**
                    """
                )
                st.markdown("#### 1. Net Payout & Max Buy Price Math")
                st.markdown(
                    f"""
                    - **30-Day {detected_condition} {anchor_label} Anchor:** \\${path_c['median']:,.2f} ({slab_stats['count']} sales)
                    - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%):** -\\${path_c['ebay_fee_median']:,.2f}
                    - **Less Outbound Bubble Mailer & Supplies:** -\\${path_c['shipping_cost']:,.2f}
                    - **Grading Cost:** \\$0.00 (Already slabbed)
                    - **Equals Net Payout:** **\\${path_c['net_payout']:,.2f}**
                    - **ROI Divisor (`1 + {target_roi_decimal:.2f}`):** \\${path_c['net_payout']:,.2f} / {1 + target_roi_decimal:.2f} = **\\${path_c['max_buy']:,.2f} Max All-In Buy**
                    """
                )
                st.markdown("#### 2. 25th-Percentile Floor Stress Test")
                floor_c_status = "PROFIT" if path_c["floor_profit_loss"] >= 0 else "LOSS"
                st.markdown(
                    f"""
                    *If you buy at the Max All-In Buy (\\${path_c['max_buy']:,.2f}) and are forced to exit at the 25th-percentile floor (\\${path_c['floor_25']:,.2f}):*
                    - **Floor Sale Price:** \\${path_c['floor_25']:,.2f}
                    - **Less {active_platform_name} Fee ({active_fee_rate * 100:.2f}%) & Shipping (\\$4.50):** -\\${path_c['ebay_fee_floor'] + path_c['shipping_cost']:,.2f}
                    - **Floor Net Payout:** \\${path_c['net_payout_floor']:,.2f}
                    - **Worst-Case Net {floor_c_status}:** **\\${path_c['floor_profit_loss']:+,.2f}**
                    """
                )


# ---------------------------------------------------------------------------
# MODE ROUTING — Centering Checker / Comps summary / Manual / Buy Side / Deal Finder
# ---------------------------------------------------------------------------
if heist_cache_open:
    st.markdown(
        brand_heading(ICON_TIER1, "Heist Cache — Rolling 1,600-Card List", size_rem=1.22, icon_px=28),
        unsafe_allow_html=True,
    )
    st.caption("Shows every card & 30-day median saved by your autonomous GitHub hunter (0 API tokens to view).")
    refresh_hc = st.button("🔄 Load / Refresh Hunter Cache", type="primary", key="load_hunter_cache_btn")
    if refresh_hc or ("hunter_cache_payload" not in st.session_state and not st.session_state.get("_hc_autoloaded")):
        st.session_state["_hc_autoloaded"] = True
        try:
            rc = requests.get(
                f"https://raw.githubusercontent.com/tdeal3127/villeinus-cipher/hunter-state/seen_listings.json?v={int(time.time())}",
                timeout=10,
            )
            if rc.status_code == 200:
                st.session_state["hunter_cache_payload"] = rc.json()
            elif refresh_hc:
                st.info("Hunter cache hasn't been mirrored yet — it will appear right after the next GitHub Actions run.")
        except Exception as exc:
            if refresh_hc:
                st.warning(f"Could not load hunter cache: {exc}")
    hc_data = st.session_state.get("hunter_cache_payload")
    if hc_data:
        cc_map = hc_data.get("comp_cache", {})
        st.caption(
            f"Last Run Date: **{hc_data.get('date', 'N/A')}** • "
            f"Comped Today: **{hc_data.get('comps_today', 0)}/50** • "
            f"Total Cached Cards: **{len(cc_map)}/1,600**"
        )
        if cc_map:
            from datetime import datetime, timezone

            now_utc = datetime.now(timezone.utc).date()
            hc_rows = []
            for ckey_, cval_ in cc_map.items():
                parts_ = ckey_.rsplit("|", 1)
                cq_ = parts_[0] if len(parts_) == 2 else ckey_
                cond_ = parts_[1] if len(parts_) == 2 else "Raw"
                comp_v = float(cval_.get("comp", 0.0))
                max_allin_v = round(comp_v * 0.85, 2)
                last_allin_v = cval_.get("last_all_in")
                prev_allin_v = cval_.get("prev_all_in")
                buy_basis = float(last_allin_v) if last_allin_v is not None else max_allin_v
                est_net_v = round((comp_v * (1.0 - 0.1325)) - 4.50 - buy_basis, 2)
                c_min = float(cval_.get("min") or 0.0)
                c_max = float(cval_.get("max") or 0.0)
                range_lbl = f"${c_min:.0f}–${c_max:.0f}" if c_max > 0 else "—"
                ship_v = cval_.get("ship")
                q_enc = requests.utils.quote(f"{cq_} {cond_}".strip())
                q_link = f"https://www.ebay.com/sch/i.html?_nkw={q_enc}&_sop=15&LH_BIN=1"
                sold_link = f"https://www.ebay.com/sch/i.html?_nkw={q_enc}&LH_Sold=1&LH_Complete=1&_sop=13"
                lh_str = str(cval_.get("last_hit") or "").strip()
                if lh_str:
                    try:
                        days_since = max(0, (now_utc - datetime.strptime(lh_str, "%Y-%m-%d").date()).days)
                        since_lbl = f"{days_since}d ago" if days_since > 0 else "Today"
                        if last_allin_v is not None and prev_allin_v is not None and float(last_allin_v) < float(prev_allin_v):
                            since_lbl = f"📉 Drop ({since_lbl})"
                    except Exception:
                        since_lbl = "Never"
                else:
                    since_lbl = "Never"
                hc_rows.append(
                    {
                        "Card Query": cq_,
                        "eBay": q_link,
                        "Sold": sold_link,
                        "Grade": cond_,
                        "30d Median ($)": round(comp_v, 2),
                        "Max All-In (15% Off)": max_allin_v,
                        "Est. Net ($)": est_net_v,
                        "Comp Range": range_lbl,
                        "Shipping ($)": None if ship_v is None else round(float(ship_v), 2),
                        "Comps (#)": int(cval_.get("cnt", 0)),
                        "Date Cached": cval_.get("date", ""),
                        "Last Match": since_lbl,
                    }
                )
            df_hc = pd.DataFrame(hc_rows).sort_values(["Date Cached", "30d Median ($)"], ascending=[False, False])

            with st.container(border=True):
                hf1, hf2, hf3, hf4 = st.columns([1.8, 1.2, 1.1, 0.8])
                with hf1:
                    hc_filter = st.text_input("Search Card / Set / Player", placeholder="e.g. Bijan, Prizm, Mosaic, Optic...", key="hc_filter_txt")
                with hf2:
                    avail_years = sorted(
                        {y for cq_ in df_hc["Card Query"] for y in re.findall(r"\b(19\d\d|20\d\d)\b", str(cq_))},
                        reverse=True,
                    )
                    hc_years = st.multiselect("Year(s)", options=avail_years, default=[], placeholder="All years", key="hc_years_ms")
                with hf3:
                    avail_grades = sorted(df_hc["Grade"].dropna().unique().tolist())
                    hc_grades = st.multiselect("Grade(s)", options=avail_grades, default=[], placeholder="All grades", key="hc_grades_ms")
                with hf4:
                    hc_min_comps = st.number_input("Min Comps (#)", min_value=0, max_value=500, value=0, step=1, key="hc_min_comps")

                hr1, hr2, hr3, hr4 = st.columns(4)
                with hr1:
                    hc_med_min = st.number_input("Min 30d Median ($)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0, key="hc_med_min")
                with hr2:
                    hc_med_max = st.number_input("Max 30d Median ($)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0, help="0 = no upper limit", key="hc_med_max")
                with hr3:
                    hc_allin_min = st.number_input("Min Max All-In ($)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0, key="hc_allin_min")
                with hr4:
                    hc_allin_max = st.number_input("Max All-In Cap ($)", min_value=0.0, max_value=10000.0, value=0.0, step=5.0, help="0 = no upper limit", key="hc_allin_max")
                hc_only_matched = st.checkbox("Only items with a match (hide 'Never')", value=False, key="hc_only_matched")

            if hc_filter.strip():
                df_hc = df_hc[df_hc["Card Query"].str.contains(hc_filter.strip(), case=False, na=False)]
            if hc_years:
                yr_pat = r"\b(?:" + "|".join(re.escape(y) for y in hc_years) + r")\b"
                df_hc = df_hc[df_hc["Card Query"].str.contains(yr_pat, regex=True, na=False)]
            if hc_grades:
                df_hc = df_hc[df_hc["Grade"].isin(hc_grades)]
            if hc_min_comps > 0:
                df_hc = df_hc[df_hc["Comps (#)"] >= int(hc_min_comps)]
            if hc_med_min > 0:
                df_hc = df_hc[df_hc["30d Median ($)"] >= float(hc_med_min)]
            if hc_med_max > 0:
                df_hc = df_hc[df_hc["30d Median ($)"] <= float(hc_med_max)]
            if hc_allin_min > 0:
                df_hc = df_hc[df_hc["Max All-In (15% Off)"] >= float(hc_allin_min)]
            if hc_allin_max > 0:
                df_hc = df_hc[df_hc["Max All-In (15% Off)"] <= float(hc_allin_max)]
            if hc_only_matched:
                df_hc = df_hc[df_hc["Last Match"] != "Never"]

            st.caption(f"Showing **{len(df_hc)}** of **{len(hc_rows)}** cached cards")
            st.dataframe(
                df_hc,
                width="stretch",
                hide_index=True,
                column_config={
                    "eBay": st.column_config.LinkColumn("eBay", display_text="View ↗"),
                    "Sold": st.column_config.LinkColumn("Sold Comps", display_text="Sold ↗"),
                    "30d Median ($)": st.column_config.NumberColumn("30d Median", format="$%.2f"),
                    "Max All-In (15% Off)": st.column_config.NumberColumn("Max All-In (15% Off)", format="$%.2f"),
                    "Est. Net ($)": st.column_config.NumberColumn("Est. Net", format="$%.2f"),
                    "Shipping ($)": st.column_config.NumberColumn("Shipping", format="$%.2f"),
                },
            )
        else:
            st.info("Cache is currently empty — cards will populate on the next hunter run.")
    else:
        st.info("Click **🔄 Load / Refresh Hunter Cache** above to view your 1,600-card rolling list.")

if stream_calc_open:
    import math

    st.markdown(
        brand_heading(ICON_TIER1, "Stream Calculator — 3-Tier COGS & Stopping Targets", size_rem=1.22, icon_px=28),
        unsafe_allow_html=True,
    )
    st.caption(
        "Models real surprise-set stopping rules where the set ends as soon as all **Chasers** are pulled — "
        "accounting for realized COGS and carryover inventory (0 API tokens)."
    )

    with st.container(border=True):
        st.markdown("**Fees & Profit Target**")
        fc1, fc2 = st.columns(2)
        with fc1:
            sc_fee_pct = st.number_input(
                "Effective Fee Rate (%)",
                min_value=0.0,
                max_value=95.0,
                value=8.0,
                step=0.5,
                format="%.2f",
                key="sc_fee_pct",
                help="Defaulted to 8.0% promo buffer. TikTok Shop Collectibles/Trading Cards referral fee is 6.0% (pre-owned is 5.0%); sellers often buffer 8%–9.5%.",
            )
            st.caption("Default 8.0% (6.0% base Collectibles fee + promo buffer).")
        with fc2:
            sc_margin_pct = st.slider(
                "Target Net Margin (%)",
                min_value=5,
                max_value=50,
                value=25,
                step=1,
                key="sc_margin_pct",
            )

    fee_rate = float(sc_fee_pct) / 100.0
    target_margin = float(sc_margin_pct) / 100.0
    be_denom = 1.0 - fee_rate
    tgt_denom = 1.0 - fee_rate - target_margin

    with st.container(border=True):
        st.markdown("**Calculation Mode & Dynamic Tiered Inventory Inputs**")
        sc_mode = st.radio(
            "Calculation Mode",
            options=[
                "I know my Loop / Spots → Solve for Price",
                "I know my Starting/Avg Bid → Solve for Loop Size & Floor Spots",
                "I know my Loop Size & Avg Bid → Solve for Profit & Break-Even",
            ],
            horizontal=True,
            key="sc_mode",
        )
        is_mode_a = sc_mode.startswith("I know my Loop / Spots")
        is_mode_b = sc_mode.startswith("I know my Starting")
        is_mode_c = sc_mode.startswith("I know my Loop Size & Avg Bid")

        if is_mode_c:
            th1, th2, th3, th4 = st.columns([1.4, 0.85, 0.85, 0.9])
        else:
            th1, th2, th3 = st.columns([1.8, 1.0, 1.0])
            th4 = None

        with th1:
            if is_mode_a:
                st.caption("Set your **Total Loop Size (N)** and upper tiers — **Floor Items** auto-fill the remaining spots.")
            elif is_mode_b:
                st.caption("Set your **Starting / Avg Bid ($)** and upper tiers — we solve for the **Total Loop Size (N)** & **Floor Spots** needed.")
            else:
                st.caption("Set both **Total Loop Size (N)** and **Avg Bid ($)** — we solve for **Profit / Loss**, **Net Margin**, and **Break-Even Stop Spot** (Target Margin slider is ignored).")
        with th2:
            if is_mode_a or is_mode_c:
                sc_target_loop_n = int(
                    st.number_input(
                        "Total Loop Size (N)",
                        min_value=1,
                        max_value=10000,
                        value=55,
                        step=1,
                        key="sc_target_loop_n",
                        help="Total number of spots in your surprise set. Floor items auto-calculate to fill the remaining spots.",
                    )
                )
                sc_avg_bid_in = 0.0
            else:
                sc_avg_bid_in = float(
                    st.number_input(
                        "Target Starting / Avg Bid ($)",
                        min_value=0.01,
                        max_value=10000.0,
                        value=5.00,
                        step=0.50,
                        format="%.2f",
                        key="sc_avg_bid",
                    )
                )
                sc_target_loop_n = 0
        if is_mode_c and th4 is not None:
            with th3:
                sc_avg_bid_in = float(
                    st.number_input(
                        "Avg / Starting Bid ($)",
                        min_value=0.01,
                        max_value=10000.0,
                        value=5.00,
                        step=0.50,
                        format="%.2f",
                        key="sc_avg_bid_c",
                    )
                )
            with th4:
                sc_num_mid_tiers = int(
                    st.number_input(
                        "Mid Tiers",
                        min_value=0,
                        max_value=8,
                        value=1,
                        step=1,
                        key="sc_num_mid_tiers",
                    )
                )
        else:
            with th3:
                sc_num_mid_tiers = int(
                    st.number_input(
                        "Mid Tiers (excl. Chasers & Floor)",
                        min_value=0,
                        max_value=8,
                        value=1,
                        step=1,
                        key="sc_num_mid_tiers",
                    )
                )

        t1a, t1b, t1c = st.columns([1.1, 1.2, 0.9])
        with t1a:
            sc_chaser_cnt = int(st.number_input("Tier 1: Chasers (Count)", min_value=1, max_value=500, value=3, step=1, key="sc_chaser_cnt"))
        with t1b:
            sc_chaser_cogs = float(st.number_input("Total Chaser COGS ($)", min_value=0.0, max_value=100000.0, value=130.00, step=5.0, format="%.2f", key="sc_chaser_cogs", help="100% of this COGS is always realized when the set stops."))
        with t1c:
            st.metric("Tier 1 Total", f"${sc_chaser_cogs:,.2f}")

        sc_mid_defaults = {
            2: ("Mid / Retail Packs", 9, 4.92),
        }
        sc_mid_cnt_total = 0
        sc_mid_cogs_total = 0.0
        for tier_idx in range(2, 2 + sc_num_mid_tiers):
            def_lbl, def_cnt, def_unit = sc_mid_defaults.get(tier_idx, (f"Tier {tier_idx} Items", 0, 1.00))
            ta, tb, tc, td = st.columns([1.35, 0.85, 0.95, 0.85])
            with ta:
                st.text_input(f"Tier {tier_idx} Label", value=def_lbl, key=f"sc_t_lbl_{tier_idx}")
            with tb:
                t_cnt = int(st.number_input("Count", min_value=0, max_value=10000, value=def_cnt, step=1, key=f"sc_t_cnt_{tier_idx}"))
            with tc:
                t_unit = float(st.number_input("Unit COGS ($)", min_value=0.0, max_value=10000.0, value=def_unit, step=0.25, format="%.2f", key=f"sc_t_unit_{tier_idx}"))
            t_tot = t_cnt * t_unit
            sc_mid_cnt_total += t_cnt
            sc_mid_cogs_total += t_tot
            with td:
                st.metric(f"Tier {tier_idx} Total", f"${t_tot:,.2f}")

        sc_upper_cnt = sc_chaser_cnt + sc_mid_cnt_total

        fa, fb, fc, fd = st.columns([1.35, 0.85, 0.95, 0.85])
        with fa:
            st.text_input("Floor Tier Label", value="Floor Items (Auto-Fill)", key="sc_floor_lbl", disabled=True)
        with fc:
            sc_floor_unit = float(st.number_input("Floor Unit COGS ($)", min_value=0.0, max_value=10000.0, value=0.55, step=0.05, format="%.2f", key="sc_floor_unit"))

        # In Mode B, solve for the Loop Size (N) needed at E[k] given sc_avg_bid_in & sc_floor_unit
        solved_be_n = None
        solved_tgt_n = None
        if is_mode_b and be_denom > 0 and tgt_denom > 0:
            for n_try in range(sc_upper_cnt, sc_upper_cnt + 2501):
                fl_try = n_try - sc_upper_cnt
                nc_cogs_try = sc_mid_cogs_total + (fl_try * sc_floor_unit)
                ek_try = max(sc_chaser_cnt, min(n_try, int(round((sc_chaser_cnt * (n_try + 1)) / (sc_chaser_cnt + 1)))))
                prop_try = ((ek_try - sc_chaser_cnt) / (n_try - sc_chaser_cnt)) if n_try > sc_chaser_cnt else 0.0
                real_try = sc_chaser_cogs + (nc_cogs_try * prop_try)
                gross_try = ek_try * sc_avg_bid_in
                net_try = gross_try * be_denom - real_try
                marg_try = (net_try / gross_try * 100.0) if gross_try > 0 else 0.0
                if solved_be_n is None and net_try >= 0:
                    solved_be_n = n_try
                if solved_tgt_n is None and marg_try >= sc_margin_pct:
                    solved_tgt_n = n_try
                if solved_be_n is not None and solved_tgt_n is not None:
                    break
            sc_target_loop_n = solved_tgt_n if solved_tgt_n is not None else (solved_be_n if solved_be_n is not None else sc_upper_cnt)

        sc_floor_cnt = sc_target_loop_n - sc_upper_cnt
        sc_floor_overflow = (is_mode_a or is_mode_c) and sc_floor_cnt < 0
        sc_floor_cnt_safe = max(0, sc_floor_cnt)
        sc_floor_total = sc_floor_cnt_safe * sc_floor_unit

        with fb:
            st.metric("Auto Floor Spots", f"{sc_floor_cnt_safe:,}")
        with fd:
            st.metric("Floor Total", f"${sc_floor_total:,.2f}")

        if sc_floor_overflow:
            st.error(
                f"Upper tiers total **{sc_upper_cnt:,} spots**, which exceeds your **Total Loop Size ({sc_target_loop_n:,})**. "
                f"Increase **Total Loop Size** to at least **{sc_upper_cnt:,}** or lower a tier count."
            )

        sc_loop_n = max(sc_upper_cnt, sc_target_loop_n)
        sc_non_chaser_cogs = sc_mid_cogs_total + sc_floor_total
        sc_full_cogs = sc_chaser_cogs + sc_non_chaser_cogs
        sc_exp_k = max(sc_chaser_cnt, min(sc_loop_n, int(round((sc_chaser_cnt * (sc_loop_n + 1)) / (sc_chaser_cnt + 1)))))

        st.divider()
        sm1, sm2, sm3 = st.columns(3)
        sm1.metric("Total Loop Size (N)" if is_mode_a else "Solved Loop Size (N)", f"{sc_loop_n:,} spots")
        sm2.metric("Max Full-Loop COGS", f"${sc_full_cogs:,.2f}")
        sm3.metric("Expected Stop Spot E[k]", f"Spot #{sc_exp_k:,}", help="Order-statistic formula: round(C * (N + 1) / (C + 1))")

    with st.expander("Optional Buyer-Appeal Check (Chaser & Floor Values)", expanded=False):
        ba1, ba2, ba3 = st.columns(3)
        with ba1:
            sc_top_chaser = st.number_input("Top Chaser Value ($)", min_value=0.0, max_value=50000.0, value=0.0, step=5.0, format="%.2f", key="sc_top_chaser")
        with ba2:
            sc_avg_chaser = st.number_input("Chaser Tier Average Value ($)", min_value=0.0, max_value=50000.0, value=0.0, step=5.0, format="%.2f", key="sc_avg_chaser")
        with ba3:
            sc_floor_val = st.number_input("Floor Value ($)", min_value=0.0, max_value=50000.0, value=0.0, step=1.0, format="%.2f", key="sc_floor_val", help="Cheapest item a buyer can walk away with.")

    def _sc_stats(k_val: int, avg_bid: float, fee_r: float, loop_n: int) -> dict:
        if loop_n <= sc_chaser_cnt:
            prop = 0.0
        else:
            prop = max(0.0, min(1.0, (k_val - sc_chaser_cnt) / (loop_n - sc_chaser_cnt)))
        realized = sc_chaser_cogs + (sc_non_chaser_cogs * prop)
        carryover = sc_non_chaser_cogs * (1.0 - prop)
        gross = k_val * avg_bid
        fees = gross * fee_r
        net = gross - fees - realized
        margin_pct = (net / gross * 100.0) if gross > 0 else 0.0
        return {
            "k": k_val,
            "prop": prop,
            "realized": realized,
            "carryover": carryover,
            "gross": gross,
            "fees": fees,
            "net": net,
            "margin_pct": margin_pct,
        }

    if sc_full_cogs <= 0:
        st.warning("Enter inventory COGS greater than **$0.00** to calculate.")
    elif be_denom <= 0:
        st.error("Effective Fee Rate must be less than **100%**.")
    elif not is_mode_c and tgt_denom <= 0:
        st.error(
            f"**Fee Rate ({sc_fee_pct:.1f}%) + Target Net Margin ({sc_margin_pct}%) = {sc_fee_pct + sc_margin_pct:.1f}%**, "
            "which must be strictly less than **100%** to solve for a profitable price or stop point."
        )
    else:
        eff_loop_n = sc_loop_n
        eff_exp_k = sc_exp_k
        if is_mode_a:
            ek_stats_zero = _sc_stats(eff_exp_k, 0.0, fee_rate, eff_loop_n)
            be_bid_ek = ek_stats_zero["realized"] / (eff_exp_k * be_denom)
            tgt_bid_ek = ek_stats_zero["realized"] / (eff_exp_k * tgt_denom)
            active_bid = tgt_bid_ek

            st.markdown(f"**Expected Stop (`E[k] = Spot #{eff_exp_k:,}`)**")
            a1, a2, a3 = st.columns(3)
            a1.metric("Break-Even Avg Bid (E[k])", f"${be_bid_ek:,.2f}")
            a2.metric("Target Avg Bid (E[k])", f"${tgt_bid_ek:,.2f}")
            a3.metric("Realized COGS @ E[k]", f"${ek_stats_zero['realized']:,.2f}")
        elif is_mode_b:
            active_bid = sc_avg_bid_in
            if solved_tgt_n is None:
                st.warning(
                    f"At **${active_bid:,.2f}** avg bid and **${sc_floor_unit:,.2f}** floor COGS, "
                    f"even a **{sc_upper_cnt + 2500:,}-spot** loop doesn't reach **{sc_margin_pct}%** net margin. "
                    "Raise your avg bid or lower floor/chaser COGS."
                )
            m1, m2, m3 = st.columns(3)
            m1.metric("Break-Even Loop Size (E[k])", f"{solved_be_n:,} spots" if solved_be_n is not None else "Unreachable")
            m2.metric("Target Margin Loop Size (E[k])", f"{solved_tgt_n:,} spots" if solved_tgt_n is not None else "Unreachable")
            m3.metric("Auto Floor Spots Needed", f"{sc_floor_cnt_safe:,}")

            min_k_be = None
            min_k_tgt = None
            for k_try in range(sc_chaser_cnt, eff_loop_n + 1):
                st_try = _sc_stats(k_try, active_bid, fee_rate, eff_loop_n)
                if min_k_be is None and st_try["net"] >= 0:
                    min_k_be = k_try
                if min_k_tgt is None and st_try["margin_pct"] >= sc_margin_pct:
                    min_k_tgt = k_try

            m4, m5, m6 = st.columns(3)
            m4.metric("Min Stop Spot to Break Even", f"Spot #{min_k_be:,}" if min_k_be is not None else f"> {eff_loop_n}")
            m5.metric("Min Stop Spot for Target Margin", f"Spot #{min_k_tgt:,}" if min_k_tgt is not None else f"> {eff_loop_n}")
            m6.metric("Expected Stop Spot E[k]", f"Spot #{eff_exp_k:,}")
        else:
            active_bid = sc_avg_bid_in
            ek_c = _sc_stats(eff_exp_k, active_bid, fee_rate, eff_loop_n)
            full_c = _sc_stats(eff_loop_n, active_bid, fee_rate, eff_loop_n)
            min_k_be = None
            for k_try in range(sc_chaser_cnt, eff_loop_n + 1):
                if _sc_stats(k_try, active_bid, fee_rate, eff_loop_n)["net"] >= 0:
                    min_k_be = k_try
                    break

            st.markdown(f"**Results @ `{eff_loop_n:,}`-Spot Loop & `${active_bid:,.2f}` Avg Bid** *(Target Margin slider ignored in this mode)*")
            c1, c2, c3 = st.columns(3)
            c1.metric("Expected Stop Spot E[k]", f"Spot #{eff_exp_k:,}")
            c2.metric("Profit / Loss @ E[k]", f"${ek_c['net']:,.2f}", f"{ek_c['margin_pct']:.1f}% net margin")
            c3.metric("Break-Even Stop Spot", f"Spot #{min_k_be:,}" if min_k_be is not None else f"Never (> #{eff_loop_n})")

            c4, c5, c6 = st.columns(3)
            c4.metric("Realized COGS @ E[k]", f"${ek_c['realized']:,.2f}")
            c5.metric("Carryover @ E[k]", f"${ek_c['carryover']:,.2f}")
            c6.metric("Full Sellout Net Profit", f"${full_c['net']:,.2f}", f"{full_c['margin_pct']:.1f}% net margin")

        st.divider()
        st.markdown("**Simulate What-If: Stopping Spot & Avg Bid**")
        sc_sig = (sc_mode, eff_loop_n, eff_exp_k, round(active_bid, 2))
        if st.session_state.get("_sc_last_sig") != sc_sig:
            st.session_state["_sc_last_sig"] = sc_sig
            st.session_state["sc_sim_k"] = max(sc_chaser_cnt, min(eff_loop_n, eff_exp_k))
            st.session_state["sc_sim_bid_input"] = max(0.01, round(active_bid, 2))
        sim_c1, sim_c2 = st.columns([1.15, 0.85])
        with sim_c1:
            if eff_loop_n > sc_chaser_cnt:
                st.session_state["sc_sim_k"] = max(sc_chaser_cnt, min(eff_loop_n, int(st.session_state.get("sc_sim_k", eff_exp_k))))
                kb_minus, kb_slide, kb_plus = st.columns([0.22, 1.56, 0.22], vertical_alignment="bottom")
                with kb_minus:
                    st.button(
                        "−",
                        key="sc_sim_k_minus",
                        use_container_width=True,
                        on_click=lambda lo=sc_chaser_cnt: st.session_state.update(
                            {"sc_sim_k": max(lo, int(st.session_state.get("sc_sim_k", lo)) - 1)}
                        ),
                    )
                with kb_slide:
                    sim_k = st.slider(
                        "Stop Spot (k)",
                        min_value=sc_chaser_cnt,
                        max_value=eff_loop_n,
                        step=1,
                        key="sc_sim_k",
                    )
                with kb_plus:
                    st.button(
                        "+",
                        key="sc_sim_k_plus",
                        use_container_width=True,
                        on_click=lambda hi=eff_loop_n: st.session_state.update(
                            {"sc_sim_k": min(hi, int(st.session_state.get("sc_sim_k", hi)) + 1)}
                        ),
                    )
            else:
                sim_k = sc_chaser_cnt
                st.caption(f"Stop Spot locked at **#{sim_k}** (all spots are chasers).")
        with sim_c2:
            sim_bid = float(
                st.number_input(
                    "What-If Avg Bid ($)",
                    min_value=0.01,
                    max_value=10000.0,
                    value=max(0.01, round(active_bid, 2)),
                    step=0.25,
                    format="%.2f",
                    key="sc_sim_bid_input",
                    help="Type any hypothetical avg bid (e.g., 6.00 or 7.25) to test profit & margin.",
                )
            )

        sim = _sc_stats(sim_k, sim_bid, fee_rate, eff_loop_n)
        sim_be_k = None
        for k_try in range(sc_chaser_cnt, eff_loop_n + 1):
            if _sc_stats(k_try, sim_bid, fee_rate, eff_loop_n)["net"] >= 0:
                sim_be_k = k_try
                break
        be_lbl = f"Spot #{sim_be_k:,}" if sim_be_k is not None else f"Never (> #{eff_loop_n})"
        st.caption(
            f"Simulating **Spot #{sim_k:,}** at **${sim_bid:,.2f}** avg bid • "
            f"**{sim['prop'] * 100:.1f}%** of non-chasers pulled • "
            f"Break-Even: **{be_lbl}**"
        )
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Realized COGS", f"${sim['realized']:,.2f}")
        s2.metric("Carryover Inventory", f"${sim['carryover']:,.2f}")
        s3.metric("Non-Chasers Pulled", f"{sim['prop'] * 100:.1f}%")
        s4.metric("Break-Even Spot @ Bid", be_lbl)

        s5, s6, s7 = st.columns(3)
        s5.metric("Gross Revenue", f"${sim['gross']:,.2f}")
        s6.metric("TikTok Fees", f"${sim['fees']:,.2f}")
        s7.metric("Net Profit", f"${sim['net']:,.2f}", f"{sim['margin_pct']:.1f}% margin")

        # Compact 3-Row Scenario Table
        early_k = max(sc_chaser_cnt, min(eff_loop_n, int(round(eff_loop_n * 0.50))))
        scenario_defs = [
            ("Early Stop (50% of Loop)", early_k),
            ("Expected Avg Stop (E[k])", eff_exp_k),
            ("Full Sellout (N spots)", eff_loop_n),
        ]
        scen_rows = []
        for lbl, k_sc in scenario_defs:
            sr = _sc_stats(k_sc, sim_bid, fee_rate, eff_loop_n)
            scen_rows.append(
                {
                    "Scenario": lbl,
                    "Stop Spot (k)": f"#{k_sc}",
                    "Non-Chasers Pulled": f"{sr['prop'] * 100:.1f}%",
                    "Realized COGS": round(sr["realized"], 2),
                    "Carryover ($)": round(sr["carryover"], 2),
                    "Gross Revenue": round(sr["gross"], 2),
                    "Fees ($)": round(sr["fees"], 2),
                    "Net Profit": round(sr["net"], 2),
                    "Net Margin": f"{sr['margin_pct']:.1f}%",
                }
            )
        st.markdown("**Scenario Comparison**")
        st.dataframe(
            pd.DataFrame(scen_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "Realized COGS": st.column_config.NumberColumn("Realized COGS", format="$%.2f"),
                "Carryover ($)": st.column_config.NumberColumn("Carryover", format="$%.2f"),
                "Gross Revenue": st.column_config.NumberColumn("Gross Revenue", format="$%.2f"),
                "Fees ($)": st.column_config.NumberColumn("Fees", format="$%.2f"),
                "Net Profit": st.column_config.NumberColumn("Net Profit", format="$%.2f"),
            },
        )

        # Optional Buyer-Appeal Check
        if active_bid > 0 and (sc_top_chaser > 0 or sc_avg_chaser > 0 or sc_floor_val > 0):
            with st.container(border=True):
                st.markdown("**🎯 Buyer Appeal Check**")
                appeal_notes = []
                if sc_top_chaser > 0:
                    mult = sc_top_chaser / active_bid
                    if mult >= 8.0:
                        appeal_notes.append(f"✅ **Strong Top Chaser Hook:** Top chaser (**${sc_top_chaser:,.2f}**) is **{mult:.1f}×** your avg bid (**${active_bid:,.2f}**).")
                    elif mult >= 4.0:
                        appeal_notes.append(f"ℹ️ **Solid Chaser Hook:** Top chaser (**${sc_top_chaser:,.2f}**) is **{mult:.1f}×** your avg bid (**${active_bid:,.2f}**).")
                    else:
                        appeal_notes.append(f"⚠️ **Weak Chaser Hook:** Top chaser (**${sc_top_chaser:,.2f}**) is only **{mult:.1f}×** your avg bid (**${active_bid:,.2f}**).")
                if sc_avg_chaser > 0:
                    appeal_notes.append(f"• **Chaser Tier Avg:** **${sc_avg_chaser:,.2f}** ({sc_avg_chaser / active_bid:.1f}× avg bid).")
                if sc_floor_val > 0:
                    floor_ratio = active_bid / sc_floor_val
                    if floor_ratio > 3.0:
                        appeal_notes.append(f"⚠️ **Wide Floor Gap:** Avg bid (**${active_bid:,.2f}**) is **{floor_ratio:.1f}×** your floor (**${sc_floor_val:,.2f}**).")
                    elif floor_ratio > 1.8:
                        appeal_notes.append(f"ℹ️ **Moderate Floor Gap:** Avg bid (**${active_bid:,.2f}**) is **{floor_ratio:.1f}×** your floor (**${sc_floor_val:,.2f}**).")
                    else:
                        appeal_notes.append(f"✅ **Strong Floor:** Avg bid (**${active_bid:,.2f}**) is close to your floor (**${sc_floor_val:,.2f}**, {floor_ratio:.1f}×).")
                for line in appeal_notes:
                    st.markdown(line)

if centering_open:
    from io import BytesIO
    import json
    from PIL import Image, ImageDraw, ImageOps

    st.markdown(
        brand_heading(ICON_TIER1, "Centering Checker — Digital Grading Loupe", size_rem=1.22, icon_px=28),
        unsafe_allow_html=True,
    )
    st.caption(
        "Hold your phone flat & straight over the card (minimal tilt), tap anywhere on the rear-camera preview to snap, "
        "then align the **Cyan (Outer Edge)** and **Rose (Inner Border)** lines to measure exact L/R and T/B centering."
    )

    if "ctr_ver" not in st.session_state:
        st.session_state["ctr_ver"] = 0
    ctr_v = st.session_state["ctr_ver"]

    c_src = st.radio(
        "Photo Source",
        ["Web Camera (Rear — Tap to Snap)", "Upload Saved Photo"],
        horizontal=True,
        key="center_src",
    )
    if c_src == "Web Camera (Rear — Tap to Snap)":
        ctr_cam_on = st.toggle(
            "📸 Start Rear Camera",
            value=False,
            key="ctr_cam_on",
            help="Keeps your phone's camera OFF until you turn this on.",
        )
        if not ctr_cam_on:
            st.caption("Camera is **OFF**. Flip **📸 Start Rear Camera** on when you're ready to snap.")
        else:
            if _zoom_camera_component is not None:
                st.caption("📸 **Line up the card inside the cyan frame until LEVEL ✓ appears, then tap Snap Photo!**")
                c_snap_bytes = zoom_camera_input(key=f"center_zcam_{ctr_v}", level_guide=True)
                if c_snap_bytes is not None:
                    st.session_state["centering_img_bytes"] = c_snap_bytes
            else:
                try:
                    from streamlit_back_camera_input import back_camera_input

                    st.caption("📸 **Tap anywhere on the rear-camera preview below to snap the photo!**")
                    c_snap = back_camera_input(height=420, width=360, key=f"center_rcam_{ctr_v}")
                    if c_snap is not None:
                        st.session_state["centering_img_bytes"] = c_snap.getvalue()
                except ImportError:
                    c_snap = st.camera_input("Snap Straight-On Card Photo", key=f"center_wcam_{ctr_v}")
                    if c_snap is not None:
                        st.session_state["centering_img_bytes"] = c_snap.getvalue()
    else:
        c_up = st.file_uploader("Upload Card Photo", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], key=f"center_up_{ctr_v}")
        if c_up is not None:
            st.session_state["centering_img_bytes"] = c_up.getvalue()

    img_bytes = st.session_state.get("centering_img_bytes")
    if not img_bytes:
        st.info("📷 Snap or upload a straight-on photo of your card above to measure centering.")
    else:
        defaults = {
            "ctr_ol": 15.0, "ctr_il": 22.0, "ctr_ir": 78.0, "ctr_or": 85.0,
            "ctr_ot": 10.0, "ctr_it": 17.0, "ctr_ib": 83.0, "ctr_ob": 90.0,
        }
        for k_, v_ in defaults.items():
            if k_ not in st.session_state:
                st.session_state[k_] = v_

        b_col1, b_col2 = st.columns([1.4, 1])
        with b_col1:
            gem_key = get_secret_key("GEMINI_API_KEY")
            if gem_key and st.button("✨ Auto-Detect Borders (AI Hint)", key="ctr_ai_btn", use_container_width=True):
                with st.spinner("Detecting card edges & inner frame..."):
                    try:
                        b64_img = base64.b64encode(img_bytes).decode("ascii")
                        prompt = (
                            "Locate the sports card's 4 outer edges and 4 inner design/border lines as percentages (0 to 100) "
                            "of the image width and height. Return ONLY valid JSON with these exact 8 float keys:\n"
                            '{"outer_left": 15.0, "inner_left": 22.0, "inner_right": 78.0, "outer_right": 85.0, '
                            '"outer_top": 10.0, "inner_top": 17.0, "inner_bottom": 83.0, "outer_bottom": 90.0}'
                        )
                        resp = requests.post(
                            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3-flash-preview:generateContent?key={gem_key}",
                            json={
                                "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}}]}],
                                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
                            },
                            timeout=25,
                        )
                        if resp.status_code == 200:
                            coords = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                            st.session_state["ctr_ol"] = float(coords.get("outer_left", 15.0))
                            st.session_state["ctr_il"] = float(coords.get("inner_left", 22.0))
                            st.session_state["ctr_ir"] = float(coords.get("inner_right", 78.0))
                            st.session_state["ctr_or"] = float(coords.get("outer_right", 85.0))
                            st.session_state["ctr_ot"] = float(coords.get("outer_top", 10.0))
                            st.session_state["ctr_it"] = float(coords.get("inner_top", 17.0))
                            st.session_state["ctr_ib"] = float(coords.get("inner_bottom", 83.0))
                            st.session_state["ctr_ob"] = float(coords.get("outer_bottom", 90.0))
                            st.rerun()
                        else:
                            st.warning(f"AI border hint returned HTTP {resp.status_code}; adjust borders manually.")
                    except Exception as exc:
                        st.warning(f"AI hint skipped ({exc}); adjust borders manually.")
        with b_col2:
            if st.button("🗑️ Clear Photo", key="ctr_clear", use_container_width=True):
                st.session_state.pop("centering_img_bytes", None)
                st.session_state["ctr_ver"] = st.session_state.get("ctr_ver", 0) + 1
                st.rerun()

        import streamlit.components.v1 as components

        img = ImageOps.exif_transpose(Image.open(BytesIO(img_bytes))).convert("RGB")
        # Resize for fast, crisp mobile canvas rendering while preserving exact aspect ratio
        disp_img = img.copy()
        disp_img.thumbnail((900, 900))
        buf = BytesIO()
        disp_img.save(buf, format="JPEG", quality=88)
        img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        dw, dh = disp_img.size
        rendered_img_h = min(460, int(420 * (dh / max(dw, 1))))
        canvas_h = rendered_img_h + 265

        init_vals = {
            "ol": float(st.session_state["ctr_ol"]),
            "il": float(st.session_state["ctr_il"]),
            "ir": float(st.session_state["ctr_ir"]),
            "or": float(st.session_state["ctr_or"]),
            "ot": float(st.session_state["ctr_ot"]),
            "it": float(st.session_state["ctr_it"]),
            "ib": float(st.session_state["ctr_ib"]),
            "ob": float(st.session_state["ctr_ob"]),
        }

        components.html(
            f"""
            <div style="font-family: system-ui, -apple-system, sans-serif; color:#f8fafc; background:#0b0714; border:1px solid #3b1d6e; border-radius:12px; padding:10px; max-width:520px; margin:0 auto;">
                <div style="font-size:11px; color:#cbd5e1; text-align:center; margin-bottom:6px;">
                    👆 <b>Drag any line directly on the card</b> &bull; <span style="color:#38bdf8;">Cyan = Outer Edge</span> &bull; <span style="color:#f43f5e;">Rose = Inner Border</span>
                </div>
                <div style="display:flex; align-items:center; justify-content:center; gap:5px; margin-bottom:6px; flex-wrap:wrap;">
                    <span style="font-size:11px; color:#94a3b8; font-weight:700;">ZOOM:</span>
                    <button class="ctr-zbtn" data-z="1" style="background:#7e22ce; color:#fff; border:1px solid #c084fc; border-radius:6px; padding:4px 9px; font-size:11px; font-weight:700; cursor:pointer;">1x</button>
                    <button class="ctr-zbtn" data-z="1.5" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 9px; font-size:11px; font-weight:700; cursor:pointer;">1.5x</button>
                    <button class="ctr-zbtn" data-z="2" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 9px; font-size:11px; font-weight:700; cursor:pointer;">2x</button>
                    <button class="ctr-zbtn" data-z="3" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 9px; font-size:11px; font-weight:700; cursor:pointer;">3x</button>
                    <button class="ctr-zbtn" data-z="4" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 9px; font-size:11px; font-weight:700; cursor:pointer;">4x</button>
                </div>
                <div style="display:flex; align-items:center; justify-content:center; gap:5px; margin-bottom:8px; flex-wrap:wrap;">
                    <span style="font-size:11px; color:#94a3b8; font-weight:700;">ROTATE:</span>
                    <button class="ctr-rbtn" data-d="-0.5" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">↺ -0.5°</button>
                    <button class="ctr-rbtn" data-d="-0.1" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">↺ -0.1°</button>
                    <span id="rotOut" style="font-size:12px; font-weight:700; color:#c084fc; min-width:46px; text-align:center;">0.0°</span>
                    <button class="ctr-rbtn" data-d="0.1" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">↻ +0.1°</button>
                    <button class="ctr-rbtn" data-d="0.5" style="background:#1e1136; color:#e2e8f0; border:1px solid #6d28d9; border-radius:6px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">↻ +0.5°</button>
                    <button id="rotReset" style="background:#1a1c29; color:#94a3b8; border:1px solid #475569; border-radius:6px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">Reset</button>
                </div>
                <div id="ctrViewport" style="max-width:100%; max-height:460px; overflow:auto; border-radius:8px; background:#05060a; text-align:center;">
                    <canvas id="ctrCanvas" style="max-width:100%; max-height:460px; width:auto; height:auto; margin:0 auto; display:block; border-radius:8px; touch-action:none; cursor:grab;"></canvas>
                </div>
                <div style="display:flex; align-items:center; justify-content:space-between; gap:6px; margin-top:8px;">
                    <span id="activeLbl" style="font-size:12px; color:#c084fc; font-weight:700;">Selected: Outer Left</span>
                    <div style="display:flex; gap:6px;">
                        <button id="nudgeMinus" style="background:#1e1136; color:#fff; border:1px solid #6d28d9; border-radius:6px; padding:6px 14px; font-weight:700; cursor:pointer;">-0.2%</button>
                        <button id="nudgePlus" style="background:#1e1136; color:#fff; border:1px solid #6d28d9; border-radius:6px; padding:6px 14px; font-weight:700; cursor:pointer;">+0.2%</button>
                    </div>
                </div>
                <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-top:10px; flex-wrap:wrap;">
                    <div style="background:#160d28; border:1px solid #4c1d95; border-radius:8px; padding:6px 10px; flex:1; text-align:center;">
                        <div style="font-size:11px; color:#94a3b8;">LEFT / RIGHT</div>
                        <div id="lrOut" style="font-size:15px; font-weight:800; color:#f8fafc;">--</div>
                    </div>
                    <div style="background:#160d28; border:1px solid #4c1d95; border-radius:8px; padding:6px 10px; flex:1; text-align:center;">
                        <div style="font-size:11px; color:#94a3b8;">TOP / BOTTOM</div>
                        <div id="tbOut" style="font-size:15px; font-weight:800; color:#f8fafc;">--</div>
                    </div>
                    <div style="background:#160d28; border:1px solid #4c1d95; border-radius:8px; padding:6px 10px; flex:1.15; text-align:center;">
                        <div style="font-size:11px; color:#94a3b8;">PSA 10 / SGC 10</div>
                        <div id="verdictOut" style="font-size:14px; font-weight:800;">--</div>
                    </div>
                </div>
            </div>
            <script>
            (function() {{
                const canvas = document.getElementById('ctrCanvas');
                const ctx = canvas.getContext('2d');
                const img = new Image();
                const vals = {json.dumps(init_vals)};
                const labels = {{
                    ol: 'Outer Left (Cyan)', il: 'Inner Left (Rose)',
                    ir: 'Inner Right (Rose)', or: 'Outer Right (Cyan)',
                    ot: 'Outer Top (Cyan)', it: 'Inner Top (Rose)',
                    ib: 'Inner Bottom (Rose)', ob: 'Outer Bottom (Cyan)'
                }};
                let activeKey = 'ol';
                let dragging = null;
                let panning = false, panStartX = 0, panStartY = 0, panScrollL = 0, panScrollT = 0;
                let loupeZoom = 1.0, baseW = 0, baseH = 0, rotDeg = 0.0;
                const vp = document.getElementById('ctrViewport');
                const zBtns = Array.from(document.querySelectorAll('.ctr-zbtn'));
                const rBtns = Array.from(document.querySelectorAll('.ctr-rbtn'));
                const rotOut = document.getElementById('rotOut');
                function setRot(deg) {{
                    rotDeg = Math.max(-15.0, Math.min(15.0, Math.round(deg * 10) / 10));
                    rotOut.textContent = rotDeg.toFixed(1) + '°';
                    draw();
                }}
                rBtns.forEach(b => b.addEventListener('click', () => setRot(rotDeg + parseFloat(b.dataset.d))));
                document.getElementById('rotReset').addEventListener('click', () => setRot(0.0));

                function setLoupeZoom(z) {{
                    if (!baseW || !baseH) {{
                        const r = canvas.getBoundingClientRect();
                        if (r.width > 0 && r.height > 0) {{ baseW = r.width; baseH = r.height; }}
                    }}
                    loupeZoom = z;
                    zBtns.forEach(b => {{
                        const active = parseFloat(b.dataset.z) === z;
                        b.style.background = active ? '#7e22ce' : '#1e1136';
                        b.style.borderColor = active ? '#c084fc' : '#6d28d9';
                        b.style.color = active ? '#ffffff' : '#e2e8f0';
                    }});
                    if (z <= 1.0 || !baseW) {{
                        canvas.style.maxWidth = '100%';
                        canvas.style.maxHeight = '460px';
                        canvas.style.width = 'auto';
                        canvas.style.height = 'auto';
                    }} else {{
                        canvas.style.maxWidth = 'none';
                        canvas.style.maxHeight = 'none';
                        canvas.style.width = Math.round(baseW * z) + 'px';
                        canvas.style.height = Math.round(baseH * z) + 'px';
                    }}
                }}
                zBtns.forEach(b => b.addEventListener('click', () => setLoupeZoom(parseFloat(b.dataset.z))));

                function clampVal(k, v) {{
                    if (k === 'ol' || k === 'il' || k === 'ot' || k === 'it') return Math.max(0.5, Math.min(49.5, v));
                    return Math.max(50.5, Math.min(99.5, v));
                }}

                function updateMetrics() {{
                    const l = Math.max(0, (vals.il - vals.ol) * canvas.width / 100);
                    const r = Math.max(0, (vals.or - vals.ir) * canvas.width / 100);
                    const t = Math.max(0, (vals.it - vals.ot) * canvas.height / 100);
                    const b = Math.max(0, (vals.ob - vals.it) * canvas.height / 100);
                    const tb = Math.max(0, (vals.ob - vals.ib) * canvas.height / 100);
                    const lrSum = l + r;
                    const tbSum = t + tb;
                    const lrEl = document.getElementById('lrOut');
                    const tbEl = document.getElementById('tbOut');
                    const vEl = document.getElementById('verdictOut');
                    if (lrSum > 0 && tbSum > 0) {{
                        const lp = (l / lrSum) * 100, rp = 100 - lp;
                        const tp = (t / tbSum) * 100, bp = 100 - tp;
                        lrEl.textContent = lp.toFixed(1) + '% / ' + rp.toFixed(1) + '%';
                        tbEl.textContent = tp.toFixed(1) + '% / ' + bp.toFixed(1) + '%';
                        const worst = Math.max(lp, rp, tp, bp);
                        if (worst <= 55.0) {{
                            vEl.textContent = '✅ PASS (' + worst.toFixed(1) + '/' + (100 - worst).toFixed(1) + ')';
                            vEl.style.color = '#4ade80';
                        }} else if (worst <= 60.0) {{
                            vEl.textContent = '⚠️ PSA 9 (' + worst.toFixed(1) + '/' + (100 - worst).toFixed(1) + ')';
                            vEl.style.color = '#facc15';
                        }} else {{
                            vEl.textContent = '❌ OFF (' + worst.toFixed(1) + '/' + (100 - worst).toFixed(1) + ')';
                            vEl.style.color = '#f43f5e';
                        }}
                    }} else {{
                        lrEl.textContent = 'Check Lines';
                        tbEl.textContent = 'Check Lines';
                        vEl.textContent = 'Rose inside Cyan';
                        vEl.style.color = '#facc15';
                    }}
                    document.getElementById('activeLbl').textContent = 'Selected: ' + labels[activeKey];
                }}

                function draw() {{
                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                    ctx.save();
                    ctx.fillStyle = '#0f111a';
                    ctx.fillRect(0, 0, canvas.width, canvas.height);
                    ctx.translate(canvas.width / 2, canvas.height / 2);
                    ctx.rotate(rotDeg * Math.PI / 180);
                    ctx.drawImage(img, -canvas.width / 2, -canvas.height / 2, canvas.width, canvas.height);
                    ctx.restore();
                    const lw = Math.max(2, Math.round(Math.min(canvas.width, canvas.height) * 0.005));
                    const lines = [
                        ['ol', 'v', '#38bdf8'], ['il', 'v', '#f43f5e'],
                        ['ir', 'v', '#f43f5e'], ['or', 'v', '#38bdf8'],
                        ['ot', 'h', '#38bdf8'], ['it', 'h', '#f43f5e'],
                        ['ib', 'h', '#f43f5e'], ['ob', 'h', '#38bdf8'],
                    ];
                    lines.forEach(([k, dir, col]) => {{
                        ctx.save();
                        ctx.strokeStyle = col;
                        ctx.lineWidth = (k === activeKey) ? lw + 2 : lw;
                        ctx.beginPath();
                        if (dir === 'v') {{
                            const x = canvas.width * (vals[k] / 100);
                            ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height);
                            ctx.stroke();
                            ctx.fillStyle = col;
                            ctx.beginPath(); ctx.arc(x, canvas.height * 0.5, lw * 2.6, 0, Math.PI * 2); ctx.fill();
                        }} else {{
                            const y = canvas.height * (vals[k] / 100);
                            ctx.moveTo(0, y); ctx.lineTo(canvas.width, y);
                            ctx.stroke();
                            ctx.fillStyle = col;
                            ctx.beginPath(); ctx.arc(canvas.width * 0.5, y, lw * 2.6, 0, Math.PI * 2); ctx.fill();
                        }}
                        ctx.restore();
                    }});
                    updateMetrics();
                }}

                function getPos(e) {{
                    const rect = canvas.getBoundingClientRect();
                    return {{
                        x: ((e.clientX - rect.left) / rect.width) * 100,
                        y: ((e.clientY - rect.top) / rect.height) * 100
                    }};
                }}

                canvas.addEventListener('pointerdown', (e) => {{
                    e.preventDefault();
                    const p = getPos(e);
                    let best = null, bestDist = 6.5;
                    ['ol', 'il', 'ir', 'or'].forEach(k => {{
                        const d = Math.abs(p.x - vals[k]);
                        if (d < bestDist) {{ bestDist = d; best = k; }}
                    }});
                    ['ot', 'it', 'ib', 'ob'].forEach(k => {{
                        const d = Math.abs(p.y - vals[k]);
                        if (d < bestDist) {{ bestDist = d; best = k; }}
                    }});
                    if (best) {{
                        dragging = best;
                        activeKey = best;
                        canvas.setPointerCapture(e.pointerId);
                        draw();
                    }} else if (loupeZoom > 1.0) {{
                        panning = true;
                        panStartX = e.clientX;
                        panStartY = e.clientY;
                        panScrollL = vp.scrollLeft;
                        panScrollT = vp.scrollTop;
                        canvas.setPointerCapture(e.pointerId);
                    }}
                }});

                canvas.addEventListener('pointermove', (e) => {{
                    if (panning) {{
                        e.preventDefault();
                        vp.scrollLeft = panScrollL - (e.clientX - panStartX);
                        vp.scrollTop = panScrollT - (e.clientY - panStartY);
                        return;
                    }}
                    if (!dragging) return;
                    e.preventDefault();
                    const p = getPos(e);
                    const isV = ['ol', 'il', 'ir', 'or'].includes(dragging);
                    vals[dragging] = clampVal(dragging, isV ? p.x : p.y);
                    draw();
                }});

                canvas.addEventListener('pointerup', () => {{ dragging = null; panning = false; }});
                canvas.addEventListener('pointercancel', () => {{ dragging = null; panning = false; }});

                document.getElementById('nudgeMinus').addEventListener('click', () => {{
                    vals[activeKey] = clampVal(activeKey, vals[activeKey] - 0.2);
                    draw();
                }});
                document.getElementById('nudgePlus').addEventListener('click', () => {{
                    vals[activeKey] = clampVal(activeKey, vals[activeKey] + 0.2);
                    draw();
                }});

                img.onload = () => {{
                    canvas.width = {dw};
                    canvas.height = {dh};
                    draw();
                }};
                img.src = 'data:image/jpeg;base64,{img_b64}';
            }})();
            </script>
            """,
            height=canvas_h,
        )
        st.caption(
            "**Thresholds:** PSA 10 & SGC 10 require **55/45** or better on both axes • "
            "PSA 9 requires **60/40** or better • BGS 9.5 requires **55/45** (50/50 for BGS 10 Black Label)."
        )

elif not centering_open and not heist_cache_open and not stream_calc_open and data_mode == "Manual / Paste Comps":
    render_tier1(card_sales_data, detected_condition, selected_card_title)

elif data_mode == "eBay Live Listings (Buy Side)":
    st.markdown(
        brand_heading(ICON_PATH_A, "Buy Side — Live Listings vs. Your Buy Ceiling", size_rem=1.22, icon_px=30),
        unsafe_allow_html=True,
    )
    st.caption(
        "Pulls the 30-day sold comps for your search automatically, then scores every active eBay listing "
        "against your Path A / Path B / Slab buy ceilings."
    )
    if "buy_query" not in st.session_state:
        st.session_state.buy_query = ""

    render_card_scanner("buy_query", target_grade_key="buy_grade", target_auto_key="buy_auto")

    bq1, bq2, bq3 = st.columns([2.1, 1.0, 0.9])
    with bq1:
        buy_query = st.text_input(
            "Search Card",
            placeholder="e.g. 2023 Prizm Bijan Robinson Silver 305",
            key="buy_query",
            help="Starts blank to save API tokens. Type a card and press Enter, or click Bijan Silver #305.",
        )
    with bq2:
        buy_grade = st.selectbox(
            "Grade Filter",
            options=["Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10"],
            index=0,
            key="buy_grade",
        )
    with bq3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button(
            "⚡ Bijan Silver #305",
            key="load_bijan_buy",
            use_container_width=True,
            on_click=lambda: st.session_state.update({"buy_query": "2023 Prizm Bijan Robinson Silver 305"}),
        )

    bf1, bf2, bf3, bf4 = st.columns(4)
    with bf1:
        buy_auto = st.selectbox("Autograph Filter", ["Non-Auto Only", "Autographs Only", "All"], key="buy_auto")
    with bf2:
        buy_sort = st.selectbox("Sort", ["Price + Shipping: Lowest First", "Newly Listed", "Best Match"], key="buy_sort")
    with bf3:
        buy_type = st.selectbox("Listing Type", ["All", "Buy It Now only", "Auction only"], key="buy_type")
    with bf4:
        buy_show = st.selectbox(
            "Show",
            ["Matching Grade Only", "All Grades", "Deals Only"],
            key="buy_show",
        )
    bc1, bc2 = st.columns(2)
    with bc1:
        buy_excl = st.checkbox("Block Inserts, Variations & Other Sets", value=True, key="buy_excl")
    with bc2:
        buy_auctions = st.checkbox(
            "Include Graded Auctions (Goldin, Fanatics, MySlabs)",
            value=False,
            key="buy_auctions",
            help="Off by default to save CompSniper credits (1 call vs 5 calls). Toggle ON when checking raw-to-slab or slab comps.",
        )

    if not buy_query.strip():
        st.info("🔎 Enter a card above and press **Enter** (or click **⚡ Bijan Silver #305**) to load live eBay listings. Blank by default so opening the app uses zero API tokens.")
    else:
        render_marketplace_links(buy_query)
        with st.spinner("Pulling 30-day comps + live eBay listings..."):
            deal_res = build_deal_rows(buy_query, buy_excl, buy_auto, True, buy_auctions, buy_sort, buy_type)

        for e_ in deal_res["errors"]:
            st.caption(f"⚠️ {e_}")

        st.markdown(
            brand_heading(ICON_PATH_B, "Live eBay Listings", size_rem=1.22, icon_px=30),
            unsafe_allow_html=True,
        )
        if not deal_res["ok"]:
            st.error(deal_res["error"])
        elif not deal_res["rows"]:
            st.warning("No active listings matched your filters.")
        else:
            buy_df = pd.DataFrame(deal_res["rows"])
            if buy_show == "Matching Grade Only":
                buy_df = buy_df[buy_df["Grade"] == buy_grade]
            elif buy_show == "Deals Only":
                buy_df = buy_df[buy_df["Verdict"].str.startswith(("✅", "🎯"))]
            deal_count = int(buy_df["Verdict"].str.startswith(("✅", "🎯")).sum()) if len(buy_df) else 0
            st.caption(f"{len(buy_df)} listings shown • {deal_count} at or under your buy ceiling")
            st.dataframe(
                buy_df.drop(columns=["Search"]),
                width="stretch",
                hide_index=True,
                column_config=DEAL_TABLE_CONFIG,
            )

elif data_mode == "Deal Finder":
    st.markdown(
        brand_heading(ICON_PATH_C, "Heist Protocol — Deal Finder & Buy Ceilings", size_rem=1.22, icon_px=30),
        unsafe_allow_html=True,
    )
    heist_mode = st.radio(
        "Heist Mode",
        ["🌐 Market-Wide Hunter (Price Range)", "🎯 Watchlist Mode (Specific Cards)"],
        horizontal=True,
        key="heist_mode_select",
    )

    if heist_mode.startswith("🌐"):
        st.caption(
            "Scan broad eBay categories for cards that comp in your target dollar range (e.g. $50–$90) "
            "and can be bought all-in for 15–20%+ below comp value. Step 1 (Scan eBay) uses 0 CompSniper tokens; "
            "Step 2 (Hunt Deals) uses 1 CompSniper token per candidate card checked."
        )
        mh_presets = {
            "NFL 2017+ High-Upside (Prizm/Optic/Select/Auto)": "NFL Prizm Optic Select",
            "NFL Prizm Silver": "NFL Prizm Silver",
            "NFL Optic Rated Rookie": "NFL Optic Rated Rookie",
            "NFL Auto / RPA": "NFL Rookie Auto",
            "NFL PSA 10 Slabs": "NFL PSA 10",
            "NBA Prizm": "NBA Prizm Silver",
            "Custom": "",
        }
        m1, m2, m3 = st.columns([1.6, 1.8, 1.2])
        with m1:
            mh_preset = st.selectbox("Market Preset", list(mh_presets.keys()), key="mh_preset")
        with m2:
            default_mh_q = mh_presets.get(mh_preset, "NFL Prizm Optic Select")
            mh_query = st.text_input(
                "Market Search Keywords",
                value=default_mh_q or "NFL Prizm Optic Select",
                key=f"mh_query_{mh_preset}",
                help="Broad category or set keywords (no specific player needed).",
            )
        with m3:
            mh_type = st.selectbox("Listing Type", ["Buy It Now only", "Auction only", "All"], key="mh_type")

        r1, r2, r3, r4, r5 = st.columns([0.9, 0.9, 1.2, 0.85, 0.9])
        with r1:
            mh_min_comp = st.number_input("Min Comp ($)", min_value=10.0, max_value=2000.0, value=40.0, step=5.0, key="mh_min_comp")
        with r2:
            mh_max_comp = st.number_input("Max Comp ($)", min_value=15.0, max_value=5000.0, value=90.0, step=5.0, key="mh_max_comp")
        with r3:
            mh_min_disc = st.slider("Min Discount (%)", min_value=10, max_value=60, value=15, step=1, key="mh_min_disc")
        with r4:
            mh_tax_pct = st.number_input("Sales Tax (%)", min_value=0.0, max_value=15.0, value=6.0, step=0.5, format="%.1f", key="mh_tax_pct", help="Added to (Price + Shipping) for true All-In cost.")
        with r5:
            mh_max_check = st.number_input("Max Comps", min_value=3, max_value=50, value=15, step=1, key="mh_max_check", help="1 CompSniper token per card checked.")

        f1, f2 = st.columns(2)
        with f1:
            mh_2017_plus = st.checkbox("2017–Present Only (skip older cards)", value=True, key="mh_2017_plus")
        with f2:
            mh_high_upside = st.checkbox("High-Upside Filter (Parallel / Rookie / Auto / #d / Slab)", value=True, key="mh_high_upside", help="Saves tokens by skipping plain base veteran cards before comping.")

        tax_mult = 1.0 + (mh_tax_pct / 100.0)
        ask_min = round((mh_min_comp * 0.35) / tax_mult, 2)
        ask_max = round((mh_max_comp * (1.0 - mh_min_disc / 100.0)) / tax_mult, 2)
        st.caption(
            f"🔎 eBay pre-tax scan window: **${ask_min:.2f} – ${ask_max:.2f}** "
            f"(targeting **${mh_min_comp:.0f}–${mh_max_comp:.0f}** comps at **≥{mh_min_disc}%** off **All-In incl. {mh_tax_pct:.1f}% tax + ship**)"
        )

        if st.button("🔍 Scan eBay Market (0 Tokens)", type="primary", key="mh_scan_btn"):
            sort_mode = "Ending Soonest" if mh_type == "Auction only" else "Newly Listed"
            el_mh = fetch_ebay_active_listings(
                mh_query,
                get_secret_key("EBAY_APP_ID"),
                get_secret_key("EBAY_CERT_ID"),
                sort_mode,
                mh_type,
                min_price=ask_min,
                max_price=ask_max,
                limit=100,
            )
            if not el_mh["ok"]:
                st.error(el_mh["error"])
            else:
                seen_links = st.session_state.get("mh_seen_links", set())
                upside_re = re.compile(r"\b(prizm|optic|select|mosaic|chrome|bowman|silver|holo|auto|autograph|rpa|psa|bgs|sgc|rookie|rc)\b|/\d+", re.IGNORECASE)
                cands = []
                for l in el_mh["records"]:
                    if l["Link"] in seen_links or JUNK_TITLE_PATTERNS.search(l["Title"]):
                        continue
                    if mh_2017_plus:
                        yrs = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", l["Title"])]
                        if yrs and max(yrs) < 2017:
                            continue
                    if mh_high_upside and not upside_re.search(l["Title"]):
                        continue
                    pre_tax = l["Price ($)"] + (l["Ship ($)"] or 0.0)
                    all_in_tax = round(pre_tax * tax_mult, 2)
                    if pre_tax < ask_min or all_in_tax > mh_max_comp * (1.0 - mh_min_disc / 100.0):
                        continue
                    cond = classify_sale_condition({"title": l["Title"]})
                    comp_q = clean_title_for_comp(l["Title"])
                    if len(comp_q.split()) < 3:
                        continue
                    cands.append(
                        {
                            "Photo": l["Photo"],
                            "Grade": cond,
                            "All-In ($)": all_in_tax,
                            "Price ($)": l["Price ($)"],
                            "Ship ($)": l["Ship ($)"],
                            "Type": l["Type"],
                            "Comp Query": comp_q,
                            "Title": l["Title"],
                            "Link": l["Link"],
                        }
                    )
                st.session_state["mh_candidates"] = cands
                st.session_state["mh_results"] = None

        cands_ = st.session_state.get("mh_candidates")
        if cands_ is not None:
            st.caption(f"Found **{len(cands_)}** clean eBay candidates (All-In incl. {mh_tax_pct:.1f}% tax).")
            if cands_:
                if st.button(f"🏴‍☠️ Hunt Deals (Comp Top {min(len(cands_), int(mh_max_check))} Cards)", type="primary", key="mh_hunt_btn"):
                    cs_key = get_secret_key("COMPSNIPER_API_KEY")
                    tca_key = get_secret_key("THECARDAPI_KEY")
                    fee_rate = get_active_platform_fee()[1]
                    to_scan = cands_[: int(mh_max_check)]
                    seen_links = st.session_state.get("mh_seen_links", set())
                    prog_m = st.progress(0.0, text="Pulling comps...")
                    found_deals: list[dict] = []
                    for idx_m, cand in enumerate(to_scan):
                        seen_links.add(cand["Link"])
                        prog_m.progress(idx_m / max(len(to_scan), 1), text=f"Comping ({idx_m + 1}/{len(to_scan)}): {cand['Comp Query']}")
                        recs, _errs = gather_merged_comps(cand["Comp Query"], cs_key, tca_key, True, "All", True, False)
                        cond_prices = [float(r["Sold Price ($)"]) for r in recs if r.get("Include", True) and r.get("Condition") == cand["Grade"]]
                        if not cond_prices:
                            continue
                        stats_ = compute_comp_stats(cond_prices)
                        comp_val = stats_["median"]
                        if comp_val < mh_min_comp or comp_val > mh_max_comp:
                            continue
                        disc_pct = ((comp_val - cand["All-In ($)"]) / comp_val) * 100.0
                        net_after_fee = (comp_val * (1.0 - fee_rate)) - OUTBOUND_SHIPPING
                        est_profit = net_after_fee - cand["All-In ($)"]
                        verdict = "✅ STEAL" if disc_pct >= mh_min_disc else "❌ Too close"
                        found_deals.append(
                            {
                                "Photo": cand["Photo"],
                                "Verdict": verdict,
                                "Grade": cand["Grade"],
                                "All-In ($)": cand["All-In ($)"],
                                "30d Comp ($)": round(comp_val, 2),
                                "Discount (%)": round(disc_pct, 1),
                                "Est. Net ($)": round(est_profit, 2),
                                "Comps (#)": stats_["count"],
                                "Comp Query": cand["Comp Query"],
                                "Title": cand["Title"],
                                "Link": cand["Link"],
                            }
                        )
                    prog_m.empty()
                    st.session_state["mh_seen_links"] = seen_links
                    st.session_state["mh_results"] = found_deals

                mh_res = st.session_state.get("mh_results")
                if mh_res is not None:
                    mh_only = st.checkbox("Deals only (hide listings under min discount)", value=True, key="mh_deals_only")
                    if not mh_res:
                        st.info("No checked cards fell inside your $50–$90 comp range. Try scanning more cards or widening the category/price range.")
                    else:
                        df_mh = pd.DataFrame(mh_res)
                        if mh_only:
                            df_mh = df_mh[df_mh["Verdict"].str.startswith("✅")]
                        df_mh = df_mh.sort_values("Discount (%)", ascending=False)
                        st.caption(f"{len(df_mh)} deals shown (from {len(mh_res)} matched in ${mh_min_comp:.0f}–${mh_max_comp:.0f} comp range)")
                        if df_mh.empty:
                            st.info("No cards met your minimum discount %. Uncheck 'Deals only' to see all comped matches.")
                        else:
                            st.dataframe(
                                df_mh,
                                width="stretch",
                                hide_index=True,
                                column_config={
                                    "Photo": st.column_config.ImageColumn("Photo", width="small"),
                                    "All-In ($)": st.column_config.NumberColumn("All-In", format="$%.2f"),
                                    "30d Comp ($)": st.column_config.NumberColumn("30d Comp", format="$%.2f"),
                                    "Discount (%)": st.column_config.NumberColumn("Discount", format="%.1f%%"),
                                    "Est. Net ($)": st.column_config.NumberColumn("Est. Net Profit", format="$%.2f"),
                                    "Link": st.column_config.LinkColumn("eBay", display_text="View ↗"),
                                    "Title": st.column_config.TextColumn("Title", width="large"),
                                },
                            )
                else:
                    st.dataframe(
                        pd.DataFrame(cands_[:25]),
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "Photo": st.column_config.ImageColumn("Photo", width="small"),
                            "All-In ($)": st.column_config.NumberColumn("All-In", format="$%.2f"),
                            "Price ($)": st.column_config.NumberColumn("Price", format="$%.2f"),
                            "Ship ($)": st.column_config.NumberColumn("Ship", format="$%.2f"),
                            "Link": st.column_config.LinkColumn("eBay", display_text="View ↗"),
                            "Title": st.column_config.TextColumn("Title", width="large"),
                        },
                    )
    else:
        st.caption(
            "Add up to 8 watchlist cards below with their own Active toggle and filters, then click Search to pull live eBay listings (0 CompSniper tokens). "
            "Configure Heist Controls below and click Perform Heist to pull 30-day comps and filter to deals."
        )

        wl_rows = st.session_state.heist_watchlist_rows
        for idx_, row in enumerate(wl_rows):
            rid = row["id"]
            wc0, wc1, wc2, wc3, wc4, wc5 = st.columns([0.45, 2.5, 1.3, 1.1, 1.25, 0.45])
            with wc0:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                row["enabled"] = st.checkbox("On", value=row["enabled"], key=f"wl_en_{rid}", label_visibility="collapsed", help="Toggle this card ON/OFF for Search & Heist")
            with wc1:
                row["query"] = st.text_input(
                    f"Card #{idx_ + 1}" if idx_ == 0 else f"Card #{idx_ + 1}",
                    value=row["query"],
                    placeholder="e.g. 2023 Prizm Bijan Robinson Silver 305",
                    key=f"wl_q_{rid}",
                )
            with wc2:
                auto_opts = ["Non-Auto Only", "Autographs Only", "All"]
                row["auto"] = st.selectbox("Autograph", auto_opts, index=auto_opts.index(row["auto"]), key=f"wl_auto_{rid}")
            with wc3:
                grade_opts = ["All", "Raw only", "Slabs only"]
                row["grades"] = st.selectbox("Grades", grade_opts, index=grade_opts.index(row["grades"]), key=f"wl_gr_{rid}")
            with wc4:
                type_opts = ["All", "Buy It Now only", "Auction only"]
                row["buy_type"] = st.selectbox("Listing Type", type_opts, index=type_opts.index(row["buy_type"]), key=f"wl_type_{rid}")
            with wc5:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                st.button(
                    "✕",
                    key=f"wl_rm_{rid}",
                    on_click=_remove_watchlist_row,
                    args=(rid,),
                    disabled=len(wl_rows) <= 1,
                    help="Remove this card slot",
                )

        ac1, ac2, ac3 = st.columns([1.2, 2.0, 2.0])
        with ac1:
            st.button(
                f"➕ Add Card ({len(wl_rows)}/8)",
                on_click=_add_watchlist_row,
                disabled=len(wl_rows) >= 8,
                use_container_width=True,
            )
        with ac2:
            df_excl = st.checkbox("Block Inserts, Variations & Other Sets", value=True, key="df_excl")
        with ac3:
            df_auctions = st.checkbox(
                "Include Graded Auctions (Goldin, Fanatics, MySlabs)",
                value=True,
                key="df_auctions",
                help="ON by default in Deal Finder so it searches everything (eBay + Graded Auction Houses).",
            )

        if st.button("Search", type="primary"):
            active_rows = [r for r in st.session_state.heist_watchlist_rows if r["enabled"] and r["query"].strip()][:8]
            all_listings: dict[str, list[dict]] = {}
            configs_map: dict[str, dict] = {}
            scan_errors: list[str] = []
            if not active_rows:
                st.warning("Turn ON at least one card with a search term above.")
            else:
                prog = st.progress(0.0, text="Searching eBay...")
                for i_, r_ in enumerate(active_rows):
                    q_ = r_["query"].strip()
                    prog.progress(i_ / max(len(active_rows), 1), text=f"Searching eBay: {q_}")
                    configs_map[q_] = {"auto": r_["auto"], "grades": r_["grades"], "buy_type": r_["buy_type"]}
                    el = fetch_ebay_active_listings(
                        q_, get_secret_key("EBAY_APP_ID"), get_secret_key("EBAY_CERT_ID"), "Price + Shipping: Lowest First", r_["buy_type"]
                    )
                    if el["ok"]:
                        filtered_ = [
                            l for l in el["records"] if title_passes_filters(l["Title"], q_, df_excl, r_["auto"])
                        ]
                        all_listings[q_] = filtered_
                    else:
                        all_listings[q_] = []
                        scan_errors.append(f"{q_}: {el['error']}")
                prog.empty()
                st.session_state["deal_finder_listings"] = all_listings
                st.session_state["deal_finder_configs"] = configs_map
                st.session_state["deal_finder_sales"] = {}
                st.session_state["deal_finder_errors"] = scan_errors
                st.session_state["heist_active"] = False

        if "deal_finder_listings" in st.session_state:
            for e_ in st.session_state.get("deal_finder_errors", []):
                st.error(e_)

            listings_map = st.session_state.get("deal_finder_listings", {})
            configs_map = st.session_state.get("deal_finder_configs", {})
            sales_map = st.session_state.get("deal_finder_sales", {})
            heist_active = bool(st.session_state.get("heist_active", False))

            def _passes_row_grade(q_: str, cond_: str) -> bool:
                gf = configs_map.get(q_, {}).get("grades", "All")
                if gf == "Raw only":
                    return cond_ == "Raw"
                if gf == "Slabs only":
                    return cond_ != "Raw"
                return True

            st.markdown(
                brand_heading(ICON_PATH_B, "Heist Results" if heist_active else "eBay Search Results", size_rem=1.22, icon_px=30),
                unsafe_allow_html=True,
            )

            if not heist_active:
                raw_rows: list[dict] = []
                for q_, l_list in listings_map.items():
                    for l in l_list:
                        cond = classify_sale_condition({"title": l["Title"]})
                        if not _passes_row_grade(q_, cond):
                            continue
                        total = l["Price ($)"] + (l["Ship ($)"] or 0.0)
                        raw_rows.append(
                            {
                                "Photo": l["Photo"],
                                "Grade": cond,
                                "All-In ($)": round(total, 2),
                                "Price ($)": l["Price ($)"],
                                "Ship ($)": l["Ship ($)"],
                                "Type": l["Type"],
                                "Search": q_,
                                "Title": l["Title"],
                                "Link": l["Link"],
                            }
                        )
                if raw_rows:
                    df_raw = pd.DataFrame(raw_rows).sort_values("All-In ($)", ascending=True, na_position="last")
                    st.caption(f"{len(df_raw)} active eBay listings found. Set Heist Controls below and click Perform Heist to filter to deals.")
                    st.dataframe(df_raw, width="stretch", hide_index=True, column_config=DEAL_TABLE_CONFIG)
                else:
                    st.info("No active eBay listings found for the enabled cards/filters.")
            else:
                scored_rows: list[dict] = []
                for q_, l_list in listings_map.items():
                    for row_s in score_deal_rows(l_list, sales_map.get(q_, {}), q_):
                        if _passes_row_grade(q_, row_s["Grade"]):
                            scored_rows.append(row_s)
                if scored_rows:
                    dfinder = pd.DataFrame(scored_rows)
                    total_before_heist = len(dfinder)
                    deal_count = int(dfinder["Verdict"].str.startswith(("✅", "🎯")).sum()) if total_before_heist else 0
                    hide_over = st.checkbox("Hide over-ceiling listings", value=True, key="df_hide_over")
                    if hide_over:
                        dfinder = dfinder[dfinder["Verdict"].str.startswith(("✅", "🎯"))]
                    dfinder = dfinder.sort_values("Room ($)", ascending=False, na_position="last")
                    st.caption(f"{deal_count} of {total_before_heist} listings fit your Heist Criteria ({len(dfinder)} shown)")
                    if dfinder.empty:
                        st.info("No listings fit your current Heist Criteria. Uncheck 'Hide over-ceiling listings' to see how close each card is, or adjust Heist Controls below.")
                    else:
                        st.dataframe(dfinder, width="stretch", hide_index=True, column_config=DEAL_TABLE_CONFIG)
                else:
                    st.info("No active eBay listings found for the enabled cards/filters.")

            st.markdown(
                brand_heading(ICON_PATH_C, "Heist Controls", size_rem=1.18, icon_px=28),
                unsafe_allow_html=True,
            )
            with st.container(border=True):
                mc1, mc2, mc3, mc4 = st.columns([2.0, 0.7, 0.7, 1.8])
                with mc1:
                    st.slider(
                        "Margin Control — Target ROI %",
                        min_value=1,
                        max_value=100,
                        step=1,
                        key="target_roi_pct",
                        help="Default: 10%. Drag or use -1% / +1% for exact 1% steps.",
                    )
                with mc2:
                    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
                    st.button("➖ 1%", on_click=_step_roi, args=(-1,), use_container_width=True)
                with mc3:
                    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
                    st.button("➕ 1%", on_click=_step_roi, args=(1,), use_container_width=True)
                with mc4:
                    st.radio(
                        "Primary Valuation Anchor",
                        options=["30-Day Median (Spec Default)", "30-Day Average (Mean)"],
                        key="anchor_mode",
                    )
                target_roi_pct = int(st.session_state.target_roi_pct)
                target_roi_decimal = target_roi_pct / 100.0
                anchor_key = "mean" if "Average" in st.session_state.anchor_mode else "median"
                anchor_label = "Average" if anchor_key == "mean" else "Median"
                fp1, fp2 = st.columns([3.5, 1.2])
                with fp1:
                    st.radio(
                        "Selling Platform (Auto-Sets Fee %)",
                        options=list(PLATFORM_FEE_RATES.keys()),
                        horizontal=True,
                        key="sell_platform",
                    )
                with fp2:
                    if st.session_state.sell_platform == "Custom":
                        st.number_input(
                            "Custom Fee %",
                            min_value=0.0,
                            max_value=50.0,
                            step=0.25,
                            format="%.2f",
                            key="custom_fee_pct",
                        )
                active_platform_name, active_fee_rate = get_active_platform_fee()
                pt0, pt1, pt2, pt3 = st.columns([0.9, 2.3, 1.0, 1.0])
                with pt0:
                    st.radio(
                        "Grader",
                        options=["PSA", "BGS"],
                        horizontal=True,
                        key="grading_company",
                        on_change=_on_grading_company_change,
                    )
                active_tiers = DEFAULT_GRADING_TIERS.get(st.session_state.grading_company, DEFAULT_GRADING_TIERS["PSA"])
                with pt1:
                    st.selectbox(
                        f"{st.session_state.grading_company} Grading Tier (Path B)",
                        options=list(active_tiers.keys()),
                        key="psa_tier",
                        on_change=_on_psa_tier_change,
                    )
                with pt2:
                    st.number_input(
                        "Ins. & Ship ($)",
                        min_value=0.0,
                        max_value=250.0,
                        step=0.50,
                        format="%.2f",
                        key="psa_ship_ins",
                        help="Amortized inbound/return shipping, insurance & prep per card. Auto-updates with tier, or adjust manually.",
                    )
                with pt3:
                    if st.session_state.psa_tier == "Custom":
                        st.number_input(
                            f"Custom {st.session_state.grading_company} ($)",
                            min_value=0.0,
                            max_value=2000.0,
                            step=1.00,
                            format="%.2f",
                            key="psa_custom_base",
                        )
                gd = get_active_grading_details()
                psa_tier_short, psa_base_fee, psa_ship_ins, psa_total_cost = gd["short"], gd["base"], gd["ship_ins"], gd["total"]
                status_badge = f" • Status: <strong style='color:#4ade80;'>{gd['status']}</strong>" if gd["status"] == "Open" else f" • Status: <strong style='color:#fbbf24;'>{gd['status']}</strong>"
                st.markdown(
                    f"""
                    <div style="font-size:0.86rem; color:#e2e8f0; background:rgba(147,51,234,0.10); border:1px solid rgba(168,85,247,0.35); border-radius:8px; padding:7px 12px; margin-top:4px;">
                        <span style="color:#c084fc; font-weight:700; letter-spacing:0.04em;">FIXED HEIST OVERHEAD:</span>
                        {active_platform_name} Fee: <strong style="color:#f8fafc;">{active_fee_rate * 100:.2f}%</strong> &nbsp;•&nbsp;
                        Outbound Shipping &amp; Supplies: <strong style="color:#f8fafc;">${OUTBOUND_SHIPPING:.2f}</strong> &nbsp;•&nbsp;
                        {gd['company']} All-In Grading ({psa_tier_short}): <strong style="color:#f8fafc;">${psa_total_cost:.2f}</strong>
                        <span style="color:#cbd5e1;">(${psa_base_fee:.2f} tier + ${psa_ship_ins:.2f} ins/ship • Est. {gd['turnaround']})</span>{status_badge}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.caption(
                    "Verify current pricing & open tiers before submitting: "
                    "[PSA Pricing](https://www.psacard.com/pricing) • [Beckett Grading](https://www.beckett.com/grading)"
                )
                if st.button("Perform Heist", type="primary"):
                    cs_key = get_secret_key("COMPSNIPER_API_KEY")
                    tca_key = get_secret_key("THECARDAPI_KEY")
                    new_sales = dict(sales_map)
                    heist_errors = list(st.session_state.get("deal_finder_errors", []))
                    to_fetch = [q_ for q_, l_list in listings_map.items() if l_list and q_ not in new_sales]
                    if to_fetch:
                        prog_h = st.progress(0.0, text="Pulling 30-day comps...")
                        for i_, q_ in enumerate(to_fetch):
                            prog_h.progress(i_ / max(len(to_fetch), 1), text=f"Pulling comps: {q_}")
                            q_auto = configs_map.get(q_, {}).get("auto", "Non-Auto Only")
                            recs, errs = gather_merged_comps(q_, cs_key, tca_key, df_excl, q_auto, True, df_auctions)
                            q_sales: dict[str, list[float]] = {}
                            for r in recs:
                                if r.get("Include", True):
                                    q_sales.setdefault(r["Condition"], []).append(float(r["Sold Price ($)"]))
                            new_sales[q_] = q_sales
                            heist_errors.extend(errs)
                        prog_h.empty()
                    st.session_state["deal_finder_sales"] = new_sales
                    st.session_state["deal_finder_errors"] = heist_errors
                    st.session_state["heist_active"] = True
                    st.rerun()

            if heist_active and sales_map:
                t1_col1, t1_col2 = st.columns([2.2, 1])
                with t1_col1:
                    t1_card = st.selectbox("Heist Snapshot Card", options=list(sales_map.keys()), key="df_t1_card")
                with t1_col2:
                    t1_grade = st.selectbox(
                        "Valuation Grade",
                        options=["Raw", "PSA 10", "PSA 9", "BGS 9.5", "SGC 10"],
                        index=0,
                        key="df_t1_grade",
                    )
                render_tier1(sales_map[t1_card], t1_grade, t1_card)
                render_marketplace_links(t1_card)
