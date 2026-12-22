# CheatCheck-BGMI training dataset card

## Purpose

`backend/app/data/processed/train.csv` is the training table for the RandomForest `MultiOutputClassifier` that predicts three independent binary labels from a BGMI stats screenshot: `aimbot`, `recoil_script`, `wallhack`. It exists because no labelled real-player data was available. `backend/app/data/processed/edge_cases.csv` is a separate testing-only file for the app's "need more data" path and must never be used for training.

## What this data is

**The included model uses simulated data.** The 3,000 profiles are reproducible with seed 42. The generator applies rules given by one competitive BGMI player plus the assumptions below. Imported rows marked `profile=real` must satisfy the schema, consistency checks and match minimum. The simulator's K/D and headshot rules never override those labels.

A model trained on this data reproduces expert-defined rules, and results on it do not prove real-world cheat detection.

## Audit of the bundled data

The local training CSV contains 3,000 simulated profiles and no reviewed players. Validation found no duplicate stat lines or rule violations. There are 780 aimbot, 465 recoil script and 452 wallhack labels. Labels overlap on 430 profiles. Wins are blank on 210 rows, Top 10 on 189 and damage on 194. Only 48 simulated clean players have a headshot rate between 19% and 20%, and none exceed 20%. The generator assigns an aimbot label above 20% by construction.

### What changed the result

I refit the existing 300-tree classifier on 2,400 profiles using the seed-42 stratified split. The 600 held-out profiles included 360 simulated clean players and 240 with one or more labels. A player counted as flagged when any rounded category score reached the threshold. The following comparisons use the same held-out players every time.

| Input or threshold change | False alerts out of 360 | Missed positives out of 240 |
| --- | ---: | ---: |
| Existing features, 45% review threshold | 2 | 4 |
| Existing features, 70% high threshold | 0 | 12 |
| Hide average damage, 45% | 4 | 18 |
| Hide wins, 45% | 1 | 11 |
| Hide Top 10, 45% | 1 | 9 |
| Refit with only ratio, headshot rate, win rate, Top 10 rate, damage and log matches, 45% | 2 | 4 |

For the missing-field tests I replaced each field across the test split with the API default. For damage I also recomputed its standardized value and the recoil estimate. The six-feature refit removed the three standardized copies and the two estimated measures. Its recoil F1 was 0.757 versus 0.756 with all features, and wallhack F1 was 0.785 versus 0.792. These small, mixed differences give little reason to replace the current model. The baseline and the reduced model can make different mistakes even when their totals match.

Keep 45 and 70 as provisional screening thresholds. Moving from 45 to 70 avoided two simulated false alerts but missed eight more positive profiles. The evaluation set is synthetic and has a fixed 40% positive share. It cannot establish real-world precision or justify decisions about an individual player.

### Priorities for the next dataset

1. **Separate transcription quality from classification.** Build an opt-in fixture set with manually transcribed fields for different resolutions, UI versions and JPEG compression levels. Measure exact field agreement, manual review rate and incorrect automatic scores. Keep every resized copy of a screenshot in the same split. Track F/D separately from K/D.
2. **Review labels independently.** Include clean high-skill players on both sides of the 20% headshot boundary and verified positives below it. Record season, rank, perspective, mode and ratio type in a separate evaluation manifest. Keep different seasons of one player together. Exclude disputed and unknown labels.
3. **Test missingness and feature selection.** Compare explicit missing-field indicators and training-fold imputation with the current fixed defaults. Repeat the six-feature experiment on reviewed players. Reaction time and recoil control are transformations of existing inputs and supply no independent observations.
4. **Evaluate imbalance and thresholds on real data.** The forests already use balanced subsampling. Compare that setting to unweighted training on the same player-grouped folds. Choose each category's threshold on a validation split under an agreed false-alert budget. Report precision, recall, PR-AUC, abstention rate and false alerts per 1,000 clean players by skill and mode on a separate untouched test set. Include confidence intervals. Calibrate scores on separate reviewed examples before presenting any score as a real probability.

### Input safeguards

The bundled training maxima are 54.8 for K/D and 68.8% for headshots. The API withholds a verdict above either maximum, in addition to the existing low-sample and gap checks. The trainer derives these maxima from its feature matrix for future builds. These limits describe training coverage only. The model weights and operating thresholds remain unchanged.

The importer preserves fractional damage such as 1331.8. Wins and Top 10 must be integer counts with wins ≤ Top 10 ≤ matches. The trainer clears invalid fractional counts before constructing rates. The scan API requests review for inconsistent optional values and preserves valid fields. Truly absent optional values can still use the documented defaults.

## Simulation rules

