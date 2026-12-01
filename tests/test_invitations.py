from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.dependencies.config import settings
from app.models import Family, FamilyInvitation, FamilyMember, User
from app.services import invitations
from app.services.invitations import (
    AlreadyMember,
    InvalidInvitation,
    accept_invitation,
    create_invitation,
    get_valid_invitation,
    invitation_link,
)
from app.utils import as_utc, hash_token

HTMX = {"HX-Request": "true"}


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


def login(client, username):
    client.cookies.clear()
    client.post("/login", data={"login": username, "password": "correct-horse"})


@pytest.fixture
def family_id(client, session):
    """Zoe owns a family with Bob. Andy isn't in it. Zoe is logged in."""
    for username in ["zoe", "bob", "andy"]:
        signup(client, username)
    zoe, bob = session.exec(select(User.id).where(User.username.in_(["zoe", "bob"])).order_by(User.id)).all()
    family = Family(name="<b>Lowmans", owner_id=zoe)
    session.add(family)
    session.flush()
    session.add_all(FamilyMember(family_id=family.id, user_id=user_id) for user_id in (zoe, bob))
    session.commit()
    login(client, "zoe")
    return family.id


def generate(client, family_id, htmx=True):
    return client.post(f"/families/{family_id}/invitations", headers=HTMX if htmx else {}, follow_redirects=False)


def link_in(response):
    box = response.text.split('id="invitation-url"')[1].split(">")[0]
    return box.split('value="')[1].split('"')[0]


def token_in(response):
    return link_in(response).split("/invite/")[1]


def test_generating_a_link_with_htmx_fills_the_box(client, family_id):
    response = generate(client, family_id)
    assert response.status_code == 200
    assert "<html" not in response.text and "<section" not in response.text
    assert response.text.count('<div id="my-families-body">') == 1
    assert link_in(response).startswith("http://localhost:8000/invite/")
    assert "&lt;b&gt;Lowmans" in response.text and "<b>Lowmans" not in response.text
    assert ">Copy<" in response.text and ">Share<" in response.text
    assert "for the next 7 days" in response.text
    assert "Back to families" in response.text
    assert 'id="family-name"' not in response.text
    assert response.text.count(" autofocus") == 1


@pytest.mark.parametrize("htmx", [True, False])
def test_only_the_owner_can_generate_a_link_from_the_members_screen(client, family_id, htmx):
    path = f"/families/{family_id}"
    headers = HTMX if htmx else {}
    page = client.get(path, headers=headers).text
    assert page.count("Generate invitation link") == 1
    assert f'method="post" action="{path}/invitations"' in page
    assert f'hx-post="{path}/invitations" hx-target="#my-families-body" hx-swap="outerHTML"' in page
    login(client, "bob")
    page = client.get(path, headers=headers).text
    assert "Back to families" in page and "Generate invitation link" not in page


def test_creating_a_family_without_javascript_leads_to_the_button(client, family_id):
    page = client.post("/create_family", data={"name": "Aunts"})
    assert page.url.path.startswith("/families/")
    assert "Generate invitation link" in page.text


def test_copy_and_share_start_hidden_and_know_the_link(client, family_id):
    """They need JavaScript, so app/static/js/invitations.js shows them."""
    page = generate(client, family_id).text
    copy, share = [button.split("</button>")[0] for button in page.split('<button type="button"')[1:]]
    assert copy.endswith(">Copy") and 'data-copy-from="invitation-url"' in copy
    assert share.endswith(">Share") and 'data-share-from="invitation-url"' in share
    assert 'data-title="Join &lt;b&gt;Lowmans on hushlst"' in share
    for button in (copy, share):
        assert " hidden " in button and 'data-status="invitation-status"' in button
    assert 'id="invitation-status" role="status"' in page


def test_only_logged_in_pages_load_the_copy_and_share_script(client, family_id):
    script = "/static/js/invitations.js"
    assert f'<script src="{script}" defer>' in client.get("/").text
    assert client.get(script).status_code == 200
    client.cookies.clear()
    for path in ["/", "/login", "/signup"]:
        assert script not in client.get(path).text, path


