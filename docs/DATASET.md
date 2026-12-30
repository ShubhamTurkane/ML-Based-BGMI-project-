# CheatCheck-BGMI dataset and verdict policy

**All 3,000 training profiles are synthetic and rule-based.** The scenarios use the project owner's competitive Classic estimates. They contain no verified cheaters, enforcement records or official BGMI population data. These scores measure agreement with a simulator. **No real-world accuracy is claimed.** A screenshot cannot establish cheating or identify a specific hack.

## Decision order

Apply these community checks to validated readings. A missing match count requires review.

1. With 0–19 matches, return **NEED MORE DATA** immediately.
2. With at least 20 matches, return **CHEATER** if any rule below fires. Report every hit, including its observed value. The server skips feature extraction and prediction in both early exits. Model confidence and category probabilities are null.
3. Otherwise, use the trained model. The existing 70-point cutoff applies to the highest rounded score. A lower score is clean, including the old amber band. If the compatible model is unavailable, return HTTP 503. No heuristic substitutes a prediction.

| Field | Inclusive threshold | First eligible match count |
| --- | ---: | ---: |
| Accuracy | 30% | 25 |
| Headshot rate | 40% | 51 |
| F/D | 35 | 20 |
| Most finishes in one match | 80 | 20 |

Only F/D can trigger the ratio rule. The legacy column `kd_ratio` holds F/D in generated rows. The parser prefers F/D when both are present. A real K/D screenshot skips the F/D rule and both F/D interactions. A missing ratio can be calculated from kills and positive deaths as K/D. Zero deaths leaves it unknown. We never divide by zero.

### Why the rules can be wrong

- **Accuracy is particularly sensitive to playstyle.** A selective sniper can approach the cutoff. The denominator should be shots fired, which the match count cannot establish.
- **Headshots depend on weapon and kill volume.** A low number of finishes can inflate the rate even over 51 matches. The 20% boundary carries no automatic label.
- **F/D depends on mode, recalls and match context.** A missing decimal can turn 3.50 into 350. The parser checks aligned total finishes or eliminations against matches and F/D when both are visible. An inconsistent pair requires review.
- **Most finishes is a single extreme observation.** Season eliminations, lifetime totals and misread digits are common sources of confusion. Verify the single-match tile. These thresholds are fixed per the community specification and remain unvalidated.

## Source files and isolation

All CSV files are in `backend/app/data/processed/`.

| File | Use |
| --- | --- |
| `train.csv` | The original 11 columns in order. Player ID, profile, matches, kd_ratio, headshot_pct, wins, top10, damage, aimbot, recoil_script, wallhack. |
| `train_context.csv` | One row per synthetic player ID. Accuracy, average assists, single-match maximum, game mode, sustained AR indicator and damage units. Keep both training files together. |
| `edge_cases.csv` | 109 test-only profiles with expected route and rule keys, including counts 0–19, multiple hits, and values immediately below, at and above the cutoffs. |
| `real_test.csv` | Header-only local template for manually judged profiles. Generation creates it only if absent. It is ignored by Git. Neither fitting nor threshold selection uses it. |

The trainer requires the exact training header, unique synthetic IDs, matching companion IDs, consistent units and one row per stats record. A bad label, duplicate, invalid context, contradictory count or hard-rule case fails training. Small samples and damaged rows reported during preparation must be corrected before fitting. The former real-data merge and label-flipping options are removed to keep the training set synthetic.

## How simulation works

Seed 42 drives the playstyle, match volume, game mode, weapon context, hidden skill, pace, precision, teamwork and scenario strength. Style comes first. Each style can produce clean or flagged examples. A scenario assigns three binary labels before generating measurements. Several labels can occur together. Skill and pace influence finishes, aim influences headshots and accuracy, and teamwork influences assists and placement. Wins are sampled within Top 10 finishes. Damage depends on finishes, assists and style. Short histories are noisier.

The generator rejects hard-rule rows after rounding, before masking optional values. Wins, Top 10, damage and average assists each have a 7% chance of being absent. The generated set has 1,888 clean and 1,112 positive profiles. Of the 820 clean rushers, creators and experts, 215 have F/D of at least 10, accuracy of at least 25% or headshots of at least 25%. Roles and IDs are excluded from the model.

| Clean profile | Median F/D | Median headshots | Median accuracy |
| --- | ---: | ---: | ---: |
| Casual | 1.83 | 13.11% | 12.83% |
| Classic | 3.99 | 18.10% | 15.00% |
| Rusher | 6.69 | 17.72% | 12.64% |
| Sniper | 4.38 | 23.45% | 22.65% |
| Creator | 8.48 | 19.10% | 19.94% |
| Expert | 13.19 | 23.00% | 21.74% |

Reference headshot bands are under 15% for spray-heavy play, 15–<20% for standard Classic, 20–<25% for skilled rifle play and 25% or higher for a grey zone. F/D bands are below 2 for survival or beginner play, 2–<3 for casual, 3–<5 for average Classic, 5–<7 for solid, 7–<10 for very strong and 10–<35 for outliers. These estimates motivate sampling and explanations. They do not label rows.