| Rule | Statement | How the generator and validator apply it |
|---|---|---|
| R1 | A legit player's headshot rate stays between 0 and 20 percent. 0 to 13 is normal, 14 to 18 very skilled, 19 to 20 exceptional. Above 20 is a cheater. | `headshot_pct` is the only such column. Legit rows are drawn from three bands (72 / 25 / 3 percent) and never exceed 20.0. Any row above 20 must have `aimbot=1`. |
| R2 | K/D alone never decides. Legit K/D 15 to 20 is possible at headshot 20 or less. Headshot above 20 is a cheater even at K/D 2 to 3. | Aimbot rows keep 35 percent of their K/D mass between 1.5 and 5, so the low-K/D cheater is well represented. Legit elite rows reach K/D 19.99. |
| R3 | K/D of 40 to 50 is 100 percent a cheater, whatever the headshot. | `kd_extreme` rows have K/D 40 or more and half of them have headshot 20 or less. Validation rejects any row with K/D of 40 or more and all labels 0. |
| R4 | Fewer than 20 matches gets no verdict ("need more data"). | `train.csv` has `matches >= 20` only. Validation rejects anything lower. |
| R5 | K/D 20 to 40 with headshot 20 or less is undecided. | The generator emits no such rows and validation rejects them. The zone is treated as 20.00 up to, but not including, 40.00, so K/D 20.00 counts as inside it. Legit rows stop at 19.99. |

## Archetypes

Shares are of all rows (default 3000). All numbers live in the `CONFIG` dict at the top of the generator.

| Archetype | Share | Labels (aimbot / recoil / wallhack) | Key ranges |
|---|---|---|---|
| casual | 20% | 0 / 0 / 0 | matches median 150, K/D 0.4 to 1.6, damage 150 to 350, win rate 0.01 to 0.05, top10 rate 0.08 to 0.25 |
| average | 24% | 0 / 0 / 0 | matches median 400, K/D 1.2 to 3, damage 300 to 550, win rate 0.03 to 0.10, top10 rate 0.20 to 0.40 |
| skilled | 12% | 0 / 0 / 0 | K/D 3 to 10, damage 500 to 850, win rate 0.08 to 0.22, top10 rate 0.30 to 0.60 |
| elite | 4% | 0 / 0 / 0 | matches 1000 to 20000, K/D 10 to 20, damage 700 to 1100, win rate 0.12 to 0.32, top10 rate 0.40 to 0.70 |
| aimbot_only | 12% | 1 / 0 / 0 | headshot above 20 (21 to 25: 30%, 26 to 40: 45%, 41 to 50: 15%, 51 to 70: 10%); K/D mixture 1.5 to 5 (35%), 5 to 15 (35%), 15 to 25 (20%), 25 to 50 (10%); damage and rates follow K/D |
| kd_extreme | 4% | 1 / 40% / 25% | K/D 40 to 50 (90%) or 50 to 55 (10%); headshot 5 to 50, half at 20 or below |
| recoil_script_only | 6% | 0 / 1 / 0 | headshot 12 to 20.0, damage per match 900 to 1500, K/D 4 to 15 |
| wallhack_only | 6% | 0 / 0 / 1 | headshot 8 to 20.0, top10 rate 0.55 to 0.90, win rate 0.20 to 0.50, K/D 5 to 19 |
| aimbot_recoil | 4% | 1 / 1 / 0 | blend of the two profiles; headshot above 20 |
| aimbot_wallhack | 4% | 1 / 0 / 1 | blend of the two profiles; headshot above 20 |
| recoil_wallhack | 2% | 0 / 1 / 1 | blend of the two profiles; headshot 20.0 or less |
| all_three | 2% | 1 / 1 / 1 | blend of the three profiles; headshot above 20 |

Cheater matches are lognormal with median about 250 (minimum 20, cap 200000). In a blend, K/D is the geometric mean of the component K/Ds, damage and rates are the mean of the component values, and headshot comes from the aimbot profile when `aimbot=1`.

Prevalence follows from these shares: aimbot 0.26 exactly, recoil_script about 0.156 and wallhack about 0.150 (the `kd_extreme` coin flips add to the 0.14 each that the clean archetypes give). The 0.14 targets in the request are therefore met within about 0.015, not exactly.

## Expert rules versus assumptions

**Expert rules:** R1 to R5 above, including the three headshot bands for legit players and the requirement that a headshot above 20 means a cheater.

**Assumptions (not from the expert):**

- The entire `recoil_script` profile: headshot 12 to 20.0, damage per match 900 to 1500, K/D 4 to 15.
- The entire `wallhack` profile: headshot 8 to 20.0, top10 rate 0.55 to 0.90, win rate 0.20 to 0.50, K/D 5 to 19.
- The label combinations and their shares, and the 40 percent and 25 percent extra-label chances on `kd_extreme`.
- The shares of each archetype, the K/D and headshot mixtures inside `aimbot_only`, and every non-headshot, non-K/D range (damage, win rate, top10 rate) for all archetypes.
- Matches for `skilled` (lognormal, median 900), the lognormal spreads, and the cheater median of 250.
- The correlation structure: a Gaussian copula over K/D, damage, top10 rate and win rate with K/D-damage 0.7, K/D-top10 0.6, win-top10 0.8 as requested, plus K/D-win 0.5, damage-top10 0.5 and damage-win 0.4 chosen to keep the matrix positive definite.
- Small samples (20 to 60 matches): wins and top10 are binomial, and K/D spread is widened up to 1.8 times.
- The 7 percent independent blank rate on `wins`, `top10` and `damage`.