def test_generating_a_link_without_javascript_is_the_whole_page(client, session, family_id):
    response = generate(client, family_id, htmx=False)
    assert response.status_code == 200
    assert "<html" in response.text and "My lists" in response.text
    assert response.text.count('<div id="my-families-body">') == 1
    assert response.text.count(" autofocus") == 1
    invitation = session.exec(select(FamilyInvitation)).one()
    assert invitation.token_hash == hash_token(token_in(response))


def test_only_the_tokens_hash_is_stored(client, session, family_id):
    raw_token = token_in(generate(client, family_id))
    invitation = session.exec(select(FamilyInvitation)).one()
    assert invitation.family_id == family_id
    assert invitation.token_hash == hash_token(raw_token)
    assert invitation.token_hash != raw_token


def test_link_lasts_seven_days(client, session, family_id):
    before = datetime.now(UTC)
    generate(client, family_id)
    expires_at = as_utc(session.exec(select(FamilyInvitation)).one().expires_at)
    assert before + timedelta(days=7) <= expires_at <= datetime.now(UTC) + timedelta(days=7)


def test_generating_again_makes_another_link_and_keeps_the_first(client, session, family_id):
    tokens = {token_in(generate(client, family_id)) for _ in range(2)}
    assert len(tokens) == 2
    assert set(session.exec(select(FamilyInvitation.token_hash))) == {hash_token(token) for token in tokens}


@pytest.mark.parametrize("app_url", ["https://example.com", "https://example.com/"])
def test_link_uses_the_apps_public_address(monkeypatch, app_url):
    monkeypatch.setattr(settings, "app_url", app_url)
    assert invitation_link("abc") == "https://example.com/invite/abc"


@pytest.mark.parametrize("htmx", [True, False])
def test_only_the_owner_can_generate_a_link(client, session, family_id, htmx):
    login(client, "bob")
    as_member = generate(client, family_id, htmx)
    login(client, "andy")
    as_stranger = generate(client, family_id, htmx)
    missing = generate(client, 9999, htmx)
    assert as_member.status_code == as_stranger.status_code == missing.status_code == 404
    assert as_member.text == as_stranger.text == missing.text
    assert as_member.headers.get("HX-Refresh") == ("true" if htmx else None)
    assert session.exec(select(FamilyInvitation)).all() == []


def test_link_cannot_be_generated_with_a_get(client, session, family_id):
    assert client.get(f"/families/{family_id}/invitations").status_code == 405
    assert session.exec(select(FamilyInvitation)).all() == []


def test_logged_out_visitor_cannot_generate_a_link(client, session, family_id):
    client.cookies.clear()
    assert generate(client, family_id, htmx=False).headers["location"] == "/login"
    assert generate(client, family_id).headers["HX-Redirect"] == "/login"
    assert session.exec(select(FamilyInvitation)).all() == []


def test_deleting_a_family_deletes_its_invitations(client, session, family_id):
    generate(client, family_id)
    client.post(f"/families/{family_id}/delete", headers=HTMX)
    assert session.exec(select(FamilyInvitation)).all() == []


def test_creating_an_invitation_leaves_the_commit_to_the_caller(client, session, family_id):
    zoe = session.exec(select(User).where(User.username == "zoe")).one()
    family, raw_token = create_invitation(session, zoe, family_id)
    assert family.id == family_id and raw_token
    session.rollback()
    assert session.exec(select(FamilyInvitation)).all() == []


# Opening a link

COOKIE = "hushlst_invitation"


def open_link(client, token):
    return client.get(f"/invite/{token}", follow_redirects=False)


def expire(session):
    invitation = session.exec(select(FamilyInvitation)).one()
    invitation.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    session.add(invitation)
    session.commit()


def assert_dead_link(response):
    assert response.status_code == 400
    assert "This invitation doesn't work" in response.text
    # An expired, empty cookie tells the browser to delete the one it has
    assert response.headers["set-cookie"].startswith(f'{COOKIE}=""') and "Max-Age=0" in response.headers["set-cookie"]


