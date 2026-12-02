from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.models import Family, FamilyInvitation, FamilyMember, Present, PresentList, Purchase, User, UserSession
from app.services.admin import AppStats, get_app_stats


def signup(client, username):
    client.cookies.clear()
    client.post(
        "/signup",
        data={
            "username": username,
            "email": f"{username}@example.com",
            "password": "correct-horse",
            "first_name": username.title(),
        },
    )


def user_id(session, username):
    return session.exec(select(User.id).where(User.username == username)).one()


@pytest.fixture
def admin(client, session):
    """Andy, the admin, logged in."""
    signup(client, "andy")
    user = session.exec(select(User).where(User.username == "andy")).one()
    user.is_admin = True
    session.commit()


def test_admin_sees_the_admin_screen(client, admin):
    response = client.get("/admin")
    assert response.status_code == 200
    assert "<h1" in response.text and "Admin</h1>" in response.text
    assert 'href="/"' in response.text  # back to the normal home screen


def test_other_users_are_told_it_isnt_there(client):
    signup(client, "zoe")
    response = client.get("/admin")
    assert response.status_code == 404
    assert "That page isn't here" in response.text


def test_logged_out_visitors_are_sent_to_log_in(client):
    response = client.get("/admin", follow_redirects=False)
    assert response.headers["location"] == "/login"


def test_admin_button_shows_only_for_the_admin(client, admin):
    assert 'href="/admin"' in client.get("/").text
    signup(client, "zoe")
    assert 'href="/admin"' not in client.get("/").text


def test_stats_count_the_whole_app(client, session, admin):
    signup(client, "zoe")  # logged in on a second browser session
    signup(client, "old")
    andy, zoe, old = (user_id(session, name) for name in ("andy", "zoe", "old"))
    now = datetime.now(UTC)

    session.get(User, old).created_at = now - timedelta(days=8)
    # Old's only session has expired, so they don't count as logged in
    for user_session in session.exec(select(UserSession).where(UserSession.user_id == old)):
        user_session.expires_at = now - timedelta(minutes=1)

    family = Family(name="Lowmans", owner_id=andy)
    session.add(family)
    session.flush()
    session.add_all([FamilyMember(family_id=family.id, user_id=andy), FamilyMember(family_id=family.id, user_id=zoe)])
    session.add_all(
        [
            FamilyInvitation(family_id=family.id, token_hash="a" * 64, expires_at=now + timedelta(days=1)),
            FamilyInvitation(family_id=family.id, token_hash="b" * 64, expires_at=now - timedelta(days=1)),
        ]
    )
    for owner in (andy, zoe):
        present_list = PresentList(owner_id=owner, name="Birthday")
        session.add(present_list)
        session.flush()
        session.add_all([Present(present_list_id=present_list.id, name=f"Present {n}") for n in range(3)])
    session.flush()
    first_present = session.exec(select(Present.id).order_by(Present.id)).first()
    session.add(Purchase(present_id=first_present, bought_by_id=zoe))
    session.commit()

    assert get_app_stats(session) == AppStats(
        users=3,
        new_users=2,
        lists=2,
        presents=6,
        presents_bought=1,
        families=1,
        people_in_families=2,
        logged_in_users=2,
        working_invitations=1,
    )

    client.cookies.clear()
    client.post("/login", data={"login": "andy", "password": "correct-horse"})
    page = client.get("/admin").text
    assert "2 joined in the last 7 days" in page
    assert "1 bought" in page
    assert "2 people in a family" in page


def test_stats_for_an_empty_app(session):
    assert get_app_stats(session) == AppStats(0, 0, 0, 0, 0, 0, 0, 0, 0)
