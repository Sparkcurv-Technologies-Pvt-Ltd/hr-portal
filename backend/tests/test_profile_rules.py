"""Profile field checks (no database needed)."""
import pytest
from fastapi import HTTPException

from app.routers.employees import clean_profile_update


def test_valid_values_are_cleaned():
    out = clean_profile_update({"phone": " +91 98765 43210 ", "pan": "abcde1234f", "aadhaar": "1234 5678 9012", "ifsc": "sbin0001234", "address": "  12 Main St "})
    assert out == {"phone": "+91 98765 43210", "pan": "ABCDE1234F", "aadhaar": "123456789012", "ifsc": "SBIN0001234", "address": "12 Main St"}


def test_empty_clears_field():
    assert clean_profile_update({"phone": "  ", "pan": ""}) == {"phone": None, "pan": None}


@pytest.mark.parametrize("field,value", [("phone", "abc"), ("pan", "12345"), ("aadhaar", "1234"), ("ifsc", "BAD"), ("bank_account", "12"), ("personal_email", "nope")])
def test_bad_values_are_refused(field, value):
    with pytest.raises(HTTPException):
        clean_profile_update({field: value})