Recoil and wallhack rows with headshot 20 or less overlap heavily with legit skilled and elite players on headshot and K/D. Whatever a model learns to separate them rests on the assumed damage and rate profiles above.

## The undecided K/D 20 to 40 zone

The bundled dataset has zero rows with 20 ≤ K/D < 40 and headshot percentage ≤ 20. Training records this count in `metadata.json`. When the count is zero, the API returns `insufficient` with reason `training_gap` for that range. The match-count check runs first. A nonzero count alone does not establish reliability in this region.

## Adding reviewed examples

1. Collect one de-identified record per player. Include the six stats and three binary labels listed below. Leave unavailable optional stats empty. Include a stable pseudonymous `player_id` so duplicates can be detected. Keep records with unknown outcomes out of supervised training.
2. Assign labels using independent review or a verified outcome for each specific cheat type. A high headshot rate, a player report or an unspecified ban cannot establish an aimbot label. Include skilled clean players, cases close to the simulated thresholds, and confirmed positives with ordinary-looking stats.
3. Reserve a separate real-player evaluation set before merging. Keep every snapshot of the same player in one set. Include multiple seasons, modes, ranks, screen resolutions and screenshot compression levels. Check OCR transcription separately from classifier performance.
4. From `backend/`, create a candidate dataset and model without replacing the shipped model.

```powershell
.\.venv\Scripts\python.exe -m app.data.generate_dataset --merge app/data/raw/reviewed.csv --out app/data/processed/candidate.csv
.\.venv\Scripts\python.exe -m app.data.generate_dataset --check app/data/processed/candidate.csv
.\.venv\Scripts\python.exe -m app.ml.train --data app/data/processed/candidate.csv --out-dir build/candidate
```

The importer drops exact duplicates and invalid rows, rejects repeated player IDs and conflicting labels for identical stat lines, and replaces simulated duplicates with reviewed records. New `R` IDs are assigned after validation. Keep the original split manifest private so the same players never enter the evaluation set later.

The trainer reports false alerts and recall at both app thresholds in `metrics.screening`. The original seed-42 split has 600 holdout profiles, including 360 simulated clean players. Two reached the 45% review threshold and none reached 70%. The generator encodes a deterministic headshot rule, so even perfect simulated aimbot scores cannot predict accuracy for real players. Before replacing the model, compare false alerts, precision and recall on the same untouched real-player set, including the skilled clean subgroup.

## Why matches below 20 are excluded

With fewer than 20 matches, K/D, headshot and rates are too noisy for a verdict, and any label would be a guess. `train.csv` therefore has `matches >= 20` only. `edge_cases.csv` holds 100 rows with 1 to 19 matches (all labels 0, `profile=insufficient_data`, IDs prefixed `E`) purely to test the "need more data" path.

## Columns

Core: `matches`, `kd_ratio` (2 decimals), `headshot_pct` (percentage points, 1 decimal). Optional, independently blank in about 7 percent of rows (empty cell, never 0 or the text NaN): `wins`, `top10`, `damage`. Labels: `aimbot`, `recoil_script`, `wallhack`. Audit columns ignored by the trainer: `player_id` (`P` prefix generated, `R` prefix real, `E` prefix edge cases) and `profile`.

`damage` depends on the backend setting `damage_field_mode`. If it equals `average`, `damage` is average damage per match (0 to 5000). Otherwise it is the lifetime total (0 to matches times 5000). The generator reads the setting through `get_settings()`, or `--damage-mode` overrides it. A file generated in one mode is wrong for a backend set to the other, so regenerate after changing the setting.

## Seed and regeneration

Default seed 42, using `numpy.random.default_rng(seed)`. The same seed, row count, options and library versions give a byte-identical file; the edge-case file uses its own stream derived from the seed and never changes `train.csv`.

```powershell
cd "C:\CheatCheck-BGMI\backend"
.\.venv\Scripts\python.exe -m app.data.generate_dataset --rows 3000 --seed 42 --edge-cases-out app/data/processed/edge_cases.csv
.\.venv\Scripts\python.exe -m app.data.generate_dataset --check app/data/processed/train.csv
.\.venv\Scripts\python.exe -m pytest tests -q
```

Options: `--rows`, `--seed`, `--out`, `--damage-mode average|total`, `--label-noise` (default 0.0; above 0 the expert-rule invariants become warnings because random flips contradict them), `--merge real.csv`, `--check file.csv`, `--edge-cases-out path`. A generated file is validated before it replaces the output path; if validation fails nothing is written and the exit code is 2.

## Limits

This is simulated data built from one expert's rules and the assumptions above. A model trained on it reproduces those rules, and its accuracy on this data says nothing about how well it detects cheating in real players. Treat verdicts as a rules-based screening aid, and replace or supplement the simulated rows with validated real-player data before relying on them.
