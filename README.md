<p align="center">
  <img src="web/assets/img/logo.svg" width="72" alt="Fitora logo">
</p>

<h1 align="center">Fitora</h1>

<p align="center"><b>The stylist that already knows your wardrobe.</b><br>
Photograph your clothes once. Get three complete, explained outfits for any day, from what you own, with AI that runs on your computer.</p>

<p align="center">
  🌐 <b>Website:</b> <a href="https://joffin225.github.io/fitora/">joffin225.github.io/fitora</a> ·
  ▶️ <b>Live demo:</b> <a href="https://joffin225.github.io/fitora/demo/">try it in your browser</a> ·
  ⬇️ <b>Download:</b> <a href="https://github.com/joffin225/fitora/releases/latest/download/Fitora-macOS-arm64.dmg">Fitora for macOS (.dmg)</a>
</p>

<p align="center"><img src="site/assets/screens/today.jpg" width="900" alt="Fitora: three office outfits with compatibility, occasion, taste and freshness scores and the reasons behind each"></p>

---

## What it does

```
Photos ─► AI tags (vision model + fashion model cross-check) ─► (you review) ─► Your day + weather + taste ─► 3 scored, explained outfits ─► (you wear / like / swap) ─► Fitora learns
```

- **Understands every piece.** A local vision-language model (Qwen3-VL via Ollama) tags type, colour, pattern, formality and occasions; a fashion embedding model (Marqo FashionSigLIP) double-checks it. Disagreements go to a review queue.
- **A real recommendation engine.** Every top × bottom × shoes combination is scored on *compatibility* (colour theory, formality, patterns, style coherence, plus a learned set-transformer), *occasion & weather*, *your taste* (BPR learned from your feedback) and *freshness*, then diversified so the options truly differ.
- **Explains itself.** Each look shows its four scores and the concrete reasons behind them. Swap any piece and see ranked alternatives.
- **Never invents clothes.** Every suggested item is validated against your wardrobe.
- **Algorithm Lab.** Compare five algorithms blind on your own clothes (Elo leaderboard), measure fill-in-the-blank accuracy, compatibility AUC and ablations, tune the weights, and train your own compatibility model, even by distilling the local AI stylist.
- **Private by default.** Everything runs locally. Cloud models (Gemini, any OpenAI-compatible API) are refused unless you switch them on.

## Install

**Mac app (Apple silicon, macOS 14+, 16 GB RAM recommended):**

1. Download **[Fitora-macOS-arm64.dmg](https://github.com/joffin225/fitora/releases/latest/download/Fitora-macOS-arm64.dmg)** (17 MB).
2. Open it and drag **Fitora** to **Applications**.
3. Open Fitora. The first time, macOS asks you to confirm an app from the internet: click **Done**, then go to
   **System Settings → Privacy & Security** and click **Open Anyway**.
4. The **setup assistant** downloads the local AI once: the engine (~0.9 GB), the fashion model (~0.8 GB) and,
   optionally, the vision model via [Ollama](https://ollama.com) (~6 GB, it can install Ollama for you).

Your wardrobe stays in `~/Library/Application Support/Fitora`.

<details><summary><b>Windows, Linux or a server</b></summary>

```bash
cp .env.example .env      # set FITORA_UI_PASSWORD
docker compose up -d --build
```
See [docs/DEPLOYMENT_AND_MODELS.md](docs/DEPLOYMENT_AND_MODELS.md).
</details>

<details><summary><b>Developers: run from source</b></summary>

```bash
git clone https://github.com/joffin225/fitora.git && cd fitora
scripts/run_local.sh            # macOS / Linux  → http://localhost:8000
.\scripts\run_local.ps1         # Windows PowerShell
python -m pytest -q             # full pipeline with fake models, in seconds
python packaging/macos/build_app.py --repo joffin225/fitora   # builds dist/Fitora-macOS-arm64.dmg
```
No Ollama? `FITORA_TAGGING=zero-shot scripts/run_local.sh` tags clothes instantly from image embeddings.
</details>

## Documentation

| Document | For |
|---|---|
| **[docs/USER_MANUAL.md](docs/USER_MANUAL.md)** | **Start here:** install, every screen and setting, tuning recommendations, your data (plain language) |
| [docs/RUN_LOCALLY.md](docs/RUN_LOCALLY.md) | Starting, using and stopping Fitora day to day; troubleshooting |
| [docs/PRD.md](docs/PRD.md) | Product requirements: problem, users, features, metrics, roadmap |
| [docs/PRODUCT_DEVELOPMENT.md](docs/PRODUCT_DEVELOPMENT.md) | How Fitora works end to end, for technical and non-technical readers |
| [docs/ALGORITHMS.md](docs/ALGORITHMS.md) | The recommendation algorithms, models and evaluation, mapped to the design spec |
| [docs/DEPLOYMENT_AND_MODELS.md](docs/DEPLOYMENT_AND_MODELS.md) | Desktop app, GitHub publishing (site, demo, releases), Docker/servers, other models (local and cloud) |
| `http://localhost:8000/docs` | Interactive API reference (while Fitora is running) |

## Project layout

```
backend/   FastAPI API, settings, auth, jobs, services (wardrobe, recommend, learning, lab)
ai/        LLM providers + prompts, fashion embedders + zero-shot, compatibility (rules + set-transformer),
           ranking engine (hybrid score, BPR preference, MMR), evaluation metrics
web/       the app: vanilla HTML/CSS + ES modules, no build step
desktop/   macOS window + first-launch setup assistant (pywebview)
packaging/ macOS .app/.dmg builder        site/  landing page + live demo        scripts/  run, site, Polyvore training
```

MIT licence. Polyvore Outfits (optional training data) is licensed for non-commercial research only.
