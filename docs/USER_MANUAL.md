# Fitora user manual

Everything you need to install Fitora, use it every day, and shape its recommendations to your taste. No technical
knowledge needed: where a command is required, you can copy and paste it.

**Contents**
1. [What Fitora does](#1-what-fitora-does)
2. [Install and open Fitora](#2-install-and-open-fitora)
3. [Your first 15 minutes](#3-your-first-15-minutes)
4. [A tour of the app](#4-a-tour-of-the-app)
5. [How Fitora chooses outfits (in plain words)](#5-how-fitora-chooses-outfits-in-plain-words)
6. [Tweaking your recommendations](#6-tweaking-your-recommendations)
7. [Every setting explained](#7-every-setting-explained)
8. [Your data: backup, moving, resetting](#8-your-data-backup-moving-resetting)
9. [Updating Fitora](#9-updating-fitora)
10. [Troubleshooting](#10-troubleshooting)
11. [Words you may see](#11-words-you-may-see)

---

## 1. What Fitora does

Fitora is a personal stylist for the clothes you already own.

1. You photograph each piece of clothing once.
2. Fitora's AI describes every piece (what it is, its colour, how formal it is) and you check its notes.
3. Each day you tell Fitora about your day, for example *"office, client meeting at 11"*.
4. Fitora suggests **three complete outfits** from your wardrobe. Each one has a score and the reasons it was
   chosen.
5. When you wear, like or change an outfit, Fitora learns your taste.

**Privacy:** the AI runs on your own computer. Your photos are not uploaded anywhere unless you deliberately switch
on a cloud AI service (see [section 7](#7-every-setting-explained)).

## 2. Install and open Fitora

### On a Mac (recommended)

You need an Apple-silicon Mac (M1 or newer) with macOS 14 or later. 16 GB of memory is recommended.

1. Download **Fitora-macOS-arm64.dmg** from the website or the
   [releases page](https://github.com/joffin225/fitora/releases/latest).
2. Double-click the downloaded file and drag **Fitora** onto **Applications**.
3. Open Fitora from Applications. The first time, macOS warns you that the app is from the internet:
   - click **Done**;
   - open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**;
   - open Fitora again and confirm.
4. The **setup assistant** appears. It downloads the AI once, in three steps:

   | Step | What it is | Size |
   |---|---|---|
   | AI engine | The program that runs Fitora's models | about 0.9 GB |
   | Vision model | Describes your clothes and reads your photos. It needs the free app *Ollama*; click **Install Ollama for me** if asked | about 6 GB |
   | Fashion model | Understands style and finds matching pieces | about 0.8 GB |

   This takes 10–30 minutes depending on your internet. You can use your Mac meanwhile. If you quit, setup
   continues where it stopped next time.

   **Low on space or memory?** Click **Skip: use quick tags** at the vision-model step. Fitora still works: it tags
   clothes instantly, with a little less detail.
5. Click **Open Fitora**. From now on, Fitora opens straight to the app and works offline.

### On Windows or Linux

Fitora runs in your web browser using *Docker Desktop*, a free app.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Download Fitora: on the [GitHub page](https://github.com/joffin225/fitora), click **Code → Download ZIP**, and
   unzip it.
3. In the Fitora folder, copy the file `.env.example` and name the copy `.env`. Open it in a text editor and set a
   password on the line `FITORA_UI_PASSWORD=` (remove the `#` at the start of the line).
4. Open a terminal in that folder and run:
   ```
   docker compose up -d --build
   ```
5. Open <http://localhost:8000> in your browser and sign in with your password.

The first start downloads the AI models (several GB). To stop Fitora, run `docker compose down`. Your wardrobe is
kept.

### From the source code (for tinkerers)

```bash
git clone https://github.com/joffin225/fitora.git
cd fitora
scripts/run_local.sh          # macOS / Linux
.\scripts\run_local.ps1       # Windows PowerShell
```
Then open <http://localhost:8000>. Press `Ctrl + C` in the terminal to stop.

## 3. Your first 15 minutes

1. **Photograph your clothes.** Use one item per photo, laid flat or on a hanger, in reasonable light. The
   background doesn't matter. Shoes as a pair are fine.
2. **Add them:** **Wardrobe → Add clothes**. Drag the photos in (iPhone HEIC photos work), or put them in a folder
   and use **Import photo folder** (source version). Fitora removes hidden location data from your photos before
   anything else happens.
3. **Wait a little.** Each item is understood in the background: instantly with quick tags, or about 15–20 seconds
   per item with the vision model. You can keep using the app meanwhile.
4. **Check the tags:** **Review tags** shows the items where the AI wasn't sure first. Click **Looks right**, or
   **Edit** to correct something. **Confirm items without warnings** approves all the rest at once.
5. **Tell Fitora about you:** **Style profile**.
   - Add 1–3 photos of yourself and click **Analyse my look**. Fitora suggests colours that flatter you.
   - Add your **city** for daily weather.
   - Add your **favourite colours** and the **colours to avoid**.
6. **Get dressed:** **Today**. Pick an occasion, optionally describe your day, and click **Style me**.

## 4. A tour of the app

The menu on the left has three groups: **Style**, **Intelligence** and **You**. The pill at the bottom of the menu
shows the AI's status. Green bars mean it's ready; grey means something needs attention (click it to open Settings).

### Today
Your daily screen.
- **Top cards:** how many items you have, tags to check, outfits worn this month, and how much of your wardrobe you
  actually used in the last 30 days.
- **Next:** a purple hint that always tells you the most useful thing to do next.
- **What's today about?**
  - choose an occasion: Office, Casual, Date, Party, Formal, Travel, Sport, Home or Festive;
  - optionally describe your day in your own words;
  - choose an **Algorithm** (the default, *Hybrid ranker*, is best for most people, see
    [section 6](#6-tweaking-your-recommendations));
  - click **Style me**.
- **Each outfit card shows:**
  - the pieces, with the main piece shown large;
  - an **overall score** (0–100);
  - four **bars**: Compatibility, Occasion & weather, Your taste, Freshness;
  - **reasons**, colour-coded by the bar they came from (for example *"Navy + beige: neutral palette"*,
    *"Formality 4 for office"*);
  - if an AI-stylist algorithm was used, an **AI stylist note**.
- **Buttons on each card:**
  - **Wear today** logs the outfit. Those pieces rest for a few days so your wardrobe gets used evenly.
  - 👍 / 👎 tell Fitora you like or dislike the look. It learns from both.
  - 🔖 saves the look to **My looks**.
  - **⇄** (on any piece) swaps that piece. You see the alternatives ranked, with how much each would improve or
    lower the score. Your choice teaches Fitora too.
- **Show different options** gives three new looks with different tops.

### Wardrobe
All your clothes.
- **Add clothes** opens the drop area for new photos.
- **Filter** by type (Tops, Bottoms, Footwear, Layers, Accessories), or **search** by colour or type.
- **Badges:** *AI suggestion* (not checked yet), *Check tags* (the AI had a doubt), *Confirmed* (you checked),
  *Processing*, *Failed*.
- **Click an item** to open its page:
  - **Edit** its name, category, type, colour, pattern, material, formality (1 = loungewear, 5 = very formal),
    occasions and seasons, then **Save and confirm**. Your edits are never overwritten by the AI.
  - Untick **Include in recommendations** for items in the laundry, lent out or packed away.
  - **Complete the look** builds the best outfits around this piece.
  - **Visually similar** finds look-alike pieces (handy for duplicates). Looking alike doesn't mean they go together.
  - **Re-tag** asks the AI to describe it again. **Delete** removes it from Fitora (your original photo file is not
    touched).

### Review tags
The AI's notes stay *suggestions* until you confirm them. Items appear here first when:
- the name doesn't match the category (for example a shirt named "joggers");
- Fitora's two AI models disagree on what the item is;
- the AI wasn't confident;
- the item looks like a duplicate.

Fix or confirm them; it takes seconds and makes every recommendation better.

### My looks
Everything you **wore**, **saved** or **liked**, newest first.

### Style profile
- **Photos of you** and **Analyse my look**: the AI describes your colouring and build, and suggests colours and fits
  that flatter you. It never guesses identity, age or ethnicity.
- **Preferences:**
  - your name and city;
  - favourite colours, which get a bonus;
  - colours to avoid, which get a strong penalty;
  - styles you like;
  - notes for the AI stylist.

### Algorithm Lab
An optional "workshop" for curious users. See [section 6.4](#64-use-the-algorithm-lab).

### Settings
System health, AI models, privacy and your data folder. See [section 7](#7-every-setting-explained).

## 5. How Fitora chooses outfits (in plain words)

For every request, Fitora tries **every combination** of your tops, bottoms and shoes (often several hundred) and
gives each a score made of four parts:

| Part | Question it answers | Bar colour |
|---|---|---|
| **Compatibility** (40%) | Do these pieces go together? It looks at colours (neutrals with one accent work; clashing colours don't), similar formality, at most one bold pattern, and whether the pieces share a style | Pink |
| **Occasion & weather** (30%) | Does it suit the day? It checks the dress code of the occasion, your own words, the season, rain (no light trousers or suede), heat (no unnecessary jacket) and cold (add a layer) | Blue |
| **Your taste** (20%) | Is this you? It uses your favourite and avoided colours, flattering colours, and what you've worn, liked, disliked and swapped before | Violet |
| **Freshness** (10%) | Did you wear these recently? Pieces you just wore rest for a few days | Green |

It then picks three good looks that are **different from each other** and explains each one. A layer (jacket,
blazer) is only added when it helps or the weather is cold. A belt is added when the look calls for one.

Fitora never suggests clothes you don't own: every piece is checked against your wardrobe.

## 6. Tweaking your recommendations

Start at the top of this list. Most people never need to go further than step 2.

### 6.1 The everyday way: just react
| You want… | Do this |
|---|---|
| More looks like this one | 👍, **Wear today** or 🔖 |
| Fewer looks like this one | 👎 |
| The same look with a better piece | **⇄** on that piece, then pick an alternative |
| Something completely different | **Show different options** |
| An item never to be suggested for now | Open it → untick **Include in recommendations** |
| Better results overall | Keep tags accurate: **Review tags** |

Fitora retrains its taste model after each of these, in about a second.

### 6.2 Tell it about you
| You want… | Do this |
|---|---|
| Your favourite colours more often | Style profile → **Favourite colours** |
| A colour gone | Style profile → **Colours to avoid** |
| Colours that suit your skin tone | Style profile → add photos → **Analyse my look** |
| Weather-appropriate outfits | Style profile → **City** (and Settings → Weather: On) |
| Outfits for a specific situation | On Today, describe it: *"outdoor wedding, hot afternoon"* |
| A whole day built around one piece | Wardrobe → the item → **Complete the look** |

### 6.3 Choose an algorithm (on Today)

| Algorithm | Best for | Speed |
|---|---|---|
| **Hybrid ranker** (default) | Everyday use: balanced, explained, learns from you | Instant |
| **Hybrid + AI stylist** | Friendlier written notes: Fitora builds the outfits and the AI stylist picks three and explains them | 20–40 s |
| **AI stylist only** | Comparison with the "ask the AI" approach; good notes, less consistent | 30–70 s |
| **Rules only** | Low-power computers; colour and dress-code rules only | Instant |
| **Visual similarity** | Curiosity: pairs pieces that *look* alike, to show why that isn't enough | Instant |

The AI-stylist options need the vision model. If it is unavailable, Fitora falls back to the hybrid ranker and
tells you.

### 6.4 Use the Algorithm Lab

| Tab | What it does | When to use it |
|---|---|---|
| **Blind comparison** | Two hidden algorithms style the same request; you pick the better look; then it reveals which was which. Your vote also teaches Fitora your taste | Whenever you have a minute: 20+ votes give a fair ranking |
| **Leaderboard** | Ranks the algorithms by your votes (Elo rating, as used in chess) | To see which approach suits you |
| **Evaluate** | Measures Fitora on your own history. *Fill-in-the-blank*: hides one piece of each look you wore or liked and checks whether Fitora puts it back. *Without …* rows show what each of the four parts contributes | After you have worn/liked 20+ looks |
| **Ranking weights** | Four sliders for the four parts of the score (section 5) | To shift the balance, e.g. raise *Occasion & weather* if looks feel off-occasion, raise *Your taste* if they feel generic. Run **Evaluate** afterwards to check |
| **Models** | Trains Fitora's own **compatibility model** (it learns which pieces go together *for you*) | See 6.5 |

**Weight examples:**

| If outfits feel… | Try |
|---|---|
| Stylish but wrong for the occasion | Occasion & weather ↑ (0.40), Compatibility ↓ (0.30) |
| Correct but boring or generic | Your taste ↑ (0.30) |
| Always the same few clothes | Freshness ↑ (0.20) |
| Odd colour combinations | Compatibility ↑ (0.50) |

**Reset to defaults** brings back 0.40 / 0.30 / 0.20 / 0.10.

### 6.5 Train Fitora's own compatibility model (optional)
Algorithm Lab → **Models**:
- **Train from my feedback** learns from the looks you wore, liked and saved, and from the ones you disliked. It
  needs at least 8 liked/worn looks.
- **Teach from the AI stylist** has the local AI style your wardrobe for about 10 occasions (5–10 minutes), then
  learns from those looks. It's useful when you're new and have little feedback.

A trained model is switched on **only if it passes a quality check** (its validation score, called AUC, is at least
0.60). You can turn any model on or off in the table. Advanced users can also train a general model on the public
Polyvore dataset (research use only, needs a powerful computer); see
[DEPLOYMENT_AND_MODELS.md](DEPLOYMENT_AND_MODELS.md#43-learned-compatibility-model).

### 6.6 Change the AI models
Settings → **AI models**. All changes are optional.

| Change | Why | How |
|---|---|---|
| **Smaller vision model** (`qwen3-vl:4b-instruct`, or `qwen3-vl:2b-instruct` for 8 GB Macs) | Faster tagging, less memory; a little less detail | Type the name in **Model**, Save. If Fitora says the model isn't installed, open Terminal and run `ollama pull qwen3-vl:4b-instruct` |
| **Bigger vision model** (`qwen3-vl:30b-a3b-instruct`) | More accurate tags on 32 GB+ Macs | Same as above |
| **Quick tags** (Tagging → *Quick tags*) | No vision model at all: instant tags from the fashion model | Settings → Tagging |
| **Fashion embedding model** | *Marqo FashionSigLIP* (default, fashion-tuned), *FashionCLIP*, or *SigLIP 2* (general). Different models "see" style differently; compare them in the Lab | Choose it, Save. Fitora re-processes your wardrobe in the background (seconds) |
| **Cloud AI** (Google Gemini, OpenAI or another compatible service) | Faster or stronger tagging without a powerful computer | Provider: *Google Gemini* or *OpenAI-compatible*; Model (e.g. `gemini-3.8-flash`); API key from the provider; tick **Allow cloud AI providers**; Save |

**Privacy note for cloud AI:** with a cloud provider, your clothing photos and your style-profile photos are sent to
that company, and some free plans allow the provider to use them. Daily recommendations with the Hybrid ranker never
use the AI model, so they stay on your computer even then.

## 7. Every setting explained

**Settings → System health**

| Check | Green means | If red |
|---|---|---|
| AI model | The vision model is installed and running | Open the Ollama app (or run `ollama pull <model>`), or switch Tagging to Quick tags |
| Fashion embeddings | The fashion model is ready | Re-run the Setup Assistant (Mac app menu: Fitora → Run Setup Assistant…) |
| Storage | At least 2 GB free | Free some disk space |

**Settings → AI models**

| Setting | Default | What it does |
|---|---|---|
| Vision-language model provider | Ollama (local) | Where the AI that describes clothes runs: on your computer (Ollama), Google Gemini, or any OpenAI-compatible service |
| Model | `qwen3-vl:8b-instruct` | Which vision model to use (see 6.6) |
| Server URL | `http://localhost:11434` | Only for cloud or custom servers |
| API key | empty | Only for cloud providers. Stored on your computer; the field stays blank after saving |
| Allow cloud AI providers | Off | Safety switch: while off, Fitora refuses to send anything to a cloud AI |
| Fashion embedding model | Marqo FashionSigLIP | The model that understands style (see 6.6) |
| Tagging | Detailed tags | *Detailed* uses the vision model (about 15 s per item); *Quick* uses only the fashion model (instant) |
| Default algorithm | Hybrid ranker | What Today uses unless you pick another |
| Weather | On | Looks up today's weather for your city (only the city name is sent, to the free Open-Meteo service) |

**Settings → Data & privacy** shows where your data is stored and whether a password is set.

**Algorithm Lab → Ranking weights** holds the four sliders (section 6.4).

**Advanced (`.env` file, source and Docker versions):** `FITORA_UI_PASSWORD` (needed before sharing Fitora on a
network), `FITORA_PORT`, `FITORA_SEED_DIR` (the folder for **Import photo folder**). All options are listed in
`.env.example`.

## 8. Your data: backup, moving, resetting

**Where it lives**
- Mac app: `~/Library/Application Support/Fitora/data`. In Finder, press `Cmd + Shift + G` and paste that path, or
  use the menu **Fitora → Open Data Folder**.
- Source version: the `data/` folder inside the Fitora folder.
- Docker: the `data` volume.

The folder holds your photos (resized, with location data removed), the tags, your looks and feedback, and your
trained models.

**Back up:** quit Fitora and copy the whole `data` folder somewhere safe.

**Restore or move to another Mac:** install Fitora there and finish setup, then quit it. Replace its `data` folder
with your copy, and open Fitora again.

**Moving from the source version to the Mac app.** This applies if you tried Fitora from the source code first and
want your wardrobe, looks and training in the app.
1. Quit the Fitora app.
2. Open Terminal in the Fitora source folder and run:
   ```bash
   python3 scripts/move_data.py
   ```
3. Type `y` to confirm, then open the app.

The tool backs up whatever the app already had (to `data.backup-<date>`), copies everything safely, and keeps the
app's own settings.

**Start fresh:** quit Fitora, then delete (or rename) the `data` folder.

**Uninstall the Mac app:** delete Fitora from Applications and the folder `~/Library/Application Support/Fitora`.

## 9. Updating Fitora

- **Mac app:** menu **Fitora → Check for Updates…**. If a new version is available, download the new `.dmg` and
  drag Fitora to Applications, replacing the old one. Your wardrobe and settings are kept, because they live in
  the data folder, not in the app. If the new version needs a newer AI engine, the setup assistant updates it
  automatically.
- **Docker:** `git pull` (or download the new ZIP), then `docker compose up -d --build`.
- **Source:** `git pull`, then `scripts/run_local.sh`.

## 10. Troubleshooting

| Problem | Solution |
|---|---|
| "Fitora can't be opened because Apple cannot check it" | System Settings → Privacy & Security → **Open Anyway** (once) |
| Status pill is grey: *Setup needs attention* | Open Settings: each red check says what to do |
| "Ollama is not running" | Open the **Ollama** app (in Applications), wait a few seconds, refresh. Or switch to Quick tags |
| Items stuck on *Failed* | Wardrobe → **Retry failed**, or open the item → **Retry from the failed step** |
| A tag is wrong | Open the item, fix it, **Save and confirm**. It will never be overwritten |
| Outfits ignore the weather | Style profile → City, and Settings → Weather: On |
| The same clothes keep appearing | Mark items you wear with **Wear today** (they rest), raise **Freshness** in Ranking weights, or use **Show different options** |
| Office looks always end with sneakers | Fitora only uses what you own: add a photo of formal shoes |
| The Mac gets slow while tagging | It's the vision model working. Use a smaller model or Quick tags (6.6) |
| The first recommendation takes a few seconds | The fashion model loads once; later ones are instant |
| The page looks broken after an update | Reload: `Cmd + R` (Mac) or `Ctrl + F5` |

Logs for support: Mac app menu **Fitora → Show Logs**.

## 11. Words you may see

| Word | Meaning |
|---|---|
| **Tag** | The AI's description of an item: type, colour, pattern, formality, occasions, seasons |
| **AI suggestion / Confirmed** | Tags not yet checked by you / checked by you |
| **Formality 1–5** | 1 loungewear, 2 casual, 3 smart-casual, 4 business, 5 formal |
| **Vision model** | AI that looks at a photo and describes it (Qwen3-VL by default) |
| **Fashion (embedding) model** | AI that turns each photo into a "style fingerprint" so Fitora can compare clothes with each other and with your words |
| **Ollama** | Free app that runs AI models on your own computer |
| **Algorithm** | The method Fitora uses to pick outfits (section 6.3) |
| **Compatibility model** | A small AI Fitora can train to learn which pieces go together for you |
| **Elo** | A rating system (from chess) used to rank algorithms by your votes |
| **AUC** | A quality score from 0.5 (guessing) to 1.0 (perfect) |
| **Cloud AI** | An AI service on the internet (e.g. Google Gemini). Off unless you allow it |
