from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlmodel import select

from app.models import Present, PresentList, Purchase, User
from app.schema.present import PresentCreate
from app.services.presents import add_present_to_list, delete_present, update_present

HTMX = {"HX-Request": "true"}
SCREENS = ["/lists/{}", "/add_present/{}"]
PRESENT_SCREENS = ["/lists/{}/presents/{}", "/lists/{}/presents/{}/edit"]


def signup(client, username="andy"):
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


def make_list(client, session, name="Birthday"):
    client.post("/lists", data={"name": name}, headers=HTMX)
    return session.exec(select(PresentList.id).where(PresentList.name == name)).one()


def add(client, list_id, htmx=True, **data):
    return client.post(f"/add_present/{list_id}", data=data, headers=HTMX if htmx else {}, follow_redirects=False)


def presents(session):
    session.rollback()
    return session.exec(select(Present).order_by(Present.id)).all()


@pytest.fixture
def list_id(client, session):
    signup(client)
    return make_list(client, session)


@pytest.mark.parametrize("path", SCREENS)
def test_screen_with_htmx_is_just_the_modal_body(client, list_id, path):
    response = client.get(path.format(list_id), headers=HTMX)
    assert response.status_code == 200
    assert response.text.count(f'<div id="list-{list_id}-body">') == 1
    assert "<html" not in response.text
    assert "<dialog" not in response.text
    assert ("Save present" in response.text) == (path == "/add_present/{}")
    assert response.text.count(" autofocus") == 1


@pytest.mark.parametrize("path", SCREENS)
def test_screen_without_javascript_opens_only_that_list(client, session, list_id, path):
    make_list(client, session, "Christmas")
    response = client.get(path.format(list_id))
    assert response.status_code == 200
    assert "<html" in response.text
    assert response.text.count('class="modal" open>') == 1
    assert response.text.count("Save present") == (path == "/add_present/{}")
    assert response.text.count(" autofocus") == 1


@pytest.mark.parametrize("path", SCREENS)
def test_cannot_open_screens_of_someone_elses_list(client, session, list_id, path):
    signup(client, "sarah")
    for headers in (HTMX, {}):
        theirs = client.get(path.format(list_id), headers=headers)
        missing = client.get(path.format(9999), headers=headers)
        assert theirs.status_code == missing.status_code == 404
        assert theirs.text == missing.text


@pytest.mark.parametrize("path", SCREENS)
def test_logged_out_visitor_cannot_open_screens(client, list_id, path):
    client.cookies.clear()
    assert client.get(path.format(list_id), follow_redirects=False).headers["location"] == "/login"


def test_expanding_a_list_opens_its_modal_and_loads_its_presents(client, list_id):
    add(client, list_id, name="Lego")
    page = client.get("/").text
    assert f'command="show-modal" commandfor="list-{list_id}"' in page
    assert f'hx-get="/lists/{list_id}" hx-target="#list-{list_id}-body" hx-swap="outerHTML"' in page
    assert page.count(f'<div id="list-{list_id}-body">') == 1
    assert f'<a href="/lists/{list_id}"' in page  # without JavaScript
    assert "Lego" not in page


def test_home_page_opens_no_modal_and_has_no_present_forms(client, list_id):
    page = client.get("/").text
    assert 'class="modal" open>' not in page
    assert "Save present" not in page


def test_add_present_with_htmx_returns_the_modal_body_and_count(client, session, list_id):
    response = add(client, list_id, name="  Big   Lego ", notes=" a\nb ", url="https://example.com", price="12.50")
    assert response.status_code == 200
    assert f'<div id="list-{list_id}-body">' in response.text
    assert "<html" not in response.text
    assert "<dialog" not in response.text
    assert "Added “Big Lego”" in response.text
    assert "£12.50" in response.text
    assert f'id="list-{list_id}-count" hx-swap-oob="true"' in response.text
    assert "1 present<" in response.text

    (present,) = presents(session)
    assert present.name == "Big Lego"
    assert present.notes == "a\nb"
    assert present.url == "https://example.com"
    assert present.price == Decimal("12.50")


def test_add_present_without_javascript_redirects_home(client, list_id):
    response = add(client, list_id, htmx=False, name="Lego")
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    page = client.get("/").text
    assert "1 present<" in page
    assert "Lego</h3>" in client.get(f"/lists/{list_id}").text
    assert "hx-swap-oob" not in page


