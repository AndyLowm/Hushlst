import pytest
from sqlalchemy import event
from sqlmodel import select

from app.models import Family, FamilyMember, Present, PresentList, Purchase, User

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


def make_family(session, name, owner, *others):
    """The owner is a member too."""
    ids = [session.exec(select(User.id).where(User.username == username)).one() for username in (owner, *others)]
    family = Family(name=name, owner_id=ids[0])
    session.add(family)
    session.flush()
    session.add_all(FamilyMember(family_id=family.id, user_id=user_id) for user_id in ids)
    session.commit()
    return family.id


@pytest.fixture
def family_id(client, session):
    """Zoe owns a family with Bob and Andy. Andy is logged in."""
    for username in ["zoe", "bob", "andy"]:
        signup(client, username)
    return make_family(session, "Lowmans", "zoe", "bob", "andy")


def families_section(page):
    return page.split('<section id="my-families"')[1].split("</section>")[0]


def test_home_page_shows_only_my_families_by_name(client, session, family_id):
    make_family(session, "<b>aunts", "andy")
    make_family(session, "Strangers", "bob", "zoe")
    section = families_section(client.get("/").text)
    aunts, lowmans = section.split("<li>")[1:]
    assert "&lt;b&gt;aunts" in aunts and "1 member<" in aunts and "Owner" in aunts
    assert "Lowmans" in lowmans and "3 members<" in lowmans and "Owner" not in lowmans
    assert "Strangers" not in section
    assert f'href="/families/{family_id}"' in lowmans
    assert f'hx-get="/families/{family_id}" hx-target="#my-families-body" hx-swap="outerHTML"' in lowmans
    assert " autofocus" not in section


def test_home_page_without_families_shows_the_empty_state(client):
    signup(client, "andy")
    assert "You're not in any families yet." in families_section(client.get("/").text)


def test_opening_a_family_with_htmx_returns_only_its_members(client, family_id):
    response = client.get(f"/families/{family_id}", headers=HTMX)
    assert response.status_code == 200
    assert response.text.count('<div id="my-families-body">') == 1
    assert "<html" not in response.text and "<section" not in response.text
    zoe, andy, bob = response.text.split("<li")[1:]  # the owner, then by first name
    assert "Zoe" in zoe and "Owner" in zoe and "(you)" not in zoe
    assert "Andy" in andy and "(you)" in andy and "Owner" not in andy
    assert "Bob" in bob and "(you)" not in bob
    assert "@example.com" not in response.text
    assert 'hx-get="/families" hx-target="#my-families-body" hx-swap="outerHTML"' in response.text
    assert response.text.count(" autofocus") == 1


def test_opening_a_family_without_javascript_is_the_whole_page(client, family_id):
    response = client.get(f"/families/{family_id}")
    assert response.status_code == 200
    assert "<html" in response.text and "My lists" in response.text
    assert "Zoe" in families_section(response.text)
    assert response.text.count('<div id="my-families-body">') == 1
    assert response.text.count(" autofocus") == 1


@pytest.mark.parametrize("htmx", [True, False])
def test_going_back_shows_the_families(client, family_id, htmx):
    response = client.get("/families", headers=HTMX if htmx else {})
    assert response.status_code == 200
    assert response.text.count('<div id="my-families-body">') == 1
    assert ("<html" in response.text) != htmx
    assert "Lowmans" in response.text and "3 members<" in response.text
    assert response.text.count(" autofocus") == 1


def test_cannot_open_a_family_you_are_not_in(client, session, family_id):
    strangers = make_family(session, "Strangers", "bob", "zoe")
    for headers in (HTMX, {}):
        theirs = client.get(f"/families/{strangers}", headers=headers)
        missing = client.get("/families/9999", headers=headers)
        assert theirs.status_code == missing.status_code == 404
        assert theirs.text == missing.text
        assert theirs.headers.get("HX-Refresh") == ("true" if headers else None)
    assert "That family isn't here" in theirs.text


def test_removed_member_can_no_longer_open_it(client, session, family_id):
    andy = session.exec(select(User.id).where(User.username == "andy")).one()
    session.delete(session.get(FamilyMember, (family_id, andy)))
    session.commit()
    assert client.get(f"/families/{family_id}").status_code == 404
    login(client, "bob")
    assert "2 members<" in client.get("/").text


@pytest.mark.parametrize("path", ["/families", "/families/{}"])
def test_logged_out_visitor_cannot_see_families(client, family_id, path):
    client.cookies.clear()
    assert client.get(path.format(family_id), follow_redirects=False).headers["location"] == "/login"
    assert client.get(path.format(family_id), headers=HTMX).headers["HX-Redirect"] == "/login"


def test_families_show_on_every_version_of_the_page(client, session, family_id):
    client.post("/lists", data={"name": "Birthday"})
    list_id = session.exec(select(PresentList.id)).one()
    client.post(f"/add_present/{list_id}", data={"name": "Lego"})
    present_id = session.exec(select(Present.id)).one()
    present = f"/lists/{list_id}/presents/{present_id}"
    responses = [client.get(path) for path in [f"/lists/{list_id}", f"/add_present/{list_id}", present, f"{present}/edit"]]
    responses += [client.post(path, data={"name": ""}) for path in ["/lists", f"/add_present/{list_id}", f"{present}/edit"]]
    for response in responses:
        assert "Lowmans" in families_section(response.text)


def test_families_never_read_purchases(client, session, engine, family_id):
    client.post("/lists", data={"name": "Birthday"})
    present = Present(present_list_id=session.exec(select(PresentList.id)).one(), name="Lego")
    session.add(present)
    session.flush()
    session.add(Purchase(present_id=present.id, bought_by_id=session.exec(select(User.id)).first()))
    session.commit()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    for path in ["/", "/families", f"/families/{family_id}"]:
        client.get(path)
        client.get(path, headers=HTMX)
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]
