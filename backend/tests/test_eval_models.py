"""The eval's model options choose the extraction models on every set (the long set used to ignore them)."""
from argparse import Namespace

from app.config import settings
from app.eval import long as long_eval
from app.eval.__main__ import models_of


def test_model_options_choose_the_extraction_models():
    assert models_of(Namespace(model=None, text_model=None, vision_model=None)) == (settings.model_text, settings.model_vision)
    assert models_of(Namespace(model="M", text_model=None, vision_model=None)) == ("M", "M")
    assert models_of(Namespace(model="M", text_model="T", vision_model=None)) == ("T", "M")
    assert models_of(Namespace(model=None, text_model=None, vision_model="V")) == (settings.model_text, "V")


def test_the_long_set_extracts_with_the_chosen_models():
    assert long_eval.models_of is models_of  # one rule for every set
