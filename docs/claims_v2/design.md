# Texts vs this photo, claim by claim (claims-v2): design

28 Nov 2026. This design fits `backend/` on branch `UI-v1`. That includes the uncommitted start of claims-v2 (`vision/claim_reader.py`, `eval/claim_texts.py`, `eval/photo_texts.py`) and the 28 Nov index fixes: page headings no longer count as captions, and file names such as image003.png no longer count as photo references. The check stays off behind `PHOTO_CHECK=v5` (which needs `PHOTO_PIPELINE=v5`) until the gates in section 11 pass.

## 1. The answer

**What it does.**
- A text model reads each caption, report sentence and damage row once, together with the text around it.
- It keeps only what a photo could show. For each statement it records:
  - the exact words;
  - the photos the statement is about;
  - whether the text says the damage is there or is not there;
  - the part, in plain visual words;
  - the damage type.
- Code checks that reading against the words.
- Then, for each photo, the photo model answers short questions that code builds. A question never contains the file's words. There are three:
  1. Is this part in the photo?
  2. What condition does it show? The stated condition is hidden among others.
  3. Does it show this visible condition?
- photo-v5's stored boxes, already confirmed close up, count as evidence.
- Code turns the probabilities of the answers into the verdict. The model never gives the verdict.

**What a flag means.** "Photo differs" goes to the review queue only when the part is clearly in view and every signal agrees. Two examples:
- **"Water staining on the ceiling tiles".** Every one of these must hold:
  - the ceiling is visible;
  - the neutral question picks "no damage or marks";
  - the direct check says no in two wordings;
  - photo-v5 marked no staining there.
- **"No evidence of water inside the control enclosure".** photo-v5 confirmed staining there close up, and a fresh close look at that box agrees.

A part that is not in the photo gets "Not in this photo", never a flag. A statement about a range ("Images 5-8: ...") is judged as a set.

**Why this shape: measured, not assumed.** The figures below are counts of synthetic texts about 45 public photos (226 texts).

| Measure | B0: one direct question with the file's text (28 Nov) | photo-v4 (19 Nov; 151 claims, 8 photos) | claims-v2 gate |
|---|---|---|---|
| True texts flagged | **0/99** | – | ≤ 2% |
| True texts confirmed | **93/99** | 56.7% | ≥ 80% |
| False texts flagged | **89/97** | – | ≥ 75% |
| False texts accepted | 4/97 | 6.0% | **≤ 3%** |
| Part not in the photo: texts flagged | 18/19 | – | **≤ 5%** |
| Texts no photo can show: flagged | 6/11 | – | **0** |
| Flags that are right | 89/113 (78.8%) | – | **≥ 90%** |
| Time | 2.7 s per text | 29.1 s per photo | tie-break only |

How B0 was run:
- model `qwen3-vl:4b-instruct`, photo at 1024 px;
- the question: "does the photo show what this text says? yes / no / unclear";
- the answer read from the answer token's logprobs, counted at P ≥ 0.9;
- the run is in the session scratchpad, `bd_all.json`, 28 Nov 07:51 to 08:02;
- it never once answered "unclear".

Three lessons:
1. **When the part is in view, the 4B model tells these true and false texts apart well.** All 24 of B0's wrong flags are texts whose part is not in the photo (18) or that no photo can show (6). So most of the precision comes from two steps B0 lacks:
   - reading the text first, and dropping what is not visual;
   - asking whether the part is in the photo at all (the "parent question" from the Davidsonian Scene Graph paper, DSG).
2. **B0's other misses are weak attributes.** They are extent, severity, count and near-miss damage types: "about 20%", "the entire ceiling", "minor", "collapsed" on a stained tile. DSG and TIFA find these the weakest categories, so here they never raise a flag on their own.
3. **The test set is easier than real files.** It is synthetic and its false texts are blatant. Real files are subtler and about elevators. B0 also hands the model the file's words, and the sycophancy studies show that pulls small VLMs toward agreeing: Qwen-VL fell from 89.8 to 52.3 on POPE with leading queries, and Qwen2-VL-7B from 85.51 to 50.79 with conflicting text. So no photo question carries the file's words, and a flag needs a neutral question to agree.

