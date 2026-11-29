from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlmodel import select

from app.models import Present, PresentList, Purchase, User
from app.schema.present import PresentCreate
from app.services.presents import add_present_to_list

HTMX = {"HX-Request": "true"}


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
    assert "Lego</h3>" in page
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
    assert "<details class=\"open:w-full\" open>" in response.text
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


def test_adding_never_reads_purchases(client, session, engine, list_id):
    add(client, list_id, name="Lego")
    session.add(Purchase(present_id=presents(session)[0].id, bought_by_id=session.exec(select(User.id)).one()))
    session.commit()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    add(client, list_id, name="Socks")
    add(client, list_id, name="Socks")
    add(client, list_id, name="", htmx=False)
    assert statements
    assert not [sql for sql in statements if "purchase" in sql.lower()]


def test_field_ids_are_unique_on_the_page(client, session, list_id):
    make_list(client, session, "Christmas")
    page = client.get("/").text
    for element_id in ["name", f"list-{list_id}-name", f"list-{list_id}-notes", f"list-{list_id}-body"]:
        assert page.count(f' id="{element_id}"') == 1
