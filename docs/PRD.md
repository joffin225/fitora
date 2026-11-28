# PRD: Fitora

| | |
|---|---|
| **Status** | v1.0 built (desktop app, web app, Docker, website + live demo) · v1.1 planned |
| **Owner** | Product Manager (author) |
| **Last updated** | 29 Nov 2026 |
| **Related** | [Product Development](PRODUCT_DEVELOPMENT.md) · [Algorithms](ALGORITHMS.md) · [Deployment & Models](DEPLOYMENT_AND_MODELS.md) · [Run Locally](RUN_LOCALLY.md) |

---

## 1. Summary in plain language

Most people own plenty of clothes but still stand in front of the wardrobe every morning wondering what to wear.
**Fitora** is a personal stylist that already knows your wardrobe:

- You photograph your clothes once.
- Each day you tell it what the day looks like ("client pitch, then rooftop drinks").
- It suggests three complete outfits from clothes you actually own, each with a score and the reasons behind it.
- It learns your taste from what you wear, like and swap.

The AI runs on your own computer: no subscription, and your photos stay with you.

**What changed from the v0.1 prototype:** v0.1 asked one large AI model to pick outfits, which took 30–70 seconds
and gave unexplained, unmeasurable results. Fitora 1.0 adds a real recommendation engine:

- **Compatibility scoring.** Colour theory, formality, patterns, style coherence, plus a learned model.
- **Personalisation.** A taste model learned from your feedback.
- **Diversity.** The three options are genuinely different looks.
- **An Algorithm Lab** that compares and measures approaches on your own clothes.

Recommendations now take about 50 milliseconds.

## 2. Problem

| Pain | Insight |
|---|---|
| Decision fatigue every morning | A daily, repeated decision with social stakes (work, dates, events) |
| Clothes owned but forgotten | People re-wear a small share of their wardrobe |
| Generic advice doesn't fit *my* clothes | Style content recommends things you would have to buy |
| Context is hard | Dress code + weather + the day's events must all be balanced |
| AI stylists are black boxes | Users can't tell why an outfit was chosen or correct the system |
| Privacy | Photos of your body and home are sensitive |

## 3. Users

| Persona | Need | Success |
|---|---|---|
| **Busy professional** (primary) | The right office look with no effort | Good outfit in under a minute |
| **Social planner** | Something right for a date, party or wedding from what they own | Confidence at the event |
| **Privacy-conscious user** | AI help without uploading photos | Everything local |
| **Wardrobe optimiser** | Wear more of what they own, buy less | Utilisation goes up |
| **Builder / researcher** | Compare recommendation algorithms on real wardrobes | Lab metrics and an extensible engine |

## 4. Goals and non-goals

**Goals**
1. Complete outfits (top + bottom + footwear, optional layer and accessories) **only from the user's wardrobe**.
2. Adapt to occasion, free-text context, weather, appearance and learned taste.
3. **Explainable:** every score and reason comes from real signals.
4. **Measurable:** built-in evaluation and blind comparison of algorithms.
5. Near-zero setup: bulk import, AI tagging, review queue for doubtful tags.
6. Private and free by default; cloud models are opt-in.
7. Runs anywhere: Mac app, Docker (Windows/Linux/servers), source.

**Non-goals (v1.x)**
- Shopping recommendations and affiliate links.
- Virtual try-on.
- Multi-user accounts and social features.
- Detecting several garments in one photo (one item per photo for now).

## 5. User journey

```
ONBOARDING (once)                                        DAILY (≈ 1 minute)
1. Install (Mac app / Docker / source)                   1. Today → pick occasion, describe the day
2. Import photos → AI tags + cross-checks                2. Style me → 3 scored, explained outfits
3. Review flagged tags (human gate)                      3. Wear / like / dislike / save / swap a piece
4. Add photos of yourself → colour & fit profile         4. Fitora learns (preference model retrains)
5. Set city (weather) and favourite colours              5. Optional: Algorithm Lab votes and training
```

## 6. Functional requirements

