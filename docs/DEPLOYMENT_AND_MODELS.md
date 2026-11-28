# Deployment and model options

How Fitora is shipped (Mac app, website + live demo, releases), how to run it on Windows/Linux/servers, and how to
switch AI models: local open-weight models or cloud models like Gemini.

Related: [PRD](PRD.md) · [Product Development](PRODUCT_DEVELOPMENT.md) · [Algorithms](ALGORITHMS.md) · [Run Locally](RUN_LOCALLY.md)

---

## 0. The short version

> **Plain language:** Fitora is published the same way as MeetFlow. The code lives on GitHub. Every version tag
> automatically builds a downloadable Mac app and a server image. A public website with a read-only demo is built
> from the same code. People run Fitora on their own computer; nothing is hosted for them, so there's no server
> bill and no customer data on our side.

| Channel | What users get | Built by |
|---|---|---|
| **Website** `https://<owner>.github.io/fitora/` | Landing page + read-only live demo (illustrated wardrobe, real Fitora results) | `.github/workflows/pages.yml` on every push to `main` |
| **Mac app** `Fitora-macOS-arm64.dmg` | 17 MB app; setup assistant downloads the AI once | `.github/workflows/release.yml` on a `v*` tag (Apple-silicon runner, clean test install) |
| **Docker image** `ghcr.io/<owner>/fitora` | Windows / Linux / servers, with Ollama via Compose | Same release workflow |
| **Source** | `scripts/run_local.sh` / `.ps1` | n/a |

## 1. Publishing on GitHub (first time)

```bash
cd fitora
gh auth login                                   # once
gh repo create fitora --public --source . --push
gh api -X POST repos/{owner}/fitora/pages -f build_type=workflow   # Pages source: GitHub Actions
```
The **Website** workflow then publishes the site and demo. To ship the Mac app and the Docker image:
```bash
git tag v1.0.0 && git push origin v1.0.0         # must match backend/version.py
```
The stable download link is
`https://github.com/<owner>/fitora/releases/latest/download/Fitora-macOS-arm64.dmg`.

**New version:** bump `VERSION` in `backend/version.py`, commit, tag `vX.Y.Z`, push the tag.

**Refreshing the demo** (after UI or algorithm changes): `python scripts/build_site.py demo --llm`, then commit
`site/demo/`. Optionally re-capture the screenshots in `site/assets/screens/`.

**Signing:** builds are ad-hoc signed, so users click *Open Anyway* once. With an Apple Developer ID, set
`FITORA_SIGN_IDENTITY` and `FITORA_NOTARY_PROFILE` (supported by `packaging/macos/build_app.py`).

## 2. The Mac app in detail

```
Fitora.app/Contents/
  MacOS/Fitora          bash launcher: private Python 3.12 via the bundled uv, then desktop/main.py
  Resources/bin/uv      pinned, checksum-verified
  Resources/app/        ai/ backend/ configs/ desktop/ web/ requirements.lock build_info.json
  Info.plist            io.github.<owner>.fitora · macOS 14+ · arm64
```
First-launch assistant (resumable):
1. **AI engine:** `uv pip sync requirements.lock` (~0.9 GB).
2. **Vision model:** finds or installs Ollama, then pulls `qwen3-vl:8b-instruct` (~6 GB). This step can be
   skipped; Fitora then uses quick tags.
3. **Fashion model:** downloads Marqo FashionSigLIP (~0.8 GB).

Everything lives in `~/Library/Application Support/Fitora`. Build locally with
`python packaging/macos/build_app.py --repo <owner>/fitora [--verify]`.

> macOS 14+ is required because the PyTorch 2.15 wheels target macOS 14.

## 3. Windows, Linux and servers (Docker)

```bash
cp .env.example .env            # FITORA_UI_PASSWORD is required (Compose refuses to start without it)
docker compose up -d --build    # Fitora + Ollama + one-shot model pull → http://localhost:8000
```
| Need | Command |
|---|---|
| Prebuilt image | `.env`: `FITORA_IMAGE=ghcr.io/<owner>/fitora:latest`, then `docker compose pull && docker compose up -d` |
| HTTPS with automatic certificates | `DOMAIN=fitora.example.com docker compose --profile https up -d` (Caddy) |
| NVIDIA GPU for Ollama | `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d` |
| No LLM (small server) | `.env`: `FITORA_TAGGING=zero-shot` |

Data lives in Docker volumes (`data`, `models`, `ollama`). Back up the `data` volume. On a Mac, prefer the app:
Docker on macOS cannot use the Apple GPU.

### Hosting on the internet: checklist

