# AMB-230 Digital Product Passport — setup guide

This package is the **judge/submission bundle** for the K-Dub Hacks 2026 Track 2
Digital Product Passport (product AMB-230, demo sales order SO-26-0388).

What's inside (relative to this guide's folder):

```
amb230_passport.sqlite       seeded reviewer DB (root; what the web app serves by default)
amb230_passport.sqlite-journal   default seed's journal, safe to delete
generate-db/                 FastAPI + Jinja2 app + importer (package `passport/`)
generate-db/amb230_passport.sqlite  reset seed (pristine, before any demo imports)
generate-db/.env             pre-configured: live Spur key (spur-glm-5-3) + offline replay
                             dir (captures). Both work together: the two staged imports run
                             instantly offline from replay; anything else (a different
                             document) runs through the live key. Care: this is a shared
                             sponsor credential — do not upload the file or paste the key
                             anywhere public. (hidden file — check "show hidden items")
generate-db/.env.example     what a real Spur key run looks like
generate-db/captures/        recorded Spur replay captures (JSON files for two imports)
data/Avonbrook/              every DB row cites a file here (4 personal-leaning files removed)
deliverables/                final EN + FR demo videos (mp4)
plan/                        architecture and demo notes
README.md                    data model + CLI quick start (lower-level)
```

## 1. Requirements

* Python 3.11+ on your PATH (3.13 works)
* Any modern browser
* Optional: nothing. The bundled `generate-db/.env` is pre-configured with a
  live Spur key for anything the replay captures don't cover — the two staged
  imports run instantly offline from `captures/`, no network required.

## 2. Full setup (copy-paste)

```powershell
# 1. from the folder you unzipped (the one containing this SETUP.md)
cd generate-db

# 2. virtualenv + deps
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. run the web app
.\.venv\Scripts\python.exe -m app
#   -> Serving at http://127.0.0.1:8000
```

The server binds **8000** by default and serves the **root** `amb230_passport.sqlite`.
Open `http://127.0.0.1:8000/` — the reviewer login is **Paul Beaudry / demo**
(or click Sign in as demo reviewer on /review).

## 3. Verify the demo state before showing judges

Sign in and open the order: `http://127.0.0.1:8000/review/orders/SO-26-0388`

You should see:
* two **confirmed** order requirements (Recycled content ≥30%, Aluminium origin 100%)
* one **Production** follow-up request for the missing order→lot allocation
* the product panel with **draft 1.24 kg / spec 1.42 kg** claims and an
  approved released-weight target
* a **published passport** at `http://127.0.0.1:8000/passport/AMB-230`
  (includes the QR code; scan it or open the shown short link)
* private pages (order, sources, review) require the reviewer session;
  the public passport page does not.

If the DB has drifted from that state (you ran parts of the story), reset:

```powershell
# from generate-db\
.\.venv\Scripts\python.exe -m passport reset --source ..\amb230_passport.sqlite-journal---reset-seed
```

If `reset` is not available in your build, copy the pristine seed:
```powershell
Copy-Item generate-db\amb230_passport.sqlite .\ -Force
```
(that resets to the packaged "before demo imports" state)

## 4. Run the whole story from a clean seed (recommended for a fresh demo)

```powershell
# 1. reset (see section 3), then
cd generate-db; .\.venv\Scripts\python.exe -m app      # terminal 1

# 2. browser: sign in at http://127.0.0.1:8000/review, open SO-26-0388,
#    open the cited sources from their citations (links on the order page)

#    - UI: from an order or product page, Buyer follow-up email +
#      Supplier datasheet forms take the paths below
#    - CLI:
.\.venv\Scripts\python.exe -m passport import Avonbrook/02_Sales/LindqvistHaag/RE_DPP_data_lot_level_followup.eml
.\.venv\Scripts\python.exe -m passport import Avonbrook/03_Purchasing/Alumarel_FR/Fiche_technique_6061-T6_rev2026-05.pdf
# note: the datasheet PDF path differs from the root README's older path
#       (Fiche_technique_6061-T6_rev2026-05.pdf is the current file)

# 4. confirm the two unbound customer requirements on the order page
#    (attributions are reviewer decisions)

# 5. record the Production follow-up for the missing order→lot allocation
#    (button unlocks after attribution is confirmed)

# 6. approvals (UI or CLI):
.\.venv\Scripts\python.exe -m passport evidence AMB-230 --field net_mass
.\.venv\Scripts\python.exe -m passport approve <claim-id> --reviewer "Name"
#    claim ids are in the evidence panel at /review/products/AMB-230

# 7. publish the versioned snapshot
.\.venv\Scripts\python.exe -m passport publish AMB-230 --by "Name"

# 8. public page + QR: http://127.0.0.1:8000/passport/AMB-230
#    open the QR link in a signed-out browser to see the published passport;
#    /review/* and raw source files 403/redirect when signed out.
```

