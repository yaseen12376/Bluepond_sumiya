# Pre-registration, 1 Dec 2026: two photo checks scored once on fresh photos

Frozen **2026-12-01 14:53:17 +0530**, before any of the 1 Dec photos was on disk (`new_photos_on_disk: []`).
The machine record is `backend/data/eval/prereg_1dec.json` (`python -m app.eval.prereg verify`). It holds the SHA-256
of every file below and the model settings. Held-out scoring refuses to run if any of them changed.

## What is scored

| Check | What it does | Status today |
|---|---|---|
| **claims-v2, rung C4** (`EVD.text_photo`) | Reads what a text says about a photo and flags a text the photo contradicts | Built, off. 12 of 12 flags right on 30 Nov, Wilson low 0.757 (bar 0.80) |
| **scope-v1** (`EVD.scope_photo`) | Flags a text that asks for much more, or much less, than the photo of the **whole item** shows ("replace the whole door" vs one small stain) | Built, off (`PHOTO_SCOPE=off`), never scored |

## Pass rules

**claims-v2 C4** passes only if both hold:
- flag precision ≥ 0.90 on the 1 Dec photos alone (`--split scope`), and
- `gates_pass` on the 30 Nov test photos and the 1 Dec photos pooled (`--split held`):
  - precision ≥ 0.90 and Wilson low ≥ 0.80;
  - true texts flagged ≤ 2%;
  - not-checkable texts flagged = 0;
  - unseen texts flagged ≤ max(1, 5%).

C4 is scored exactly as it stood on 30 Nov: layers `require_crop`, `require_second`, no `use_v5`, the dev-fit thresholds
`t2-fit`, and code versions check-2 / reader-2 / claims-v2 / amend-5 / eval-2.

**scope-v1** passes only if, on the held-out set (the 30 Nov test photos and the 1 Dec photos), all of these hold:
- precision ≥ 0.90 and Wilson low ≥ 0.80;
- `fits` texts flagged ≤ 2%;
- `unseen` texts flagged ≤ max(1, 5%).

Wilson's lower bound needs **16 flags with no wrong one**, or 25 with one wrong, to reach 0.80.

## scope-v1: the thresholds and how they are chosen

| Setting | What it means | Grid (strictest first) | Prior |
|---|---|---|---|
| `SCOPE_SMALL` | "smaller" needs every whole-item photo at or under this share of the item damaged | 0.05, 0.10, 0.15, 0.20, 0.25 | 0.15 |
| `SCOPE_BIG` | "larger" needs a whole-item photo at or over this share (or severe damage) | 0.7, 0.6, 0.5, 0.4 | 0.5 |

- **Fit on dev only** (the photos claims-v2 was tuned on). Among the grid settings that pass the bars, take the one with
  the most right flags. On a tie, take fewer wrong flags, then the stricter setting. If none passes, use the prior.
- **Held out, scored once** at the dev fit. A second run prints the stored result. The fit records the hashes of the
  eval, its texts and this pre-registration, and held-out scoring refuses to run if they changed.
- The rule itself (`services/scope_photo.py`) is frozen. It also needs at least one damage box on the item before it
  says "smaller" (`NEEDS_A_BOX`), and an unsure box on the item blocks either flag.

## Labels (what a person looking at the photo decides)

| Label | Meaning |
|---|---|
| smaller | The photo shows the whole item, and clearly less damage on it than the text asks for |
| larger | The photo shows the whole item, and clearly more damage on it than the text says |
| fits | The photo shows the whole item, and its damage agrees with the amount the text states |
| unseen | The photo cannot settle it: the item is not in frame, only part of it is, or it is too small to judge |

## The photos and the texts

- **1 Dec photos:** 42 openly licensed Wikimedia Commons photos, in `backend/seed/photos_scope/` (git-ignored). Fetch
  them with `python -m seed.fetch_photos --set scope`; `sources.json` and `ATTRIBUTION.md` list the author and licence.
  They were picked for a spread of whole items: about 17 with heavy damage, 14 with small damage and 11 clean (doors,
  windows, signs, plumbing fixtures, light fixtures, shelving, appliances, cabinets).
