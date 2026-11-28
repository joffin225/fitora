# Running Fitora day to day

There are three ways to run Fitora. Pick the one that matches how you installed it.

---

## A. The Mac app (recommended)

1. Open **Fitora** from Applications, Launchpad or Spotlight.
2. The first time only, the **setup assistant** downloads the AI. It shows its progress and resumes if you quit.
3. Use Fitora in its own window. Close the window to quit. Background jobs resume next time.

Menu **Fitora →** *Check for Updates*, *Open Data Folder*, *Show Logs*, *Run Setup Assistant*.
Data lives in `~/Library/Application Support/Fitora/data`.

## B. From source (macOS / Linux)

```bash
cd fitora                     # the folder you cloned
scripts/run_local.sh
```
Open <http://localhost:8000>. Stop with `Ctrl + C`. The script:
- creates the Python environment on the first run;
- starts Ollama if needed;
- downloads the vision model once.

Windows (PowerShell): `.\scripts\run_local.ps1`.

## C. Docker (Windows, Linux, servers)

```bash
cp .env.example .env          # set FITORA_UI_PASSWORD
docker compose up -d --build  # http://localhost:8000
docker compose down           # stop (data is kept in Docker volumes)
```

---

## First use

1. **Wardrobe → Add clothes.** Drop photos (one item per photo) or put them in a folder and click **Import photo folder** (default `wardrobe_photos/` in the Fitora folder; change it with `FITORA_SEED_DIR` in `.env`).
   Each item is embedded instantly and tagged in the background: about 15–20 s each with the vision model, or
   instant with "Quick tags".
2. **Review tags.** Items where the two AI models disagree or are unsure appear first. Click **Looks right**, or
   edit. **Confirm items without warnings** confirms the rest in one click.
3. **Style profile.** Add 1–3 photos of yourself and click **Analyse my look**. Then set your city (for weather)
   and your favourite colours.

## Every day

1. **Today:** pick an occasion and, optionally, describe the day.
2. **Style me** gives 3 outfits, each with scores (compatibility, occasion & weather, your taste, freshness) and
   reasons.
3. **Wear today** logs the outfit, and those pieces rest for a few days. 👍 / 👎 / 🔖 teach Fitora your taste. The
   ⇄ button on any piece swaps it for ranked alternatives.

## The Algorithm Lab (optional)

| Tab | Use it to |
|---|---|
| Blind comparison | Get two looks from two hidden algorithms and pick the better one |
| Leaderboard | See which algorithm wins for you (Elo) |
| Evaluate | Measure fill-in-the-blank, compatibility AUC, ablations, diversity, coverage on your data |
| Ranking weights | Tune the four signals, then evaluate |
| Models | Train your compatibility model from feedback, or **Teach from the AI stylist** (5–10 min) |

## Settings you might change

| Setting | Where | Effect |
|---|---|---|
| Quick tags (no LLM) | Settings → Tagging, or `FITORA_TAGGING=zero-shot` | Runs on any laptop, without Ollama |
| Smaller vision model | Settings → Model `qwen3-vl:4b-instruct` (then `ollama pull qwen3-vl:4b-instruct`) | About 2× faster tagging |
| Embedding model | Settings → Fashion embedding model | Switch between FashionSigLIP, FashionCLIP and SigLIP 2; re-embeds automatically |
| Default algorithm | Settings, or the selector on Today | Hybrid, Hybrid + AI stylist, AI stylist only, Rules, Visual similarity |
| Phone on the same Wi-Fi | `.env`: `FITORA_HOST=0.0.0.0`, `FITORA_UI_PASSWORD=…`; restart | Open `http://<your-mac-ip>:8000` on the phone |

## Backup, reset, uninstall

- **Backup:** copy the data folder (`data/` from source, or `~/Library/Application Support/Fitora/data`).
- **Reset:** quit Fitora and delete the data folder.
- **Uninstall the Mac app:** delete Fitora.app and `~/Library/Application Support/Fitora`.

Your original photos are never modified.

## Troubleshooting

| Symptom | Fix |
|---|---|
| macOS: "Fitora can't be opened" | System Settings → Privacy & Security → **Open Anyway** (once) |
| Status pill: *Setup needs attention* | Open Settings: each red check says how to fix it |
| "Ollama is not running" | Open the Ollama app, or `brew services start ollama`. Or switch to Quick tags |
| "Model not installed" | `ollama pull qwen3-vl:8b-instruct` (or the model shown) |
| First recommendation slow | The fashion model loads once (a few seconds); later ones take ~50 ms |
| Items stuck in **Failed** | Wardrobe → **Retry failed**, or open the item and **Retry from the failed step** |
| `Address already in use` | Fitora is already running; use it, or `lsof -ti:8000 \| xargs kill` |
| Page looks outdated after an update | Hard refresh: `Cmd + Shift + R` |

Logs: Mac app → menu *Show Logs*; from source → the Terminal window.
