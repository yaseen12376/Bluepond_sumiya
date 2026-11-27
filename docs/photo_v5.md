# Photo pipeline v5

26 to 27 Nov 2026. Code: `backend/app/vision/tasks/photo_v5.py` (the steps), `backend/app/services/photos.py` (the job, what
downstream may use, dismiss, page headings), `backend/app/eval/triage.py` (the measurement).

## Why

On CLM-90009 an elevator-door photo was shown as **Electrical · Water Staining · Minor 90%**. The box sat on a "7"
sticker, the caption was the page heading "Fire Report", and the 90% was the model rating itself. Measured before any
change (photo-v3, qwen3-vl:4b-instruct): **every clean photo of the test set came back with damage** (30 of 30), and
all 127 stored photo results of CLM-90009 carry at least one damage box (81 "needs a look", 46 "damage", 0 "no damage").

Causes:

- The prompt calls every image a damage photo and never offers "no damage" as an answer.
- `water_staining` meant any discoloration.
- There was no part for an elevator, an appliance or furniture.
- The model's own `is_damage_photo` was ignored.
- The confidence was the model's self-rating.
- A page heading passed as a caption.
- An empty answer went to review.
- Nothing took a second look.
- Outputs a reviewer rejected still fed the rules downstream.

## Switch

`PHOTO_PIPELINE=v3|v5` in `backend/.env` (default **v3**). photo-v5 passed its gates on 27 Nov in config v5-a, which
is `PHOTO_PIPELINE=v5` with the other lines left empty (Numbers below). Optional: `PHOTO_QUICK_MODEL`
(empty: `MODEL_PHOTO`), `PHOTO_SECOND_MODEL` (empty: no second opinion), `PHOTO_READ_SIDE` (default 1024). photo-v3 is
unchanged when the switch is v3, except the page-heading fix below, which is always on.

**:8000 runs v5-a since 27 Nov 2026 (06:25 IST), with the user's OK.** `PHOTO_PIPELINE=v5` was appended to
`backend/.env` (the file was not opened) and :8000 was started from the `claims-app` launch entry (it was down). The app
then read `v5`, an empty quick and second model, a 1024 px read and `qwen3-vl:4b-instruct`. To go back: set the line to
`v3` and restart. The code's default stays v3, so a server without the line runs photo-v3.

Tests run photo-v3 whatever `backend/.env` says: under pytest, `tests/conftest.py` sets `PHOTO_PIPELINE=v3` and empties
the other three lines, and a photo-v5 test switches to v5 itself. The sandbox scripts also load conftest, for the test
password, but not under pytest, so a sandbox follows `backend/.env` like :8000.

## Steps (the code decides, never the model)

| # | Step | When | What |
|---|---|---|---|
| 1 | Free checks | always | A row printed at the same place on 3 or more pages is a page heading or footer, never a caption or nearby text (in `load_pdf` for new files; at photo time and in `GET /photos` for files filed before). A copy of a photo already read on the same claim (pHash distance ≤ 6) reuses that result and never goes to review. The photo's own OCR text goes into the context as printed text. |
| 2 | Quick look | always | The image alone at 768 px, no caption, a neutral question: subject, scene, damage_visible (yes / no / unclear). Its "no" skips every later step, so it answers no only when every surface it can see looks intact: a list of what counts as damage (stains or water marks, cracks even thin ones, holes, peeling, mould, rust, burn or soot marks, broken glass, sagging, missing or fallen pieces) and the not-damage list (stickers, labels, numbers, signs, text, logos, reflections, glare, shadows, leaves, artifacts). |
| 3 | Full read | quick look yes or unclear, or the caption or the rows above the photo name damage | The v5 prompt: an empty list is normal and correct; the not-damage list; `water_staining` = marks left by water, not any discoloration; confidence words defined. Schema judges first (`damage_visible` before anything else) and adds the parts elevator, appliance, furniture. |
| 3b | Second look | the quick look said yes and the full read marked no area | A closer read at 1280 px. It is told that a first look saw damage and the first read marked none, to look closely at every surface, and to mark faint damage too (thin cracks, light stains, water on a floor), since every area is checked close up afterwards. When it marks areas, its subject, caption answer and summary replace the first read's, which saw no damage. When it marks none, the photo goes to a look. It never runs when only a caption or nearby text names damage. |
| 4 | Close-up check | the full read (or the second look) marked boxes (at most 6) | Each box cropped from the original (20% of its size on each side, at least 256 px), all crops in one call. Each crop gets a neutral question ("what condition does the part show?") and its opposite ("is it clean and undamaged?"). Kept = a damage type seen and clean = no; dropped = none seen and clean = yes; anything else unsure. |
| 5 | Second opinion | unsure boxes only, when `PHOTO_SECOND_MODEL` is set | The same two questions to another model. |
| 6 | Settle | always | **damage** = at least one kept box; **look** = an unsure box, a caption that does not fit a photo showing damage, or steps that disagree; **context** = no damage. Dropped boxes go to `content.withheld` with the reason: kept for audit, never shown or used. The code decides whether a caption fits (`caption_mismatch`): the full read's "no" is a mismatch, and its "partly" is one only when the caption names damage and none of it is of a family (water, mould, fire, structure, other) that a shown box has. A photo that shows no damage never goes to a look because of its caption. |