def test_blank_optional_fields_are_stored_as_none(client, session, list_id):
    response = add(client, list_id, name="Lego", notes="  ", url=" ", price="")
    assert "£0.00" not in response.text
    (present,) = presents(session)
    assert (present.notes, present.url, present.price) == (None, None, None)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "Give the present a name."),
        ({"name": "   "}, "Give the present a name."),
        ({"name": "x" * 201}, "Keep it to 200 characters."),
        ({"name": "Lego", "url": "x" * 2049}, "That link is too long."),
        ({"name": "Lego", "price": "cheap"}, "Enter the price as a number"),
        ({"name": "Lego", "price": "NaN"}, "Enter the price as a number"),
        ({"name": "Lego", "price": "-1"}, "less than zero"),
        ({"name": "Lego", "price": "1.234"}, "two decimal places"),
        ({"name": "Lego", "price": "123456789"}, "That price is too big."),
        ({"name": "Lego", "price": "12345678901"}, "That price is too big."),
    ],
)
def test_bad_input_is_rejected(client, session, list_id, data, message):
    response = add(client, list_id, **data)
    assert response.status_code == 400
    assert message.replace("'", "&#39;") in response.text
    assert "Save present" in response.text
    assert presents(session) == []


def test_typed_values_are_kept_and_escaped(client, list_id):
    response = add(client, list_id, name="Lego", notes="</textarea><b>", url="example.com", price="cheap")
    for text in ['value="Lego"', "&lt;/textarea&gt;&lt;b&gt;</textarea>", 'value="example.com"', 'value="cheap"']:
        assert text in response.text


def test_error_without_javascript_opens_only_that_list(client, session, list_id):
    make_list(client, session, "Christmas")
    response = add(client, list_id, htmx=False, price="cheap")
    assert response.status_code == 400
    assert "<html" in response.text
    assert response.text.count("Give the present a name.") == 1
    assert response.text.count('value="cheap"') == 1
    assert response.text.count('class="modal" open>') == 1


def test_duplicate_is_rejected_ignoring_case(client, session, list_id):
    add(client, list_id, name="Lego")
    response = add(client, list_id, name="LEGO")
    assert response.status_code == 400
    assert "already on this list" in response.text
    assert [present.name for present in presents(session)] == ["Lego"]


def test_same_present_can_be_on_two_lists(client, session, list_id):
    other_id = make_list(client, session, "Christmas")
    assert add(client, list_id, name="Lego").status_code == 200
    assert add(client, other_id, name="Lego").status_code == 200


@pytest.mark.parametrize("data", [{"name": "Lego"}, {"name": ""}])
def test_cannot_add_to_someone_elses_list(client, session, list_id, data):
    signup(client, "sarah")
    make_list(client, session, "Sarah's list")
    theirs, missing = add(client, list_id, **data), add(client, 9999, **data)
    assert theirs.status_code == missing.status_code == 404
    assert theirs.text == missing.text
    assert theirs.headers["HX-Refresh"] == "true"
    assert presents(session) == []


def test_logged_out_visitor_cannot_add_presents(client, session, list_id):
    client.cookies.clear()
    assert add(client, list_id, name="Lego").headers["HX-Redirect"] == "/login"
    assert presents(session) == []


def test_adding_leaves_the_commit_to_the_caller(session, list_id):
    user = session.exec(select(User)).one()
    present = add_present_to_list(session, user, list_id, PresentCreate(name="Lego"))
    assert present.id is not None
    assert presents(session) == []


def edit(client, list_id, present_id, htmx=True, **data):
    url = f"/lists/{list_id}/presents/{present_id}/edit"
    return client.post(url, data=data, headers=HTMX if htmx else {}, follow_redirects=False)


@pytest.fixture
def present_id(client, session, list_id):
    add(client, list_id, name="Lego", notes="The big one", url="https://example.com", price="12.50")
    return presents(session)[0].id


def test_saving_with_htmx_shows_the_updated_present(client, session, list_id, present_id):
    response = edit(client, list_id, present_id, name=" Big  Lego ", notes=" a\nb ", url="https://e.com", price="20")
    assert response.status_code == 200
    assert response.text.count(f'<div id="list-{list_id}-body">') == 1
    assert "<html" not in response.text
    assert "Edit</a>" in response.text and "Save changes" not in response.text
    assert 'value="Big Lego"' in response.text and 'value="20.00"' in response.text
    assert response.text.count(" autofocus") == 1
    (present,) = presents(session)
    assert (present.id, present.present_list_id) == (present_id, list_id)
    assert (present.name, present.notes, present.url) == ("Big Lego", "a\nb", "https://e.com")
    assert present.price == Decimal("20")