@pytest.mark.parametrize("logged_in", [True, False])
def test_opening_a_link_sets_the_cookie_and_hides_the_token(client, family_id, logged_in):
    token = token_in(generate(client, family_id))
    if not logged_in:
        client.cookies.clear()
    response = open_link(client, token)
    assert response.status_code == 303
    assert response.headers["location"] == "/invite"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}={token};")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Max-Age=3600" in cookie and "Path=/" in cookie
    assert "Secure" not in cookie  # development is plain HTTP
    assert token not in response.text


def test_invitation_cookie_is_https_only_in_production(client, family_id, monkeypatch):
    token = token_in(generate(client, family_id))
    monkeypatch.setattr(settings, "environment", "production")
    assert "Secure" in open_link(client, token).headers["set-cookie"]
    assert "Secure" in open_link(client, "made-up").headers["set-cookie"]


def test_opening_a_link_does_not_join_the_family_or_use_it_up(client, session, family_id):
    token = token_in(generate(client, family_id))
    login(client, "andy")
    assert open_link(client, token).status_code == 303
    assert open_link(client, token).status_code == 303
    assert len(session.exec(select(FamilyMember)).all()) == 2
    assert len(session.exec(select(FamilyInvitation)).all()) == 1


def test_expired_link_does_not_work(client, session, family_id):
    token = token_in(generate(client, family_id))
    expire(session)
    assert_dead_link(open_link(client, token))


def test_made_up_link_does_not_work(client, family_id):
    assert_dead_link(open_link(client, "made-up"))


def test_stored_hash_does_not_work_as_a_link(client, session, family_id):
    generate(client, family_id)
    assert_dead_link(open_link(client, session.exec(select(FamilyInvitation.token_hash)).one()))


def test_link_to_a_deleted_family_does_not_work(client, family_id):
    token = token_in(generate(client, family_id))
    client.post(f"/families/{family_id}/delete", headers=HTMX)
    assert_dead_link(open_link(client, token))


def test_valid_invitation_is_for_its_own_family(session, family_id):
    zoe = session.exec(select(User).where(User.username == "zoe")).one()
    other = Family(name="Aunts", owner_id=zoe.id)
    session.add(other)
    session.flush()
    for family in (family_id, other.id):
        _, raw_token = create_invitation(session, zoe, family)
        assert get_valid_invitation(session, raw_token).family_id == family
    with pytest.raises(InvalidInvitation):
        get_valid_invitation(session, "made-up")


# The invitation page


@pytest.fixture
def token(client, family_id):
    """An invitation to Zoe's family. Nobody is logged in."""
    raw_token = token_in(generate(client, family_id))
    client.cookies.clear()
    return raw_token


def log_in_keeping_cookies(client, username):
    return client.post(
        "/login", data={"login": username, "password": "correct-horse"}, follow_redirects=False
    )


def test_invitation_page_shows_the_family_and_who_created_it(client, session, token):
    login(client, "andy")
    open_link(client, token)
    response = client.get("/invite", follow_redirects=False)
    assert response.status_code == 200
    assert "Join &lt;b&gt;Lowmans?" in response.text and "<b>Lowmans" not in response.text
    assert "created by Zoe" in response.text
    assert 'method="post" action="/invite/accept"' in response.text
    assert 'method="post" action="/invite/decline"' in response.text
    assert token not in response.text
    assert COOKIE in client.cookies
    assert len(session.exec(select(FamilyMember)).all()) == 2  # looking doesn't join


def test_logged_out_visitor_logs_in_then_returns_to_the_invitation(client, token):
    open_link(client, token)
    assert client.get("/invite", follow_redirects=False).headers["location"] == "/login"
    assert log_in_keeping_cookies(client, "andy").headers["location"] == "/invite"
    assert "Join &lt;b&gt;Lowmans?" in client.get("/invite").text


def test_mistyped_password_keeps_the_invitation(client, token):
    open_link(client, token)
    wrong = client.post("/login", data={"login": "andy", "password": "wrong-password"})
    assert wrong.status_code == 400
    assert log_in_keeping_cookies(client, "andy").headers["location"] == "/invite"