Shown confidence comes from the steps agreeing: 0.9 seen in the full read and confirmed close up; 0.8 confirmed by the
second model, or found only by the second look and confirmed close up; 0.5 not confirmed. Review: context never; look
yes; damage stays unreviewed (not flagged).

## Downstream

Only the **kept** boxes of outputs a reviewer has not rejected are used (`services/photos.kept`). photo-v5's unsure boxes
count once a reviewer accepts the photo. A dismissed box never counts. Readers:

- `rules/adjuster.photo_observations`, and through it coverage's mould check and the inventory suggestions.
- `insights._observations` (the photo card) and `insights.raw_count`.
- The claim summary's photo sentence (`api/review.summary`).

photo-v3 boxes have no check, so they all count as before. A rejected photo-v3 output ("No damage here") no longer feeds
the rules.

## API

### `GET /api/claims/{id}/photos`

New fields per photo, stored by photo-v5 and derived for photo-v3 results (`services/photos.derive`):

| Field | Meaning |
|---|---|
| `group` | `damage`, `look` or `context`; `null` when not analysed |
| `area` | room or area named by the full read |
| `verdict` | one plain sentence, e.g. "Visible damage: staining on the ceiling." / "Needs a look: possible mould on the ceiling that the close-up check could not confirm." / "No damage visible (elevator doors)." |
| `severity` | the highest kept severity, or `null` |
| `checks` | one entry per step: `{step, model, answer, seconds}`; steps `quick_look`, `full_read`, `second_look`, `close_up`, `second_opinion`, `copy`. photo-v3: one `full_read` entry |
| `agreement` | how the steps agreed, e.g. "Seen in the full read, confirmed close up." photo-v3: "One full read; no second step checked it (photo-v3)." |
| `dismissed` | indexes of the boxes a reviewer dismissed |
| `caption_mismatch` | `true` when the photo shows damage that its caption does not fit: the one case where the caption is worth showing beside the verdict. photo-v5: the code's decision (step 6). photo-v3: a "no" or "partly" on a photo with boxes. `null` when not analysed |
| `source.caption` | a filed figure's caption without its file's page heading or footer; `source.heading_removed` says when one was removed (the stored source is unchanged) |

photo-v5 content (`analysis`) also holds:

- `observations[*].check` (`kept` / `unsure`), `close_up`, `second_opinion`, `agreement` and `confidence`.
- `withheld` (dropped boxes with `reason`).
- `quick_look`, `damage_visible`, `scene` and `copy_of`.
- `caption_match` and `caption_note` (the full read's own answer, kept for audit) and `caption_mismatch` (the code's
  decision, which settles the group).

### `POST /api/outputs/{output_id}/observations/{n}/dismiss`

Body `{"reason": "..."}` (required). Sets box `n` of a photo output aside. It is stored as a `Correction` (field
`observation:<n>`, original value = the box, corrected value `dismissed`) plus the audit event
`photo.observation_dismissed`. The machine output is never edited. The rule checks re-run (crosscheck). Returns
`{"dismissed": true|false, "observation": n}`, where false means it was already dismissed.

Errors:

| Code | When |
|---|---|
| 404 | no such photo output, or no such box |
| 403 | the role cannot review the stage |
| 423 | the claim is locked |
| 400 | empty reason |

## Numbers

Measured one photo at a time, as the app runs them, with the eval holding the machine's GPU lock. Round 2 ran from 02:09
to 03:44 on 27 Nov, and :8000 ran no job in that time (its last one finished at 23:44 on 26 Nov).

