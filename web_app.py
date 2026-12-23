#!/usr/bin/env python3
"""
Manuscript Humanizer — Web Edition
Carbon-copy web UI of the Windows desktop app (v4.04+).
All working modes, tabs, dual-model, AI Scanner, and humanizer settings.
Run:  streamlit run web_app.py
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import traceback
from pathlib import Path

import streamlit as st

# ---------------------------------------------------------------------------
# Path / import desktop backend
# ---------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

# Load .env if present
_env = APP_DIR / ".env"
if _env.is_file():
    for line in _env.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

# ---------------------------------------------------------------------------
# Headless stubs — customtkinter/tkinter are desktop-only and are NOT installed
# on Render. Stub them before importing manuscript_humanizer so the shared
# backend loads cleanly for Streamlit.
# ---------------------------------------------------------------------------
def _install_gui_stubs():
    import types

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

            ctk.CTk = _Dummy
            ctk.CTkFrame = _Dummy
            ctk.CTkLabel = _Dummy
            ctk.CTkButton = _Dummy
            ctk.CTkEntry = _Dummy
            ctk.CTkTextbox = _Dummy
            ctk.CTkOptionMenu = _Dummy
            ctk.CTkCheckBox = _Dummy
            ctk.CTkRadioButton = _Dummy
            ctk.CTkScrollableFrame = _Dummy
            ctk.CTkTabview = _Dummy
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
            tk.StringVar = lambda *a, **k: types.SimpleNamespace(get=lambda: "", set=lambda *a, **k: None)
            tk.BooleanVar = lambda *a, **k: types.SimpleNamespace(get=lambda: False, set=lambda *a, **k: None)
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
# Page config + dark theme (match desktop)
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
    .stTextArea textarea, .stTextInput input, .stSelectbox div[data-baseweb] {
        background-color: #21262d !important; color: #e6edf3 !important;
        border: 1px solid #30363d !important;
    }
    div[data-testid="stMetricValue"] { color: #e6edf3; }
    .block-container { padding-top: 1.2rem; }
    .mh-banner {
        background: #161b22; border: 1px solid #30363d; border-radius: 10px;
        padding: 1rem 1.25rem; margin-bottom: 1rem;
    }
    .mh-kicker { color: #238636; font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; }
    .mh-footer { color: #8b949e; font-size: 0.8rem; margin-top: 2rem; text-align: center; }
</style>
""",
    unsafe_allow_html=True,
)

APP_VERSION = getattr(mh, "APP_VERSION", "4.04.0")
APP_NAME = getattr(mh, "APP_NAME", "Manuscript Humanizer & Rebuilder")

# ---------------------------------------------------------------------------
# Session state defaults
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
        "last_mode": "Manuscript",
        "processing_log": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


_init_state()

