import pytest
from pydantic import ValidationError

from app.schema.present import PresentCreate, PresentListCreate
from app.schema.user import UserCreate
from app.utils import collapse_whitespace, normalise_email, normalise_identifier


def test_normalise_identifier():
    assert normalise_identifier("  Andy  ") == "andy"
    assert normalise_identifier("ＡＮＤＹ") == "andy"  # full-width letters via NFKC


def test_normalise_email():
    assert normalise_email("A@B.COM ") == "a@b.com"


def test_collapse_whitespace():
    assert collapse_whitespace("  Christmas   2026 ") == "Christmas 2026"


def test_user_create_normalises():
    user = UserCreate(
        username=" Andy ",
        email=" Andy@Example.COM ",
        password="correct-horse",
        first_name="  Andrew ",
        nickname=" Andy  L ",
    )
    assert user.username == "andy"
    assert user.email == "andy@example.com"
    assert user.first_name == "Andrew"
    assert user.nickname == "Andy L"


def test_username_rejects_spaces():
    with pytest.raises(ValidationError):
        UserCreate(username="an dy", email="a@b.com", password="correct-horse", first_name="A")


def test_present_list_name_keeps_case():
    assert PresentListCreate(name="  Christmas   2026 ").name == "Christmas 2026"


def test_present_notes_keep_line_breaks():
    present = PresentCreate(name=" Lego ", notes="  line one\nline two  ")
    assert present.name == "Lego"
    assert present.notes == "line one\nline two"