| Must do | Why |
|---|---|
| `FITORA_UI_PASSWORD` (+ optional `FITORA_API_KEY`) | Fitora is single-user; the password protects the API and all photos |
| HTTPS (Caddy profile, or your platform's TLS) | Session cookies and photos travel over the network |
| Persistent volume for `/data` | SQLite + photos must survive restarts. Avoid object-storage mounts for SQLite |
| Enough RAM | 16 GB for the 8B vision model; 4 GB is fine with `FITORA_TAGGING=zero-shot` or a cloud LLM |

Cheapest private remote access is your own Mac plus **Tailscale**: `tailscale serve --bg 8000` gives HTTPS on your
private network only. Check `tailscale serve --help` for your version's syntax.

## 4. Switching AI models

All model choices are settings: in the app (**Settings → AI models**), in `.env`, or as `FITORA_*` variables.

### 4.1 Vision-language model (tagging, style profile, AI-stylist algorithms)

**Local (Ollama), private and free:**

| Model | Download | Notes |
|---|---|---|
| `qwen3-vl:2b-instruct` | 1.9 GB | 8 GB machines |
| `qwen3-vl:4b-instruct` | 3.3 GB | ~2× faster than 8B |
| **`qwen3-vl:8b-instruct`** (default) | 6.2 GB | Best balance on 16 GB |
| `gemma3:12b` | 8.2 GB | Strong alternative |
| `qwen3-vl:30b-a3b-instruct` | 19.6 GB | 32 GB+ machines |

```bash
ollama pull qwen3-vl:4b-instruct
# Settings → Model: qwen3-vl:4b-instruct   (or FITORA_LLM_MODEL=qwen3-vl:4b-instruct)
```
Other local servers (LM Studio, llama.cpp, vLLM) work through the OpenAI-compatible provider with a `localhost` URL.
These count as local, so no cloud opt-in is needed.

**Cloud (closed models), opt-in:**

```ini
# .env: Google Gemini
FITORA_LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key                  # https://aistudio.google.com/apikey
FITORA_LLM_MODEL=gemini-3.8-flash        # check current names: https://ai.google.dev/gemini-api/docs/models
FITORA_ALLOW_EXTERNAL_LLM=true

# .env: any OpenAI-compatible API (OpenAI, Groq, OpenRouter, Together …)
FITORA_LLM_PROVIDER=openai
FITORA_LLM_BASE_URL=https://api.openai.com/v1
FITORA_LLM_API_KEY=your-key
FITORA_LLM_MODEL=<a vision-capable model id>
FITORA_ALLOW_EXTERNAL_LLM=true
```
Without `FITORA_ALLOW_EXTERNAL_LLM=true`, cloud providers are blocked, and Settings explains why. With a cloud
model, garment photos and photos of you are sent to the provider. Read its data terms: free tiers may use inputs to
improve products. The ranking engine always stays local. Gemini runs through its OpenAI-compatible endpoint, and
Fitora validates every reply. Test one tag and one recommendation after switching.

**Rough cloud cost** (measured token use with the local model; other providers tokenise differently):

| Action | Input | Output | How often |
|---|---|---|---|
| Tag one item | ~1.6k | ~150 | once per item |
| Style profile | ~4k | ~300 | rarely |
| One AI-stylist recommendation | ~1.9k | ~600 | only with the LLM algorithms |

The default hybrid ranker uses **no LLM tokens at all**, so daily use is free even with a cloud tagger.

### 4.2 Fashion embedding model

| Key | Model | Licence |
|---|---|---|
| `marqo-fashionsiglip` (default) | Marqo/marqo-fashionSigLIP | Apache-2.0 |
| `fashion-clip` | patrickjohncyh/fashion-clip | MIT |
| `siglip2` | google/siglip2-base-patch16-224 | Apache-2.0 |

Changing it re-embeds the wardrobe in the background (seconds per hundred items). Trained compatibility models
belong to the embedder they were trained with.

### 4.3 Learned compatibility model

Algorithm Lab → Models:
- **Train from my feedback** (needs 8+ positive looks).
- **Teach from the AI stylist** (distillation; needs the vision model).

For a general prior, train on Polyvore Outfits (research licence) on a GPU:
```bash
python scripts/train_polyvore.py --data /path/to/polyvore_outfits --split nondisjoint --device cuda \
       --out polyvore.pt --register "<Fitora data folder>"
```
Then switch it on in Algorithm Lab → Models.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| Pages site 404 after the first push | Settings → Pages → Source: **GitHub Actions**, then re-run the Website workflow |
| Release failed: tag doesn't match | Tag must equal `v` + `VERSION` in `backend/version.py` |
| `docker compose` says FITORA_UI_PASSWORD missing | Set it in `.env` (by design) |
| "External AI is disabled for privacy" | Settings → allow cloud AI, or `FITORA_ALLOW_EXTERNAL_LLM=true` |
| Gemini/OpenAI returns 401/403 | Check the key and that the model id exists and accepts images |
| Local Mac build: `CERTIFICATE_VERIFY_FAILED` | python.org Python lacks root certificates: run its *Install Certificates.command*, or `SSL_CERT_FILE=$(python -m certifi)` |
