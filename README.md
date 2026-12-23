[README (1).md](https://github.com/user-attachments/files/36771038/README.1.md)
**v3.6 — Peer-review Response Letter helper mode**

**v3.6 — High-impact critical revision mode (Deep default)**

# Manuscript Humanizer & Rebuilder v3.6

Desktop app that rebuilds research manuscripts with natural academic tone, multi-provider AI, reference PDFs, and advanced web + scholarly research.

## Search providers (v3.6)

| Provider | Key needed? | Notes |
|----------|-------------|-------|
| **DuckDuckGo** | No | Default free option + automatic fallback |
| **Tavily** | Free key | 1,000 credits/month — https://tavily.com |
| **Serper** | Free key | 2,500 trial credits — https://serper.dev |
| **SearXNG** | No (your instance) | Enter base URL (JSON format must be enabled) |

**Scholarly search (always free):** OpenAlex + Semantic Scholar — no key required.  
Enable with the checkbox “Include scholarly search”.

**Fallback logic:** If the primary provider returns few results, the app automatically tries DuckDuckGo (and Tavily if a key is present).

## API key for AI rewriting is optional

- **No AI key** → Free Research Report (web + PDFs + scholarly)
- **With AI key** → Full rewrite, grammar fix, citations, journal templates

Supported AI providers: xAI Grok, OpenAI, DeepSeek, Kimi, Groq, OpenRouter, Together, Fireworks, Mistral, Perplexity, SambaNova, Cerebras, Custom.

## Quick start

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manuscript_humanizer.py
```

Or use `run_app.bat` / `build_exe.bat`.

## Version history

- **v3.6** – Multi search providers (Tavily, Serper, SearXNG), fallback, OpenAlex + Semantic Scholar
- **v3.3** – API key optional / free research mode
- **v3.2** – More AI providers, manual queries, higher web limits
- **v3.1** – Multi-provider AI + web research
- **v3.0** – Citation styles, journal templates, grammar fixing


## Peer-review Response Letter mode

1. Select **Peer-review Response Letter** under Working Mode.
2. Open the **Response Letter** tab and paste editor + reviewer comments.
3. (Recommended) Load manuscript / put revised text in the Revised tab.
4. Click **Enhance / Research**.
5. With an API key: full drafted point-by-point letter. Without key: structured free template.
