#!/usr/bin/env python3
"""
Manuscript Humanizer — Web Edition (Render / Streamlit)
Full feature parity with the Windows desktop app + user accounts.
Run:  streamlit run web_app.py
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import secrets
import sys
import tempfile
import traceback
import types
from datetime import datetime
from pathlib import Path

import streamlit as st

# ---------------------------------------------------------------------------
# Path / headless stubs / backend
# ---------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

_env = APP_DIR / ".env"
if _env.is_file():
    for line in _env.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())


def _install_gui_stubs():
    """customtkinter is desktop-only; stub it so the shared backend imports on Render."""
    if "customtkinter" not in sys.modules:
        try:
            import customtkinter  # noqa: F401
        except Exception:
            ctk = types.ModuleType("customtkinter")

            class _Dummy:
                def __init__(self, *a, **k):
                    pass

                def __call__(self, *a, **k):
                    return self

                def __getattr__(self, name):
                    return _Dummy()

                def grid(self, *a, **k):
                    return None

                def pack(self, *a, **k):
                    return None

                def configure(self, *a, **k):
                    return None

                def get(self, *a, **k):
                    return ""

                def set(self, *a, **k):
                    return None

                def insert(self, *a, **k):
                    return None

                def delete(self, *a, **k):
                    return None

                def bind(self, *a, **k):
                    return None

            for name in (
                "CTk", "CTkFrame", "CTkLabel", "CTkButton", "CTkEntry", "CTkTextbox",
                "CTkOptionMenu", "CTkCheckBox", "CTkRadioButton", "CTkScrollableFrame",
                "CTkTabview", "CTkSlider", "CTkProgressBar", "CTkSwitch",
            ):
                setattr(ctk, name, _Dummy)
            ctk.CTkFont = lambda *a, **k: None
            ctk.StringVar = lambda *a, **k: types.SimpleNamespace(get=lambda: "", set=lambda *a, **k: None)
            ctk.BooleanVar = lambda *a, **k: types.SimpleNamespace(get=lambda: False, set=lambda *a, **k: None)
            ctk.IntVar = lambda *a, **k: types.SimpleNamespace(get=lambda: 0, set=lambda *a, **k: None)
            ctk.set_appearance_mode = lambda *a, **k: None
            ctk.set_default_color_theme = lambda *a, **k: None
            sys.modules["customtkinter"] = ctk

    if "tkinter" not in sys.modules:
        try:
            import tkinter  # noqa: F401
        except Exception:
            tk = types.ModuleType("tkinter")
            tk.filedialog = types.SimpleNamespace(
                askopenfilename=lambda *a, **k: "",
                asksaveasfilename=lambda *a, **k: "",
                askopenfilenames=lambda *a, **k: (),
            )
            tk.messagebox = types.SimpleNamespace(
                showinfo=lambda *a, **k: None,
                showerror=lambda *a, **k: None,
                showwarning=lambda *a, **k: None,
                askyesno=lambda *a, **k: False,
            )
            sys.modules["tkinter"] = tk
            sys.modules["tkinter.filedialog"] = tk.filedialog
            sys.modules["tkinter.messagebox"] = tk.messagebox


_install_gui_stubs()

try:
    import manuscript_humanizer as mh
except Exception as e:
    st.set_page_config(page_title="Manuscript Humanizer", layout="wide")
    st.error(f"Could not import manuscript_humanizer.py: {e}")
    st.code(traceback.format_exc())
    st.stop()

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

# ---------------------------------------------------------------------------
# Page config + theme
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Manuscript Humanizer & Rebuilder",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    .stApp { background-color: #0d1117; color: #e6edf3; }
    [data-testid="stSidebar"] { background-color: #161b22; border-right: 1px solid #30363d; }
    h1, h2, h3, h4 { color: #e6edf3 !important; }
    .stTextArea textarea, .stTextInput input {
        background-color: #21262d !important; color: #e6edf3 !important;
        border: 1px solid #30363d !important;
    }
    .block-container { padding-top: 1rem; max-width: 1400px; }
    .mh-banner {
        background: linear-gradient(135deg, #161b22 0%, #1c2333 100%);
        border: 1px solid #30363d; border-radius: 12px;
        padding: 1.25rem 1.5rem; margin-bottom: 1rem;
    }
    .mh-kicker { color: #238636; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.06em; }
    .mh-card {
        background: #161b22; border: 1px solid #30363d; border-radius: 10px;
        padding: 1rem 1.1rem; margin-bottom: 0.75rem; min-height: 110px;
    }
    .mh-card h4 { margin: 0 0 0.35rem 0; color: #e6edf3; font-size: 0.95rem; }
    .mh-card p { margin: 0; color: #8b949e; font-size: 0.82rem; line-height: 1.4; }
    .mh-footer { color: #8b949e; font-size: 0.78rem; margin-top: 2rem; text-align: center; }
    .mh-stat { color: #58a6ff; font-weight: 600; }
    div[data-testid="stTabs"] button { font-size: 0.82rem; }
</style>
""",
    unsafe_allow_html=True,
)

APP_VERSION = getattr(mh, "APP_VERSION", "4.04.0")
APP_NAME = getattr(mh, "APP_NAME", "Manuscript Humanizer & Rebuilder")

# ---------------------------------------------------------------------------
# User accounts (JSON store — portable on Render disk / local)
# ---------------------------------------------------------------------------
USERS_FILE = Path(os.environ.get("MH_USERS_FILE", str(APP_DIR / "web_users.json")))
AUTH_SECRET = os.environ.get("MH_AUTH_SECRET", "mh-web-auth-change-me-2026")

# ---------------------------------------------------------------------------
# Subscriptions (web monetisation — replaces offline licence keys)
# ---------------------------------------------------------------------------
# Env vars (set in Render dashboard — never commit live secrets):
#   PAYSTACK_SECRET_KEY, PAYSTACK_PUBLIC_KEY
#   STRIPE_SECRET_KEY, STRIPE_PRICE_ID_PRO, STRIPE_PRICE_ID_INST
#   MH_PAYSTACK_PRO_LINK, MH_PAYSTACK_INST_LINK   (optional fixed payment links)
#   MH_STRIPE_PRO_LINK, MH_STRIPE_INST_LINK
#   MH_TRIAL_DAYS (default 14)
TRIAL_DAYS_WEB = int(os.environ.get("MH_TRIAL_DAYS", "14"))

SUBSCRIPTION_PLANS = {
    "trial": {
        "label": "Free trial",
        "price": "Free",
        "days": TRIAL_DAYS_WEB,
        "modes": "all",
        "desc": f"{TRIAL_DAYS_WEB}-day full access after signup",
    },
    "pro": {
        "label": "Pro",
        "price": "From ₦15,000 / $12 per month",
        "days": 30,
        "modes": "all",
        "desc": "Individual researchers — all modes, dual-model, exports",
    },
    "institutional": {
        "label": "Institutional",
        "price": "Custom / yearly",
        "days": 365,
        "modes": "all",
        "desc": "Departments & libraries — multi-seat, priority support",
    },
    "admin": {
        "label": "Admin",
        "price": "—",
        "days": None,
        "modes": "all",
        "desc": "Operator account",
    },
}