def test_new_person_signs_up_then_returns_to_the_invitation(client, token):
    open_link(client, token)
    response = client.post(
        "/signup",
        data={
            "username": "sam",
            "email": "sam@example.com",
            "password": "correct-horse",
            "first_name": "Sam",
        },
        follow_redirects=False,
    )
    assert response.headers["location"] == "/invite"
    assert "Join &lt;b&gt;Lowmans?" in client.get("/invite").text


@pytest.mark.parametrize("path", ["/login", "/signup"])
def test_already_logged_in_returns_to_the_invitation(client, token, path):
    login(client, "andy")
    assert client.get(path, follow_redirects=False).headers["location"] == "/"
    open_link(client, token)
    assert client.get(path, follow_redirects=False).headers["location"] == "/invite"


def test_login_without_an_invitation_goes_home(client, family_id):
    client.cookies.clear()
    assert log_in_keeping_cookies(client, "andy").headers["location"] == "/"


def test_invitation_page_without_an_invitation_goes_home(client, family_id):
    login(client, "andy")
    assert client.get("/invite", follow_redirects=False).headers["location"] == "/"


@pytest.mark.parametrize("username", ["zoe", "bob"])
def test_existing_member_goes_home_and_the_cookie_is_deleted(client, token, username):
    login(client, username)
    open_link(client, token)
    response = client.get("/invite", follow_redirects=False)
    assert response.headers["location"] == "/"
    assert COOKIE not in client.cookies


def test_invitation_that_expires_before_login_does_not_work(client, session, token):
    open_link(client, token)
    log_in_keeping_cookies(client, "andy")
    expire(session)
    assert_dead_link(client.get("/invite"))
    assert COOKIE not in client.cookies
    assert client.get("/invite", follow_redirects=False).headers["location"] == "/"


def test_made_up_cookie_does_not_work(client, family_id):
    login(client, "andy")
    client.cookies.set(COOKIE, "made-up")
    assert_dead_link(client.get("/invite"))


def test_logging_out_forgets_the_invitation(client, token):
    login(client, "andy")
    open_link(client, token)
    client.post("/logout")
    assert COOKIE not in client.cookies
    assert log_in_keeping_cookies(client, "bob").headers["location"] == "/"


def test_the_last_link_opened_wins(client, session, token):
    zoe = session.exec(select(User).where(User.username == "zoe")).one()
    aunts = Family(name="Aunts", owner_id=zoe.id)
    session.add(aunts)
    session.flush()
    _, other_token = create_invitation(session, zoe, aunts.id)
    session.commit()
    login(client, "andy")
    open_link(client, token)
    open_link(client, other_token)
    assert "Join Aunts?" in client.get("/invite").text


# Accepting and declining


def accept(client):
    return client.post("/invite/accept", follow_redirects=False)


def decline(client):
    return client.post("/invite/decline", follow_redirects=False)


def member_names(session, family_id):
    statement = (
        select(User.username)
        .join(FamilyMember, FamilyMember.user_id == User.id)
        .where(FamilyMember.family_id == family_id)
        .order_by(User.username)
    )
    return session.exec(statement).all()


def assert_went_home_and_forgot(client, response):
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert COOKIE not in client.cookies


def test_whole_journey_from_link_to_family(client, session, family_id, token):
    assert client.get(f"/invite/{token}").url.path == "/login"
    page = client.post("/login", data={"login": "andy", "password": "correct-horse"})
    assert page.url.path == "/invite" and "Join &lt;b&gt;Lowmans?" in page.text
    home = client.post("/invite/accept")
    assert home.url.path == "/"
    assert "&lt;b&gt;Lowmans" in home.text and "3 members<" in home.text
    family = client.get(f"/families/{family_id}").text
    assert "Andy" in family and "Zoe" in family and "Bob" in family
    assert COOKIE not in client.cookies