The test set (`app.eval.triage`) has 49 photos:

- 41 uploads from Wikimedia Commons (openly licensed). 25 show no damage: elevator doors and panels, lobbies, hallways,
  building fronts, signs, plaques, breaker panels, labels, drop ceilings, a tile floor, a shingle roof, a photographed
  form. 16 show damage: ceiling stains, mould, a collapsed ceiling, cracks, storm and fire damage, broken glass. Each
  is sent under a camera-like name, so the file name gives nothing away.
- 8 photos printed in a synthetic 5-page "Fire Report" (5 clean, 3 with damage). The page heading sits right above
  photos that have no caption, and one photo is printed twice.

The swapped-caption check is `app.eval.figures`: 11 photos in synthetic PDFs, 2 with a caption that belongs to another
photo and 8 with their own. "Flagged" is what the app shows the reviewer: photo-v5's `caption_mismatch`, or photo-v3's
"no" or "partly". IoU is `app.vision.calibrate` (known boxes drawn on photos) for qwen3-vl:4b-instruct, which reads
the boxes in every config.

### Result: round 2, with the second look (27 Nov)

| Config | False damage | Missed damage | Needs a look | Wrong types | s/photo | IoU | Swapped captions flagged |
|---|---|---|---|---|---|---|---|
| v3 (today's photo-v3) | 30/30 (100%) | 0/19 | 8/49 | 10/39 (25.6%) | 14.6 | 0.93 | 2/2 |
| **v5-a: qwen3-vl:4b-instruct for every step** | **0/30** | **0/19** | **2/49** | **0/28** | **13.4** | **0.93** | **2/2** |
| v5-a, full read at 1280 px | 1/30 (3.3%) | 0/19 | 0/49 | 1/30 (3.3%) | 13.8 | 0.93 | 2/2 |
| v5-b: MiniCPM-V 4.6 quick look | 0/30 | 1/19 (5.3%) | 2/49 | 0/26 | 15.7 | 0.93 | 2/2 |
| v5-c: v5-a plus a MiniCPM second opinion | 0/30 | 0/19 | 2/49 | 0/28 | 15.8 | 0.93 | 2/2 |
| v5-d: v5-a plus a gemma4:12b second opinion | 0/30 | 0/19 | 1/49 | 0/28 | 16.5 | 0.93 | 2/2 |

The gates, in order:

1. **Missed damage ≤ 5%.** v5-b fails (1/19, 5.3%).
2. **Lowest false damage.** v5-a, v5-c and v5-d show none (0/30). The 1280-px read is out (1/30).
3. **Swapped captions still 2/2.** All pass.
4. **IoU ≥ 0.9.** All pass at 0.93, since qwen3-vl reads the boxes in every config.
5. **A tie goes to the faster config.** **v5-a** wins: 13.4 s/photo, against 15.8 for v5-c and 16.5 for v5-d.

`PHOTO_PIPELINE=v5` with the other `PHOTO_*` lines empty runs v5-a, because `MODEL_PHOTO` defaults to
qwen3-vl:4b-instruct.

What the numbers show:

- **Captions.** No config flagged any of the 8 true captions. The full read's own answer was "partly" on all 8,
  which is why the code makes the call (step 6).
- **v5-a's two looks.** The clean shingle roof: the quick look saw damage and neither full read marked any. The
  ceiling corner stain: 2 boxes that the close-up check could not confirm.
- **v5-a's second looks.** The second look ran on 3 of 49 photos. On the concrete cracks it marked 2 boxes, both
  kept, so the photo shows damage. On the corner stain it marked 2 boxes, both unsure, so the photo needs a look.
  On the shingle roof it marked none, so the photo needs a look.
- **Time.** v5-a takes about 7 s on a photo that shows no damage (the quick look alone, median 6.1 s). On a damage
  photo it takes about 24 s (median 24.5 s, at most 39 s with the second look). photo-v3 takes about 14.5 s on every
  photo. So photo-v5 is faster on a claim that has many context photos and slower on one that is mostly damage: on the
  figures set, 28.8 s/photo against 15.9 s.
- **1024 against 1280 px.** Read at 1280 px, the full read marked 2 cracks on the clean shingle roof, and the close-up
  check confirmed them. So 1024 stays the full read's size (`PHOTO_READ_SIDE`). The second look always reads at
  1280 px.
- **v5-b.** MiniCPM's quick look answered "unclear" on 12 photos, 10 of them with damage. qwen3-vl never answered
  unclear on this set. On the concrete cracks MiniCPM said unclear and the full read marked nothing. The second look
  runs on a "yes" only, so it did not run, and the photo was filed as no damage.
- **v5-c.** MiniCPM ran once, on the corner stain: 1 box kept, 1 still unsure. Every damage photo after that call took
  5 to 7 s longer than in v5-a, although MiniCPM did not run on any of them.
- **v5-d.** gemma4:12b ran once, on the corner stain. It kept both boxes, so that photo shows damage instead of
  needing a look. The call took 135 s, because gemma4:12b (7.6 GB) does not fit the 4 GB GPU.

### Round 1: before the second look (26 Nov)

| Config | False damage | Missed damage | Needs a look | Wrong types | s/photo | Swapped captions flagged |
|---|---|---|---|---|---|---|
| v3 | 30/30 (100%) | 0/19 | 8/49 | 10/39 | 14.6 | 2/2 |
| v5-a | 0/30 | 2/19 (10.5%) | 3/49 | 0/24 | 13.7 | 1/2 |
| v5-a, read at 1280 px | 0/30 | 1/19 (5.3%) | 2/49 | 1/28 | 14.4 | 1/2 |
| v5-b | 0/30 | 2/19 (10.5%) | 2/49 | 0/24 | 17.7 | 1/2 |
| v5-c | 0/30 | 2/19 (10.5%) | 3/49 | 0/24 | 15.3 | 1/2 |
| v5-d | 0/30 | 2/19 (10.5%) | 3/49 | 0/24 | 13.3 | 1/2 |

No config passed. Each one missed more than 5% of the damage photos: the ceiling corner stain and the concrete
cracks (at 1280 px, only the cracks). Each one also flagged only 1 of the 2 swapped captions. All three failures had
one cause: the quick look saw damage and the full read marked no area. photo-v5 checks a caption only on a photo that
shows damage, so a photo with no box got no flag either. Step 3b, the second look, was added for this case.

On the report set, v5-a fixed what photo-v3 got wrong (the same in both rounds):

| | v3 | v5-a |
|---|---|---|
| Captions that are the page heading | 3 of 8 | **0 of 8** |
| Captions as they should be | 5 of 8 | **8 of 8** |
| Copies reused | 0 of 1 | **1 of 1** |

### CLM-90009

Before, `--claim CLM-90009` on the stored results (photo-v3): 127 photo outputs, of which 81 are "needs a look", 46
are "damage" and 0 are "no damage". Reviewers have clicked on none of them, so there is nothing to compare.

**Re-run with photo-v5 (v5-a) on 27 Nov, 06:26 to 07:03 IST, on :8000, with the user's OK.**

- **Backup first:** `backend/data/backups/app-2026-11-27-before-photo-v5.db`. Its integrity check is ok, and it has
  the same counts as the live database.
- **How:** one photo job per photo, through the app's own queue, with one `photo.rerun_requested` audit row each.
- **What changed in the database:** each job superseded the photo's photo-v3 result (127 superseded, none edited)
  and added its photo-v5 result.

Counts only:

| | photo-v3 (before) | **photo-v5 (after)** |
|---|---|---|
| Damage | 46 | **18** |
| Needs a look | 81 | **25** |
| No damage | 0 | **84** |
| Caption mismatch flagged | 76 | **0** |
| Damage boxes shown | 296 | **48** |

- **Steps:**
  - The quick look settled 72 photos as no damage from the image alone. 6 photos reused an identical photo's result.
  - 49 photos had a full read. The second look ran on 33 of them: the quick look saw damage and the first full read
    marked none. Of those 33, 9 became damage and 24 needs a look.
  - The close-up check ran on 28 photos and dropped 3 boxes. Dropped boxes stay in the record but are not shown.
- **No damage the quick look saw was filed away:** all 43 photos where it saw damage ended as damage or needs a look.
  No quick look answered "unclear", so the "unclear" gap (Known gaps) did not come up.
- **Needs a look (25):** 15 because the quick look saw damage that neither full read marked, and 10 because the
  close-up check could not confirm a box.
- **The elevator-door photo** that started this work is now no damage. The quick look, which sees the image only,
  settled it.
- **Time:** 37.5 min for the 127 photos, 17.7 s on average: 11.1 s for no damage, 28.3 s for needs a look and 34.0 s
  for damage.
- **Findings:** the claim's 117 open findings did not change (same ids, same data).
- **Not checked:** no reviewer has looked at these photos, so the table shows how the groups moved, not whether each
  photo is in the right one.

**Second re-run, after the page-heading fix (27 Nov, 07:50 to 08:02 IST, with the user's OK).**

- **Backup first:** `backend/data/backups/app-2026-11-27-before-heading-rerun.db`.
- **Which photos:** the 25 whose full read had seen heading words. 22 saw them as their caption, and 3 through nearby
  text or a mixed caption.
- **How:** they were read again without those words. The audit confirms that for all 25.

| The 25 photos | Before the fix | **After the fix** |
|---|---|---|
| Damage | 12 | **10** |
| Needs a look | 13 | **15** |
| No damage | 0 | **0** |
| Damage boxes shown | 27 | **24** |

- **Moves:** 2 damage photos became needs a look, and none became no damage.
- **The claim now:** 16 damage, 27 needs a look and 84 no damage. Its 117 open findings did not change.
- **Time:** 29.6 s per photo; all 25 had full reads.
- **Shown captions:** the claim's other 45 changed photos were settled by the quick look, which never reads the
  caption, so only their shown caption changed. Across the claim's filed photos, copies included, 65 no longer show
  heading words.

## Decisions

- **photo-v5 is a new module.** photo-v3 (`tasks/photo.py`) is left as it was, so `PHOTO_PIPELINE=v3` runs today's code
  and its pinned tests stay as they are.
- **The page-heading fix is always on, not behind the switch.** A page heading is never a caption, whichever pipeline
  reads the photo, so photo-v3 gets it too.
  - **Files read since 26 Nov:** filing sets headings aside by position.
  - **Photos filed earlier (since 27 Nov):** the check runs when the photo is read and when it is shown. It looks up
    the caption's own lines on the page by position (`services/photos.py`, `_caption_by_lines`). A caption made only
    of heading lines goes. A caption that starts or ends with heading words loses those words, but only when the
    remaining words come from its other lines. Nearby text goes when it is a piece of a heading printed just above the
    photo.
  - **Before 27 Nov,** this later check compared text only. It missed a caption that was just part of a heading: on
    CLM-90009, 2 words of a 6-word heading.
- **IoU is per model.** Box placement is measured by `app.vision.calibrate`, which draws known boxes. Every config reads
  boxes with qwen3-vl:4b-instruct and the same box wording, so they share one IoU.
- **The second look runs only when the steps disagree.** It runs when the quick look said yes and the full read marked
  nothing. It never runs on a caption or nearby text alone, because a text that names damage is not damage. It does
  not run on an "unclear" either, since qwen3-vl never answered unclear on the test set.
- **v5-a over v5-d.** gemma4:12b turned one "needs a look" into "damage" and cost 135 s on that photo. By the tie rule,
  the faster config wins.

## Known gaps

- **"Unclear" plus an empty read means no damage.** When the quick look says unclear and the full read marks nothing,
  the photo is filed as no damage. With qwen3-vl this did not happen on the test set. With MiniCPM it hid the concrete
  cracks (v5-b). If another quick-look model is tried, send that case to a look or to the second look, and measure
  again.
- **A photo both steps call clean is filed as no damage.** The figures set's drywall photo (a worker cutting out
  sheetrock) shows no damage to either step, so it is filed as no damage although its caption names the removal. The
  figures set has no damage labels, so no table counts that photo.
- **The test set is small.** One photo moves missed damage by 5.3 points and false damage by 3.3.
- **A mixed caption is cut only at its start or end.** When heading words sit in the middle of a caption, or the words
  left cannot be traced to its other lines, the old text check applies. That did not happen on CLM-90009.

## Measuring

- Test set: `python -m seed.fetch_photos --set triage` (Wikimedia Commons, openly licensed, attribution in
  `backend/seed/photos_triage/ATTRIBUTION.md`; the folder is gitignored) and
  `python -m seed.generate_figures --triage` (a synthetic 5-page "Fire Report" with photos under the page heading).
- `python -m app.eval.triage --config v3|v5-a|v5-b|v5-c|v5-d [--read-side 1280]` writes `data/eval/triage_<tag>.json`.
- `python -m app.eval.figures --config <config>` runs the swapped-caption gate.
- `python -m app.eval.triage --claim CLM-90009` counts stored groups against reviewer clicks. It opens the database
  read-only and keeps counts only.
