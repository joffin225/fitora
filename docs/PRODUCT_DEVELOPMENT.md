# Product Development Document: Fitora

How Fitora works from scratch: the idea, the models, the architecture, the data and how it was built and tested.
Each section starts with a **plain-language** explanation, then the **technical** detail. Algorithms are covered in
depth in [ALGORITHMS.md](ALGORITHMS.md).

| | |
|---|---|
| **Version** | 1.0.0 |
| **Last updated** | 29 Nov 2026 |
| **Related** | [PRD](PRD.md) · [Algorithms](ALGORITHMS.md) · [Deployment & Models](DEPLOYMENT_AND_MODELS.md) · [Run Locally](RUN_LOCALLY.md) |

---

## 1. The product in one picture

> **Plain language:** Picture a stylist with a perfect memory. First they catalogue every piece you own, and a
> second expert double-checks each label. Each morning they lay out every outfit your wardrobe allows. They score
> each one on four things: does it go together, does it suit the day and the weather, is it your taste, and have you
> worn it recently. They hand you the three best, all different, and tell you why. When you wear, like or swap
> something, they remember. Fitora does exactly this, on your own computer.

```
 Photos ─► Clean (rotate, strip GPS) ─► Fashion model (embedding + style) ─► Vision LLM tags ─► Guardrail check ─► Review queue (you)
                                                                                                        │
 Today: occasion + your words + weather ─► Retrieve ─► Assemble ─► Score ─► Diversify ─► Explain ─► 3 outfits ─► Wear / like / swap
                                                         ▲                                                          │
                                   Preference model (BPR) + learned compatibility model ◄─────── Learning ◄─────────┘
```

## 2. Required models

> **Plain language:** Fitora uses two free, open AI models. One **sees and describes** clothes (a vision-language
> model). The other **understands fashion style** and turns every photo into a "fingerprint" that can be compared
> with words and with other clothes (an embedding model). Neither is paid per use, and both run offline after one
> download. You can skip the first one entirely on a smaller computer.

| Role | Default | Licence | Size | Alternatives |
|---|---|---|---|---|
| Vision-language model (tagging, profile, AI-stylist algorithms) | **Qwen3-VL 8B Instruct** via Ollama | Apache-2.0 | 6.2 GB | `qwen3-vl:4b-instruct` (3.3 GB), `qwen3-vl:2b-instruct` (1.9 GB), `gemma3:12b`, Gemini / OpenAI-compatible cloud (opt-in) |
| Fashion embeddings (retrieval, zero-shot tags, style, compatibility, learned models) | **Marqo FashionSigLIP** via open_clip | Apache-2.0 | ~0.8 GB | FashionCLIP (MIT), SigLIP 2 (Apache-2.0) |
| Learned compatibility | Fitora set-transformer (trained on your data) | n/a | < 2 MB | Polyvore-trained prior (research licence) |
| Preference | BPR linear model (trained on your feedback) | n/a | KB | n/a |
| Weather | Open-Meteo API (only the city name is sent) | Free | n/a | Off |

Hardware: an Apple Silicon Mac with 16 GB for the full stack. Without the vision LLM, Fitora runs
on any machine that runs PyTorch.

## 3. How it works, step by step

### 3.1 Adding clothes
> **Plain language:** Fitora keeps a tidy copy of each photo, turned upright and stripped of hidden location data.
> Your originals are never touched, and duplicates are skipped.

Pillow + pillow-heif decode the photo; EXIF orientation is applied; a fresh JPEG is saved, which drops all metadata
including GPS. Files are stored at 1280 px and as a 400 px thumbnail. Each item gets a SHA-1 content hash, so
importing the same photo again does nothing. A `process_item` job is queued.

### 3.2 Understanding each garment (background job)
> **Plain language:** Each item passes through three checkpoints. If one fails, it retries from that checkpoint,
> not from the start.

| Stage | What happens |
|---|---|
| `embed` | Fashion-model vector (768-d) + zero-shot style distribution saved in `item_vectors` |
| `tag` | Vision LLM (JSON schema, validated, ≤ 2 re-asks) or zero-shot tags; prompt version logged in `model_runs` |
| `check` | Guardrails → flags → review queue |

