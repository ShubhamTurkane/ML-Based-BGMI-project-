# CheatCheck-BGMI

CheatCheck-BGMI is a web app that looks at a screenshot of a BGMI player's stats and gives an **indicative** fair-play analysis.

You upload a stats screenshot. The backend reads the numbers from the picture (OCR), turns them into features, scores three cheat types (aimbot, recoil script, wallhack) with a scikit-learn model, explains the score with SHAP or a rule-based ranking, and returns a verdict. The frontend shows the result in a dark, yellow-accented gaming UI with two pages: **Home** and **Check Player**. You can also download the result as a PDF report.

> **Indicative, not proof.** A score is a pattern match on a handful of numbers. It can be wrong. Never accuse or ban anyone based on this tool alone.

> **Unofficial fan project.** Not affiliated with or endorsed by KRAFTON or BGMI; BGMI and KRAFTON are trademarks of their owners.

## Screenshots

The examples below use fictional stats. [See the dataset audit and evaluation plan](docs/DATASET.md#audit-of-the-bundled-data).

![CheatCheck home](docs/ui-reference/community-home.png)
![Reviewing missing values](docs/ui-reference/community-review.png)
![Example analysis](docs/ui-reference/community-report.png)

## How it works

```
Raster screenshot (first frame or page)
   |
   v
Validate file (type, size, dimensions, not blank)        core/validators.py
   |
   v
OCR with EasyOCR or Tesseract, up to two passes              core/ocr.py
   |
   v
Parse stats from the text (matches, K/D or F/D, headshot %, core/parser.py
wins, top 10, damage, optional 7-day K/D)
   |
   v
Build features + estimates                                core/features.py
   |
   v
Score three cheat types                                   ml/model.py
(trained model if present, otherwise heuristic)
   |
   v
Explain the top reasons (SHAP or z-score ranking)         ml/explain.py
   |
   v
Verdict + JSON response  ->  React UI  ->  optional PDF   services/*.py
```

In plain words: the server reads the numbers off the picture, compares them with what a typical player looks like, and turns the difference into three percentages. The biggest percentage decides the verdict.

## Project structure

```
CheatCheck-BGMI/
├── README.md
├── .gitignore
├── render.yaml
├── docs/
│   └── ui-reference/
│       └── .gitkeep
├── backend/
│   ├── requirements.txt
│   ├── .env.example
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── api/
│       │   └── routes/
│       │       ├── health.py
│       │       ├── analyze.py
│       │       └── report.py
│       ├── core/
│       │   ├── ocr.py
│       │   ├── parser.py
│       │   ├── validators.py
│       │   └── features.py
│       ├── ml/
│       │   ├── train.py
│       │   ├── model.py
│       │   ├── explain.py
│       │   └── artifacts/
│       │       └── .gitkeep
│       ├── schemas/
│       │   └── analysis.py
│       ├── services/
│       │   ├── analysis_service.py
│       │   └── report_service.py
│       ├── data/
│       │   ├── raw/
│       │   │   └── .gitkeep
│       │   └── processed/
│       │       └── .gitkeep
│       ├── notebooks/
│       │   └── .gitkeep
│       └── tests/
│           ├── test_parser.py
│           ├── test_features.py
│           └── test_api.py
└── frontend/
    ├── .env.example
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── api/
        │   └── client.js
        ├── styles/
        │   ├── index.css
        │   └── theme.css
        ├── utils/
        │   ├── constants.js
        │   └── formatters.js
        ├── hooks/
        │   ├── useAnalyze.js
        │   └── useTheme.js
        ├── pages/
        │   ├── Home.jsx
        │   └── CheckPlayer.jsx
        └── components/
            ├── layout/
            │   ├── Navbar.jsx
            │   ├── ThemeToggle.jsx
            │   └── PageBackground.jsx
            ├── common/
            │   ├── Button.jsx
            │   ├── DropZone.jsx
            │   └── Panel.jsx
            ├── home/
            │   ├── Hero.jsx
            │   ├── UploadCard.jsx
            │   ├── WhatThisToolDoes.jsx
            │   └── HowItWorks.jsx
            └── check/
                ├── StepTracker.jsx
                ├── PlayerStatsPanel.jsx
                ├── ScreenshotPreview.jsx
                ├── ModeRegionSelect.jsx
                ├── AnalysisPanel.jsx
                ├── charts/
                │   ├── BehaviorRadar.jsx
                │   ├── KDTrendChart.jsx
                │   └── PlayerVsNormal.jsx
                └── verdict/
                    ├── VerdictCard.jsx
                    ├── CheatProbabilities.jsx
                    ├── WhyWeThinkSo.jsx
                    └── ActionButtons.jsx
```

## Local setup

### Requirements

- **Python 3.11.** This is the version Render uses and the version the project was checked with. Do not use Python 3.13: the pinned PyTorch (2.2.x) and NumPy (1.26.x) publish no wheels for it, so `pip install -r requirements.txt` fails. Vercel uses a separate Python 3.12 inference package.
- Node.js 18 or newer.

### Backend

Run everything from inside `backend/`.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

On Windows (PowerShell):

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

The first install is large because of PyTorch (CPU build) and EasyOCR. The first time OCR runs, EasyOCR downloads its language models (about 100 MB) into `~/.EasyOCR`.

Open `http://localhost:8000/api/health` to check the server. With the bundled classifier you should see a response like this.

```json
{"status":"ok","ocr_ready":false,"model_source":"trained","version":"1.0.0"}
```

`ocr_ready` turns `true` once the OCR models have loaded.

Run the tests from `backend/`. The integration test uses the bundled English OCR data.

```bash
python -m pytest tests -q
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open `http://localhost:5173`. Run `npm test` for upload and routing checks. Leave `VITE_API_BASE_URL` empty to use same-origin `/api` paths. Vite proxies them to `http://127.0.0.1:8000` during development and preview. Production builds ignore a local loopback URL left in `.env`. A separate deployment can specify an HTTPS API origin.

### Interface and screenshot review

CheatCheck is an independent community tool. The frontend serves Teko and Barlow locally through Fontsource and uses `frontend/public/hero/hero-bg.png` as the backdrop. The shared palette, home page and player check styles are in `frontend/src/styles/`.

Upload a screenshot or paste it from the clipboard. On Home, select **Analyze stats** after choosing the file. On Check Player, use **Analyze**. The parser checks aligned Eliminations or Finishes counts against matches and the displayed F/D ratio. It requests review when the tiles disagree. You can open **View screenshot** in the review form, or use **Edit stats** after a completed scan. A failed submission keeps your corrections available for retry.

## API reference

Base URL locally: `http://localhost:8000`.

### `GET /api/health`

```json
{"status":"ok","ocr_ready":true,"model_source":"heuristic","version":"1.0.0"}
```

| Field | Meaning |
| --- | --- |
| `status` | Always `"ok"` when the server is up |
| `ocr_ready` | `true` once the configured OCR reader has initialized on this instance |
| `model_source` | `"trained"` if a trained model artifact was loaded, otherwise `"heuristic"` |
| `version` | App version |

### `POST /api/analyze`

The server identifies raster images from their contents. Supported formats include PNG, JPEG/JFIF, WebP, GIF, BMP, TIFF, HEIC/HEIF, AVIF, JPEG 2000, TGA, QOI and PPM. The first frame or page is oriented and converted to RGB, with transparency composited onto white. The server rejects empty, unreadable or uniform images and skips document renderers such as EPS, SVG and PDF. Some formats can be analyzed even when the browser cannot preview them.

`multipart/form-data` with these fields:

| Field | Required | Allowed values | Default |
| --- | --- | --- | --- |
| `file` | yes | Decodable raster image, up to `MAX_UPLOAD_MB` (8 MB), between 300x200 and 8000x8000 px | - |
| `game_mode` | no | `Solo`, `Duo`, `Squad` | `Squad` |
| `region` | no | `Asia`, `Europe`, `North America`, `South America`, `Middle East` | `Asia` |
| `perspective` | no | `Classic (TPP)`, `Classic (FPP)` | `Classic (TPP)` |

Example:

```bash
curl -F "file=@player_stats.png" -F "game_mode=Squad" -F "region=Asia" \
     -F "perspective=Classic (TPP)" http://localhost:8000/api/analyze
```

Response (`AnalysisResponse`):

```json
{
  "analysis_id": "a1b2c3d4e5f6",
  "created_at": "2026-11-07T05:00:00Z",
  "scan_time_seconds": 2.3,
  "filename": "player_stats.png",
  "meta": {
    "game_mode": "Squad",
    "region": "Asia",
    "perspective": "Classic (TPP)",
    "model_source": "heuristic",
    "low_sample": false,
    "imputed_fields": [],
    "ocr_mean_confidence": 0.91
  },
  "stats": {"matches": 284, "kd_ratio": 12.6, "headshot_pct": 78.4, "wins": 112, "top10": 215, "damage": 2573},
  "radar": [{"key": "headshot_rate", "label": "Headshot Rate", "value": 78}],
  "comparison": [{"key": "headshot_rate", "label": "Headshot Rate", "value": 76.8, "unit": "%", "normal": 25, "fill": 0.768, "estimated": false}],
  "kd_trend": null,
  "probabilities": {"aimbot": 84, "recoil_script": 38, "wallhack": 9},
  "verdict": {"level": "cheat", "label": "AIMBOT", "title": "SUSPECTED CHEAT", "confidence": 84},
  "reasons": [{"key": "headshot", "icon": "crosshair", "text": "Headshot rate far above normal."}]
}
```

| Field | Meaning |
| --- | --- |
| `analysis_id` | 12 hex characters, unique per analysis |
| `created_at` | ISO-8601 UTC time |
| `scan_time_seconds` | Total server time for the request |
| `filename` | Cleaned name of the uploaded file |
| `meta.model_source` | `"trained"` or `"heuristic"` |
| `meta.low_sample` | `true` when the player has fewer than `MIN_MATCHES_FOR_CONFIDENCE` matches (no verdict is issued) |
| `meta.imputed_fields` | Optional stats that were not found and were filled with typical values (any of `wins`, `top10`, `damage`) |
| `meta.ocr_mean_confidence` | Average OCR confidence, 0 to 1, or `null` for manual review |
| `meta.ratio_label` | `K/D` or `F/D`. When only F/D is available, the model uses it as an estimate for its K/D input (`stats.kd_ratio`). |
| `meta.reviewed` | `true` for manually submitted stats |
| `stats` | Numbers read from the screenshot or reviewed by the user. `wins`, `top10`, `damage` can be `null`. Damage can have a fractional part. |
| `radar` | Five axes, each 0 to 100 (`headshot_rate`, `reaction_time`, `recoil_control`, `kd_spike`, `damage_match`) |
| `comparison` | Player value vs a typical player for headshot rate, reaction time (ms), recoil control. `fill` is the bar length (0 to 1). `estimated: true` means the value is derived, not read |
| `kd_trend` | Seven `{day, kd}` points, or `null` when the screenshot did not contain seven daily values |
| `probabilities` | Integer 0 to 100 for `aimbot`, `recoil_script`, `wallhack` |
| `verdict` | See below |
| `reasons` | 0 to 3 items. `icon` is `crosshair`, `bolt` or `trend` |

**How the verdict is chosen.** Take the highest of the three probabilities.

| Top probability | `level` | `title` | `label` | `confidence` |
| --- | --- | --- | --- | --- |
| 70 or more | `cheat` | `SUSPECTED CHEAT` | `AIMBOT`, `RECOIL SCRIPT` or `WALLHACK` | the top probability |
| 45 to 69 | `suspicious` | `SUSPICIOUS ACTIVITY` | same as above | the top probability |
| below 45 | `clean` | `NO CHEAT DETECTED` | `NONE` | 100 minus the top probability |

The two thresholds can be changed with `CHEAT_THRESHOLD` and `SUSPICIOUS_THRESHOLD`. The percentages are model scores. They have no calibration against real-player outcomes. Below the minimum match count or in the [documented training gap](docs/DATASET.md), `level` is `insufficient`, `title` is `NEED MORE DATA`, and the zero scores stand for a withheld result. Check `reasons` for details.

### `POST /api/review`

If a scan returns `insufficient_stats`, Check Player pre-fills the review form using `detail.partial_stats` and `detail.ratio_label`. Check the ratio label and supply the missing values. The browser sends only JSON for review and keeps the screenshot local during this step.

```json
{"ratio_label":"F/D","stats":{"matches":120,"kd_ratio":3.75,"headshot_pct":14.5,"wins":18,"top10":65,"damage":612.7}}
```

Enter the headshot percentage in percentage points. The optional fields `filename`, `game_mode`, `region` and `perspective` go alongside `stats`. The response uses the same scoring rules and schema as an automatic scan. F/D and K/D can differ, and the simulated training data does not validate this substitution for real players.

### `POST /api/report`

Send the full `AnalysisResponse` JSON from `/api/analyze` or `/api/review` as the request body. The response is a PDF.

```
Content-Type: application/pdf
Content-Disposition: attachment; filename="cheatcheck-report-<analysis_id>.pdf"
```

### Rate limit

`POST /api/analyze`, `POST /api/review` and `POST /api/report` share the per-IP limit of `RATE_LIMIT_PER_MINUTE` requests per minute (default 20, set to 0 to switch it off). Going over returns `429` with a `Retry-After` header.

### Errors

Every error has the same shape:

```json
{"detail": {"code": "insufficient_stats", "message": "Some stats could not be verified. Check the highlighted values.", "missing_fields": ["kd_ratio"], "partial_stats": {"matches":120, "headshot_pct":14.5}, "ratio_label":"F/D"}}
```

`missing_fields` only appears when it is relevant.

| Code | HTTP | When it happens |
| --- | --- | --- |
| `invalid_file_type` | 415 | No supported raster decoder recognizes the file content |
| `file_too_large` | 413 | File is bigger than `MAX_UPLOAD_MB` |
| `invalid_image` | 400 | Empty file, unreadable image, or dimensions outside 300x200 to 8000x8000 |
| `blank_image` | 400 | The image is blank or one flat colour |
| `ocr_failed` | 422 | The OCR engine failed on the image |
| `insufficient_stats` | 422 | A required value is unreadable or a detected field is inconsistent. Check `missing_fields` and retain `partial_stats` |
| `invalid_request` | 422 | Missing field, bad `game_mode` / `region` / `perspective`, or a bad report body |
| `rate_limited` | 429 | Too many requests |
| `internal_error` | 500 | Unexpected server error |

### Backend environment variables

All of these are optional. Copy `backend/.env.example` to `backend/.env` and change what you need.

| Variable | Default | What it does |
| --- | --- | --- |
| `APP_ENV` | `development` | `development` or `production` |
| `CORS_ORIGINS` | See `backend/.env.example` | Comma-separated list of websites allowed to call the API |
| `CORS_ORIGIN_REGEX` | matches `https://cheat-check-bgmi-*.vercel.app` | Extra pattern for Vercel preview URLs. Set it to empty to turn it off |
| `MAX_UPLOAD_MB` | `8` | Upload size limit |
| `OCR_ENGINE` | `easyocr` locally, `tesseract` on Vercel | Tesseract uses bundled English data |
| `OCR_LANGS` | `en` | EasyOCR languages, comma-separated |
| `OCR_GPU` | `false` | Keep `false` on Render |
| `OCR_MAX_SIDE` | `1600` | Images with a longer side are shrunk to this before OCR. Lower it to save memory and time |
| `OCR_CONCURRENCY` | `1` | How many OCR jobs may run at once. Keep `1` on small servers |
| `EASYOCR_MODEL_DIR` | empty | Folder for the EasyOCR models. Empty means `~/.EasyOCR` |
| `WARMUP_OCR` | `true` | Load the OCR models in the background when the server starts |
| `RATE_LIMIT_PER_MINUTE` | `20` | See Rate limit above |
| `MODEL_PATH` | `app/ml/artifacts/model.joblib` | Where the trained model is loaded from |
| `CHEAT_THRESHOLD` | `70` | Verdict `cheat` starts here. Must be higher than `SUSPICIOUS_THRESHOLD` |
| `SUSPICIOUS_THRESHOLD` | `45` | Verdict `suspicious` starts here |
| `DAMAGE_FIELD_MODE` | `average` | `average` if the screenshot shows damage per match, `total` if it shows lifetime damage |
| `MIN_MATCHES_FOR_CONFIDENCE` | `20` | The trainer filters smaller samples and the API withholds the verdict |

## The heuristic fallback and how training replaces it

### Before training

You do not need a dataset to run the app. When there is no trained model file, the backend uses a **heuristic**: a fixed, hand-written scoring rule. It works like a checklist with weights, then squashes the total into a 0 to 100 percentage:

- **Aimbot** goes up with a very high headshot rate, a very high K/D, and a very fast estimated reaction time.
- **Recoil script** goes up with near-perfect estimated recoil control and very high damage per match.
- **Wallhack** goes up with a very high top 10 rate, a very high win rate and a very high K/D.

The same input always gives the same output (it is deterministic). The response says `"model_source": "heuristic"`, and so does `/api/health`.

### After training

When a trained model exists, the backend loads it automatically and the response says `"model_source": "trained"`. Where installed, SHAP estimates how much each stat affected the score. The lightweight Vercel package uses rule-based explanations for the same classifier.

The backend loads the model once, the first time it is needed. **Restart the server after training** so it picks up the new files.

The model is safe to swap in: if the saved file cannot be loaded, or it was trained on a different feature list than the current code uses, the backend logs a warning and keeps using the heuristic.

### Training data schema

The bundled model was trained on 3,000 simulated profiles. Use the [dataset guide](docs/DATASET.md) to generate the CSV or merge independently labelled records.

| Column | Required | Type | Notes |
| --- | --- | --- | --- |
| `matches` | yes | integer | Integer from `MIN_MATCHES_FOR_CONFIDENCE` through 200000 |
| `kd_ratio` | yes | number | Between 0 and 100 |
| `headshot_pct` | yes | number | Between 0 and 100 |
| `wins` | no | integer | Not more than `matches` |
| `top10` | no | integer | Not more than `matches` |
| `damage` | no | number | Meaning depends on `DAMAGE_FIELD_MODE`. In `average` mode it is damage per match, between 0 and 5000 |
| `aimbot` | yes | 0 or 1 | Label |
| `recoil_script` | yes | 0 or 1 | Label |
| `wallhack` | yes | 0 or 1 | Label |

Rules the trainer enforces:

- Column names are case-insensitive. Labels can also be written `true/false` or `yes/no`.
- At least 100 usable rows. Repeated player IDs, identical stat rows and wins greater than top-10 finishes must be resolved before training.
- Every label needs at least 2 examples of each class (0 and 1).
- Rows with a core stat outside its range are dropped. Optional values that are impossible are cleared and treated as missing.
- Use the same `DAMAGE_FIELD_MODE` for training and for serving.

Example header and row:

```
matches,kd_ratio,headshot_pct,wins,top10,damage,aimbot,recoil_script,wallhack
284,12.6,78.4,112,215,2573,1,0,0
```

### Train

Run this from inside `backend/`:

```bash
python -m app.ml.train --data app/data/processed/train.csv
```

Other options: `--out-dir`, `--test-size` (default 0.2), `--seed`, `--n-estimators` (default 300), `--cv-folds` (default 5).

It prints precision, recall, F1 and ROC-AUC for each cheat type (on a held-out test set and with cross-validation), then writes two files into `backend/app/ml/artifacts/`:

- `model.joblib` - the trained model
- `metadata.json` - feature names, metrics, row counts and library versions

If the CSV is missing, the command stops with a clear message and exit code 2.

## Limitations

- **Reaction time and recoil control are estimates.** A stats screenshot does not contain them. They are calculated from headshot rate, K/D and damage, and are marked `estimated: true` in the response and "est." in the UI. Treat them as a summary of the other numbers, not as separate evidence.
- **The 7-day K/D trend only appears when the screenshot contains it.** If seven daily values are not found, `kd_trend` is `null` and the UI omits the chart. The app never makes up a trend.
- **OCR accuracy depends on screenshot quality.** Blurry, cropped, compressed, very dark or heavily themed screenshots can be misread. A wrong digit changes the result.
- **The heuristic is a rule of thumb, not a trained detector.** Until you train a model on real labelled data, the percentages only measure how unusual the numbers look.
- **High stats are not cheating.** Skilled players, small samples and stat-padding all exist. The app withholds a verdict below the match minimum and in known gaps or above the ratio and headshot maxima recorded in the model metadata.
- **Results are not proof.** Do not use them to accuse, report or punish anyone.

## Deployment

### Vercel frontend and API

Use `frontend` as the Vercel project root and the Vite preset. Keep access to files outside the project root enabled. Leave `VITE_API_BASE_URL` unset. The Vite build runs `npm run build` and outputs `dist`. The Python function in `frontend/api/[route].py` serves `/api/health`, `/api/analyze`, `/api/review` and `/api/report`. The uv path dependency in `frontend/pyproject.toml` packages `../backend` with the trained forest and the [English Tesseract weights](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata) under the [Apache 2.0 license](backend/app/core/tessdata/LICENSE).

Check [production health](https://ml-based-bgmi-project.vercel.app/api/health) after a deployment. Expect `status=ok` and `model_source=trained`. OCR readiness may be false while the instance starts. Verify a stats image and PDF through [Check Player](https://ml-based-bgmi-project.vercel.app/#/check).

The app accepts images up to 8 MiB. For the [default Vercel request limit](https://vercel.com/docs/functions/limitations#request-body-size), the browser tries to resize and JPEG-encode images over 4 MiB before upload. An oversized file that the browser cannot decode or shrink may still return 413. Export that screenshot under 4 MiB or use a dedicated API.

### Optional standalone backend on Render

`render.yaml` in the repo root already describes the service. You can use it as a Blueprint, or create a Web Service by hand with the same values.

| Setting | Value |
| --- | --- |
| Root directory | `backend` |
| Runtime | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |
| Plan | The blueprint uses `free`. Check available memory before choosing an OCR engine. |

**Memory.** PyTorch and EasyOCR together need well over 1 GB of RAM once the models are loaded, plus extra while a screenshot is being read. The 512 MB plans will run out of memory. Use the `standard` plan (2 GB) or bigger. Keep `OCR_CONCURRENCY=1` so two screenshots are not processed at the same time, and lower `OCR_MAX_SIDE` if memory is still tight.

**First request and model download.** EasyOCR downloads its models the first time a reader is created. With `WARMUP_OCR=true` this starts in the background when the service boots, and `/api/health` shows `"ocr_ready": false` until it finishes. If someone uploads a screenshot before that, the first analyze request has to wait for the download and can be slow. Render's disk is wiped on each deploy unless you attach a persistent disk, so expect the download again after a deploy. If you attach a disk, point `EASYOCR_MODEL_DIR` at it.

**Environment variables.**

| Variable | Value on Render |
| --- | --- |
| `PYTHON_VERSION` | `3.11.9` (any 3.11.x works) |
| `APP_ENV` | `production` |
| `CORS_ORIGINS` | The exact frontend origin, e.g. `https://ml-based-bgmi-project.vercel.app` |
| `OCR_CONCURRENCY` | `1` |
| `WARMUP_OCR` | `true` |
| `MAX_UPLOAD_MB` | `8` |
| `RATE_LIMIT_PER_MINUTE` | `20` |

The other variables from the table above are optional.

The repository tracks both model files under `backend/app/ml/artifacts/`. To use a separate backend, set `VITE_API_BASE_URL` to its HTTPS origin, update `CORS_ORIGINS` there, then redeploy the frontend. Check the separate API's `/api/health` before uploading.

## Troubleshooting

| Problem | Likely cause | Fix |
| --- | --- | --- |
| OCR returns nothing, or you get `insufficient_stats` / `ocr_failed` | The screenshot is blurry, cropped, too small or too dark, or it is not the stats screen | Use a sharp, uncropped screenshot of the full stats screen. Check the `missing_fields` list in the error to see what was not found. The first run also needs the model download to finish: watch `ocr_ready` on `/api/health` |
| `blank_image` error | The file is a flat colour or almost no detail (for example a black screenshot or a failed capture) | Take the screenshot again and open it first to check it really shows the stats |
| `invalid_file_type` for a real screenshot | The decoder cannot identify this format | Export a standard raster image such as PNG or WebP |
| CORS error in the browser console | The frontend URL is not in `CORS_ORIGINS`, or `VITE_API_BASE_URL` points to the wrong place | Add the exact frontend URL (with `https://`, no trailing slash) to `CORS_ORIGINS` on the backend and restart. Check `VITE_API_BASE_URL` and redeploy the frontend |
| Out-of-memory crash or restarts on Render | The plan has too little RAM for PyTorch plus EasyOCR | Use the `standard` plan or bigger, keep `OCR_CONCURRENCY=1`, lower `OCR_MAX_SIDE` (for example 1200) |
| First analyze takes very long or times out | EasyOCR is still downloading its models | Keep `WARMUP_OCR=true`, wait until `/api/health` shows `ocr_ready: true`, then try again |
| `pip install` fails with "no matching distribution" for `torch`, `numpy` or `torchvision` | You are on Python 3.13 or newer, which the pinned versions do not support | Create the virtual environment with Python 3.11 (`python3.11 -m venv .venv` or `py -3.11 -m venv .venv`) |
| `ModuleNotFoundError: No module named 'app'` | You ran the command from the wrong folder | Run `uvicorn`, `pytest` and the trainer from inside `backend/` |
| `/api/health` still says `heuristic` after training | The server was not restarted, the artifacts are in the wrong folder, or the model was trained on different features | Restart the backend and check that `model.joblib` and `metadata.json` are in `backend/app/ml/artifacts/` |
| `429 rate_limited` | More than `RATE_LIMIT_PER_MINUTE` requests from one IP | Wait for the time in the `Retry-After` header, or raise the limit |
| Frontend shows "Cannot reach the server" | The backend is not running, is still waking up, or the base URL is wrong | Start the backend, open `/api/health` in the browser, and check `VITE_API_BASE_URL` |
