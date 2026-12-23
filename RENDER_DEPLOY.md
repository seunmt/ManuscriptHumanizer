# Deploy Manuscript Humanizer Web on Render

## Files used by Render
- `web_app.py` — Streamlit app entry point
- `manuscript_humanizer.py` — shared backend (GUI optional)
- `humanizer_engine.py` — style polish engine
- `requirements.txt` — Python dependencies
- `Procfile` — start command
- `render.yaml` — Blueprint (optional)
- `runtime.txt` — Python 3.11
- `.streamlit/config.toml` — headless + dark theme

## Deploy steps
1. Push this folder to a GitHub/GitLab repo (include the files above).
2. In [Render](https://dashboard.render.com) → **New** → **Web Service**.
3. Connect the repo.
4. Settings:
   - **Runtime:** Python
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `streamlit run web_app.py --server.port=$PORT --server.address=0.0.0.0 --server.headless=true`
5. (Optional) Add environment variables for API keys in the Render dashboard:
   - `DEEPSEEK_API_KEY`
   - `OPENROUTER_API_KEY`
   - `ZEROGPT_API_KEY`, `SAPLING_API_KEY`, `COPLEAKS_API_KEY`, `COPLEAKS_EMAIL`
6. Deploy. Open the `*.onrender.com` URL.

## Notes
- Free tier may spin down after idle time; first request can be slow.
- Large PDF / long thesis jobs need a paid plan with more RAM/CPU if they time out.
- Do not commit live API keys; use Render Environment Variables.