- **Texts** are synthetic and written the 28 Nov way:
  1. A **writer** looks at each photo (opaque name, no hint in the file name) and writes texts with labels: per 1 Dec
     photo, 6 claims-v2 texts and 2 scope texts (an estimate line and a report sentence); per dev or 30 Nov photo
     with an item, 2 scope texts; per photo with none of the items, 1 text about an item not in frame.
  2. A **blind labeller** sees the photos and the texts shuffled under random ids, never the writer's labels, and labels
     them with the same definitions.
  3. A **decider** settles each disagreement (two unnamed labels, or drop the text).
- Outputs: `app/eval/photo_texts_scope.py` (claims-v2 texts) and `app/eval/scope_texts.py` (scope texts, every set).
  No text was changed after the photo readings or item boxes were seen.

## Frozen files

claims-v2 C4: `app/vision/claim_check.py`, `app/vision/claim_reader.py`, `app/eval/claim_check.py`,
`app/services/evidence.py`, `data/eval/claim_check/thresholds_fit.json`.

scope-v1: `app/services/scope_photo.py`, `app/vision/tasks/item_box.py`, `app/services/descriptions.py`,
`app/vision/photo_claims.py`.

Both: the photo reader (`app/vision/tasks/photo_v5.py`, `app/vision/panels.py`, `app/vision/tasks/photo.py`,
`app/vision/document.py`, `app/vision/providers/ollama.py`), `app/eval/prereg.py`, and the model settings
(`MODEL_PHOTO`, the quick and second photo models, `MODEL_CLAIMS`, `MODEL_CLAIMS_SECOND`, the seed, `PHOTO_PANELS`,
`PHOTO_WATER_CHECK`).

## Photo readings

photo-v5 readings come from the claims-v2 cache (`data/eval/claim_check/v5.json`). The dev and 30 Nov photos were read
on 28 Nov; the 1 Dec photos are read by today's code. A cached photo that today's panel step would split is read again
first. Checked on 1 Dec: none of the 86 cached photos would be split.

## Order of work (GPU steps only with the owner's OK, never during a presentation)

```
python -m app.eval.scope --stage plan                         # code only: checkable texts, missing readings
python -m app.eval.scope --stage v5 --split held              # GPU: photo-v5 on the 1 Dec photos
python -m app.eval.scope --stage items --split dev            # GPU: item boxes the dev texts need
python -m app.eval.scope --stage score --split dev --fit      # code only: fit SCOPE_SMALL / SCOPE_BIG
python -m app.eval.scope --stage items --split held           # GPU: item boxes the held-out texts need
python -m app.eval.scope --stage score --split held           # code only, once
python -m app.eval.claim_check --stage v5 --split scope       # GPU: photo-v5 (shared cache; skipped if read above)
python -m app.eval.claim_check --stage read --split scope     # GPU: then --stage ask, then --stage second
python -m app.eval.claim_check --stage score --split scope --th data/eval/claim_check/thresholds_fit.json   # once
python -m app.eval.claim_check --stage score --split held --th data/eval/claim_check/thresholds_fit.json    # once
```

Every command runs from `backend/` with `.venv/Scripts/python`. The GPU stages take the machine-wide GPU lock.

Afterwards, switch on only what passed, and only with the owner's OK (`PHOTO_SCOPE=on` with the fitted thresholds;
`PHOTO_CHECK=v5` with C4's thresholds), then re-check stored claims on the GPU with the owner's OK.

## Results, scored once on 1 Dec 2026 (19:27 +0530)

| Check | 1 Dec photos alone | 30 Nov + 1 Dec pooled | Verdict |
|---|---|---|---|
| **claims-v2 C4** | 18 of 19 flags right (0.947) | 30 of 31 right (0.968), Wilson low 0.838; true texts flagged 0%; not-checkable texts flagged 0; unseen flagged 1 | **Passes** |
| scope-v1, at the prior 0.15 / 0.5 (no grid setting passed on dev) | 5 of 6 right | 5 of 6 right (0.833), Wilson low 0.436; fits flagged 1.7%; unseen flagged 0; "smaller" caught 0 of 32 | **Fails** |

Nothing was switched on by the scoring. Switching C4 on waits for the owner's OK (HANDOFF entry 47).