## 2. The pipeline at a glance

```
evidence index ─► T0 text units, free filters ─► T1 read in context (1 call per unit) ─► T2 code checks
              ─► T3 round trip ─► T4 one repair ─► text_claim rows
photo-v5 stored result ─► V0 evidence and free gates (code) ─► V1 is the part in this photo?
              ─► V2 neutral condition question ─► V3 direct visual check
              ─► V4 close look (flag candidates, small parts) ─► V5 second model (candidates, optional)
              ─► V6 settle per photo, per set, per text (code) ─► photo_claim rows ─► review prompt (Photo differs only)
```

- **One claim file at a time, batched by model.** All text units of a claim file run through the text model (`qwen3.5:4b`) first. Then all photo questions run on `qwen3-vl:4b-instruct`. Last comes the optional second model on flag candidates.
- That means 2 or 3 model loads per claim file, about 6 s each, and one call at a time under the GPU lock.
- A photo nothing describes costs nothing beyond photo-v5.

## 3. The text step: understanding each text in context

### 3.1 Units and free filters (T0, code)

**One unit per text, not one per photo.** A unit is one caption, one report sentence or one damage row. A sentence that cites Images 21 to 28 is read once, and code fans its claims out to the photos. The current claim_reader reads once per pairing of text and photo, so the 8 readings of one sentence can disagree.

**Dropped before any model call:**
- page headings and labels (`photos.shown_caption`, in the index since 28 Nov);
- bare labels ("Image 12", "Photo");
- lines whose only photo reference is a file name;
- units with no part word, no condition word and no photo reference.

**Two captions run together by a two-column page:**
- Code splits them at their labels.
- Each piece goes to the figure nearest to it in the same column, using the text blocks and figure boxes PyMuPDF already gives.
- A piece that cannot be placed is not checked. A model can split the words, but it cannot know which half sits under which photo.

**Context, kept outside the focal text:**
- the section heading path;
- 3 sentences before and 1 after;
- the captions of the cited photos;
- the photo numbers the file holds.

The focal text sits inside markers, as VeriScore does.

**Re-reading.** Each unit carries a hash of its text, its context and the reader version. An unchanged unit is never read again.

### 3.2 The reading call (T1, one JSON-schema call per unit)

**Model and settings.**
- `qwen3.5:4b` with thinking off, unless the A/B on the reader set picks `qwen3:4b-instruct-2507` or `qwen3-vl:4b-instruct`. All three are installed. A tie goes to the model that saves a load.
- Temperature 0, seed 42, a cap on num_predict, and the schema repeated in the prompt.

**Order of the answer: notes first.** The answer opens with notes of up to 40 words: what the text refers to, whether it negates or hedges, and which photos it cites. Then come the claims, then the statements that are not visual. Putting reasoning before the answer matters: in the "Structure Tax" study, Gemma3-4B scored 27% answer-first against 84% reasoning-first.

**What the prompt tells the model.** These rules are Claimify's three decisions, written as fields, plus the radiology-report rules from MAIRA-2 / RadFact.
- **Keep what one photo could show.** A statement that something is not there is a claim of absence:
  - "no evidence of", "not evidenced", "appears normal", "dry", "did not show", "unable to document".
  - Claimify's rule that a lack of information cannot be checked is reversed here.
- **Drop interpretation and history** into the not-visual list, each with a reason:
  - cause, dates, who did what, measurements, expectations;
  - coverage, safety or cost;
  - what a party said.
- **Assertion.** Each claim is one of present, absent, possible, planned_or_recommended, reported_by_party or past_action. This follows the clinical assertion scheme of Kocaman et al., 2025.
  - Only present and absent claims are checked against photos.
  - A possible claim may support, never contradict.
  - A past action with a visible end state becomes a present claim of that state. Example: "drywall was removed" becomes "drywall missing".
- **Scope.**
  - this_photo: about one photo.
  - any_of_listed: about several photos together. This is the default for any range or list.
  - each_of_listed: used only when the text says each, all, every or both, or a row pairs one photo with one item.
  - comparison: the text compares photos, an expectation or an earlier time.
