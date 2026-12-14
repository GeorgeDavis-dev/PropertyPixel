"""Live check against NSW data for the seven example buildings. Needs network.

Run with:  pytest tests/test_examples.py
"""
import asyncio

import pytest

import propertydata as pd

CASES = [
    ("5/20 Bayley Street Marrickville", 11661, True),
    ("22/19 Pile Street Marrickville", 8904, True),
    ("5/480 Illawarra Road Marrickville", 4503, True),
    ("26/324B Marrickville Road Marrickville", 37933, None),  # 1990 conversion, photo decides
    ("402/28 Cliff Road Epping", 101810, False),
    ("14/10-14 Hazlewood Place Epping", 94841, False),
    ("304/250 Wardell Road Marrickville", 110466, False),
]


@pytest.mark.parametrize("address,plan,old", CASES)
def test_strata_lookup(address, plan, old):
    r = asyncio.run(pd.lookup(address))
    assert r["strata"]["plannumber"] == plan
    p = r["records_score"]["p_pre1990"]
    if old is True:
        assert p > 0.9
    elif old is False:
        assert p < 0.5