def test_saving_without_javascript_redirects_to_the_present(client, session, list_id, present_id):
    response = edit(client, list_id, present_id, htmx=False, name="Socks")
    assert response.status_code == 303
    assert response.headers["location"] == f"/lists/{list_id}/presents/{present_id}"
    assert 'value="Socks"' in client.get(response.headers["location"]).text


def test_saving_blank_optional_fields_clears_them(client, session, list_id, present_id):
    assert edit(client, list_id, present_id, name="Lego", notes=" ", url=" ", price=" ").status_code == 200
    (present,) = presents(session)
    assert (present.notes, present.url, present.price) == (None, None, None)


@pytest.mark.parametrize("htmx", [True, False])
@pytest.mark.parametrize(
    ("data", "message"),
    [({"name": " "}, "Give the present a name."), ({"name": "Typed", "price": "cheap"}, "Enter the price as a number")],
)
def test_bad_edit_keeps_typed_values_and_saves_nothing(client, session, list_id, present_id, data, message, htmx):
    response = edit(client, list_id, present_id, htmx=htmx, notes="<b>typed</b>", **data)
    assert response.status_code == 400
    assert message in response.text
    assert "Save changes" in response.text
    assert "&lt;b&gt;typed&lt;/b&gt;</textarea>" in response.text
    assert f'value="{data["name"]}"' in response.text
    assert ("<html" in response.text) != htmx
    assert response.text.count(" autofocus") == 1
    (present,) = presents(session)
    assert (present.name, present.notes, present.price) == ("Lego", "The big one", Decimal("12.50"))


def test_cannot_rename_to_another_present_on_the_list(client, session, list_id, present_id):
    add(client, list_id, name="Socks")
    response = edit(client, list_id, present_id, name="SOCKS", notes="typed")
    assert response.status_code == 400
    assert "already on this list" in response.text
    assert 'value="SOCKS"' in response.text
    assert [(present.name, present.notes) for present in presents(session)] == [("Lego", "The big one"), ("Socks", None)]


@pytest.mark.parametrize("name", ["Lego", "LEGO", "Socks"])
def test_can_keep_its_name_change_case_or_match_another_list(client, session, list_id, present_id, name):
    add(client, make_list(client, session, "Christmas"), name="Socks")
    assert edit(client, list_id, present_id, name=name).status_code == 200
    assert presents(session)[0].name == name


@pytest.mark.parametrize("name", ["Stolen", ""])
def test_cannot_edit_a_present_that_isnt_on_your_list(client, session, list_id, present_id, name):
    other_id = make_list(client, session, "Christmas")
    responses = [edit(client, *ids, htmx=False, name=name) for ids in [(other_id, present_id), (list_id, 9999)]]
    signup(client, "sarah")
    responses.append(edit(client, list_id, present_id, htmx=False, name=name))
    for response in responses:
        assert response.status_code == 404
        assert "That present isn't here" in response.text
        assert response.text == responses[0].text
    assert edit(client, list_id, present_id, name=name).headers["HX-Refresh"] == "true"
    assert presents(session)[0].name == "Lego"


def test_logged_out_visitor_cannot_edit_presents(client, session, list_id, present_id):
    client.cookies.clear()
    assert edit(client, list_id, present_id, name="Stolen").headers["HX-Redirect"] == "/login"
    assert presents(session)[0].name == "Lego"


def test_updating_leaves_the_commit_to_the_caller(session, list_id, present_id):
    user = session.exec(select(User)).one()
    assert update_present(session, user, list_id, present_id, PresentCreate(name="Socks")).name == "Socks"
    assert presents(session)[0].name == "Lego"


def test_editing_never_reads_purchases_and_keeps_them(client, session, engine, list_id, present_id):
    add(client, list_id, name="Socks")
    session.add(Purchase(present_id=present_id, bought_by_id=session.exec(select(User.id)).one()))
    session.commit()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    assert edit(client, list_id, present_id, name="Big Lego").status_code == 200
    assert edit(client, list_id, present_id, name="Socks").status_code == 400
    assert edit(client, list_id, present_id, name="", htmx=False).status_code == 400
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]
    assert session.exec(select(Purchase.present_id)).one() == present_id


def remove(client, list_id, present_id, htmx=True):
    url = f"/lists/{list_id}/presents/{present_id}/delete"
    return client.post(url, headers=HTMX if htmx else {}, follow_redirects=False)