def _parse_iso(s: str):
    if not s:
        return None
    try:
        s = s.replace("Z", "+00:00") if s.endswith("Z") else s
        dt = datetime.fromisoformat(s.replace("Z", ""))
        if getattr(dt, "tzinfo", None) is not None:
            dt = dt.replace(tzinfo=None)
        return dt
    except Exception:
        return None


def _user_entitlement(rec: dict) -> dict:
    """
    Returns status dict:
      status: active | trial | expired | admin
      plan, message, days_left, can_run
    """
    if not rec:
        return {"status": "expired", "plan": "none", "message": "No account", "days_left": 0, "can_run": False}
    role = (rec.get("role") or "user").lower()
    if role == "admin":
        return {
            "status": "admin",
            "plan": "admin",
            "message": "Admin — full access",
            "days_left": None,
            "can_run": True,
        }
    plan = (rec.get("plan") or "trial").lower()
    now = datetime.utcnow()
    # Explicit paid expiry wins
    exp = _parse_iso(rec.get("subscription_expires") or "")
    if plan in ("pro", "institutional") and exp:
        if exp > now:
            days_left = max(0, (exp - now).days)
            return {
                "status": "active",
                "plan": plan,
                "message": f"{SUBSCRIPTION_PLANS.get(plan, {}).get('label', plan)} active — {days_left} day(s) left (ends {exp.strftime('%Y-%m-%d')})",
                "days_left": days_left,
                "can_run": True,
            }
        return {
            "status": "expired",
            "plan": plan,
            "message": f"Subscription ended {exp.strftime('%Y-%m-%d')}. Renew under Billing.",
            "days_left": 0,
            "can_run": False,
        }
    # Trial from account created date
    created = _parse_iso(rec.get("created") or "") or now
    trial_end = created + __import__("datetime").timedelta(days=TRIAL_DAYS_WEB)
    # Allow override trial_ends field
    te = _parse_iso(rec.get("trial_ends") or "")
    if te:
        trial_end = te
    if now <= trial_end:
        days_left = max(0, (trial_end - now).days)
        hours_left = max(0, int((trial_end - now).total_seconds() // 3600))
        return {
            "status": "trial",
            "plan": "trial",
            "message": f"Trial active — {days_left} day(s) / ~{hours_left}h left (ends {trial_end.strftime('%Y-%m-%d')})",
            "days_left": days_left,
            "can_run": True,
            "trial_ends": trial_end.strftime("%Y-%m-%d"),
        }
    return {
        "status": "expired",
        "plan": "trial",
        "message": f"Trial ended {trial_end.strftime('%Y-%m-%d')}. Choose Pro or Institutional under Billing to continue.",
        "days_left": 0,
        "can_run": False,
        "trial_ends": trial_end.strftime("%Y-%m-%d"),
    }


def _activate_subscription(username: str, plan: str, days: int = None, note: str = "") -> bool:
    users = _load_users()
    rec = users.get(username)
    if not rec:
        return False
    plan = (plan or "pro").lower()
    days = days if days is not None else SUBSCRIPTION_PLANS.get(plan, {}).get("days") or 30
    now = datetime.utcnow()
    # Stack from current expiry if still active
    exp_existing = _parse_iso(rec.get("subscription_expires") or "")
    start = exp_existing if exp_existing and exp_existing > now else now
    new_exp = start + __import__("datetime").timedelta(days=int(days))
    rec["plan"] = plan
    rec["subscription_expires"] = new_exp.strftime("%Y-%m-%dT%H:%M:%SZ")
    rec["subscription_note"] = (note or "")[:200]
    rec["subscription_activated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    users[username] = rec
    _save_users(users)
    return True


def _payment_links() -> dict:
    """Public payment URLs (Paystack/Stripe Payment Links work well with Streamlit)."""
    return {
        "paystack_pro": os.environ.get("MH_PAYSTACK_PRO_LINK", "").strip(),
        "paystack_inst": os.environ.get("MH_PAYSTACK_INST_LINK", "").strip(),
        "stripe_pro": os.environ.get("MH_STRIPE_PRO_LINK", "").strip(),
        "stripe_inst": os.environ.get("MH_STRIPE_INST_LINK", "").strip(),
        "contact_email": os.environ.get("MH_BILLING_EMAIL", "barkingwoodintegratedltd@gmail.com"),
        "contact_phone": os.environ.get("MH_BILLING_PHONE", "+2347086394285"),
    }


def _refresh_session_user():
    """Reload plan fields into session user from disk."""
    u = st.session_state.get("user") or {}
    uname = u.get("username")
    if not uname:
        return
    users = _load_users()
    rec = users.get(uname) or {}
    ent = _user_entitlement(rec)
    st.session_state.user = {
        "username": uname,
        "name": rec.get("name") or u.get("name"),
        "email": rec.get("email") or u.get("email"),
        "role": rec.get("role", "user"),
        "plan": ent.get("plan"),
        "entitlement": ent,
    }



def _hash_password(password: str, salt: str = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, dig = stored.split("$", 1)
        check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(check, dig)
    except Exception:
        return False


def _load_users() -> dict:
    if not USERS_FILE.is_file():
        # seed admin on first run — change password after login
        seed = {
            "admin": {
                "password": _hash_password("admin123"),
                "name": "Administrator",
                "email": "admin@local",
                "created": datetime.utcnow().isoformat() + "Z",
                "role": "admin",
                "plan": "admin",
            }
        }
        USERS_FILE.write_text(json.dumps(seed, indent=2), encoding="utf-8")
        return seed
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_users(users: dict):
    USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")


def _require_login():
    if st.session_state.get("user"):
        return True

    st.markdown(
        f"""
<div class="mh-banner">
  <div class="mh-kicker">MANUSCRIPT HUMANIZER · WEB</div>
  <h2 style="margin:0.3rem 0;">Sign in</h2>
  <p style="color:#8b949e;margin:0;">Create an account or log in to use all academic writing tools.</p>
</div>
""",
        unsafe_allow_html=True,
    )

    tab_login, tab_register = st.tabs(["Log in", "Create account"])
    users = _load_users()

    with tab_login:
        with st.form("login_form"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            ok = st.form_submit_button("Log in", type="primary")
        if ok:
            rec = users.get((u or "").strip().lower())
            if rec and _verify_password(p or "", rec.get("password", "")):
                uname = (u or "").strip().lower()
                ent = _user_entitlement(rec)
                st.session_state.user = {
                    "username": uname,
                    "name": rec.get("name") or u,
                    "email": rec.get("email", ""),
                    "role": rec.get("role", "user"),
                    "plan": ent.get("plan"),
                    "entitlement": ent,
                }
                st.success("Logged in.")
                st.rerun()
            else:
                st.error("Invalid username or password.")
        st.caption("Default admin (change after first login): username `admin` · password `admin123`")

    with tab_register:
        with st.form("reg_form"):
            name = st.text_input("Full name")
            email = st.text_input("Email")
            u2 = st.text_input("Username (new)")
            p2 = st.text_input("Password (min 6 chars)", type="password")
            p3 = st.text_input("Confirm password", type="password")
            reg = st.form_submit_button("Create account")
        if reg:
            uname = (u2 or "").strip().lower()
            if not uname or len(uname) < 3:
                st.error("Username must be at least 3 characters.")
            elif uname in users:
                st.error("Username already taken.")
            elif len(p2 or "") < 6:
                st.error("Password must be at least 6 characters.")
            elif p2 != p3:
                st.error("Passwords do not match.")
            else:
                created = datetime.utcnow().isoformat() + "Z"
                trial_end = (datetime.utcnow() + __import__("datetime").timedelta(days=TRIAL_DAYS_WEB)).strftime("%Y-%m-%dT%H:%M:%SZ")
                users[uname] = {
                    "password": _hash_password(p2),
                    "name": (name or uname).strip(),
                    "email": (email or "").strip(),
                    "created": created,
                    "role": "user",
                    "plan": "trial",
                    "trial_ends": trial_end,
                }
                _save_users(users)
                st.success("Account created. Switch to Log in.")
    st.stop()


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
def _init_state():
    defaults = {
        "original_text": "",
        "revised_text": "",
        "reference_papers": [],
        "manuscript_images": [],
        "manuscript_captions": [],
        "reviews_text": "",
        "ai_scan_report": "",
        "found_papers_report": "",
        "processing_log": "",
        "active_page": "Home",
        "enhance_notes": "",
        "para_notes": "",
        "prop_notes": "",
        "essay_notes": "",
        "rp_notes": "",
        "thesis_notes": "",
        "thesis_expand_notes": "",
        "fp_notes": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


_init_state()
_require_login()
_refresh_session_user()

# ---------------------------------------------------------------------------
# LLM helpers
# ---------------------------------------------------------------------------
def _make_client(api_key: str, base_url: str, provider: str = ""):
    if OpenAI is None:
        raise RuntimeError("openai package not installed")
    key = (api_key or "").strip()
    base = (base_url or "").strip() or mh.DEFAULT_BASE_URL
    if not key and "ollama" in (provider or "").lower():
        key = "ollama"
    if not key:
        key = "sk-placeholder"
    return OpenAI(api_key=key, base_url=base)


def _chat(client, model: str, system: str, user, temperature: float = 0.42, max_tokens: int = 32000) -> str:
    resp = client.chat.completions.create(
        model=model or mh.DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def _dual_chat(primary_client, primary_model, system, user, dual_mode, sec_client, sec_model, temperature=0.42):
    primary = _chat(primary_client, primary_model, system, user, temperature=temperature)
    if dual_mode == "Primary only" or sec_client is None:
        return primary
    if dual_mode == "Draft + review":
        improved = _chat(
            sec_client,
            sec_model,
            "You are a senior academic editor. Review the draft and return an improved version. "
            "Preserve claims, numbers, citations, and figure markers.",
            primary[:300000],
            temperature=0.35,
        )
        return improved or primary
    if dual_mode == "Show both":
        second = _chat(sec_client, sec_model, system, user, temperature=temperature)
        return "=== PRIMARY MODEL ===\n\n" + primary + "\n\n=== SECOND MODEL ===\n\n" + second
    return primary


def _apply_humanizer(text, client=None, model=None, level="Moderate", enable_refine=True, n_passes=3):
    if not text or not getattr(mh, "_HUMANIZER_AVAILABLE", False):
        return text
    try:
        n = max(2, min(8, int(n_passes)))
    except Exception:
        n = 3
    working = text
    for i in range(1, n + 1):
        refine = enable_refine and client is not None and i == n
        try:
            fn = getattr(mh, "humanize_pipeline_v2", None) or getattr(mh, "humanize_pipeline", None)
            if not fn:
                break
            out = fn(
                working,
                client=client if refine else None,
                model=model if refine else None,
                level=level,
                enable_refine=refine,
            )
            working = out[0] if isinstance(out, tuple) else out
        except Exception:
            break
    return working


def _preserve_figures(text: str) -> str:
    try:
        return mh.ensure_manuscript_figures_preserved(
            text or "",
            manuscript_images=list(st.session_state.get("manuscript_images") or []),
            manuscript_captions=list(st.session_state.get("manuscript_captions") or []),
            original_text=st.session_state.get("original_text") or "",
        )
    except Exception:
        return text


def _sanitize(text: str) -> str:
    try:
        return mh.sanitize_revised_output(text or "")
    except Exception:
        return text or ""


def _load_pdf_bytes(data: bytes, name: str, as_manuscript: bool = False):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(data)
        path = tmp.name
    try:
        if hasattr(mh, "extract_pdf_with_structure"):
            result = mh.extract_pdf_with_structure(path, extract_images=True)
        else:
            result = {"text": "", "images": [], "captions": [], "tables_text": ""}
            if getattr(mh, "fitz", None):
                doc = mh.fitz.open(path)
                result["text"] = "\n".join(page.get_text() for page in doc)
                doc.close()
        text = result.get("text") or ""
        images = result.get("images") or []
        captions = result.get("captions") or []
        tables = result.get("tables_text") or ""
        if as_manuscript:
            st.session_state.original_text = text
            st.session_state.manuscript_images = images
            st.session_state.manuscript_captions = captions
            return text, len(images), len(captions)
        paper = {
            "filename": name,
            "title": name,
            "text": text,
            "images": images,
            "captions": captions,
            "tables_text": tables,
        }
        st.session_state.reference_papers.append(paper)
        return text, len(images), len(captions)
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# SIDEBAR — settings + mode + account
# ---------------------------------------------------------------------------
MODE_LABELS = [
    ("Enhance Manuscript", "Manuscript"),
    ("Peer-review Response", "Response"),
    ("Plagiarism Check", "Plagiarism"),
    ("Ref Style / Journal", "RefStyle"),
    ("Deep Paraphrase", "Paraphrase"),
    ("Research Proposal", "Proposal"),
    ("Essay Writer", "Essay"),
    ("ThesisWrite (PhD)", "ThesisWrite"),
    ("Review Paper", "ReviewPaper"),
    ("Find Related Papers", "FindPapers"),
    ("Critical Review", "Review"),
    ("Revise from Review", "ReviseFromReview"),
    ("Submission Checklist", "SubmitCheck"),
]

with st.sidebar:
    user = st.session_state.user
    st.markdown(f"### 📘 {APP_NAME}")
    st.caption(f"Web · v{APP_VERSION}")
    st.markdown(f"**Signed in:** {user.get('name') or user.get('username')}")
    ent = user.get("entitlement") or {}
    status = ent.get("status", "trial")
    if status == "admin":
        st.success(ent.get("message", "Admin"))
    elif status in ("active", "trial"):
        st.info(ent.get("message", "Access active"))
    else:
        st.error(ent.get("message", "Subscription expired"))
        st.caption("Open the **Billing** tab to renew.")
    if st.button("Log out", use_container_width=True):
        st.session_state.user = None
        st.rerun()
    st.markdown("---")

    st.markdown("#### Workspace")
    st.caption("1 Load MS · 2 Add refs · 3 Choose mode · 4 Run")

    st.markdown("#### AI provider")
    providers = list(getattr(mh, "PROVIDERS", {}).keys()) or ["DeepSeek", "OpenRouter", "Ollama (Local)"]
    default_prov = getattr(mh, "PRELOADED_PROVIDER_DEFAULTS", {}).get("provider", "DeepSeek")
    if default_prov not in providers:
        default_prov = providers[0]
    provider = st.selectbox("Provider", providers, index=providers.index(default_prov))
    prov_info = mh.PROVIDERS.get(provider, {})
    st.caption(prov_info.get("note", "")[:160])
    pre_key = getattr(mh, "PRELOADED_PROVIDER_DEFAULTS", {}).get("api_key", "")
    api_key = st.text_input("AI API key (optional)", value=pre_key, type="password")
    base_url = st.text_input("Base URL", value=prov_info.get("base_url") or mh.DEFAULT_BASE_URL)
    model = st.text_input("Model", value=prov_info.get("default_model") or mh.DEFAULT_MODEL)

    st.markdown("#### Second model")
    dual_mode = st.selectbox("Dual mode", ["Primary only", "Draft + review", "Show both"])
    sec_defaults = getattr(mh, "SECONDARY_DEFAULTS", {})
    sec_provider = st.selectbox(
        "Second provider", providers,
        index=providers.index("OpenRouter") if "OpenRouter" in providers else 0,
    )
    sec_key = st.text_input("Second API key", value=sec_defaults.get("api_key", ""), type="password")
    sec_base = st.text_input("Second base URL", value=sec_defaults.get("base_url", "https://openrouter.ai/api/v1"))
    sec_model = st.text_input("Second model", value=sec_defaults.get("model", "openai/gpt-4o-mini"))

    st.markdown("#### Rewrite intensity")
    intensity = st.radio("Intensity", ["Light", "Moderate", "Deep"], index=2, horizontal=True)
    multipass = st.checkbox("Multi-pass rewrite", value=True)
    n_passes = st.selectbox("Passes", ["2", "3", "4", "5", "6", "7", "8"], index=2)
    humanize_level = st.selectbox("Style polish", ["Light", "Moderate", "Aggressive"], index=1)
    enable_refine = st.checkbox("Extra style refine", value=True)

    st.markdown("#### Advanced options")
    citation_styles = getattr(mh, "CITATION_STYLES", ["APA 7th", "Nature", "IEEE"])
    journals = getattr(mh, "JOURNAL_TEMPLATES", ["None (generic academic)"])
    citation = st.selectbox("Citation style", citation_styles, index=min(6, len(citation_styles) - 1))
    journal = st.selectbox("Journal / publisher template", journals, index=0)
    grammar = st.checkbox("Strict grammar & technical fix", value=True)
    web_research = st.checkbox("Web research", value=False)
    scholarly = st.checkbox("Scholarly search (OpenAlex / S2)", value=True)
    search_providers = [
        "DuckDuckGo", "All free providers", "Wikipedia", "arXiv", "Crossref",
        "PubMed", "Tavily", "Serper", "SearXNG",
    ]
    search_provider = st.selectbox("Search provider", search_providers)
    search_key = st.text_input("Search API key (Tavily/Serper)", type="password")
    web_max = st.number_input("Max web results", 4, 25, 12)
    max_ref_chars = st.number_input("Max chars / reference", 8000, 400000, 400000, 1000)

    st.markdown("#### Working mode")
    mode_choice = st.radio(
        "Mode",
        options=[m[1] for m in MODE_LABELS],
        format_func=lambda x: next(l for l, v in MODE_LABELS if v == x),
        index=0,
    )

    st.markdown("---")
    can_run = bool((user.get("entitlement") or {}).get("can_run", True))
    if not can_run:
        st.warning("Working modes locked — trial/subscription ended. See **Billing**.")
        run_btn = False
    else:
        run_btn = st.button("▶  Run · Enhance / Research", type="primary", use_container_width=True)

# ---------------------------------------------------------------------------
# MAIN TABS — full desktop set
# ---------------------------------------------------------------------------
tab_names = [
    "Home",
    "Original",
    "Revise (Outputs)",
    "Side-by-Side",
    "References",
    "Response Letter",
    "Ref Style",
    "Paraphrase",
    "Proposal",
    "Essay",
    "Review Paper",
    "ThesisWrite",
    "Find Papers",
    "Review",
    "Submit Check",
    "AI Scanner",
    "Billing",
    "Account",
    "Support",
    "Help",
]
tabs = st.tabs(tab_names)

# ---- Home ----
with tabs[0]:
    st.markdown(
        f"""
<div class="mh-banner">
  <div class="mh-kicker">MANUSCRIPT HUMANIZER · WEB EDITION</div>
  <h2 style="margin:0.25rem 0 0.4rem 0;">📘 Academic writing, organised for serious work</h2>
  <p style="color:#8b949e;margin:0;">
    Review manuscripts, revise for submission, find papers, check similarity, write theses and proposals —
    full parity with the Windows desktop build. Signed in as <span class="mh-stat">{user.get('username')}</span>.
  </p>
</div>
""",
        unsafe_allow_html=True,
    )

    n_refs = len(st.session_state.reference_papers or [])
    n_chars = len(st.session_state.original_text or "")
    n_rev = len(st.session_state.revised_text or "")
    n_img = len(st.session_state.manuscript_images or [])
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Manuscript", f"{n_chars:,} chars")
    m2.metric("Reference PDFs", str(n_refs))
    m3.metric("Figures loaded", str(n_img))
    m4.metric("Last output", f"{n_rev:,} chars")

    st.markdown("##### Quick actions")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """<div class="mh-card"><h4>📄 Original manuscript</h4>
            <p>Upload PDF / DOCX / TXT on the <b>Original</b> tab. PDF preferred when figures must be retained in DOCX export.</p></div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            """<div class="mh-card"><h4>📚 Reference PDF library</h4>
            <p>Open the <b>References</b> tab to upload multiple journal PDFs. Used for citations, intro/R&amp;D depth, review papers, and plagiarism context.</p></div>""",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """<div class="mh-card"><h4>★ Critical Review → Revise</h4>
            <p>Run <b>Critical Review</b>, then <b>Revise from Review</b> at Deep intensity for a submission-ready rewrite.</p></div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            """<div class="mh-card"><h4>🎓 ThesisWrite (PhD)</h4>
            <p>Generate a PhD-level thesis from notes + references. Combined Results and Discussion chapter. Expand chapters iteratively.</p></div>""",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """<div class="mh-card"><h4>🔍 Find related papers</h4>
            <p>Match notes to OpenAlex / Semantic Scholar with match %. Add hits into the reference library workflow.</p></div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            """<div class="mh-card"><h4>🛡 AI Scanner · Plagiarism</h4>
            <p>Local + optional commercial AI-likelihood scan. Similarity check with web/scholarly sources and flagged regions.</p></div>""",
            unsafe_allow_html=True,
        )

    st.markdown("##### All working modes")
    cols = st.columns(2)
    for i, (label, value) in enumerate(MODE_LABELS):
        with cols[i % 2]:
            st.markdown(f"- **{label}** (`{value}`)")

    st.info(
        "Use the **tabs across the top** for every section: Original · References · Revise (Outputs) · "
        "Response · Ref Style · Paraphrase · Proposal · Essay · Review Paper · ThesisWrite · Find Papers · "
        "Review · Submit Check · AI Scanner · Account · Support · Help. "
        "Select the working mode in the **left sidebar**, then click **Run**."
    )

# ---- Original ----
with tabs[1]:
    st.subheader("Original manuscript")
    st.caption("Load the manuscript you want to enhance, review, paraphrase, or use as context for other modes.")
    st.session_state.enhance_notes = st.text_area(
        "Optional notes for Enhance Manuscript",
        value=st.session_state.enhance_notes,
        height=80,
        placeholder="e.g. Strengthen gap statement; emphasise mechanism; target Nature-style citations…",
        key="enhance_notes_box",
    )
    up = st.file_uploader("Upload manuscript (PDF / TXT / DOCX)", type=["pdf", "txt", "docx"], key="ms_up")
    if up is not None:
        if up.name.lower().endswith(".pdf"):
            text, nimg, ncap = _load_pdf_bytes(up.read(), up.name, as_manuscript=True)
            st.success(f"Loaded PDF · {len(text):,} chars · {nimg} figure(s) · {ncap} caption(s)")
        elif up.name.lower().endswith(".docx") and mh.Document:
            doc = mh.Document(io.BytesIO(up.read()))
            text = "\n".join(p.text for p in doc.paragraphs)
            st.session_state.original_text = text
            st.success(f"Loaded DOCX · {len(text):,} chars")
        else:
            text = up.read().decode("utf-8", errors="ignore")
            st.session_state.original_text = text
            st.success(f"Loaded text · {len(text):,} chars")
    st.session_state.original_text = st.text_area(
        "Manuscript text (editable)",
        value=st.session_state.original_text,
        height=420,
        key="orig_box",
    )

# ---- Revise (Outputs) ----
with tabs[2]:
    st.subheader("Revise (Outputs)")
    st.caption("All mode results appear here after you click Run in the sidebar.")
    st.session_state.revised_text = st.text_area(
        "Revised / generated output",
        value=st.session_state.revised_text,
        height=480,
        key="rev_box",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        st.download_button(
            "Download TXT",
            data=st.session_state.revised_text or "",
            file_name="revised_manuscript.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with c2:
        if st.button("Build DOCX", use_container_width=True):
            if mh.Document is None:
                st.error("python-docx not installed")
            else:
                try:
                    out_path = Path(tempfile.gettempdir()) / "revised_manuscript.docx"
                    text = _preserve_figures(st.session_state.revised_text or "")
                    mh.create_docx_from_text(
                        text,
                        str(out_path),
                        title="Revised Manuscript",
                        images=list(st.session_state.get("manuscript_images") or []),
                    )
                    st.download_button(
                        "Download DOCX file",
                        data=out_path.read_bytes(),
                        file_name="revised_manuscript.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                except Exception as e:
                    st.error(str(e))
    with c3:
        st.caption(f"{len(st.session_state.revised_text or ''):,} characters")

# ---- Side-by-Side ----
with tabs[3]:
    st.subheader("Side-by-Side comparison")
    a, b = st.columns(2)
    with a:
        st.markdown("**Original**")
        st.text_area("o", value=st.session_state.original_text, height=480, key="side_o", label_visibility="collapsed")
    with b:
        st.markdown("**Revise (Outputs)**")
        st.text_area("r", value=st.session_state.revised_text, height=480, key="side_r", label_visibility="collapsed")

# ---- References (library) ----
with tabs[4]:
    st.subheader("📚 Reference PDF library")
    st.markdown(
        "Upload **multiple published papers (PDF)** so the app can read text, tables, and figure captions "
        "and use them to strengthen Introduction, Results & Discussion, citations, review papers, proposals, and essays. "
        "Reference **images are analysed in prose only** — they are never copied into the revised manuscript."
    )
    ref_up = st.file_uploader(
        "Add reference PDFs (multi-select)",
        type=["pdf"],
        accept_multiple_files=True,
        key="ref_up",
        help="Select several journal PDFs at once",
    )
    if ref_up:
        for f in ref_up:
            try:
                text, nimg, ncap = _load_pdf_bytes(f.read(), f.name, as_manuscript=False)
                st.success(f"Added **{f.name}** · {len(text):,} chars · {nimg} fig(s) · {ncap} caption(s)")
            except Exception as e:
                st.error(f"{f.name}: {e}")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Clear entire reference library", type="secondary"):
            st.session_state.reference_papers = []
            st.rerun()
    with c2:
        st.metric("Papers in library", len(st.session_state.reference_papers or []))

    papers = st.session_state.reference_papers or []
    if not papers:
        st.info("No reference PDFs yet. Upload above to build your library.")
    for i, p in enumerate(papers):
        with st.expander(f"{i+1}. {p.get('filename') or p.get('title')}", expanded=False):
            st.caption(
                f"{len(p.get('text') or ''):,} chars · "
                f"{len(p.get('images') or [])} images · "
                f"{len(p.get('captions') or [])} captions"
            )
            if st.button(f"Remove #{i+1}", key=f"rm_ref_{i}"):
                st.session_state.reference_papers.pop(i)
                st.rerun()
            st.text((p.get("text") or "")[:4000])

# ---- Response Letter ----
with tabs[5]:
    st.subheader("Peer-review response letter")
    st.caption("Paste editor and reviewer comments, load the manuscript on Original, set mode = Peer-review Response, then Run.")
    st.session_state.reviews_text = st.text_area(
        "Editor + reviewer comments",
        value=st.session_state.reviews_text,
        height=260,
        key="reviews_box",
    )

# ---- Ref Style ----
with tabs[6]:
    st.subheader("Reference style / journal format")
    st.write(f"**Citation style:** {citation}")
    st.write(f"**Journal template:** {journal}")
    st.caption("Change style/template in the sidebar Advanced options. Set mode = Ref Style / Journal, then Run.")

# ---- Paraphrase ----
with tabs[7]:
    st.subheader("Deep professional paraphrase")
    st.session_state.para_notes = st.text_area(
        "Focus notes (optional)",
        value=st.session_state.para_notes,
        height=100,
        key="para_notes_box",
    )
    st.caption("Mode = Deep Paraphrase · human academic tone only.")

# ---- Proposal ----
with tabs[8]:
    st.subheader("Research proposal (grant)")
    st.session_state.prop_notes = st.text_area(
        "Aims, agency, duration, budget notes",
        value=st.session_state.prop_notes,
        height=140,
        key="prop_notes_box",
        placeholder="Agency / call:\nDuration:\nAims:\n…",
    )
    st.caption("Uses notes + manuscript + reference library. Mode = Research Proposal.")

# ---- Essay ----
with tabs[9]:
    st.subheader("Academic essay writer")
    st.session_state.essay_notes = st.text_area(
        "Essay prompt / assignment brief",
        value=st.session_state.essay_notes,
        height=140,
        key="essay_notes_box",
    )
    st.caption("Mode = Essay Writer. Enable web research if needed.")

# ---- Review Paper ----
with tabs[10]:
    st.subheader("Review paper (from journals)")
    st.session_state.rp_notes = st.text_area(
        "Scope / title / structure notes",
        value=st.session_state.rp_notes,
        height=120,
        key="rp_notes_box",
    )
    st.caption("Upload journal PDFs in **References** first. Mode = Review Paper.")

# ---- ThesisWrite ----
with tabs[11]:
    st.subheader("ThesisWrite (PhD)")
    st.session_state.thesis_notes = st.text_area(
        "Thesis notes / instructions",
        value=st.session_state.thesis_notes,
        height=150,
        key="thesis_notes_box",
        placeholder="Title, aims, methods outline, chapter focus…",
    )
    chapter = st.selectbox(
        "Expand chapter (optional after first full draft)",
        [
            "",
            "Chapter 1 Introduction",
            "Chapter 2 Literature Review",
            "Chapter 3 Methods",
            "Chapter 4 Results and Discussion",
            "Chapter 5 Conclusions",
        ],
    )
    st.session_state.thesis_expand_notes = st.text_area(
        "Expansion instructions",
        value=st.session_state.thesis_expand_notes,
        height=80,
        key="thesis_expand_box",
    )
    st.caption("Mode = ThesisWrite (PhD). Chapter 4 is combined Results and Discussion.")

# ---- Find Papers ----
with tabs[12]:
    st.subheader("Find related papers")
    st.session_state.fp_notes = st.text_area(
        "Research topic / notes / keywords",
        value=st.session_state.fp_notes,
        height=120,
        key="fp_notes_box",
        placeholder="Title / keywords / abstract-like notes…",
    )
    prefer_oa = st.checkbox("Prefer open access", value=True)
    max_results = st.slider("Max results", 10, 100, 50)
    st.caption("Mode = Find Related Papers · OpenAlex + Semantic Scholar with match %.")

# ---- Review ----
with tabs[13]:
    st.subheader("Critical review report")
    st.caption(
        "Mode = Critical Review. Produces a professor-level peer-review report of the loaded manuscript. "
        "Then switch mode to **Revise from Review** to apply it."
    )
    st.info("Output is written to the **Revise (Outputs)** tab after Run.")

# ---- Submit Check ----
with tabs[14]:
    st.subheader("Submission checklist")
    st.write(f"Journal template: **{journal}** · Citation: **{citation}**")
    st.caption("Mode = Submission Checklist.")

# ---- AI Scanner ----
with tabs[15]:
    st.subheader("AI Scanner")
    st.caption("Local heuristics + optional LLM review + commercial detectors when keys are configured.")
    scan_src = st.radio("Source", ["Revised", "Original", "Pasted"], horizontal=True)
    pasted = st.text_area("Paste text (optional)", height=100, key="scan_paste")
    c1, c2, c3 = st.columns(3)
    do_local = c1.button("Local scan", use_container_width=True)
    do_llm = c2.button("AI-powered scan", use_container_width=True)
    do_comm = c3.button("Commercial scan", use_container_width=True)

    def _scan_text():
        if scan_src == "Revised":
            return st.session_state.revised_text or ""
        if scan_src == "Original":
            return st.session_state.original_text or ""
        return pasted or ""

    if do_local or do_llm or do_comm:
        content = _scan_text()
        if len(content.strip()) < 50:
            st.warning("Not enough text to scan.")
        else:
            report = ""
            try:
                report = mh.run_ai_scanner(content)
            except Exception as e:
                report = f"Local scan error: {e}"
            if do_llm and api_key:
                try:
                    client = _make_client(api_key, base_url, provider)
                    sample = content[:12000]
                    prompt = (
                        "You are an academic integrity analyst. Assess AI-likelihood signals. "
                        "Give Low/Medium/High/Very high with a 0–100 score, main reasons, "
                        "flagged passages, and caveats. Not proof of authorship.\n\nTEXT:\n" + sample
                    )
                    llm_part = _chat(
                        client, model,
                        "You are a careful academic integrity analyst.",
                        prompt, temperature=0.3, max_tokens=1500,
                    )
                    report += "\n\n" + "=" * 50 + "\nAI-ASSISTED ANALYSIS\n" + "=" * 50 + "\n\n" + llm_part
                except Exception as e:
                    report += f"\n\nAI-powered analysis failed: {e}"
            if do_comm:
                try:
                    if hasattr(mh, "run_commercial_ai_scans"):
                        report += "\n\n" + str(mh.run_commercial_ai_scans(content))
                    else:
                        report += "\n\nCommercial scanners not available in this build."
                except Exception as e:
                    report += f"\n\nCommercial scan failed: {e}"
            st.session_state.ai_scan_report = report
    st.text_area("Scan report", value=st.session_state.ai_scan_report, height=400, key="scan_rep")

# ---- Billing ----
with tabs[16]:
    st.subheader("Billing & subscription")
    ent = user.get("entitlement") or {}
    st.markdown(f"**Status:** {ent.get('message', '—')}")
    st.markdown("##### Plans")
    for key in ("trial", "pro", "institutional"):
        p = SUBSCRIPTION_PLANS[key]
        st.markdown(f"- **{p['label']}** — {p['price']}  \n  {p['desc']}")

    links = _payment_links()
    st.markdown("##### Pay online")
    st.caption(
        "Recommended for Nigeria/Africa: **Paystack**. International cards: **Stripe**. "
        "Create Payment Links in your dashboard, then set them as environment variables on Render."
    )
    cols = st.columns(2)
    with cols[0]:
        st.markdown("**Paystack**")
        if links["paystack_pro"]:
            st.link_button("Pay Pro (Paystack)", links["paystack_pro"], use_container_width=True)
        else:
            st.info("Set env `MH_PAYSTACK_PRO_LINK` to your Paystack Payment Link.")
        if links["paystack_inst"]:
            st.link_button("Pay Institutional (Paystack)", links["paystack_inst"], use_container_width=True)
    with cols[1]:
        st.markdown("**Stripe**")
        if links["stripe_pro"]:
            st.link_button("Pay Pro (Stripe)", links["stripe_pro"], use_container_width=True)
        else:
            st.info("Set env `MH_STRIPE_PRO_LINK` to your Stripe Payment Link.")
        if links["stripe_inst"]:
            st.link_button("Pay Institutional (Stripe)", links["stripe_inst"], use_container_width=True)

    st.markdown("##### After payment")
    st.markdown(
        f"1. Complete payment with the link above.  \n"
        f"2. Email proof / reference to **{links['contact_email']}** or WhatsApp **{links['contact_phone']}** "
        f"with your **username**.  \n"
        f"3. Admin activates your plan (or use the verification box below if enabled)."
    )

    with st.form("manual_ref_form"):
        st.caption("Optional: paste Paystack/Stripe reference for admin review")
        pref = st.text_input("Payment reference")
        note = st.text_input("Note (optional)")
        sub_ref = st.form_submit_button("Submit reference")
    if sub_ref and pref.strip():
        users = _load_users()
        rec = users.get(user["username"]) or {}
        rec["pending_payment_ref"] = pref.strip()[:120]
        rec["pending_payment_note"] = (note or "")[:200]
        rec["pending_payment_at"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        users[user["username"]] = rec
        _save_users(users)
        st.success("Reference saved. We will activate your plan after confirmation.")

    # Admin tools
    if (user.get("role") or "").lower() == "admin":
        st.markdown("---")
        st.markdown("##### Admin — activate subscriber")
        users = _load_users()
        pending = [
            (uname, r) for uname, r in users.items()
            if r.get("pending_payment_ref")
        ]
        if pending:
            st.write("Pending payment references:")
            for uname, r in pending:
                st.caption(f"{uname}: {r.get('pending_payment_ref')} — {r.get('pending_payment_note', '')}")
        with st.form("admin_activate"):
            target = st.text_input("Username to activate")
            plan = st.selectbox("Plan", ["pro", "institutional"])
            days = st.number_input("Days valid", min_value=1, max_value=3660, value=30)
            act_note = st.text_input("Note", value="manual activation")
            go = st.form_submit_button("Activate subscription")
        if go and target.strip():
            ok = _activate_subscription(target.strip().lower(), plan, int(days), act_note)
            if ok:
                users = _load_users()
                if target.strip().lower() in users:
                    users[target.strip().lower()].pop("pending_payment_ref", None)
                    _save_users(users)
                st.success(f"Activated {target} → {plan} for {days} days.")
            else:
                st.error("User not found.")

# ---- Account ----
with tabs[17]:
    st.subheader("Account")
    st.write(f"**Username:** {user.get('username')}")
    st.write(f"**Name:** {user.get('name')}")
    st.write(f"**Email:** {user.get('email') or '—'}")
    st.write(f"**Role:** {user.get('role')}")
    st.write(f"**Plan:** {user.get('plan') or '—'}")
    st.write(f"**Access:** {(user.get('entitlement') or {}).get('message', '—')}")
    st.markdown("##### Change password")
    with st.form("pw_form"):
        old_p = st.text_input("Current password", type="password")
        new_p = st.text_input("New password (min 6)", type="password")
        new_p2 = st.text_input("Confirm new password", type="password")
        save_pw = st.form_submit_button("Update password")
    if save_pw:
        users = _load_users()
        rec = users.get(user["username"])
        if not rec or not _verify_password(old_p or "", rec.get("password", "")):
            st.error("Current password incorrect.")
        elif len(new_p or "") < 6:
            st.error("New password too short.")
        elif new_p != new_p2:
            st.error("New passwords do not match.")
        else:
            rec["password"] = _hash_password(new_p)
            users[user["username"]] = rec
            _save_users(users)
            st.success("Password updated.")

# ---- Support ----
with tabs[18]:
    st.subheader("Support — demos, licences, help")
    st.markdown(
        """
**Barkingwood Integrated Ltd (BIL)**

- **Email:** barkingwoodintegratedltd@gmail.com  
- **Phone / WhatsApp:** +2347086394285 · 07086394285 · 07080978517  
- Contact for demos, institutional licences, and support  

Powered by Barkingwood Integrated Ltd (BIL) · © 2026 Barkingwood Integrated Ltd. All rights reserved.
"""
    )

# ---- Help ----
with tabs[19]:
    st.subheader("Help / User guide")
    guide = getattr(mh, "HELP_GUIDE", None)
    if isinstance(guide, dict):
        qs = guide.get("quick_start") or []
        if qs:
            st.markdown("##### Quick start")
            for line in qs:
                st.markdown(f"- {line}")
        for section in guide.get("modes", []) or []:
            with st.expander(section.get("name", "Mode")):
                st.write(section.get("how", ""))
                st.caption(section.get("needs_llm", ""))
                st.caption(section.get("tips", ""))
        for section in guide.get("sections", []) or []:
            with st.expander(section.get("title", "Section")):
                st.write(section.get("body", ""))
    else:
        st.markdown(
            """
1. **Original** — upload manuscript (PDF preferred for figures).  
2. **References** — upload multiple reference PDFs (library).  
3. Choose a **Working mode** in the left sidebar.  
4. Set provider, intensity, dual-model, humanizer options.  
5. Click **Run**. Results → **Revise (Outputs)**.  
6. **AI Scanner** / **Plagiarism Check** for integrity tools.  
7. Export TXT or DOCX (original figures retained when loaded from PDF).
"""
        )

# ---------------------------------------------------------------------------
# RUN dispatcher
# ---------------------------------------------------------------------------
def _build_system_prompt(mode: str) -> str:
    base = getattr(mh, "SYSTEM_PROMPT", "You are a senior academic editor.")
    intensity_map = getattr(mh, "INTENSITY_INSTRUCTIONS", {})
    intens = intensity_map.get(intensity, intensity_map.get("Deep", ""))
    system = base + "\n\n=== INTENSITY ===\n" + intens
    if getattr(mh, "_HUMANIZER_AVAILABLE", False) and hasattr(mh, "build_humanization_prompt_addendum"):
        try:
            system += mh.build_humanization_prompt_addendum(humanize_level)
        except Exception:
            pass
    mode_systems = {
        "Response": getattr(mh, "RESPONSE_LETTER_SYSTEM", base),
        "Paraphrase": getattr(mh, "PARAPHRASE_SYSTEM", base),
        "Proposal": getattr(mh, "PROPOSAL_SYSTEM", base),
        "Essay": getattr(mh, "ESSAY_SYSTEM", base),
        "ThesisWrite": getattr(mh, "THESIS_SYSTEM", base),
        "ReviewPaper": getattr(mh, "REVIEW_PAPER_SYSTEM", getattr(mh, "SYSTEM_PROMPT", base)),
        "Review": getattr(mh, "REVIEW_SYSTEM", base),
        "ReviseFromReview": getattr(mh, "REVISE_FROM_REVIEW_SYSTEM", base),
        "RefStyle": getattr(mh, "REFERENCE_FORMAT_SYSTEM", base),
    }
    if mode in mode_systems:
        system = mode_systems[mode]
        if getattr(mh, "_HUMANIZER_AVAILABLE", False) and hasattr(mh, "build_humanization_prompt_addendum"):
            try:
                system += mh.build_humanization_prompt_addendum(humanize_level)
            except Exception:
                pass
    return system


def _run_mode(mode: str):
    log = []
    original = st.session_state.original_text or ""
    refs = st.session_state.reference_papers or []

    if mode == "Plagiarism":
        log.append("Plagiarism / similarity scan…")
        try:
            report = mh.analyze_plagiarism(
                original,
                refs,
                ngram_n=8,
                web_scan=True,
                scholarly_scan=scholarly,
                search_provider=search_provider,
                search_api_key=search_key,
                searxng_url="",
            )
            text = mh.format_plagiarism_report(report) if hasattr(mh, "format_plagiarism_report") else str(report)
        except TypeError:
            report = mh.analyze_plagiarism(original, refs)
            text = mh.format_plagiarism_report(report) if hasattr(mh, "format_plagiarism_report") else str(report)
        return _sanitize(text), log

    if mode == "FindPapers":
        topic = (st.session_state.get("fp_notes") or original or "")[:2000]
        log.append("Searching related papers…")
        if hasattr(mh, "search_related_papers"):
            report = mh.search_related_papers(topic, max_results=max_results, prefer_oa=prefer_oa)
        else:
            report = "Find-papers helper not available in this build."
        return _sanitize(str(report)), log

    if mode == "SubmitCheck":
        log.append("Submission checklist…")
        if hasattr(mh, "generate_submission_checklist"):
            report = mh.generate_submission_checklist(original, journal, citation)
        else:
            report = (
                f"Submission checklist for {journal}\nCitation style: {citation}\n\n"
                "Verify author guidelines on the journal site before submission."
            )
        return _sanitize(str(report)), log

    no_key = provider == "Ollama (Local)" or "ollama" in (base_url or "").lower()
    if not api_key and not no_key:
        return (
            "API key required for this mode (or select Ollama Local).\n"
            "You can still use Plagiarism Check, Find Related Papers, and free web research options.",
            log,
        )

    client = _make_client(api_key, base_url, provider)
    sec_client = None
    if dual_mode != "Primary only" and sec_key:
        try:
            sec_client = _make_client(sec_key, sec_base, sec_provider)
        except Exception:
            sec_client = None

    system = _build_system_prompt(mode)
    parts = [
        f"Intensity: {intensity}",
        f"Citation style: {citation}",
        f"Journal template: {journal}",
    ]
    if grammar:
        parts.append("STRICT: thorough grammar and technical language correction.")
    if web_research and hasattr(mh, "perform_web_research"):
        log.append("Web research…")
        try:
            web_text = mh.perform_web_research(
                original or (st.session_state.get("fp_notes") or ""),
                max_results=int(web_max),
                manual_queries="",
                provider=search_provider,
                search_api_key=search_key,
                searxng_url="",
                scholarly=scholarly,
            )
            parts.append("=== WEB RESEARCH ===\n" + web_text)
        except Exception as e:
            parts.append(f"[Web research failed: {e}]")

    if refs:
        parts.append("=== REFERENCE PAPERS (LIBRARY) ===")
        for i, p in enumerate(refs[:12], 1):
            body = (p.get("text") or "")[: int(max_ref_chars)]
            parts.append(f"--- REF {i}: {p.get('filename')} ---\n{body}")

    if mode == "Manuscript":
        parts.append("=== ORIGINAL MANUSCRIPT ===\n" + original)
        enh = st.session_state.get("enhance_notes") or ""
        if enh.strip():
            parts.append("=== AUTHOR NOTES ===\n" + enh)
        parts.append(
            "Return the FULL revised manuscript end-to-end. Retain original [FIGURE n] markers and tables. "
            "Human academic tone only. No meta-commentary."
        )
    elif mode == "Response":
        parts.append("=== MANUSCRIPT ===\n" + original[:200000])
        parts.append("=== REVIEWER / EDITOR COMMENTS ===\n" + (st.session_state.reviews_text or ""))
        parts.append("Write a complete peer-review response letter.")
    elif mode == "Paraphrase":
        parts.append(original)
        pn = st.session_state.get("para_notes") or ""
        if pn.strip():
            parts.append("Focus: " + pn)
        parts.append("Deep professional paraphrase. Human academic tone only.")
    elif mode == "Proposal":
        parts.append("Notes:\n" + (st.session_state.get("prop_notes") or ""))
        parts.append("Manuscript context:\n" + original[:100000])
        parts.append("Produce a full grant-style research proposal.")
    elif mode == "Essay":
        parts.append("Assignment / notes:\n" + (st.session_state.get("essay_notes") or ""))
        parts.append("Source material:\n" + original[:100000])
        parts.append("Write a complete academic essay.")
    elif mode == "ThesisWrite":
        parts.append("Thesis notes:\n" + (st.session_state.get("thesis_notes") or ""))
        exp = st.session_state.get("thesis_expand_notes") or ""
        if chapter:
            parts.append(f"Focus expansion on: {chapter}\n{exp}")
        parts.append("Manuscript / data context:\n" + original[:150000])
        parts.append(
            "Produce a complete PhD-level thesis. Chapter 4 must be combined Results and Discussion. "
            "Do not invent data or citations."
        )
    elif mode == "ReviewPaper":
        parts.append("Scope notes:\n" + (st.session_state.get("rp_notes") or ""))
        parts.append("Write a comprehensive review paper from the reference PDFs.")
    elif mode == "Review":
        parts.append("=== MANUSCRIPT TO REVIEW ===\n" + original)
        parts.append("Write a critical peer-review report as a professor with ~80 years experience.")
    elif mode == "ReviseFromReview":
        parts.append("=== ORIGINAL MANUSCRIPT ===\n" + original)
        parts.append("=== CRITICAL REVIEW ===\n" + (st.session_state.revised_text or "")[:200000])
        parts.append("Revise the manuscript to address the review. Full text. Retain figures/tables.")
    elif mode == "RefStyle":
        parts.append(original)
        parts.append(f"Reformat citations and references to {citation} for {journal}.")
    else:
        parts.append(original)

    user_content = "\n\n".join(parts)
    log.append(f"Calling {provider} / {model} (dual={dual_mode})…")

    try:
        out = _dual_chat(
            client, model, system, user_content,
            dual_mode, sec_client, sec_model, temperature=0.42,
        )
    except Exception as e:
        return f"LLM error: {e}\n\n{traceback.format_exc()}", log

    if multipass and out and len(out) > 200 and mode in (
        "Manuscript", "Paraphrase", "ThesisWrite", "ReviewPaper", "Essay", "Proposal", "ReviseFromReview"
    ):
        try:
            n = max(2, min(8, int(n_passes)))
        except Exception:
            n = 3
        pass_system = (
            "You are an erudite professor with ~80 years of research experience. "
            "Polish for academic quality: rephrase, vary rhythm, remove stock AI phrases, "
            "keep formal register. Preserve claims, numbers, citations, [FIGURE n] markers, tables. "
            "Return only the polished text."
        )
        for p in range(2, n + 1):
            log.append(f"Multi-pass {p}/{n}…")
            try:
                polished = _chat(client, model, pass_system, out[:400000], temperature=0.4)
                if polished and len(polished) > len(out) * 0.5:
                    out = polished
            except Exception:
                break

    log.append("Humanizer engine…")
    out = _apply_humanizer(
        out, client=client, model=model, level=humanize_level,
        enable_refine=enable_refine, n_passes=int(n_passes),
    )
    out = _preserve_figures(out)
    out = _sanitize(out)
    log.append("Done.")
    return out, log


if run_btn:
    with st.spinner("Processing… this can take several minutes for long manuscripts."):
        try:
            result, log = _run_mode(mode_choice)
            st.session_state.revised_text = result
            st.session_state.processing_log = "\n".join(log)
            st.success("Finished — open the **Revise (Outputs)** tab.")
            st.rerun()
        except Exception as e:
            st.error(f"Failed: {e}")
            st.code(traceback.format_exc())

if st.session_state.processing_log:
    with st.expander("Last run log"):
        st.text(st.session_state.processing_log)

st.markdown(
    f'<p class="mh-footer">Manuscript Humanizer {APP_VERSION} · Powered by Barkingwood Integrated Ltd (BIL) · '
    f'© 2026 Barkingwood Integrated Ltd. All rights reserved.</p>',
    unsafe_allow_html=True,
)
