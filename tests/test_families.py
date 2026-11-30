from decimal import Decimal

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


def user_id(session, username):
    return session.exec(select(User.id).where(User.username == username)).one()


def make_lists(session, username, *lists):
    """lists: (name, how many presents)."""
    for name, count in lists:
        present_list = PresentList(owner_id=user_id(session, username), name=name)
        session.add(present_list)
        session.flush()
        session.add_all(Present(present_list_id=present_list.id, name=f"Present {n}") for n in range(count))
    session.commit()


def test_other_members_are_links_but_you_are_not(client, session, family_id):
    zoe, andy, bob = client.get(f"/families/{family_id}", headers=HTMX).text.split("<li")[1:]
    for row, username in [(zoe, "zoe"), (bob, "bob")]:
        url = f"/families/{family_id}/members/{user_id(session, username)}"
        assert f'<a href="{url}"' in row
        assert f'hx-get="{url}" hx-target="#my-families-body" hx-swap="outerHTML"' in row
    assert "<a" not in andy and "hx-get" not in andy


def test_opening_a_member_with_htmx_returns_only_their_lists(client, session, family_id):
    make_lists(session, "zoe", ("<b>Birthday", 1), ("Christmas", 2))
    make_lists(session, "andy", ("Mine", 0))
    make_lists(session, "bob", ("Bobs", 0))
    response = client.get(f"/families/{family_id}/members/{user_id(session, 'zoe')}", headers=HTMX)
    assert response.status_code == 200
    assert response.text.count('<div id="my-families-body">') == 1
    assert "<html" not in response.text and "<section" not in response.text
    assert "Zoe's lists" in response.text
    christmas, birthday = response.text.split("<li")[1:]  # newest first
    assert "Christmas" in christmas and "2 presents<" in christmas
    assert "&lt;b&gt;Birthday" in birthday and "1 present<" in birthday
    assert "Mine" not in response.text and "Bobs" not in response.text
    assert "@example.com" not in response.text
    assert "hx-post" not in response.text and 'method="post"' not in response.text
    assert f'hx-get="/families/{family_id}" hx-target="#my-families-body" hx-swap="outerHTML"' in response.text
    assert response.text.count(" autofocus") == 1


def test_member_without_lists_shows_the_empty_state(client, session, family_id):
    response = client.get(f"/families/{family_id}/members/{user_id(session, 'bob')}", headers=HTMX)
    assert "Bob hasn't made any lists yet." in response.text


def test_opening_a_member_without_javascript_is_the_whole_page(client, session, family_id):
    make_lists(session, "zoe", ("Christmas", 2))
    make_lists(session, "andy", ("Mine", 0))
    page = client.get(f"/families/{family_id}/members/{user_id(session, 'zoe')}").text
    assert "<html" in page
    assert page.count('<div id="my-families-body">') == 1
    assert "Christmas" in families_section(page) and "Mine" not in families_section(page)
    assert "Mine" in page and page.count("Christmas") == 2  # its card and its closed dialog
    assert 'class="modal" open>' not in page
    assert page.count(" autofocus") == 1


def test_cannot_open_someone_outside_the_family(client, session, family_id):
    signup(client, "stranger")
    make_family(session, "Friends", "stranger", "andy")
    login(client, "andy")
    stranger = user_id(session, "stranger")
    url = f"/families/{family_id}/members"
    for headers in (HTMX, {}):
        theirs = client.get(f"{url}/{stranger}", headers=headers)
        missing = client.get(f"{url}/9999", headers=headers)
        assert theirs.status_code == missing.status_code == 404
        assert theirs.text == missing.text
        assert theirs.headers.get("HX-Refresh") == ("true" if headers else None)
    assert "That family member isn't here" in theirs.text and "left the family" in theirs.text
    friends = session.exec(select(Family.id).where(Family.name == "Friends")).one()
    assert client.get(f"/families/{friends}/members/{stranger}").status_code == 200


def test_cannot_open_yourself(client, session, family_id, zoes_list):
    url = f"/families/{family_id}/members/{user_id(session, 'andy')}"
    missing = client.get(f"/families/{family_id}/members/9999")
    assert client.get(url).status_code == 404
    assert client.get(url).text == missing.text
    assert client.get(url, headers=HTMX).headers["HX-Refresh"] == "true"
    login(client, "zoe")
    assert client.get(zoes_list[1]).status_code == 404


def test_cannot_open_members_of_a_family_you_are_not_in(client, session, family_id):
    bob = user_id(session, "bob")  # shares another family with Andy
    strangers = make_family(session, "Strangers", "bob", "zoe")
    theirs = client.get(f"/families/{strangers}/members/{bob}")
    missing = client.get(f"/families/9999/members/{bob}")
    assert theirs.status_code == missing.status_code == 404
    assert theirs.text == missing.text
    assert "That family isn't here" in theirs.text


def test_logged_out_visitor_cannot_see_members(client, session, family_id):
    url = f"/families/{family_id}/members/{user_id(session, 'zoe')}"
    client.cookies.clear()
    assert client.get(url, follow_redirects=False).headers["location"] == "/login"
    assert client.get(url, headers=HTMX).headers["HX-Redirect"] == "/login"