def test_deleting_with_htmx_returns_the_modal_body_and_count(client, session, list_id, present_id):
    add(client, list_id, name="Socks")
    response = remove(client, list_id, present_id)
    assert response.status_code == 200
    assert response.text.count(f'<div id="list-{list_id}-body">') == 1
    assert "<html" not in response.text
    assert "<dialog" not in response.text
    assert "Deleted “Lego”" in response.text
    assert "Lego</h3>" not in response.text and "Socks</h3>" in response.text
    assert f'id="list-{list_id}-count" hx-swap-oob="true"' in response.text
    assert "1 present<" in response.text
    assert response.text.count(" autofocus") == 1
    assert [present.name for present in presents(session)] == ["Socks"]


def test_deleting_the_last_present_shows_the_empty_state(client, list_id, present_id):
    text = remove(client, list_id, present_id).text
    assert "No presents on this list yet." in text
    assert "0 presents<" in text


def test_deleting_without_javascript_redirects_to_the_list(client, session, list_id, present_id):
    response = remove(client, list_id, present_id, htmx=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/lists/{list_id}"
    assert "No presents on this list yet." in client.get(response.headers["location"]).text
    assert presents(session) == []


def test_deleting_a_present_that_is_gone(client, list_id, present_id):
    remove(client, list_id, present_id)
    response = remove(client, list_id, present_id, htmx=False)
    assert response.status_code == 404
    assert "That present isn't here" in response.text
    assert remove(client, list_id, present_id).headers["HX-Refresh"] == "true"


def test_cannot_delete_a_present_that_isnt_on_your_list(client, session, list_id, present_id):
    other_id = make_list(client, session, "Christmas")
    responses = [remove(client, *ids, htmx=False) for ids in [(other_id, present_id), (list_id, 9999)]]
    signup(client, "sarah")
    responses.append(remove(client, list_id, present_id, htmx=False))
    for response in responses:
        assert response.status_code == 404
        assert "That present isn't here" in response.text
        assert response.text == responses[0].text
    assert remove(client, list_id, present_id).headers["HX-Refresh"] == "true"
    assert [present.name for present in presents(session)] == ["Lego"]


def test_logged_out_visitor_cannot_delete_presents(client, session, list_id, present_id):
    client.cookies.clear()
    assert remove(client, list_id, present_id).headers["HX-Redirect"] == "/login"
    assert [present.name for present in presents(session)] == ["Lego"]


def test_deleting_leaves_the_commit_to_the_caller(session, list_id, present_id):
    user = session.exec(select(User)).one()
    assert delete_present(session, user, list_id, present_id) == "Lego"
    assert [present.name for present in presents(session)] == ["Lego"]


def test_deleting_removes_the_purchase_without_reading_it(client, session, engine, list_id, present_id):
    session.add(Purchase(present_id=present_id, bought_by_id=session.exec(select(User.id)).one()))
    session.commit()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    assert remove(client, list_id, present_id).status_code == 200
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]
    session.rollback()
    assert session.exec(select(Purchase)).all() == []


def test_adding_never_reads_purchases(client, session, engine, list_id):
    add(client, list_id, name="Lego")
    session.add(Purchase(present_id=presents(session)[0].id, bought_by_id=session.exec(select(User.id)).one()))
    session.commit()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    add(client, list_id, name="Socks")
    add(client, list_id, name="Socks")
    add(client, list_id, name="", htmx=False)
    for path in SCREENS:
        client.get(path.format(list_id))
        client.get(path.format(list_id), headers=HTMX)
    for path in PRESENT_SCREENS:
        assert client.get(path.format(list_id, 1)).status_code == 200
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]


def test_field_ids_are_unique_on_the_page(client, session, list_id):
    make_list(client, session, "Christmas")
    page = client.get(f"/add_present/{list_id}").text
    for element_id in ["name", f"list-{list_id}-name", f"list-{list_id}-notes", f"list-{list_id}-body"]:
        assert page.count(f' id="{element_id}"') == 1


def test_list_shows_only_names_and_prices(client, session, list_id):
    body = add(client, list_id, name="Lego", notes="The big one", url="https://example.com", price="12.5").text
    present_id = presents(session)[0].id
    assert f'href="/lists/{list_id}/presents/{present_id}"' in body
    assert "Lego" in body and "£12.50" in body
    assert "The big one" not in body
    assert "https://example.com" not in body