| # | Requirement | Priority | Status |
|---|---|---|---|
| F1 | Bulk import + upload (JPG/PNG/HEIC); duplicates skipped; GPS stripped | P0 | ✅ |
| F2 | Garment tagging: detailed (vision LLM) or quick (zero-shot embeddings) | P0 | ✅ |
| F3 | Cross-model guardrails + review queue; AI tags stay "suggested" until confirmed | P0 | ✅ |
| F4 | Edit, hide, re-tag, delete items; user edits never overwritten | P0 | ✅ |
| F5 | Hybrid ranker: retrieval → assembly → compatibility + context + preference + freshness → MMR | P0 | ✅ |
| F6 | Explanations generated from the scoring signals; signal bars per outfit | P0 | ✅ |
| F7 | Zero invented items (validation on every algorithm) | P0 | ✅ |
| F8 | Weather-aware rules (rain, heat, cold) | P0 | ✅ |
| F9 | Feedback: wear, like, dislike, save, swap a piece (ranked alternatives) | P0 | ✅ |
| F10 | BPR preference model retrained after feedback | P1 | ✅ |
| F11 | Complete the look around a chosen item | P1 | ✅ |
| F12 | Visually-similar items (duplicates) | P1 | ✅ |
| F13 | Style profile from user photos (undertone, flattering colours, fit) | P1 | ✅ |
| F14 | Algorithm Lab: blind A/B arena + Elo, evaluation + ablations, weight tuning | P1 | ✅ |
| F15 | Learned compatibility model: train from feedback, distillation from the LLM, Polyvore script | P1 | ✅ |
| F16 | Model choice: local Ollama models, Gemini, any OpenAI-compatible API (opt-in) | P1 | ✅ |
| F17 | Password + API key for any shared/online deployment | P1 | ✅ |
| F18 | macOS app with first-launch assistant; Docker; website + read-only demo; CI/release | P1 | ✅ |
| F19 | Wardrobe gap insights ("no formal shoes: office looks end with sneakers") | P1 | Planned |
| F20 | Leave-one-out "weakest piece" detection (VICTOR-style) | P2 | Planned |
| F21 | Multi-garment photo detection | P2 | Planned |
| F22 | Calendar context, packing lists for trips | P2 | Planned |
| F23 | Multi-user hosted version; collaborative filtering (LightGCN/VBPR) | P2 | Planned |

## 7. Non-functional requirements

| Area | Requirement | v1.0 measured |
|---|---|---|
| Latency | Recommendation < 1 s (hybrid) | ~50 ms warm, ~1.2 s first request |
| Tagging | 100 items unattended < 45 min (detailed), < 1 min (quick) | ~15–20 s/item detailed; ~0.03 s/item embedding |
| Accuracy | ≥ 90% correct categories; 0 invented items | 93% cross-model agreement on a test wardrobe; validator enforced |
| Privacy | No photo leaves the device by default; GPS stripped | ✅ local models; CSP-strict web app; no third-party requests |
| Install | Small download, resumable setup | 17 MB .dmg; engine 0.89 GB (verified clean install) |
| Platforms | macOS 14+ app; Windows/Linux via Docker or source | ✅ |
| Quality | Tests run in seconds with fake models; no JS errors; no horizontal scroll at 390 px | 24 tests pass; Playwright walk clean |

## 8. Success metrics

| Metric | Definition | Target (30-day pilot) |
|---|---|---|
| Acceptance rate | Shown looks that were worn, liked or saved | ≥ 40% |
| Time to outfit | Opening the app → choosing a look | < 1 min |
| Wardrobe utilisation | Unique items worn in 30 days ÷ active items | +25% vs baseline |
| Tag correction rate | Items edited ÷ items tagged | < 15% |
| Fill-in-the-blank hit@3 | On the user's positive looks (Lab) | ≥ 60% |
| Hybrid vs LLM-only Elo | Blind comparisons | Hybrid ≥ LLM-only at 1000× lower latency |

All of these are computed inside the app (Today stats, Algorithm Lab).

## 9. Release plan

| Release | Scope | Status |
|---|---|---|
| v0.1 | LLM-only prototype | ✅ Superseded |
| **v1.0** | Fitora: hybrid engine, learning, Lab, desktop app, Docker, website + demo | ✅ Built 29 Nov 2026 |
| v1.1 | Gap insights, weakest-piece detection, notarised app | Next |
| v2.0 | Multi-user hosted version, collaborative filtering, optional shopping catalogue | Later |

## 10. Risks

| Risk | Mitigation |
|---|---|
| Wrong AI tags | Two-model cross-check, review queue, one-click edits that are never overwritten |
| Odd combinations | Compatibility rules + learned model + 3 diverse options + swap; feedback lowers similar looks |
| Small personal data → noisy metrics | Counts shown with every metric; warnings under 20 looks; distillation bootstraps training data |
| Wardrobe gaps (e.g. no formal shoes) | Gap insights (v1.1); visible formality reasons today |
| Polyvore licence (non-commercial) | Optional script only; personal models train on your own data |
| Unsigned Mac app friction | Documented "Open Anyway"; notarisation in v1.1 |
| Cloud model privacy | Blocked unless explicitly enabled; warning in Settings |

## 11. Open questions

1. Target the personal open-source tool, or a hosted multi-user product (v2.0)?
2. Default to the 4B vision model for faster onboarding on 8–16 GB machines?
3. Add shopping (gap-filling) recommendations, and how to keep them honest?