## Features and missing data

Model inputs are headshot and accuracy percentages, win and Top 10 fractions, damage per match, log match count and three contextual indicators. The generator and API use the same feature builder. F/D never enters as a standalone predictor. Most finishes is reserved for the explicit rule. A screenshot cannot measure reaction time or recoil control, so the old derived proxies and duplicated z-scores were removed.

The following **working assumptions** translate qualitative warnings into inputs. They never trigger a hard verdict.

- Squad and Ultimate Royale (Ranked) use the same support signal. It requires F/D of at least 10 and **observed** average assists of 0.5 or less. The Ultimate Royale screenshot shows squad play. The model has no separately validated baseline for this mode, and selecting it adds no risk by itself.
- F/D at least 12 together with a win rate of at least 50%.
- Headshot rate or accuracy strictly above 25% when the reviewer confirms sustained assault rifle play. Automatic scans leave this unchecked. Aggregate stats cannot identify which weapon produced a hit.

The review form and live model scoring require all nine numbers including matches, F/D or K/D, headshot rate, wins, Top 10, average damage, accuracy, average assists and most finishes. The API requests missing values and preserves verified zeros. The two early decisions above can still return without a model score. A missing rule input skips only that rule.

The reader retries unclear tiles on the original image. It compares F/D with eliminations per match and average assists with total assists per match. When the average damage tile exceeds its range, a missing decimal can be restored if the displayed digits match the season total divided by matches to one decimal place. A conflicting reliable total prompts review before model scoring. Synthetic training rows with masked values still use their existing baselines. Requiring complete live inputs does not change the learned weights or establish real-world accuracy.

OCR treats an unmarked fraction such as 0.30 as 30%. A percent sign preserves percentage points. Suspicious decimal repairs above 100% require review. The review UI sends explicit percentage points so 0.3% stays 0.3%. API callers can set `percentage_unit` to `percent`, `fraction` or `auto`. Auto converts values strictly between zero and one. Use an explicit unit for ambiguous values.

## Evaluation

The default split stratifies on all three labels together. Fit on 2,400 examples and evaluate on 600 untouched examples. Five-fold cross-validation runs within the 2,400 training rows. The saved model is then refit on all 3,000. Each label has a random forest of 180 trees, balanced bootstrap weights and a minimum of six rows per leaf. Class weighting helps expose minority cases but scores remain uncalibrated. The displayed clean score is 100 minus the highest category score.

| Synthetic holdout class | Actual positives | Precision | Recall | ROC-AUC |
| --- | ---: | ---: | ---: | ---: |
| Clean | 378 | 81.39% | 96.03% | 0.903 |
| Any cheat | 222 | 90.26% | 62.61% | 0.903 |
| Aimbot | 97 | 78.46% | 52.58% | 0.888 |
| Recoil script | 88 | 88.57% | 35.23% | 0.874 |
| Wallhack | 101 | 92.50% | 73.27% | 0.967 |

A false positive is one clean player with at least one category reaching the served threshold. Overall, **15/378 (3.97%)** were flagged. Among the prespecified skilled clean group of rushers, creators and experts, **12/166 (7.23%)** were flagged. Removing confirmed AR context to approximate automatic scans gave 14/378 overall and the same 12/166 skilled false positives. This comparison assumes all other readings were correct. Hard-rule accuracy and OCR errors are outside these figures.

**ROC-AUC near 1.000 is a warning.** The trainer records a warning from 0.98. Inspect duplicated profiles, label leakage and unrealistically clean separation. Even the wallhack AUC of 0.967 likely reflects the simulator's placement boost. A screenshot cannot show whether a player saw someone through a wall. Recoil recall is particularly weak. The model missed 57 of 88 simulated recoil cases.

## Real evaluation plan

Use a pseudonymous ID and one snapshot per player in `real_test.csv`. Enter zeroes for all three labels only for reviewed clean profiles. Leave uncertain labels blank and record the basis for the judgment in notes. Keep independent replay evidence, mode, rank, season, weapon mix, recall availability and sample volume where possible. Avoid labeling players solely from these same rules.

Collect enough skilled clean profiles and difficult low-signal cases across modes. Audit OCR against manual transcription separately. For future tuning, collect a separate development set, split by player and season, tune per-class cutoffs against a chosen skilled-player false-alert budget, and freeze them before evaluating real_test. Report false alerts for each rule and for the model separately. Avoid using the final test profiles to train, calibrate or select thresholds.

## Rebuild locally

Run from `backend` in PowerShell using the project environment.

```powershell
.\.venv\Scripts\python.exe -m app.data.generate_dataset
.\.venv\Scripts\python.exe -m app.data.generate_dataset --check app/data/processed/train.csv
.\.venv\Scripts\python.exe -m app.ml.train
.\.venv\Scripts\python.exe -m app.data.sanity_predictions
.\.venv\Scripts\python.exe -m pytest -q
```

Restart the API after replacing the artifacts. Full metrics, library versions and feature order are in `backend/app/ml/artifacts/metadata.json`.
