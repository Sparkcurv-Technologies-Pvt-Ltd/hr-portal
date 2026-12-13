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


def test_private_section_follows_employees_edit_tick():
    import asyncio
    from unittest.mock import patch
    from app.routers import employees

    async def sections(perms):
        async def fake(_viewer):
            return perms
        with patch.object(employees, "effective_module_permissions", fake):
            return await employees._sections_for({"id": 3, "role": "manager", "stored_role": "admin"}, 9)

    view = {"employees": {"view": True, "edit": False, "delete": False}}
    edit = {"employees": {"view": True, "edit": True, "delete": False}}
    assert asyncio.run(sections(view))["private"] is False
    assert asyncio.run(sections(edit))["private"] is True