# ---------------------------------------------------------------------------
# Helpers — clients & LLM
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
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    resp = client.chat.completions.create(
        model=model or mh.DEFAULT_MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def _dual_chat(
    primary_client,
    primary_model: str,
    system: str,
    user,
    dual_mode: str,
    sec_client,
    sec_model: str,
    temperature: float = 0.42,
) -> str:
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
        return (
            "=== PRIMARY MODEL ===\n\n"
            + primary
            + "\n\n=== SECOND MODEL ===\n\n"
            + second
        )
    return primary


def _apply_humanizer(text: str, client=None, model: str = None, level: str = "Moderate", enable_refine: bool = True, n_passes: int = 3) -> str:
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
            if hasattr(mh, "humanize_pipeline_v2"):
                out = mh.humanize_pipeline_v2(
                    working,
                    client=client if refine else None,
                    model=model if refine else None,
                    level=level,
                    enable_refine=refine,
                )
                working = out[0] if isinstance(out, tuple) else out
            else:
                out = mh.humanize_pipeline(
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
            if mh.fitz:
                doc = mh.fitz.open(path)
                texts = []
                for page in doc:
                    texts.append(page.get_text())
                result["text"] = "\n".join(texts)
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
# SIDEBAR — full left panel (providers, dual, intensity, modes, licence)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"### 📘 {APP_NAME}")
    st.caption(f"Web Edition · v{APP_VERSION}")
    st.markdown("---")
    st.markdown("**WORKSPACE**")
    st.caption("Load manuscript → Select mode → Run")

    st.markdown("#### AI PROVIDER")
    providers = list(getattr(mh, "PROVIDERS", {}).keys()) or ["DeepSeek", "OpenRouter", "Ollama (Local)"]
    default_prov = getattr(mh, "PRELOADED_PROVIDER_DEFAULTS", {}).get("provider", "DeepSeek")
    if default_prov not in providers:
        default_prov = providers[0]
    provider = st.selectbox("Provider", providers, index=providers.index(default_prov) if default_prov in providers else 0)
    prov_info = mh.PROVIDERS.get(provider, {})
    st.caption(prov_info.get("note", ""))

    pre_key = getattr(mh, "PRELOADED_PROVIDER_DEFAULTS", {}).get("api_key", "")
    api_key = st.text_input("AI API Key (optional)", value=pre_key, type="password")
    base_url = st.text_input("Base URL", value=prov_info.get("base_url") or mh.DEFAULT_BASE_URL)
    model = st.text_input("Model", value=prov_info.get("default_model") or mh.DEFAULT_MODEL)

    st.markdown("#### SECOND MODEL")
    dual_mode = st.selectbox("Dual mode", ["Primary only", "Draft + review", "Show both"], index=0)
    sec_defaults = getattr(mh, "SECONDARY_DEFAULTS", {})
    sec_provider = st.selectbox("Second provider", providers, index=providers.index("OpenRouter") if "OpenRouter" in providers else 0)
    sec_key = st.text_input("Second API key", value=sec_defaults.get("api_key", ""), type="password")
    sec_base = st.text_input("Second base URL", value=sec_defaults.get("base_url", "https://openrouter.ai/api/v1"))
    sec_model = st.text_input("Second model", value=sec_defaults.get("model", "openai/gpt-4o-mini"))

    st.markdown("#### REWRITE INTENSITY")
    intensity = st.radio("Intensity", ["Light", "Moderate", "Deep"], index=2, horizontal=True)
    multipass = st.checkbox("Multi-pass rewrite", value=True)
    n_passes = st.selectbox("Passes", ["2", "3", "4", "5", "6", "7", "8"], index=2)
    humanize_level = st.selectbox("Style polish", ["Light", "Moderate", "Aggressive"], index=1)
    enable_refine = st.checkbox("Extra style refine", value=True)

    st.markdown("#### ADVANCED OPTIONS")
    citation_styles = getattr(mh, "CITATION_STYLES", ["APA 7th", "Nature", "IEEE"])
    journals = getattr(mh, "JOURNAL_TEMPLATES", ["None (generic academic)"])
    citation = st.selectbox("Citation style", citation_styles, index=citation_styles.index("Nature") if "Nature" in citation_styles else 0)
    journal = st.selectbox("Journal / publisher template", journals, index=0)
    grammar = st.checkbox("Strict grammar & technical fix", value=True)
    web_research = st.checkbox("Web research", value=False)
    scholarly = st.checkbox("Scholarly search (OpenAlex / Semantic Scholar)", value=True)
    search_providers = ["DuckDuckGo", "All free providers", "Wikipedia", "arXiv", "Crossref", "PubMed", "Tavily", "Serper", "SearXNG"]
    search_provider = st.selectbox("Search provider", search_providers, index=0)
    search_key = st.text_input("Search API key (Tavily/Serper)", value="", type="password")
    web_max = st.number_input("Max web results", min_value=4, max_value=25, value=12)
    max_ref_chars = st.number_input("Max chars per reference", min_value=8000, max_value=400000, value=400000, step=1000)

    st.markdown("#### WORKING MODE")
    mode_labels = [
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
    mode_choice = st.radio(
        "Mode",
        options=[m[1] for m in mode_labels],
        format_func=lambda x: next(l for l, v in mode_labels if v == x),
        index=0,
    )
    st.session_state.last_mode = mode_choice

    st.markdown("---")
    run_btn = st.button("▶  Run  ·  Enhance / Research", type="primary", use_container_width=True)

# ---------------------------------------------------------------------------
# MAIN — tabs (carbon copy of desktop tabview)
# ---------------------------------------------------------------------------
tabs = st.tabs([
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
    "Support",
    "Help",
])

# ---- Home ----
with tabs[0]:
    st.markdown(
        f"""
<div class="mh-banner">
  <div class="mh-kicker">MANUSCRIPT HUMANIZER · WEB</div>
  <h2 style="margin:0.25rem 0 0.5rem 0;">📘 Academic writing, organised for serious work</h2>
  <p style="color:#8b949e;margin:0;">Review manuscripts, revise for submission, find papers, check similarity, and export polished drafts — in a controlled academic voice. Full parity with the Windows desktop build.</p>
</div>
""",
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**📄 START — Open manuscript**")
        st.caption("Load PDF, DOCX, or TXT on the Original tab. PDF preferred when figures matter.")
        st.markdown("**🔍 RESEARCH — Find related papers**")
        st.caption("Match notes to OpenAlex and Semantic Scholar. See match %, add references.")
        st.markdown("**❓ SUPPORT — Documentation**")
        st.caption("Mode-by-mode guide on the Help tab.")
    with c2:
        st.markdown("**★ RECOMMENDED — Review → Revise**")
        st.caption("Run Critical Review, then Revise from Review at Deep intensity.")
        st.markdown("**🎓 THESIS — ThesisWrite (PhD)**")
        st.caption("Generate a PhD-level thesis from notes; expand chapters iteratively.")
        st.markdown("**📞 CONTACT — Support**")
        st.caption("Demos, institutional licences — see Support tab.")
    st.info(
        "Modules: Enhance · Review · Revise (Outputs) · Essay · Proposal · Paraphrase · "
        "Response · Ref Style · Plagiarism · Find Papers · Submit Check · AI Scanner · ThesisWrite"
    )

# ---- Original ----
with tabs[1]:
    st.subheader("Original manuscript")
    notes = st.text_area(
        "Optional notes for Enhance Manuscript",
        height=80,
        placeholder="Optional — strengthen gap statement; emphasize mechanism; target journal style…",
        key="enhance_notes",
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
        "Manuscript text",
        value=st.session_state.original_text,
        height=420,
        key="orig_box",
    )

# ---- Revise (Outputs) ----
with tabs[2]:
    st.subheader("Revise (Outputs)")
    st.session_state.revised_text = st.text_area(
        "Revised output",
        value=st.session_state.revised_text,
        height=480,
        key="rev_box",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Download TXT"):
            st.download_button(
                "Save revised_manuscript.txt",
                data=st.session_state.revised_text or "",
                file_name="revised_manuscript.txt",
                mime="text/plain",
            )
    with c2:
        if st.button("Build DOCX"):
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
                        "Download DOCX",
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
    st.subheader("Side-by-Side")
    a, b = st.columns(2)
    with a:
        st.markdown("**Original**")
        st.text_area("o", value=st.session_state.original_text, height=450, key="side_o", label_visibility="collapsed")
    with b:
        st.markdown("**Revise (Outputs)**")
        st.text_area("r", value=st.session_state.revised_text, height=450, key="side_r", label_visibility="collapsed")

# ---- References ----
with tabs[4]:
    st.subheader("Reference papers")
    ref_up = st.file_uploader("Add reference PDFs", type=["pdf"], accept_multiple_files=True, key="ref_up")
    if ref_up:
        for f in ref_up:
            try:
                text, nimg, ncap = _load_pdf_bytes(f.read(), f.name, as_manuscript=False)
                st.success(f"Added {f.name} · {len(text):,} chars · {nimg} fig(s)")
            except Exception as e:
                st.error(f"{f.name}: {e}")
    if st.button("Clear all references"):
        st.session_state.reference_papers = []
        st.rerun()
    papers = st.session_state.reference_papers or []
    st.write(f"**{len(papers)} reference(s) loaded**")
    for i, p in enumerate(papers):
        with st.expander(f"{i+1}. {p.get('filename') or p.get('title')}"):
            st.caption(f"{len(p.get('text') or ''):,} chars · {len(p.get('images') or [])} images")
            st.text((p.get("text") or "")[:3000])

# ---- Response Letter ----
with tabs[5]:
    st.subheader("Peer-review response letter")
    st.session_state.reviews_text = st.text_area(
        "Paste editor + reviewer comments",
        value=st.session_state.reviews_text,
        height=220,
        key="reviews_box",
    )
    st.caption("Select mode = Peer-review Response in the sidebar, then Run.")

# ---- Ref Style ----
with tabs[6]:
    st.subheader("Reference style / journal format")
    st.write(f"Citation style: **{citation}**")
    st.write(f"Journal template: **{journal}**")
    st.caption("Select mode = Ref Style / Journal, then Run to reformat the manuscript.")

# ---- Paraphrase ----
with tabs[7]:
    st.subheader("Deep professional paraphrase")
    para_notes = st.text_area("Focus notes (optional)", height=80, key="para_notes")
    st.caption("Select mode = Deep Paraphrase, then Run. Strict human academic tone.")

# ---- Proposal ----
with tabs[8]:
    st.subheader("Research proposal (grant)")
    prop_notes = st.text_area(
        "Aims, agency, duration, budget notes",
        height=120,
        key="prop_notes",
        placeholder="Agency: …\nDuration: …\nAims: …",
    )
    st.caption("Select mode = Research Proposal, then Run. Uses notes + manuscript + references.")

# ---- Essay ----
with tabs[9]:
    st.subheader("Academic essay writer")
    essay_notes = st.text_area("Essay prompt / assignment notes", height=120, key="essay_notes")
    st.caption("Select mode = Essay Writer, then Run.")

# ---- Review Paper ----
with tabs[10]:
    st.subheader("Review paper (from journals)")
    rp_notes = st.text_area("Review paper notes / scope", height=100, key="rp_notes")
    st.caption("Upload journal PDFs under References. Select mode = Review Paper, then Run.")

# ---- ThesisWrite ----
with tabs[11]:
    st.subheader("ThesisWrite (PhD)")
    thesis_notes = st.text_area(
        "Thesis notes / instructions",
        height=140,
        key="thesis_notes",
        placeholder="Title, aims, chapter focus, methods outline…",
    )
    chapter = st.selectbox(
        "Expand chapter (optional second step)",
        ["", "Chapter 1 Introduction", "Chapter 2 Literature Review", "Chapter 3 Methods",
         "Chapter 4 Results and Discussion", "Chapter 5 Conclusions"],
        index=0,
    )
    expand_notes = st.text_area("Expansion instructions", height=80, key="thesis_expand_notes")
    st.caption("Select mode = ThesisWrite (PhD), then Run. Combined Results and Discussion chapter.")

# ---- Find Papers ----
with tabs[12]:
    st.subheader("Find related papers")
    fp_notes = st.text_area(
        "Research topic / notes / keywords",
        height=100,
        key="fp_notes",
        placeholder="Title / keywords / topic…",
    )
    prefer_oa = st.checkbox("Prefer open access", value=True)
    max_results = st.slider("Max results", 10, 100, 50)
    st.caption("Select mode = Find Related Papers, then Run.")

# ---- Review ----
with tabs[13]:
    st.subheader("Critical review report")
    st.caption("Select mode = Critical Review, then Run. Output appears under Revise (Outputs).")

# ---- Submit Check ----
with tabs[14]:
    st.subheader("Submission checklist")
    st.write(f"Journal template: **{journal}**")
    st.caption("Select mode = Submission Checklist, then Run.")

# ---- AI Scanner ----
with tabs[15]:
    st.subheader("AI Scanner — local + ZeroGPT / Sapling / Copyleaks")
    scan_src = st.radio("Source", ["Revised", "Original", "Pasted"], horizontal=True)
    pasted = st.text_area("Paste text (optional)", height=100, key="scan_paste")
    c1, c2, c3 = st.columns(3)
    with c1:
        do_local = st.button("Local scan")
    with c2:
        do_llm = st.button("AI-powered scan")
    with c3:
        do_comm = st.button("Commercial scan")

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
                    llm_part = _chat(client, model, "You are a careful academic integrity analyst.", prompt, temperature=0.3, max_tokens=1500)
                    report += "\n\n" + "=" * 50 + "\nAI-ASSISTED ANALYSIS\n" + "=" * 50 + "\n\n" + llm_part
                except Exception as e:
                    report += f"\n\nAI-powered analysis failed: {e}"
            if do_comm:
                try:
                    if hasattr(mh, "run_commercial_ai_scans"):
                        report += mh.run_commercial_ai_scans(content)
                    else:
                        report += "\n\nCommercial scanners not available in this build."
                except Exception as e:
                    report += f"\n\nCommercial scan failed: {e}"
            st.session_state.ai_scan_report = report
    st.text_area("Scan report", value=st.session_state.ai_scan_report, height=400, key="scan_rep")

# ---- Support ----
with tabs[16]:
    st.subheader("Support — demos, licences, and help")
    st.markdown(
        """
**Barkingwood Integrated Ltd (BIL)**

- Email: barkingwoodintegratedltd@gmail.com  
- Phone / WhatsApp: +2347086394285 | 07086394285 | 07080978517  
- Contact for demos, institutional licences, and support  

Powered by Barkingwood Integrated Ltd (BIL) · © 2026 Barkingwood Integrated Ltd. All rights reserved.
"""
    )

# ---- Help ----
with tabs[17]:
    st.subheader("Help / User guide")
    guide = getattr(mh, "HELP_GUIDE", None)
    if isinstance(guide, dict):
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
1. Upload your manuscript on **Original** (PDF preferred for figures).  
2. Add reference PDFs on **References**.  
3. Choose a **Working mode** in the sidebar.  
4. Set provider, intensity, dual-model, and humanizer options.  
5. Click **Run**. Results appear under **Revise (Outputs)**.  
6. Use **AI Scanner** for local / commercial AI-likelihood reports.  
7. Export TXT or DOCX (original figures retained when loaded from PDF).
"""
        )

# ---------------------------------------------------------------------------
# RUN — dispatch selected mode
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
    # Mode-specific system prompts
    mode_systems = {
        "Response": getattr(mh, "RESPONSE_LETTER_SYSTEM", base),
        "Paraphrase": getattr(mh, "PARAPHRASE_SYSTEM", base),
        "Proposal": getattr(mh, "PROPOSAL_SYSTEM", base),
        "Essay": getattr(mh, "ESSAY_SYSTEM", base),
        "ThesisWrite": getattr(mh, "THESIS_SYSTEM", base),
        "ReviewPaper": getattr(mh, "REVIEW_PAPER_SYSTEM", base) if hasattr(mh, "REVIEW_PAPER_SYSTEM") else base,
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

    # Free-mode helpers that do not need LLM
    if mode == "Plagiarism":
        log.append("Running plagiarism / similarity scan…")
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
        return _sanitize(text), log

    if mode == "FindPapers":
        topic = (st.session_state.get("fp_notes") or original or "")[:2000]
        log.append("Searching OpenAlex + Semantic Scholar…")
        if hasattr(mh, "search_related_papers"):
            report = mh.search_related_papers(topic, max_results=max_results, prefer_oa=prefer_oa)
        else:
            report = "Find-papers helper not available in this build."
        return _sanitize(str(report)), log

    if mode == "SubmitCheck":
        log.append("Building submission checklist…")
        if hasattr(mh, "generate_submission_checklist"):
            report = mh.generate_submission_checklist(original, journal, citation)
        else:
            report = f"Submission checklist for {journal}\nCitation style: {citation}\n\nVerify author guidelines on the journal site."
        return _sanitize(str(report)), log

    # LLM required
    needs_key = True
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
        parts.append("=== REFERENCE PAPERS ===")
        for i, p in enumerate(refs[:12], 1):
            body = (p.get("text") or "")[: int(max_ref_chars)]
            parts.append(f"--- REF {i}: {p.get('filename')} ---\n{body}")

    # Mode-specific user payload
    if mode == "Manuscript":
        parts.append("=== ORIGINAL MANUSCRIPT ===")
        parts.append(original)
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
            dual_mode, sec_client, sec_model,
            temperature=0.42,
        )
    except Exception as e:
        return f"LLM error: {e}\n\n{traceback.format_exc()}", log

    # Multi-pass LLM polish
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
    out = _apply_humanizer(out, client=client, model=model, level=humanize_level, enable_refine=enable_refine, n_passes=int(n_passes))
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
            st.success("Finished — see **Revise (Outputs)** tab.")
            st.rerun()
        except Exception as e:
            st.error(f"Failed: {e}")
            st.code(traceback.format_exc())

if st.session_state.processing_log:
    with st.expander("Last run log"):
        st.text(st.session_state.processing_log)

st.markdown(
    f'<p class="mh-footer">Manuscript Humanizer {APP_VERSION} · Powered by Barkingwood Integrated Ltd (BIL) · © 2026 Barkingwood Integrated Ltd. All rights reserved.</p>',
    unsafe_allow_html=True,
)