def test_accepting_joins_as_a_member_not_the_owner(client, session, family_id, token):
    login(client, "andy")
    open_link(client, token)
    assert_went_home_and_forgot(client, accept(client))
    assert member_names(session, family_id) == ["andy", "bob", "zoe"]
    zoe = session.exec(select(User.id).where(User.username == "zoe")).one()
    assert session.exec(select(Family)).one().owner_id == zoe
    assert "Delete family" not in client.get(f"/families/{family_id}").text


def test_many_people_can_accept_one_link(client, session, family_id, token):
    signup(client, "sam")
    for username in ["andy", "sam"]:
        login(client, username)
        open_link(client, token)
        assert_went_home_and_forgot(client, accept(client))
    assert member_names(session, family_id) == ["andy", "bob", "sam", "zoe"]


def test_declining_does_not_join_and_the_link_still_works(client, session, family_id, token):
    login(client, "andy")
    open_link(client, token)
    assert_went_home_and_forgot(client, decline(client))
    assert member_names(session, family_id) == ["bob", "zoe"]
    assert client.get("/invite", follow_redirects=False).headers["location"] == "/"

    open_link(client, token)
    accept(client)
    assert member_names(session, family_id) == ["andy", "bob", "zoe"]


def test_accepting_twice_joins_once(client, session, family_id, token):
    login(client, "andy")
    for _ in range(2):
        open_link(client, token)
        assert_went_home_and_forgot(client, accept(client))
    assert member_names(session, family_id) == ["andy", "bob", "zoe"]


def test_accepting_without_an_invitation_goes_home(client, session, family_id, token):
    login(client, "andy")
    assert accept(client).headers["location"] == "/"
    assert member_names(session, family_id) == ["bob", "zoe"]


def test_cannot_accept_an_expired_invitation(client, session, family_id, token):
    login(client, "andy")
    open_link(client, token)
    expire(session)
    assert_dead_link(accept(client))
    assert COOKIE not in client.cookies
    assert member_names(session, family_id) == ["bob", "zoe"]


def test_cannot_accept_an_invitation_to_a_deleted_family(client, session, family_id, token):
    login(client, "andy")
    open_link(client, token)
    session.delete(session.get(Family, family_id))
    session.commit()
    assert_dead_link(accept(client))
    assert session.exec(select(FamilyMember)).all() == []


def test_cannot_accept_a_made_up_invitation(client, session, family_id, token):
    login(client, "andy")
    client.cookies.set(COOKIE, "made-up")
    assert_dead_link(accept(client))
    assert member_names(session, family_id) == ["bob", "zoe"]


def test_accepting_while_logged_out_logs_in_first_and_keeps_the_invitation(client, session, family_id, token):
    open_link(client, token)
    assert accept(client).headers["location"] == "/login"
    assert member_names(session, family_id) == ["bob", "zoe"]
    assert log_in_keeping_cookies(client, "andy").headers["location"] == "/invite"


def test_declining_while_logged_out_forgets_the_invitation(client, token):
    open_link(client, token)
    assert_went_home_and_forgot(client, decline(client))


@pytest.mark.parametrize("path", ["/invite/accept", "/invite/decline"])
def test_a_get_never_accepts(client, session, family_id, token, path):
    login(client, "andy")
    open_link(client, token)
    client.get(path)
    assert member_names(session, family_id) == ["bob", "zoe"]


def test_joining_twice_is_caught_by_the_primary_key_when_requests_race(
    client, session, family_id, token, monkeypatch
):
    login(client, "bob")  # already a member
    monkeypatch.setattr(invitations, "is_member", lambda *args: False)
    bob = session.exec(select(User).where(User.username == "bob")).one()
    with pytest.raises(AlreadyMember):
        accept_invitation(session, bob, token)
    session.rollback()

    open_link(client, token)
    assert_went_home_and_forgot(client, accept(client))
    assert member_names(session, family_id) == ["bob", "zoe"]


def test_accepting_an_invitation_leaves_the_commit_to_the_caller(client, session, family_id, token):
    andy = session.exec(select(User).where(User.username == "andy")).one()
    assert accept_invitation(session, andy, token).id == family_id
    session.rollback()
    assert member_names(session, family_id) == ["bob", "zoe"]
