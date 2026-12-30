# CheatCheck-BGMI

CheatCheck-BGMI is a web app that looks at a screenshot of a BGMI player's stats and gives an **indicative** fair-play analysis.

The app reads a BGMI statistics screenshot, checks the community rules, and uses a trained model for the remaining profiles. Review the extracted numbers in the browser and download a PDF with the decision and reasons.

> **Independent community project.** CheatCheck has no affiliation with KRAFTON or BGMI. The training data is synthetic. A result can be wrong and cannot establish cheating. Never penalize a player from this screen alone.

## Screenshots

The examples below use fictional stats. [See the dataset audit and evaluation plan](docs/DATASET.md#audit-of-the-bundled-data).

![CheatCheck home](docs/ui-reference/community-home.png)
![Reviewing missing values](docs/ui-reference/community-review.png)
![Example analysis](docs/ui-reference/community-report.png)

## How it works

1. Validate the raster upload and extract text with EasyOCR or Tesseract.
2. Parse matching labels and values. Review uncertain readings in the browser.
3. With fewer than 20 matches, return **NEED MORE DATA**. With 20 or more, apply the four [community rules](docs/DATASET.md). Both paths bypass the model and return no scores.
4. For remaining profiles, a multi-output random forest scores three categories. SHAP ranks observed inputs when available. The serverless build lists the cutoff and observed stats without SHAP.
5. Display the verdict, rotating message and main reasons in React. Copy the summary or download a PDF.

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
│       │   ├── rules.py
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
│       │   ├── verdict_messages.py
│       │   └── report_service.py
│       ├── data/
│       │   ├── generate_dataset.py
│       │   ├── sanity_predictions.py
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

Upload a screenshot or paste it from the clipboard. On Check Player, select the game mode before scanning. For Ultimate Royale, choose **Ultimate Royale (Ranked)**. The parser checks the displayed F/D against eliminations and matches. It also compares average damage and assists with their season totals when available. Open **View screenshot** to check highlighted fields, or **Edit stats** after a scan. A failed submission keeps your corrections available for retry.

Model scoring requires all nine stats. These are matches played, F/D or K/D, headshot rate, wins, Top 10, average damage, accuracy, average assists and most finishes. Enter zero when the screenshot shows zero. The under-20 and hard-rule decisions still bypass the model.

## API reference

Base URL locally: `http://localhost:8000`.

### `GET /api/health`

```json
{"status":"ok","ocr_ready":true,"model_source":"trained","version":"1.0.0"}
```

| Field | Meaning |
| --- | --- |
| `status` | Always `"ok"` when the server is up |
| `ocr_ready` | `true` once the configured OCR reader has initialized on this instance |
| `model_source` | `"trained"` if a trained model artifact was loaded, otherwise `"unavailable"` |
| `version` | App version |

### `POST /api/analyze`

The server identifies raster images from their contents. Supported formats include PNG, JPEG/JFIF, WebP, GIF, BMP, TIFF, HEIC/HEIF, AVIF, JPEG 2000, TGA, QOI and PPM. The first frame or page is oriented and converted to RGB, with transparency composited onto white. The server rejects empty, unreadable or uniform images and skips document renderers such as EPS, SVG and PDF. Some formats can be analyzed even when the browser cannot preview them.

`multipart/form-data` with these fields:

| Field | Required | Allowed values | Default |
| --- | --- | --- | --- |
| `file` | yes | Decodable raster image, up to `MAX_UPLOAD_MB` (8 MB), between 300x200 and 8000x8000 px | - |
| `game_mode` | no | `Solo`, `Duo`, `Squad`, `Ultimate Royale (Ranked)` | `Squad` |
| `region` | no | `Asia`, `Europe`, `North America`, `South America`, `Middle East` | `Asia` |
| `perspective` | no | `Classic (TPP)`, `Classic (FPP)` | `Classic (TPP)` |

Example:

```bash
curl -F "file=@player_stats.png" -F "game_mode=Squad" -F "region=Asia" \
     -F "perspective=Classic (TPP)" http://localhost:8000/api/analyze
```

The response includes the analysis ID and time, filename, metadata, stats, optional K/D trend, charts, probabilities, verdict and reasons. The ratio label in `meta.ratio_label` identifies the meaning of the legacy `stats.kd_ratio` field.

| Source in `meta.model_source` | Decision | Scores |
| --- | --- | --- |
| `none` | Under 20 matches, level `insufficient` | Null |
| `rule` | One or more rules triggered, level `cheat` | Null |
| `trained` | Highest rounded score reaches 70 by default, level `cheat`. Otherwise `clean` | Three synthetic model scores from 0 to 100 |

Read `verdict.message` and `reasons` on every path. When the model is skipped, `verdict.confidence` and `probabilities` are both null. When scored, confidence shows the highest score for a flag or its complement for a clean result. These values are uncalibrated. The client sends the last displayed line in the optional `previous_message` field to avoid immediate repeats across workers.

### `POST /api/review`

If a scan returns `insufficient_stats`, Check Player pre-fills the review form using `detail.partial_stats` and `detail.ratio_label`. Check the ratio label and supply the missing values. The browser sends only JSON for review and keeps the screenshot local during this step.

```json
{"ratio_label":"F/D","percentage_unit":"percent","stats":{"matches":120,"kd_ratio":3.75,"headshot_pct":14.5,"accuracy_pct":15.8,"avg_assists":2.2,"most_finishes":20,"ar_play":false,"wins":18,"top10":65,"damage":612.7}}
```

The browser sends percentages in percentage points. See [units and missing fields](docs/DATASET.md#features-and-missing-data) for fraction handling. Select sustained AR play only when the weapon history is known. Optional filename, game mode, region and perspective are top-level fields. F/D rules never use K/D.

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
{"detail": {"code": "insufficient_stats", "message": "Some stats could not be verified. Check the highlighted values.", "missing_fields": ["kd_ratio"], "partial_stats": {"matches":120, "headshot_pct":14.5, "wins":18, "top10":65, "damage":612.7, "accuracy_pct":15.8, "avg_assists":2.2, "most_finishes":20}, "ratio_label":"F/D"}}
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
| `internal_error` | 500 or 503 | Unexpected error or unavailable trained model |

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
| `SUSPICIOUS_THRESHOLD` | `45` | Highlight elevated category scores. Does not create a separate verdict. |
| `DAMAGE_FIELD_MODE` | `average` | `average` if the screenshot shows damage per match, `total` if it shows lifetime damage |

## Training and limitations

Read [the dataset guide](docs/DATASET.md) for the generator, exact decision boundaries, data files, training commands, holdout results and limitations. The default generator preserves the original training columns and writes a matching context file. Use both together. Rebuild the model with the same damage units as the server and restart the API after replacing artifacts.

The classifier learns simulated patterns. Real-world precision and recall remain unknown. OCR can miss decimal points or select nearby digits. Always verify the original screenshot. A seven-day K/D chart appears only when seven readings are available.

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
| `/api/health` still says `unavailable` after training | The server was not restarted, the artifacts are in the wrong folder, or the model was trained on different features | Restart the backend and check that `model.joblib` and `metadata.json` are in `backend/app/ml/artifacts/` |
| `429 rate_limited` | More than `RATE_LIMIT_PER_MINUTE` requests from one IP | Wait for the time in the `Retry-After` header, or raise the limit |
| Frontend shows "Cannot reach the server" | The backend is not running, is still waking up, or the base URL is wrong | Start the backend, open `/api/health` in the browser, and check `VITE_API_BASE_URL` |
