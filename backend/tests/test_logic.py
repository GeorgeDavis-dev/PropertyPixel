"""Fast tests with no network and no model."""
from PIL import Image

import propertydata as pd
from app import combine
from classifier import autocrop


def test_normalise_unit_address():
    p = pd.normalise_address("5/20 Bayley St, Marrickville NSW 2204")
    assert p["unit"] == "5"
    assert p["number"] == "20"
    assert p["rest"] == "BAYLEY STREET MARRICKVILLE"


def test_number_in_range():
    assert pd._num_in_range("19", "19-25A")
    assert pd._num_in_range("22", "19-25A")
    assert not pd._num_in_range("26", "19-25A")
    assert pd._num_in_range("324", "324B")


def test_records_score():
    assert pd.score_from_records("SP", "1977-01-21")["p_pre1990"] > 0.9
    assert pd.score_from_records("SP", "2020-08-27")["p_pre1990"] < 0.5
    assert pd.score_from_records(None, None)["weight"] == 0


def test_combine_records_override_weak_photo():
    strong_old = pd.score_from_records("SP", "1970-02-17")
    assert combine({"p_pre1990": 0.4}, strong_old)["verdict"] == "pre-1990"
    late = pd.score_from_records("SP", "1990-11-19")
    assert combine({"p_pre1990": 0.99}, late)["verdict"] == "pre-1990"


def test_autocrop_cuts_screenshot_border():
    shot = Image.new("RGB", (400, 900), "white")
    shot.paste(Image.new("RGB", (400, 300), (160, 70, 40)), (0, 300))
    out, cropped = autocrop(shot)
    assert cropped and out.size == (400, 300)


def test_autocrop_leaves_plain_photo():
    photo = Image.new("RGB", (400, 300), (160, 70, 40))
    out, cropped = autocrop(photo)
    assert not cropped and out.size == (400, 300)
