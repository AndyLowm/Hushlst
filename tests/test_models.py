import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.models import Family, FamilyMember, Present, PresentList, Purchase, User


def make_user(session, username="andy", email="andy@example.com", **kwargs):
    user = User(username=username, email=email, password_hash="x", first_name="Andrew", **kwargs)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def test_duplicate_username_rejected(session):
    make_user(session)
    with pytest.raises(IntegrityError):
        make_user(session, email="other@example.com")


def test_duplicate_email_rejected(session):
    make_user(session)
    with pytest.raises(IntegrityError):
        make_user(session, username="other")


def test_list_names_unique_per_owner_case_insensitive(session):
    andy = make_user(session)
    sam = make_user(session, username="sam", email="sam@example.com")
    session.add(PresentList(owner_id=andy.id, name="Christmas 2026"))
    session.add(PresentList(owner_id=sam.id, name="Christmas 2026"))  # different owner: fine
    session.commit()

    session.add(PresentList(owner_id=andy.id, name="christmas 2026"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_family_names_unique_per_owner_case_insensitive(session):
    andy = make_user(session)
    sam = make_user(session, username="sam", email="sam@example.com")
    session.add(Family(owner_id=andy.id, name="Lowmans"))
    session.add(Family(owner_id=sam.id, name="Lowmans"))  # different owner: fine
    session.commit()

    session.add(Family(owner_id=andy.id, name="lowmans"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_present_can_only_be_bought_once(session):
    andy = make_user(session)
    sam = make_user(session, username="sam", email="sam@example.com")
    present_list = PresentList(owner_id=andy.id, name="Birthday")
    present = Present(name="Lego", present_list=present_list)
    session.add(present)
    session.commit()

    session.add(Purchase(present_id=present.id, bought_by_id=sam.id))
    session.commit()
    session.add(Purchase(present_id=present.id, bought_by_id=sam.id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_deleting_list_removes_presents_and_purchases(session):
    andy = make_user(session)
    sam = make_user(session, username="sam", email="sam@example.com")
    present_list = PresentList(owner_id=andy.id, name="Birthday")
    present = Present(name="Lego", present_list=present_list)
    session.add(present)
    session.commit()
    session.add(Purchase(present_id=present.id, bought_by_id=sam.id))
    session.commit()

    session.delete(present_list)
    session.commit()
    assert session.exec(select(Present)).all() == []
    assert session.exec(select(Purchase)).all() == []


def test_deleting_family_removes_members(session):
    andy = make_user(session)
    family = Family(name="Lowmans", owner_id=andy.id)
    session.add(family)
    session.commit()
    session.add(FamilyMember(family_id=family.id, user_id=andy.id))
    session.commit()

    session.delete(family)
    session.commit()
    assert session.exec(select(FamilyMember)).all() == []


def test_bad_foreign_key_rejected(session):
    session.add(PresentList(owner_id=999, name="Ghost"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_display_name():
    base = dict(username="a", email="a@b.com", password_hash="x", first_name="Andrew")
    assert User(**base, last_name="Lowman", nickname="Andy").display_name == "Andy"
    assert User(**base, last_name="Lowman").display_name == "Andrew Lowman"
    assert User(**base).display_name == "Andrew"
