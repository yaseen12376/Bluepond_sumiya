"""Reading documents: how uploaded files are split, read field by field and checked (modules-v1).

Only the module's description lives here, so the registry can list it without loading any of its code.
"""
from app.modules.base import Module, Part

MODULE = Module(
    key="reading",
    label="Reading documents",
    about="How uploaded files are split, read field by field and checked before anyone reviews them.",
    screens="Documents tab, the evidence viewer, every extracted field",
    parts=(
        Part("SEGMENT", "Split long files", "A long PDF holding several documents is split into one document each.",
             default="on", attr="segment"),
        Part("SCAN_FIGURES", "Photos inside PDF pages", "Finds the photos printed on PDF pages (a layout model on the CPU), so each "
             "can be read on its own.", default="on"),
        Part("PAGE_COPY", "Pictures of pages", "A picture that is only a copy of a page already in the file is treated as that "
             "page, not as a second document or a damage photo."),
        Part("EXTRACT_SPARSE", "Ask only for printed fields", "The model is asked only for the fields a group of pages "
             "actually prints.", attr="extract_sparse"),
        Part("FORM_VIEW", "Read forms box by box", "Form pages are read box by box, each value with the label of its box.",
             attr="form_view"),
        Part("FORM_CHECK", "Check each form value's box", "A value printed in another field's box (the mailing address "
             "for the loss location) is ruled out and asked once more.", attr="form_check"),
        Part("FORM_NAME_BOXES", "Name the right box when asking again", "When a value is asked again, the question names "
             "the field's own box.", attr="form_name_boxes"),
        Part("FORM_KIND_DESC", "Loss type from the description", "On a form with no KIND OF LOSS box, the loss type is read "
             "from the description box and always sent to review with that box as its source.", attr="form_kind_desc",
             note="Fresh rounds 10-12: 17 of 18 right. Every answer is reviewed; doubtful ones say \"Less sure\"."),
        Part("SCOPE_PAGES", "Every page of a repair scope", "A repair scope printed as description and quantity only is read "
             "on every page, not just the first few.", note="CLM-90016's invoice: 97 rows read before, 405 after; the "
             "findings stayed the same."),
        Part("REREAD", "A closer look at doubtful values", "Values the confidence checks dispute are read again from a "
             "sharper crop of the page.", default="on", attr="reread"),
        Part("SECOND_OPINION", "Second model on extracted values", "A second model reads the extracted values again and "
             "flags where it disagrees.", attr="second_opinion"),
    ),
)