- **visual_subject.** The part and where it is, in plain visual words, resolved from the context. It carries:
  - no damage words and no negation;
  - no numbers, names, dates or causes.

  This is the minimal visual context of the "molecular facts" paper, and the "resolve references first, then split" order of DnDScore.
- **One claim per part and polarity.** Several damage types of one part go in one claim. The "Decomposition Dilemmas" paper found that more subclaims lower F1 on single sentences.

**Examples in the prompt.** Code picks the 3 or 4 nearest of about 20 synthetic examples, using bge-m3 on the CPU. The library has one example per known failure:
- negation forms: "unable to document", "appears normal";
- range forms: a range read as a set, "each", a comparison;
- non-captions: a heading;
- word-sense traps: "signs of water", "door sill", "roof of the car";
- domain parts: door hanger, control board;
- layout and row types: merged captions, a damage row;
- non-visual statements: a party's statement, planned work.

### 3.3 Code checks on the reading (T2, no model)

- **Quote.** The quote must be found word for word in the focal text, ignoring spacing, case and punctuation.
  - Its offsets give the claim its own line ids and bbox.
  - A claim whose quote cannot be found is dropped. That also catches text copied from the examples, a risk the LangExtract README warns about.
- **Photos.**
  - Code expands references by regex: "5-8", "5 through 8", "2, 3 and 5", "P-03".
  - It keeps only photos that the unit cites and the file holds.
  - The model's arithmetic is never trusted.
- **Negation.** A NegEx-style cue list is checked against the assertion. Rules of this kind reach F1 0.897 on absent findings. A disagreement goes to the repair call.
- **Hedges.** Words such as "possible", "suspected" and "may" are checked the same way.
- **Words that make a statement not visual.** Cause words ("due to", "caused by", "consistent with"), dates, unit numbers, measurements (LF, SF, ft, %) and attribution ("stated", "reported") are kept out of the visual claim. Process verbs ("was removed / replaced / cleaned") are allowed only with a visible end state.
- **Numbers.** Any count or percentage must appear in the quote.
- **Claim cap.** No more claims than distinct part-and-condition pairs plus one.
- **Word-sense traps:**
  - a signage claim needs a sign noun, and "signs of" does not count;
  - roof is refused when the words say car or cab;
  - window needs window, glass or pane.
- **Part match.** The part goes to a photo-v5 label through a glossary and bge-m3 at the settled 0.80 meaning-match threshold, else 'other'. Code keeps a glossary of elevator parts in plain visual words (hanger, operator, COP, car top, pit, sill, controller, wireway, governor, sheave, ropes).
- **Scope.** One reference means this_photo. A range or list without an each-type cue means any_of_listed.
- **Context.** When the part is not named in the focal text itself (this cavity, it, the same area), the claim is marked subject_from_context. Such a claim may support but never flags.

### 3.4 Round trip and one repair (T3, T4)

**T3, the round trip.**
- Code renders each claim as one plain sentence, from the same fields the photo questions will use. Example: "The text says that, in Images 5-8 together, circuit boards inside a control cabinet show brown, yellow or white stains or spots."
- The model answers from the focal text and context with one letter:
  - A: the text says this;
  - B: the text says the opposite;
  - C: the text does not say this;
  - D: unclear.
- The letter is read from logprobs. A is accepted at P ≥ 0.8.
- B sends the unit to repair. C or D drops the claim.
- This closes the loop on exactly what will be asked of the photo. Research behind it:
  - Gecko: its entailment filter was the largest single gain, Spearman 0.44 to 0.55;
  - TIFA: its question-answering filter;
  - CoVe: answering the check in a fresh context.

