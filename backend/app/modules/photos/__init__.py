"""Photos: what the photos show and how they line up with the documents (modules-v1). Only the module's description
lives here. The photo reading itself (PHOTO_PIPELINE, PHOTO_CHECK) is not a part: every claim needs it."""
from app.modules.base import Module, Part

MODULE = Module(
    key="photos",
    label="Photos",
    about="Extras on top of the photo reading: collages, photo logs, the documents' words beside each photo.",
    screens="Photos tab",
    parts=(
        Part("PHOTO_PANELS", "Split collages", "One image holding several photos is read photo by photo.",
             attr="photo_panels", note="24 two-photo collages: damage panels missed 8 before, 3 after; no new false boxes."),
        Part("PHOTO_PAIRING", "Match photos to the photo log", "Each photo with no number is matched to its line in the "
             "photo log, as a suggestion the reviewer accepts or not.", proof="passed",
             note="Held-out photos: 42 of 43 suggestions right."),
        Part("PHOTO_CONTEXT", "Story first, photo beside the documents", "The Photos tab opens with what happened, from the "
             "documents; \"on\" also puts what the AI sees in each photo beside what the documents say. \"story\" shows the "
             "story card only.", choices=("off", "story", "on"), proof="trial",
             note="The story is rules only. The per-photo quotes: first fresh score 11% right; the fixes since were tuned on "
                  "that set, so not proven. Keep them off (\"story\") until a fresh never-seen test passes."),
        Part("PHOTO_SCOPE", "Whole-item check", "A text that replaces a whole item is checked against how much of the item "
             "the photos show damaged.", attr="photo_scope", proof="failed", note="Failed its held-out check. Keep off."),
        Part("PHOTO_WATER_CHECK", "Reflection check", "A close-up check that marks a standing-water box \"may be a "
             "reflection: you decide\" when it looks like a shine. It never hides a box.", attr="photo_water_check",
             proof="trial", note="v2 (7 Dec): never hides water (v1 called real water a reflection and hid it). Waits for "
                                  "the fresh photo test before it is called proven."),
        Part("PHOTO_UNREADABLE", "Mark unreadable photos", "A photo that is a black-and-white scan (every pixel pure black "
             "or white, as court filings print them) or blank says \"Too degraded to read\" instead of \"no damage\".",
             proof="trial", note="unreadable-v1 (7 Dec): 275 of 275 Andersen court scans marked, 0 of 2,368 ordinary photos. "
                                  "Measured at intake either way; this switch only shows it. Limits set on those same photos."),
    ),
)
