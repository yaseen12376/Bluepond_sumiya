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
             "documents, then puts what the AI sees in each photo beside what the documents say.", proof="trial",
             note="New. First fresh score: 11% of quotes right; the fixes since were tuned on that set, so not proven."),
        Part("PHOTO_SCOPE", "Whole-item check", "A text that replaces a whole item is checked against how much of the item "
             "the photos show damaged.", attr="photo_scope", proof="failed", note="Failed its held-out check. Keep off."),
        Part("PHOTO_WATER_CHECK", "Reflection check", "A close-up check that can only drop a standing-water box it reads as a "
             "reflection.", attr="photo_water_check", proof="failed",
             note="Failed its check: it called real water a reflection. Keep off."),
    ),
)