def test_list_has_no_delete_buttons(client, list_id):
    add(client, list_id, name="Lego")
    assert "<form" not in client.get(f"/lists/{list_id}", headers=HTMX).text


@pytest.mark.parametrize("path", PRESENT_SCREENS)
def test_present_screen_has_a_delete_button_for_its_own_form(client, session, list_id, path):
    add(client, list_id, name='"Big" <b>')
    present_id = presents(session)[0].id
    text = client.get(path.format(list_id, present_id), headers=HTMX).text
    url = f"/lists/{list_id}/presents/{present_id}/delete"
    assert text.count(f'<button type="submit" form="list-{list_id}-delete"') == 1
    before, form = text.split(f'<form id="list-{list_id}-delete" method="post" action="{url}"')
    assert before.count("<form") == before.count("</form>")  # not nested in the edit form
    assert f'hx-post="{url}" hx-target="#list-{list_id}-body" hx-swap="outerHTML"' in form
    assert 'hx-confirm="Delete “&#34;Big&#34; &lt;b&gt;”?' in form


@pytest.mark.parametrize("path", PRESENT_SCREENS)
def test_present_screen_is_filled_in_and_only_editable_when_editing(client, session, list_id, path):
    add(client, list_id, name="Lego", notes="</textarea><b>", url="https://example.com", price="12.5")
    present_id = presents(session)[0].id
    response = client.get(path.format(list_id, present_id), headers=HTMX)
    assert response.status_code == 200
    assert response.text.count(f'<div id="list-{list_id}-body">') == 1
    assert "<html" not in response.text
    for text in ['value="Lego"', "&lt;/textarea&gt;&lt;b&gt;</textarea>", 'value="https://example.com"', 'value="12.50"']:
        assert text in response.text
    editing = path.endswith("/edit")
    assert (" disabled>" in response.text) != editing
    assert ('<button type="submit" class="btn">Save changes</button>' in response.text) == editing
    assert (f'hx-post="/lists/{list_id}/presents/{present_id}/edit"' in response.text) == editing
    assert (f'action="/lists/{list_id}/presents/{present_id}/edit"' in response.text) == editing
    assert response.text.count("<form") == response.text.count("</form>") == editing + 1  # edit and delete
    assert ("Cancel</a>" in response.text) == editing
    assert ("Edit</a>" in response.text) != editing
    assert response.text.count(" autofocus") == 1


@pytest.mark.parametrize("path", PRESENT_SCREENS)
def test_present_screen_without_javascript_opens_only_that_list(client, session, list_id, path):
    make_list(client, session, "Christmas")
    add(client, list_id, name="Lego")
    page = client.get(path.format(list_id, presents(session)[0].id)).text
    assert "<html" in page
    assert page.count('class="modal" open>') == 1
    assert page.count('value="Lego"') == 1
    assert ">None<" not in page and 'value="None"' not in page


def test_only_web_addresses_become_links(client, session, list_id):
    add(client, list_id, name="Good", url="HTTPS://example.com")
    add(client, list_id, name="Bad", url="javascript:alert(1)")
    good, bad = (client.get(f"/lists/{list_id}/presents/{present.id}", headers=HTMX).text for present in presents(session))
    assert 'href="HTTPS://example.com"' in good
    assert "View online" not in bad
    assert 'href="javascript' not in bad


@pytest.mark.parametrize("path", PRESENT_SCREENS)
def test_cannot_open_a_present_that_isnt_on_your_list(client, session, list_id, path):
    add(client, list_id, name="Lego")
    present_id = presents(session)[0].id
    other_id = make_list(client, session, "Christmas")
    wrong_list = client.get(path.format(other_id, present_id))
    missing = client.get(path.format(list_id, 9999))
    signup(client, "sarah")
    someone_elses = client.get(path.format(list_id, present_id))
    for response in (wrong_list, missing, someone_elses):
        assert response.status_code == 404
        assert "That present isn't here" in response.text
        assert response.text == missing.text
    stale = client.get(path.format(list_id, present_id), headers=HTMX)
    assert stale.status_code == 404
    assert stale.headers["HX-Refresh"] == "true"


@pytest.mark.parametrize("path", PRESENT_SCREENS)
def test_logged_out_visitor_cannot_open_presents(client, session, list_id, path):
    add(client, list_id, name="Lego")
    client.cookies.clear()
    url = path.format(list_id, presents(session)[0].id)
    assert client.get(url, follow_redirects=False).headers["location"] == "/login"
