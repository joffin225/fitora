# Fitora's algorithms

How Fitora turns photos into outfit recommendations, which models it uses and why, how each part is evaluated,
and how this maps to the *AI-Powered Outfit Recommendation System* design specification.

---

## 1. The pipeline at a glance

```
            ┌────────────── once per garment (background job, checkpointed) ──────────────┐
 photo ──►  clean (rotate, strip GPS, resize) ─► EMBED (fashion model) ─► TAG (vision LLM or zero-shot) ─► CHECK (guardrails)
            └──────────────────────────────────────────────────────────────────────────────┘
                                                   │ vectors, style profile, tags, flags
 request ──► 1 RETRIEVE per slot ─► 2 ASSEMBLE all combos ─► 3 SCORE (hybrid) ─► 4 DIVERSIFY (MMR) ─► 5 EXPLAIN ─► 3 outfits
 (occasion,                                                       ▲
  your words,       feedback (wear/like/dislike/save/swap/votes) ─┴─► BPR preference model · learned compatibility model
  weather)
```

## 2. Understanding garments

| Step | Model / method | Output |
|---|---|---|
| Embed | **Marqo FashionSigLIP** (default, Apache-2.0), **FashionCLIP** (MIT) or **SigLIP 2** (Apache-2.0), chosen in Settings | 768-d image vector in a space shared with text |
| Style profile | Zero-shot: similarity to 8 style prompts (formal, smart casual, casual, athleisure, streetwear, ethnic, party, lounge) → softmax | Style distribution per item |
| Tag (detailed) | **Qwen3-VL 8B** via Ollama, JSON-schema output, validated with up to 2 re-asks | Category, type, colours, pattern, material, fit, formality 1–5, occasions, seasons, confidence |
| Tag (quick) | Zero-shot classification with the embedder (category → type → colour → pattern → formality ladder) | Same fields, instant, no LLM |
| Check | Deterministic guardrails | Flags: name/category mismatch, the two models disagree, low confidence, not clothing, possible duplicate (cosine ≥ 0.97) |

**Measured on a ~100-item test wardrobe:** the zero-shot category agreed with the LLM on 93% of items. The
disagreements were genuinely ambiguous or mis-tagged items (for example a shirt the LLM had named "joggers"), and
they were the ones flagged for review.

## 3. Recommending outfits (hybrid ranker)

**1. Retrieval.** Each slot (top, bottom, footwear, outerwear, accessory) keeps its best K items by context fit:
- `0.45 · formality fit` (distance to the occasion's target: office 4, formal 5, date/party/ethnic 3, casual/travel 2,
  sport/lounge 1)
- `0.20 · occasion tag`
- `0.15 · season fit`
- `0.20 · semantic match`: cosine between the request text ("an outfit for a date: rooftop dinner") and the item
  image, min-max normalised per slot

Weather rules adjust the scores: rain penalises light bottoms and open or suede shoes, heat penalises layers and wool,
and cold rewards layers. Recently worn items are ranked lower.

**2. Assembly.** Every top × bottom × footwear combination is scored: 12 × 10 × 6 = 720 per request. A layer is added
only if it raises the score by at least 0.015 or the weather is cold. A belt is added when the bottoms have loops and
the look is smart enough, with the shade matched to the shoes.

**3. Hybrid score.**

```
S_final = w1·S_compatibility + w2·S_context + w3·S_preference + w4·S_availability      (default 0.40 / 0.30 / 0.20 / 0.10)
S_compatibility = 0.35·colour harmony + 0.25·formality coherence + 0.15·pattern balance + 0.25·style coherence
                  (blended 50/50 with the learned model when one is trained and validated)
```

- **Colour harmony:** fashion colours are mapped to hue, saturation and lightness, with neutrals and earth tones as
  anchors. The rules reward neutral palettes, a single accent, and analogous or complementary pairs. They penalise
  clashing hues, too many colours and "matchy" repeats. Light/dark contrast between top and bottom adds a bonus.
- **Formality coherence:** based on the spread of formality across pieces (0 → 1.0, 1 → 0.88, 2 → 0.6 …).
- **Pattern balance:** solids or one statement pattern is best; competing patterns are penalised.
- **Style coherence:** the mean Bhattacharyya coefficient between the items' zero-shot style distributions, so
  pieces from the same style family pair well. This is a learned visual signal that is *not* raw visual similarity.
- **Context:** the slot-weighted item context above, minus a penalty if it's cold and there's no layer.
- **Preference:** 0.5 + explicit preferences (favourite or avoided colours, flattering colours from your style
  analysis, liked styles) + `0.5·tanh(w·φ(outfit))` from the BPR model.
- **Availability:** how fresh the pieces are (worn today 0.05 … 4+ days ago 1.0).

**4. Diversity.** Maximal Marginal Relevance picks 3 looks with `λ·score − (1−λ)·max similarity to looks already
chosen`, where similarity is 0.6·Jaccard of items + 0.4·cosine of mean embeddings. λ = 0.72, and no top repeats. The
chosen looks are then shown best-first.

**5. Explanation.** Reasons are generated from the very signals that produced the score: the colour rule, formality,
pattern, style, learned score, dress-code fit, semantic match, weather notes, freshness and preference notes. Each
reason is colour-coded by the signal it came from. Nothing is written after the fact.

**Item replacement.** For any piece, every alternative in that slot is re-scored with the rest of the look fixed,
and ranked by its score change.

## 4. The five algorithms (Algorithm Lab)