### The story in order (what the judges should see)

1. reset seed (section 3), start server
2. reviewer login (Paul Beaudry / demo), open SO-26-0388, open cited sources
3. imports: replay mode shows the replay badge; with a real key in `.env`
   it runs live AI instead
4. confirm both order requirements on the order page (reviewer decision)
5. Production follow-up for the missing order→lot allocation
6. approve released weight 1.42 kg from the order ack (claim id 20)
7. publish → visit /passport/AMB-230 signed-out (QR link, second browser)

Reset between practice runs — see section 3.

Access model, verified against the packaged server:
1. reviewer-only: everything under `/review/*` requires the session
   cookie — signed-out visitors bounce to the login page
2. `/passport/{code}` is public: published snapshot + QR, no login
3. source files are only readable via `/review/sources/{id}` with reviewer
   auth; no direct file URLs

## 5. Where things live (quick map)

```
app/server.py          FastAPI app (routes: /review/*, /passport/{code})
app/templates/         Jinja2 pages (order/product/passport/import/publish)
passport/              importer + evidence engine (package `passport`)
passport/schema.sql    DB schema (source_files, claims, order_requirements, ...)
amb230_passport.sqlite seeded DB (root) — served by default
generate-db/captures/  replay captures for the two demo imports
data/Avonbrook/        all cited source files (PDF/emails/xlsx)
```

## 6. AI vs offline mode (what to tell judges)

The importer shows which mode it used:
* **Replay mode** — re-serves the two staged imports instantly from
  `generate-db/captures/`, same result, no network. The shipped `.env` runs
  this for the staged email and datasheet.
* **LLM mode** — your live `OPENAI_API_KEY` (Spur) does grounded extraction
  (buyer email text + text-readable PDF, no OCR), then deterministic
  post-processing (ID matching, units, validation) runs after it.

As shipped, both are set at once: replay-registered prompts are served
instantly; anything the captures don't cover goes through the live key.
To change behavior, edit `generate-db/.env`:
```
# pure-offline demo (no network at all): comment out the key line
# OPENAI_API_KEY=...
# pure-live demo (every import through the LLM): comment out the replay line
# PASSPORT_LLM_REPLAY_DIR=captures
```

## 7. Package smoke test (command line)

The seed ships with **zero review decisions and zero publications** by design —
the passport page at `/passport/AMB-230` returns 404 "not published" until you
publish once (that is part of the judge story). To fill it immediately:

```powershell
cd generate-db
.\.venv\Scripts\python.exe -m passport evidence AMB-230 --field net_mass
#   -> claims 11/12/20 pending (11 = 1.42 kg spec sheet, 12 = 1.24 kg draft, 20 = 1.42 kg order ack)

.\.venv\Scripts\python.exe -m passport approve 20 --reviewer "Paul Beaudry"
#   -> {"decision_id": 1}

.\.venv\Scripts\python.exe -m passport publish AMB-230 --by "Paul Beaudry"
#   -> {"publication_id": 1}  -> /passport/AMB-230 now shows the published passport + QR
```

(To instead demo the live story, follow section 4 from a clean seed.)

## 8. Videos

`deliverables/amb230_dpp_demo_en.mp4` and `amb230_dpp_demo_fr.mp4` — the two-minute EN/FR
judge demo (login → order → imports → follow-up → approval → publish →
signed-out QR passport). Both show every screen the judge story needs; the FR
cut is the same story labelled in French.

## 9. Notes and caveats

* Serves only from the working DB you point it at (`PASSPORT_DB` env var
  overrides). Journal files next to a DB are SQLite artifacts, not corruption.
* `data/Avonbrook/` is the fictitious sponsor dataset; the DB cites files
  by relative path, so don't move it out of `data/Avonbrook/` inside the bundle.
* Removed from this bundle as too personal-adjacent even for a demo:
  `data/Avonbrook/99_Misc/HR_export_contacts_DO_NOT_SHARE.xlsx`,
  `Fantasy_Hockey_Pool_2025-26.xlsx`, `Holiday_Party_2025.eml`,
  `Lunch_order_Friday.eml`. The app never needs them.
* `generate-db/.env` carries a shared sponsor credential. Transfer this
  bundle privately (as you are doing with the zip) and never push the `.env`
  or paste the key into a public repo, screenshot, or chat. The `.gitignore`
  blocks `.env` from git by design.
* Port binding: if 8000 is taken, set `PASSPORT_PORT=8001` (or any free port)
  before launching.
* Source files are served to reviewers only through the app (`/source/...`
  route) — never through the filesystem, and never to signed-out visitors.
