"""Sign-up is invite-only: it needs the cookie set by opening a valid family invitation link."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.dependencies.invitations import INVITATION_COOKIE
from app.models import FamilyInvitation, FamilyMember, User
from app.schema.family import FamilyCreate
from app.services.auth import hash_password
from app.services.families import create_family
from app.services.invitations import create_invitation

SIGNUP = {
    "username": "sam",
    "email": "sam@example.com",
    "password": "correct-horse",
    "first_name": "Sam",
}


@pytest.fixture
def token(session):
    """A valid invitation link's raw token, for Zoe's family."""
    zoe = User(username="zoe", email="zoe@example.com", password_hash=hash_password("correct-horse"), first_name="Zoe")
    session.add(zoe)
    session.flush()
    family = create_family(session, zoe, FamilyCreate(name="Lowmans"))
    _, raw_token = create_invitation(session, zoe, family.id)
    session.commit()
    return raw_token


def new_user(session):
    return session.exec(select(User).where(User.username == "sam")).first()


def test_signup_page_without_an_invitation_is_closed(invite_only_client):
    response = invite_only_client.get("/signup")
    assert response.status_code == 403
    assert "hushlst is invite-only" in response.text


def test_signing_up_without_an_invitation_creates_no_one(invite_only_client, session):
    response = invite_only_client.post("/signup", data=SIGNUP)
    assert response.status_code == 403
    assert new_user(session) is None


def test_made_up_invitation_cookie_does_not_open_signup(invite_only_client, session):
    invite_only_client.cookies.set(INVITATION_COOKIE, "made-up")
    response = invite_only_client.post("/signup", data=SIGNUP)
    assert response.status_code == 400
    assert "This invitation doesn't work" in response.text
    assert f'{INVITATION_COOKIE}=""' in response.headers["set-cookie"]  # cleared
    assert new_user(session) is None


def test_expired_invitation_does_not_open_signup(invite_only_client, session, token):
    invite_only_client.get(f"/invite/{token}", follow_redirects=False)
    invitation = session.exec(select(FamilyInvitation)).one()
    invitation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.commit()

    response = invite_only_client.post("/signup", data=SIGNUP)
    assert response.status_code == 400
    assert new_user(session) is None


def test_invited_person_signs_up_and_joins_the_family(invite_only_client, session, token):
    invite_only_client.get(f"/invite/{token}", follow_redirects=False)
    assert invite_only_client.get("/signup").status_code == 200

    response = invite_only_client.post("/signup", data=SIGNUP, follow_redirects=False)
    assert response.headers["location"] == "/invite"
    sam = new_user(session)
    assert sam is not None
    assert sam.is_admin is False

    invite_only_client.post("/invite/accept")
    assert session.exec(select(FamilyMember).where(FamilyMember.user_id == sam.id)).first() is not None


def test_logged_in_user_is_still_sent_away_from_signup(invite_only_client, token):
    invite_only_client.get(f"/invite/{token}", follow_redirects=False)
    invite_only_client.post("/signup", data=SIGNUP)
    invite_only_client.post("/invite/decline")  # forgets the invitation

    response = invite_only_client.get("/signup", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