| Algorithm | Idea | Speed* |
|---|---|---|
| **Hybrid ranker** (default) | Sections 3.1–3.5 | 50 ms |
| **Hybrid + AI stylist** | Hybrid builds and scores 8 diverse complete looks; the LLM picks 3 and writes notes. It may only choose listed candidates, never add items | 20–40 s |
| **AI stylist only** | The v0.1 approach: the LLM composes outfits by ID from a rules shortlist; IDs are validated | 30–70 s |
| **Rules only** | Hybrid without embeddings (no semantic match, style coherence or learned model) | 30 ms |
| **Visual similarity** | Naive baseline: pairs pieces whose images look alike | 30 ms |

\*Apple-silicon laptop, 16 GB, ~100-item wardrobe. LLM-based algorithms fall back to the hybrid ranker, with a visible note, if the model
fails.

## 5. Learning from you

| Model | Data | Training | When |
|---|---|---|---|
| **BPR preference** (Bayesian Personalized Ranking) | Pairs: liked/worn/saved ≻ disliked/skipped looks from the same request; swapped-in ≻ swapped-out; Lab vote winner ≻ loser | SGD on `log σ(w·(φ⁺−φ⁻))` with L2; φ = [mean item embedding, colour bag, pattern bag, hashed type bag] | Background job after every feedback event (about a second) |
| **Compatibility set-transformer** (OutfitTransformer-style) | Positives: your worn/liked/saved looks and/or distilled stylist looks. Negatives: disliked looks + category-preserving swaps, 40% "hard" (visually similar replacement) | Item = projected embedding + category token; CLS token; 2-layer transformer encoder; BCE; AdamW; outfit-level train/validation split | On demand in Algorithm Lab → Models; switched on only if validation AUC ≥ 0.60 |
| **Distillation** ("Teach from the AI stylist") | The local LLM styles your wardrobe for 10–15 typical occasions → silver positives | Then trains the set-transformer | On demand (5–10 min) |
| **Polyvore prior** | Polyvore Outfits (research licence) | `scripts/train_polyvore.py` on a GPU; reports compatibility AUC and fill-in-the-blank accuracy; `--register` adds it to the Lab | Optional |

## 6. Evaluation (Algorithm Lab → Evaluate)

| Metric | How it is computed on your data |
|---|---|
| Fill-in-the-blank hit@1, hit@3, MRR | Hide one piece of each positive look; rank every wardrobe item of that slot with the rest fixed |
| Compatibility AUC | Positive looks vs disliked looks + one category-preserving swap per positive |
| Agreement with your votes | Share of blind-comparison votes where the current scoring ranks your winner higher |
| Ablations | The same metrics with each of the four signals switched off |
| Diversity | Mean Jaccard distance between the options shown together (60 days) |
| Coverage | Share of the active wardrobe that appeared in recommendations (60 days) |
| Utilisation | Share of the wardrobe actually worn (30 days) |
| Human pairwise evaluation | Blind comparison → Elo per algorithm (K = 24) |

Personal datasets are small, so counts are always shown next to the numbers, with a warning under 20 positive looks.

## 7. Mapping to the design specification

| Spec item | In Fitora 1.0 | Notes |
|---|---|---|
| FashionCLIP, SigLIP 2 embeddings | ✅ Both selectable; default Marqo FashionSigLIP | Comparing them is a one-click switch plus re-embedding (spec §9.2 ablation) |
| DINOv3 | ❌ | Gated download under a custom licence; not compatible with "open by default" |
| EfficientNetV2 supervised classifier | ❌ (not needed) | The vision LLM plus zero-shot classification cover tagging without labelled data |
| YOLO / multi-garment detection | ⏳ Roadmap | Today: one item per photo; flagged when no clothing is seen |
| OutfitTransformer (compatibility) | ✅ Compatibility objective | Simplified set-transformer; complementary-item retrieval training is on the roadmap |
| VICTOR (incompatible item identification) | ◐ Partial | Swap ranking shows which replacement improves the look; leave-one-out "weakest piece" is on the roadmap |
| Text2Outfit | ◐ Partial | Free-text context is matched to item images in the embedding space |
| Content-based filtering | ✅ | Attributes + embeddings |
| BPR | ✅ | Personal preference model |
| LightGCN, VBPR, MMGCN, SASRec | ❌ (deliberately) | Need multi-user interaction data, as the spec itself advises |
| Candidate retrieval → compatibility → personalisation → output | ✅ | Sections 3.1–3.5 |
| Negative sampling (random, category-preserving, hard) | ✅ | Plus explicit dislikes |
| Hybrid weighted ranking, weights validated experimentally | ✅ | Lab weights + evaluation + ablations |
| Diversity-aware ranking | ✅ | MMR |
| Explanations from actual signals | ✅ | Section 3.5 |
| Feedback: like, dislike, save, replace, alternatives, select | ✅ | Purchase/click-through when shopping integration exists |
| Polyvore Outfits | ✅ Training script | DeepFashion2 / Fashionpedia / IQON are not needed without detection or multi-user training |
| FAISS / pgvector / Qdrant | ✅ FAISS (optional, > 2,000 items) | Personal wardrobes use exact numpy search |
| PostgreSQL | ⏳ | SQLite (WAL) for single-user; Postgres for the multi-user version |
| Evaluation metrics, human pairwise evaluation, ablations | ✅ | Section 6 (NDCG@K needs multi-user ranking data) |
| Streamlit prototype → React | Replaced | Vanilla ES-module web app, per the local-first design spec (no build step, CSP-strict) |
| Docker, Git/GitHub | ✅ | Docker Compose; CI, Pages and Release workflows |