**T4, one repair, then give up safely.**
- One repair call carries the validator messages. Feeding errors back raised F1 from 24.9 to 67.7 in Decomposition Dilemmas.
- If a claim still fails:
  - when the only fault is a negation cue that still disagrees, it is kept as doubtful: it may confirm, never flag (the rule already in claim_reader);
  - any other failure makes it Not checkable (ambiguous), folded away, never a flag (Claimify's "cannot be disambiguated").

### 3.5 Changes the existing claim_reader needs

- `read_text` passes `think=` to `provider.chat_json`, whose signature has no such parameter. The first call would raise a TypeError. The fix is to add `think` to the provider.
- Read one unit with all its cited photos, not one text-and-photo pair at a time.
- Replace the `hedged` flag and the photo/set scope with the six assertion values and four scopes.
- Add `visual_subject` and `part_text`. Keep the `doubtful` rule.

## 4. Reusing photo-v5's stored result

| Stored by photo-v5 | Did that step see the caption? | Used for | Not sound for |
|---|---|---|---|
| Quick look (768 px): subject, scene, damage yes / no / unclear | No: image only | The blind subject for the swapped-caption rule. A "no" adds weight to a Photo differs on a present claim | Never the only evidence. A whole-photo glance at 768 px can miss spotting on a sill |
| Kept box (part, type, severity, box) with its close-up answers | The full read saw the caption and the rows above the photo. The close-up saw only the crop and the part name | Support for a present claim on the same part with a matching damage family, at 0 calls. The region for every later crop. One of the two sightings an absence-claim flag needs | Its type is noisy: on the test set, mould was read as water staining and a collapsed ceiling as peeling. So a type mismatch never contradicts; it only sends the claim to fresh questions. Its part name came from a read that saw the caption, so for the photo's own caption the shortcut waits for the caption-exposure eval (D4) |
| Dropped box (close-up found none and said clean) | as above | A region where the stated damage was looked for and not found. It makes the claim a flag candidate | Never a flag by itself |
| Unsure box | as above | Blocks a Photo differs on that part for that family | – |
| No box | – | Nothing. No box is not proof of no damage | – |
| caption_match, caption_note | Yes | Nothing. The full read said "partly" on 8 of 8 true captions | – |
| photo-v3 result | Yes | Nothing. 30 of 30 clean photos came back with damage, so photo-v5 runs first | – |
| Same-framed copy (pHash distance ≤ 6) | – | The checked copy's verdicts | A tighter crop is checked on its own |
| Any stored result | – | – | A different image hash, model or photo-v5 prompt version: photo-v5 runs again first |

Report sentences and damage rows are never in the full read's context. For them, stored boxes are independent evidence. This replaces photo-v4's blind description, which took 20 of its 29 s per photo.

## 5. The photo step

### 5.1 Rules for every photo question

- **What a question may contain.** It never holds the file's words, an attribution ("the report says"), a negation, a cause, a date, a number or a count. It is built only from:
  - a fixed template;
  - the checked visual_subject;
  - a fixed descriptor for the damage type. Example: "brown, yellow or white stains, spots, rings or streaks", never "water damage".
- **Why descriptors and positive wording.**
  - In the local probe, cause words scored P(yes) 0.23 to 0.33, against 0.88 to 0.99 for descriptor wording.
  - Negated questions drop small VLMs toward chance: Qwen2-VL-7B fell from 88.8 to 57.2 in the NegVQA study.
  - So an absence claim gets the same positive question, with "no" expected. The polarity stays in code.
- **Image and context.**
  - The image goes first and the question last, so Ollama can reuse the cached image across questions.
  - The image is the whole photo at 1024 px or a crop (20% margin, at least 256 px).
  - One image per call: each costs about 1,050 tokens in Ollama's qwen3-vl, which runs at a 4,096-token context.
- **How answers are read.**
  - JSON-schema enum answers, read from the value token's top_logprobs, as B0 did.
  - Case and space variants are merged, and the probabilities renormalised over the allowed options.
  - Temperature 0, seed 42, one slot. The raw logprobs are stored.
- **Code for this.** A new provider call, `probe()`, does this. `chat_json` stays unchanged except for the `think` parameter.

### 5.2 The questions

- **V1, part gate.** Example: "Is the floor of an elevator car visible in this photo? Answer yes or no."
  - The answer gives P(visible).
  - One question per photo and part, shared by every claim on that part.
  - It is skipped only when a kept box already supports a present claim on that part.
- **V2, neutral condition question.** Example: "What does the floor of an elevator car in this photo show?" with these options:
  - A) brown, yellow or white stains, spots or rings;
  - B) standing or pooled water;
  - C) debris or fallen material;
  - D) no damage or marks;
  - E) cannot see it clearly.

  Details:
  - The stated condition is hidden among two confusers that code chooses for that surface.
  - The order is fixed per claim, and rotated for flag candidates, because option order changes VLM answers.
  - The question is asked on the matching stored box's crop if there is one, else on the whole photo.
  - The design rests on TIFA's multiple-choice form and on the neutral-question fix from the LVLM sycophancy study.