@pytest.fixture
def zoes_list(client, session, family_id):
    """Zoe's Christmas list, as (its id, its URL)."""
    make_lists(session, "zoe", ("Birthday", 1), ("Christmas", 0))
    list_id = session.exec(select(PresentList.id).where(PresentList.name == "Christmas")).one()
    session.add_all(
        [
            Present(present_list_id=list_id, name="<b>Lego", notes="Big\none", url="https://example.com", price=Decimal("12.5")),
            Present(present_list_id=list_id, name="Socks", url="javascript:alert(1)"),
        ]
    )
    session.commit()
    return list_id, f"/families/{family_id}/members/{user_id(session, 'zoe')}/lists/{list_id}"


def test_list_cards_open_a_dialog_and_load_its_presents(client, zoes_list):
    list_id, url = zoes_list
    text = client.get(url.split("/lists/")[0], headers=HTMX).text
    card = text.split("<li")[1]
    dialog = f"member-list-{list_id}"
    assert f'command="show-modal" commandfor="{dialog}"' in card
    assert f'hx-get="{url}" hx-target="#{dialog}-body" hx-swap="outerHTML"' in card
    for element_id in [dialog, f"{dialog}-title", f"{dialog}-body"]:
        assert text.count(f' id="{element_id}"') == 1
    assert f'<a href="{url}"' in card  # without JavaScript
    assert text.count("<dialog") == 2
    assert 'class="modal" open>' not in text
    assert "Lego" not in text


def test_opening_a_list_with_htmx_returns_only_its_presents(client, zoes_list):
    list_id, url = zoes_list
    response = client.get(url, headers=HTMX)
    assert response.status_code == 200
    text = response.text
    assert text.count(f'<div id="member-list-{list_id}-body">') == 1
    assert "<html" not in text and "<dialog" not in text
    lego, socks = text.split("<li")[1:]
    assert "&lt;b&gt;Lego" in lego and "£12.50" in lego and "Big\none" in lego
    assert 'href="https://example.com"' in lego
    assert "Socks" in socks and "£" not in socks
    assert "View online" not in socks and "javascript:" not in socks
    assert "Present 0" not in text


def test_empty_list_shows_the_empty_state(client, session, family_id):
    make_lists(session, "bob", ("Nothing", 0))
    list_id = session.exec(select(PresentList.id)).one()
    url = f"/families/{family_id}/members/{user_id(session, 'bob')}/lists/{list_id}"
    assert "No presents on this list yet." in client.get(url, headers=HTMX).text


def test_opening_a_list_without_javascript_opens_only_its_dialog(client, session, zoes_list):
    list_id, url = zoes_list
    make_lists(session, "andy", ("Mine", 1))
    page = client.get(url).text
    section = families_section(page)
    assert "<html" in page and "Mine" in page and "Mine" not in section
    assert page.count('class="modal" open>') == 1
    assert section.split('class="modal" open>')[0].rsplit("<dialog", 1)[1].startswith(f' id="member-list-{list_id}"')
    assert "&lt;b&gt;Lego" in section and "Zoe's lists" in section
    assert page.count('<div id="my-families-body">') == 1
    assert page.count(" autofocus") == 1


def test_cannot_open_a_list_that_is_not_the_members(client, session, family_id, zoes_list):
    list_id, url = zoes_list
    bob = f"/families/{family_id}/members/{user_id(session, 'bob')}/lists"
    for headers in (HTMX, {}):
        wrong_member = client.get(f"{bob}/{list_id}", headers=headers)
        missing = client.get(f"{bob}/9999", headers=headers)
        assert wrong_member.status_code == missing.status_code == 404
        assert wrong_member.text == missing.text
        assert wrong_member.headers.get("HX-Refresh") == ("true" if headers else None)
    assert "That list isn't here" in wrong_member.text


def test_cannot_open_lists_of_people_outside_your_families(client, session, family_id, zoes_list):
    list_id, url = zoes_list
    zoe = user_id(session, "zoe")
    strangers = make_family(session, "Strangers", "bob", "zoe")
    assert client.get(f"/families/{strangers}/members/{zoe}/lists/{list_id}").status_code == 404
    signup(client, "nosy")
    make_family(session, "Nosy", "nosy")
    nosy = session.exec(select(Family.id).where(Family.name == "Nosy")).one()
    assert client.get(url).status_code == 404
    assert client.get(f"/families/{nosy}/members/{zoe}/lists/{list_id}").status_code == 404


def test_logged_out_visitor_cannot_see_members_lists(client, zoes_list):
    client.cookies.clear()
    assert client.get(zoes_list[1], follow_redirects=False).headers["location"] == "/login"
    assert client.get(zoes_list[1], headers=HTMX).headers["HX-Redirect"] == "/login"


def test_families_never_read_purchases(client, session, engine, family_id, zoes_list):
    client.post("/lists", data={"name": "Birthday"})
    present = Present(present_list_id=zoes_list[0], name="Bought")
    session.add(present)
    session.flush()
    session.add(Purchase(present_id=present.id, bought_by_id=session.exec(select(User.id)).first()))
    session.commit()

    member = f"/families/{family_id}/members/{user_id(session, 'zoe')}"
    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    for path in ["/", "/families", f"/families/{family_id}", member]:
        client.get(path)
        client.get(path, headers=HTMX)
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]