One worker runs one heavy model at a time (16 GB machines). It pauses while you wait for a recommendation.
Interrupted item jobs resume after a restart.

### 3.3 Recommending
> **Plain language:** In about 50 ms Fitora scores hundreds of combinations, picks three good, different ones and
> explains each.

See [ALGORITHMS.md §3](ALGORITHMS.md#3-recommending-outfits-hybrid-ranker) for retrieval, the hybrid score, MMR
diversity and explanations, and [§4](ALGORITHMS.md#4-the-five-algorithms-algorithm-lab) for the five selectable
algorithms.

### 3.4 Learning
> **Plain language:** Every like, dislike, swap or vote becomes a lesson: "this look beats that one". Fitora
> retrains a small taste model in about a second. With enough looks it can also train its own compatibility model,
> and can even learn from its local AI stylist.

See [ALGORITHMS.md §5](ALGORITHMS.md#5-learning-from-you).

### 3.5 Human gates
| Gate | Why |
|---|---|
| Tags are "AI suggestion" until confirmed | Labels drive every recommendation; doubtful ones are flagged first |
| You choose and log the outfit | Recommendations are proposals; only worn/liked looks become training positives |
| Learned compatibility switches on only above validation AUC 0.60 | No unvalidated model changes your results; you can turn models on or off |

## 4. Architecture

> **Plain language:** Fitora is a small website that runs on your computer. One program stores your data and runs
> the AI; the page in the window (or browser) is what you click. On a Mac it is wrapped as a normal app.

```
┌─────────────────────────────── Your computer ────────────────────────────────┐
│ Fitora.app (pywebview window) or a browser                                    │
│        │ same-origin HTTP, strict CSP (no third-party requests)               │
│ FastAPI (uvicorn) ─ routes → services → ai/ (pure algorithms)                  │
│   ├─ jobs: single worker, checkpointed stages, retry from failed stage        │
│   ├─ SQLite (WAL): items, vectors, looks, feedback, arena, jobs, models       │
│   ├─ files: images/, thumbs/, models/ (compat .pt, preference .npy)           │
│   ├─ PyTorch: fashion embedder (MPS/CUDA/CPU), set-transformer                │
│   └─ HTTP → Ollama :11434 (Qwen3-VL)  · optional: Open-Meteo, cloud LLM       │
└───────────────────────────────────────────────────────────────────────────────┘
```

| Layer | Choice | Why |
|---|---|---|
| Frontend | Vanilla HTML/CSS + native ES modules, hash router, `html```-escaped templates | No build step or Node; the same files run locally, in Docker, in the desktop window and as the static demo |
| Backend | FastAPI + Pydantic, modular monolith, one error envelope | Typed, fast, OpenAPI docs at `/docs` |
| Storage | SQLite (WAL) + files | Zero setup, single user |
| AI runtime | Ollama (LLM), PyTorch + open_clip/transformers (embeddings, learning) | Local, free, Apple GPU |
| Config | `configs/settings.yaml` → `FITORA_*` env / `.env` → Settings page | No model name hard-coded |
| Desktop | Bash launcher + uv + pywebview + first-launch assistant | 17 MB .dmg; engine installed once |
| Shipping | GitHub Actions: CI, Pages (site + demo), Release (.dmg + GHCR image) | Same pattern as MeetFlow |

### Code map

```
backend/core      config, errors, security (HMAC session cookie, X-API-Key, throttled sign-in)
backend/services  images, wardrobe (pipeline), recommend, learning, lab, profile, jobs, system, weather
backend/api       auth, system (+media, jobs), items, profile, looks, lab
ai/llm            base, ollama, openai_compat (Gemini/OpenAI/…), fake, factory (privacy gate)
ai/prompts        versioned prompt files (garment_tagging, style_profile, stylist, rerank)
ai/vision         embedders (Marqo FashionSigLIP, FashionCLIP, SigLIP 2, fake), zero_shot
ai/compat         colours, rules, model (set-transformer, negatives, AUC)
ai/ranking        engine (retrieve/assemble/score/MMR/explain/alternatives), preference (BPR)
ai/evaluation     metrics (FITB, AUC, vote agreement, diversity, coverage)
web/              index.html, assets/css/app.css, assets/js/{core,app,outfit,jobs}.js, pages/*.js
desktop/          main.py (window, server, setup), setup.html/js
packaging/macos/  launcher.sh, build_app.py, make_icon.py, Fitora.icns
scripts/          run_local.sh/.ps1, build_site.py, make_demo_wardrobe.py, train_polyvore.py, walk_ui.py
```

### Data model

| Table | Purpose |
|---|---|
| `items` | Garments: tags, review state, flags, tag source, confidence, wear stats |
| `item_vectors` | Embedding + style distribution per item per embedder |
| `profile`, `user_photos` | You: name, city, preferences, favourite/avoid colours, styles, AI analysis |
| `requests`, `looks` | Every recommendation request and outfit shown, with scores, reasons and status |
| `feedback`, `arena` | Wear/like/dislike/save/replace events; blind comparisons |
| `jobs`, `model_runs`, `compat_models` | Background work, prompt/model logs, trained models |

Databases from the v0.1 prototype are migrated in place on first start.

## 5. Privacy and security
- Local models by default; cloud LLMs are blocked unless `allow_external` is on, and Settings shows a warning.
- EXIF/GPS removed from every stored image. Photos are served only through the API, so a password protects them too.
- Strict Content-Security-Policy; no CDN, fonts or third-party scripts.
- Optional password (`FITORA_UI_PASSWORD`) → signed HttpOnly session cookie; `FITORA_API_KEY` for scripts; sign-in
  throttling. Docker refuses to start without a password.
- The style-profile prompt forbids guessing identity, age or ethnicity.

## 6. Quality: what was tested

| Check | Result |
|---|---|
| Automated tests (fake models, temp data folder) | 24 pass in ~25 s: pipeline, all 5 algorithms, feedback + BPR, swap, arena + Elo, compatibility training, evaluation, profile job, auth, CSP, Polyvore script |
| Real test wardrobe (~100 photos), real models | Embedded in ~9 s; doubtful items flagged; hybrid recommendations in ~50 ms |
| UI walk (Playwright, system Chrome) | Every route, desktop + 390 px phone: no JS errors, no horizontal scroll |
| Click-through | Style me → like → swap → complete the look → blind comparison → vote: no errors |
| Desktop app | `build_app.py --verify`: clean engine install (0.89 GB) + full test suite inside it; 17 MB .dmg |
| Website + demo | Built from real results on an illustrated wardrobe; no local paths published |

### Known limitations
1. One garment per photo (no multi-item detection yet).
2. The learned compatibility model needs ≥ 8 positive looks (or distillation) before it can help.
3. LLM-based algorithms take 20–70 s locally.
4. The Mac app is ad-hoc signed: first launch needs "Open Anyway".
5. Personal evaluation metrics are noisy until you have 20+ positive looks.

## 7. Roadmap (engineering)

| Item | Approach |
|---|---|
| Wardrobe gap insights | Per-occasion coverage checks (e.g. no formality-4 footwear) on Today and in Wardrobe |
| Weakest-piece detection | Leave-one-out compatibility deltas (VICTOR-style) highlighted on each card |
| Multi-garment photos | Open-vocabulary detector → crops → same pipeline |
| Notarised app | Developer ID signing + notarytool in the release workflow (already supported by `build_app.py`) |
| Multi-user | Postgres + object storage + job queue; LightGCN/VBPR once interaction data exists |

## 8. Glossary

| Term | Meaning |
|---|---|
| Embedding | A list of numbers that captures what an image (or text) looks like; similar things get similar numbers |
| Zero-shot | Classifying by comparing an image to text descriptions, with no training |
| Vision-language model | AI that can look at an image and answer in text |
| Compatibility | Whether pieces go together, which is different from whether they look alike |
| BPR | Bayesian Personalized Ranking: learns "you prefer A over B" from pairs |
| MMR | Maximal Marginal Relevance: picks results that are good *and* different from each other |
| AUC | Probability a good outfit scores above a bad one (0.5 = chance, 1.0 = perfect) |
| Fill-in-the-blank | Hide one piece of a real outfit and check whether Fitora picks it back |
| Distillation | Training a small fast model from a big slow model's answers |