- **V3, direct visual check.** Example: "Does the floor of an elevator car in this photo show brown, yellow or white stains, spots or rings? Answer yes or no."
  - It is the positive, code-built form of B0's question.
  - Flag candidates and borderline answers (P between 0.3 and 0.7) get a second wording. The two results are averaged, because P(yes) for one true claim ranged from 0.10 to 1.00 across 6 wordings in the probe.
- **V4, close look.** It runs for:
  - flag candidates on small parts or small damage (spotting, residue, thin cracks);
  - every absence-claim flag candidate;
  - domain parts with no stored box.

  How it works:
  - If no box covers the part, one call returns the part's box (JSON, 0 to 1000). This is a separate call from any answer: boxing and answering in one generation dropped a 3B model from 71.8 to 29.0 in the GCoT study.
  - Code crops the box. V2 (in the rotated order) and V3 are asked again on the crop.
  - Research: cropping lifts small-detail accuracy (Qwen-VL 56.4 to 70.4 with ground-truth crops in the "MLLMs know where to look" study); Zoom-Refine boxes, crops and re-asks in two passes.
- **V5, second model, optional.** On flag candidates only, V1 and V2 are asked again with `qwen3.5:4b` vision, thinking off, and the flag needs it to agree. It stays only if the eval shows a gain in precision.

### 5.3 Verdict rules (code; starting thresholds, fitted on the dev split)

| Claim | Photo shows it / Nothing seen | Photo differs (flag) | Not in this photo | Can't tell |
|---|---|---|---|---|
| Damage present | A kept box on the part with a matching family. Or: part visible (V1 ≥ 0.85), V2 gives the stated condition ≥ 0.5, and V3 says yes ≥ 0.8 | All of: V1 ≥ 0.85; V2 stated ≤ 0.10 in both option orders; V3 yes ≤ 0.10 in two wordings; no kept or unsure box of that family on the part; the crop agrees for small parts and small damage; V5 agrees when it is on | V1 ≤ 0.30, and no stored box on the part | Everything else |
| Damage absent | **Nothing seen** (never "confirmed"): V1 ≥ 0.85, no kept box of that family on the part, V3 yes ≤ 0.2, and V2 "no damage" ≥ 0.5. For a small part, a close look agrees | All of: V1 ≥ 0.85; a kept box of that family on the part (photo-v5's close-up); on that crop, V2 stated ≥ 0.85 and V3 yes ≥ 0.9; V5 agrees when it is on | V1 ≤ 0.30 | Everything else, including a fresh sighting that photo-v5 did not mark |
| Subject only (a caption naming a part, no damage) | V1 ≥ 0.85 | Only a caption about an everyday part, when: V1 ≤ 0.05 in two wordings; the blind quick-look subject does not match it (bge-m3 < 0.5); and the scene is not a close-up. This is the swapped-caption prompt | For a report sentence: V1 ≤ 0.30 | Otherwise |
| Possible, doubtful, or part read from context | As the matching row above | Never | As above | – |
| Extent, severity, count | – | Never on their own. "Partly" when code's own measures (box count, box area, photo-v5 severity two steps apart) clearly differ | – | – |

More rules:
- Any value within 0.05 of a threshold gives Can't tell. Probabilities from the same model wobble slightly between runs (arXiv 2601.06118).
- Stored evidence and fresh answers that disagree give Can't tell.
- Code image gates give Can't tell when the region is too dark, blurred or under 64 px. Small VLMs stay confident on dark photos: Qwen2-VL-2B fell from 0.99 to 0.22 accuracy with its confidence unchanged (arXiv 2607.22034).
- Until the domain gate passes, elevator, equipment, electrical and other parts may show "Photo shows it" or "Nothing seen", but never flag.
- The thresholds live in a versioned file, stored with every verdict.
- They are fitted to reach the flag-precision target. If they plateau, a small cross-validated logistic selector over the same features is tried.

### 5.4 Sets, comparisons and copies

- **A range read as a set (any_of_listed, the default).**
  - The set shows it once one listed photo supports each claim. Checking that claim then stops.
  - "Differs across the set" (one flag, citing the photos it rests on) needs all of:
    - the part is clearly in view in at least one listed photo;
    - no listed photo supports the claim;
    - no listed photo is Can't tell on that part;
    - every photo that shows the part meets the Photo-differs rule.
  - A listed photo without the part is neutral. Its panel says "Set: shown in Image 7" or "Set: part not in this photo".
  - This avoids the failure seen on the real claim, where each photo was flagged for not showing everything.
  - No published benchmark covers this reading. It is a design inference (MuirBench shows open models are weak at multi-image reasoning, so each photo is checked alone and the set is aggregated in code), and the eval measures it.
- **Absence over a set** ("unable to document ... (Images 21-28)"): one strong sighting on any listed photo is enough for a flag. "Nothing seen" needs the part to be visible in at least one listed photo.
- **Each photo (each_of_listed):** the per-photo rules apply to every listed photo.
- **Comparisons:**
  - split into per-photo claims only when the text says which photo shows what;
  - not checked: "as would be expected", "less than car #1", and comparisons over time;
  - "worse than Photo 2": code compares the stored severities, as a note only.
- **Copies:** same-framed copies show the checked copy's verdicts. Crops are checked on their own.

## 6. Verdicts, review prompts and the panel

| Verdict | Chip | Review queue |
|---|---|---|
| supported | Photo shows it | no |
| consistent | Nothing seen | no |
| partly_supported | Partly | no (decision D4) |
| not_supported | **Photo differs** (the old label "Not seen" is wrong for absence claims) | yes, medium |
| not_in_photo | Not in this photo | no |
| cannot_tell | Can't tell | no |
| not_checked | Not checkable (folded, with its reason) | no |
| set_supported / set_not_supported | Shown in the set / Differs across the set | set_not_supported only |
| texts_disagree (optional) | Texts disagree | yes, low (decision D9) |

**Review prompt.** Example: 'The report says "water spotting on the car floor" (report, p. 4). In Image 6 the car floor is in clear view and no spots, stains or marks are seen on it. A prompt to compare the text with the photo, not a finding.' It never names a cause, coverage, safety or anyone's intent.

**The panel shows what matters, with proof, as the 26 Nov feedback asked.**
- **The answer first.** For example: "1 statement differs from this photo", or "All 3 statements fit this photo".
- **The flagged statements, open, at most 3 shown.** Each shows:
  - the quote with its source button;
  - the region lit on the photo;
  - the plain answers. For example: "Asked without the report's words: Is the car floor visible? Yes (0.98). What does it show? No damage or marks (0.93). Spots or stains on it? No (0.96). Photo reading: no damage marked here."
- **The rest folded by chip, with counts.** Not checkable statements are folded with their reasons.
- **Review buttons:**
  - Looks right;
  - Not an issue (with a reason);
  - Reading is wrong (polarity, photo or part). This stores a Correction plus an audit row, then the check runs again. The machine reading is kept.

## 7. Storage and audit

**`text_claim`: a new output type, one row per unit.** Its content:
- the unit's text and kind;
- its document, page, line ids and bbox;
- the hash of its context;
- the notes;
- the claims, with the model's fields and code's fields;
- the not-visual list;
- the validator results;
- the round-trip answers and any repair;
- the reader's metadata: model, prompt version, seed, thinking off, which examples it saw.

The row's `source_refs` are the unit's lines; each claim's quote offsets carry its own line ids and bbox. `needs_review` is false.

**`photo_claim`: the existing output type with content version claims-v2, one row per claim and photo.** Its content:
- the claim snapshot;
- the verdict, the set verdict and the set's photos;
- what the photo shows, in plain visual words;
- the rule path that decided it ("why");
- the region: stored box n of output X, a located box, or the whole photo;
- the evidence: each stored item used, and for every question its step, model, template id, options in order, image side or crop box, raw top_logprobs and P;
- the thresholds version and the copies.

Its `source_refs` are the text lines, the photo box and the same box on the figure's page (the existing `_claim_refs`). `needs_review` is set only on the photos a Photo-differs verdict rests on.

**Rules for both.**
- A re-check supersedes rows. It never edits them.
- A reader correction becomes `Correction(field="claim:<n>:assertion|photos|part")` plus an audit event, `claim.reading_corrected`. The check runs again on the corrected reading.
- Re-check triggers:
  - a unit's hash;
  - the reader, check or threshold version;
  - the photo-v5 output id;
  - the image hash.

## 8. Cost

Two timing estimates for the photo calls, both measured on this machine:
- **The lean path** uses B0's own timings, posted straight to Ollama: the first question on a photo has a median of 2.5 s, and follow-ups a median of 0.85 s.
- **The conservative path** uses the research probe: about 4 s for the first question, 2.6 s for follow-ups and 4.3 s for a new crop. photo-v5's close-up takes 4.7 s per crop.

| Case | Calls | Seconds (lean – conservative) |
|---|---|---|
| Text unit: read plus round trip, repairs averaged | 2-3 text calls | 7-12 |
| Present claim backed by a confirmed stored box | 0 | 0 |
| Part not in this photo | 1 | 2.5-4 |
| Claim on a visible part, settled (V1 + V2 + V3) | 3 | 4-9 |
| Each further claim on the same part and photo | 2 | 2-5 |
| Flag candidate, present claim (rotated V2, second V3; for small parts a box call plus 2) | 5-8 | 8-25 |
| Flag candidate, absence claim (V2 + V3 on the kept box's crop) | 5 | 7-14 |
| Second model on a candidate (if it stays) | +2 | +6-10, plus one load of about 6 s per file |

- **A described photo on a real claim** has about 1.6 claims on 1.3 parts, and about 1 claim in 10 becomes a flag candidate. That costs 4 to 5 photo calls (6 to 14 s) plus about 1.4 text units read once (10 to 17 s): about 16 to 30 s per photo, once. photo-v4 took 29.1 s per photo and left 31% of claims at Can't tell.
- **CLM-90009** has about 35 photos with real describing texts and about 50 units. That is about 7 to 10 minutes of text, 4 to 8 minutes of photo questions and 2 or 3 model loads: roughly 12 to 20 minutes, once. Later document changes re-read only the changed units.
- **The public eval** has about 5 texts per photo, so it costs about 30 to 60 s per photo.
- All of these are estimates until the claim_reader and claim_check evals time them through the app's provider. The provider runs placement checks on every call, which may explain the gap between the lean and conservative timings.

## 9. Two model calls at once (the "second slot" you asked about)

It was measured on 26 Nov (HANDOFF entry 31). It was not built, and this check does not use it.

**What two slots gave** (`OLLAMA_NUM_PARALLEL=2`, two calls at a time):
- 24 text calls: 183.8 s against 242.1 s, 24% faster;
- 4 photo calls: 41.7 s against 52.1 s, 20% faster;
- peak GPU memory: 2,983 of 3,953 MiB.

**What it cost:**
- Only 17 of 24 text answers and 0 of 4 photo answers matched the one-at-a-time answers.
- One citation got worse.
- A photo that runs alone got 21% slower.

**Why the check keeps one call at a time.** It decides with fixed probability thresholds, and a re-run must give the same verdict (gate G13).

**What two slots would also need:**
- changes to GPU_LOCK;
- changes to the job runner's GPU lane;
- changes to the GPU guard's memory plan: the photo model's need_mb of 4,050 MB would grow by about 306 MB, past the card's memory.

This is decision D7.

## 10. Code changes

- **`vision/providers/ollama.py`:**
  - `chat_json(..., think=None)`;
  - `probe()` for answers read from logprobs: variants merged, renormalised, checkpointed like chat_json.
- **`vision/claim_reader.py`** (existing, uncommitted): read per unit; the new schema; T2 to T4; a synthetic example library (`claim_examples.py`); the glossary of elevator parts; the fixed damage descriptors.
- **`vision/claim_check.py`** (new): V0 to V6.
- **`services/evidence.py`:**
  - units instead of per-photo claims;
  - the two-column split by block geometry;
  - fingerprints over unit hashes, versions and the photo-v5 output id;
  - the jobs `claims_read` and `claims_check` on the GPU lane, batched per claim file and sorted by model;
  - storage for claims-v2.
- **`services/rules/evidence.py`:**
  - EVD.text_photo raised only from `not_supported`;
  - one finding per set statement;
  - optionally, the texts-disagree rule.
- **`api/evidence.py`:** mode v5; the new verdicts and set fields; a reading-correction endpoint (Correction plus audit).
- **`frontend/.../PhotoClaims.tsx`:** the new chips, set lines, the proof block and folding.
- **`config.py`:** `PHOTO_CHECK=v5`; `MODEL_CLAIMS`; `CLAIMS_CHECKER` (the round-trip model); `CLAIMS_SECOND_MODEL` (empty means off); `vision/claims_thresholds_v1.json`.
- **Evals:** `eval/claim_reader.py` (exists, gets field-level scoring) and `eval/claim_check.py` (new).

## 11. Eval and gates (in brief)

The full plan and gates are listed separately. In short:
- **Two hand-labelled sets.** One for the reader (field-level gold). One for the photos, with labels true / false / unseen / none, absence and set statements, and elevator photos.
- **Splits by photo:** 60% to fit, 40% to report.
- **An ablation ladder** from "text step + part gate + direct check" up to the full design. Each step must earn its place.
- **Required:** flag precision ≥ 90%, with no flags on unseen or not-checkable texts.
- **Then:** the simplest passing configuration wins, and only a tie goes to the faster one.

## 12. Risks and open questions

- **Transfer to elevator machinery.** Thresholds fitted on rooms may not hold for elevator parts. The domain set and the real-claim labels are the guard, and until the domain gate passes, those parts never flag.
- **Boxes for unusual parts.** How well V4 boxes parts like door hangers or wireways is not measured.
- **Reading answers from logprobs.** Variant tokens such as "Yes", " yes" and "true" must be merged, and top_logprobs stop at 20. A readout fix alone moved POPE F1 by 6 points in one audit. The readout is checked on the labelled set before any threshold is trusted.
- **Option-order bias.** For qwen3-vl in V2 it is not measured. Shuffling options on the dev split measures it; meanwhile the order is rotated for flag candidates.
- **Per-call overhead.** B0 took 0.85 s per follow-up question, the research probe 2.6 s. This is measured through the app's provider.
- **A side finding, not part of this change.** photo-v5's close-up packs up to 6 crops into one call. At about 1,000 tokens per crop, more than 3 would exceed qwen3-vl's 4,096-token context. The eval only ever had 2 or fewer; the stored prompt_tokens on CLM-90009 would show whether it has happened.
- **Captions and stored boxes.** Boxes from a full read that saw the caption could make false captions look supported. That is measured (D4) before the stored-box shortcut is used for captions.
- **Real wording.** It is subtler than the synthetic set. The local real-claim check (D6) is the only guard.
- **The reader is unmeasured.** No claim_reader run exists yet; its first eval run is the first measurement.
- **Identity and number claims stay unchecked.** Examples: a unit number on a door, a rating on a nameplate. OCR could read them, but they are not visible damage, and checking them risks reading as an accusation.

## 13. Decisions for the product owner

The decisions, each with options and a recommendation, are listed separately. In short:
- D1: how sure a flag must be;
- D2: whether absence statements can be flagged;
- D3: how to read ranges;
- D4: whether extent, severity and count go to the queue;
- D5: downloading elevator photos;
- D6: local labels on the real claim;
- D7: one call at a time;
- D8: when the check runs;
- D9: flagging texts that disagree.
