import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.models import Present, PresentList, Purchase, User
from app.schema.present import PresentListCreate
from app.services import present_lists
from app.services.present_lists import ListNameTaken, create_list, delete_list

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


def add(client, name, htmx=True):
    return client.post("/lists", data={"name": name}, headers=HTMX if htmx else {}, follow_redirects=False)


def list_names(session):
    return [present_list.name for present_list in session.exec(select(PresentList))]


def test_home_shows_empty_state(client):
    signup(client)
    page = client.get("/").text
    assert "No lists yet" in page
    assert "htmx.min.js" in page


def test_logged_out_pages_do_not_load_htmx(client):
    for path in ["/", "/login", "/signup"]:
        assert "htmx" not in client.get(path).text, path


def test_htmx_is_served(client):
    assert client.get("/static/js/htmx.min.js").status_code == 200


def test_add_list_with_htmx_returns_only_the_section(client, session):
    signup(client)
    response = add(client, "  My   Birthday ")
    assert response.status_code == 200
    assert response.text.lstrip().startswith("<section")
    assert "<html" not in response.text
    assert "Added “My Birthday”" in response.text
    assert list_names(session) == ["My Birthday"]


def test_add_list_without_javascript_redirects_home(client):
    signup(client)
    response = add(client, "Birthday", htmx=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert "Birthday" in client.get("/").text


@pytest.mark.parametrize("name", ["", "   "])
def test_blank_name_is_rejected(client, session, name):
    signup(client)
    response = add(client, name)
    assert response.status_code == 400
    assert "Give your list a name." in response.text
    assert list_names(session) == []


def test_missing_name_is_rejected(client):
    signup(client)
    assert client.post("/lists", headers=HTMX).status_code == 400


def test_too_long_name_is_rejected_and_kept_in_the_form(client, session):
    signup(client)
    response = add(client, "x" * 101)
    assert response.status_code == 400
    assert "Keep it to 100 characters." in response.text
    assert f'value="{"x" * 101}"' in response.text
    assert list_names(session) == []


def test_error_without_javascript_shows_full_page(client):
    signup(client)
    response = add(client, "", htmx=False)
    assert response.status_code == 400
    assert "<html" in response.text
    assert "Give your list a name." in response.text


def test_duplicate_name_is_rejected_ignoring_case(client, session):
    signup(client)
    add(client, "Birthday")
    response = add(client, "BIRTHDAY")
    assert response.status_code == 400
    assert "You already have a list with that name." in response.text
    assert list_names(session) == ["Birthday"]


def test_duplicate_caught_by_the_index_when_requests_race(client, session, monkeypatch):
    signup(client)
    user = session.exec(select(User)).one()
    create_list(session, user, PresentListCreate(name="Birthday"))
    session.commit()

    # Make the check miss the existing list, as it would in a race
    monkeypatch.setattr(present_lists.func, "lower", lambda value: value, raising=False)
    with pytest.raises(ListNameTaken) as caught:
        create_list(session, user, PresentListCreate(name="BIRTHDAY"))
    assert isinstance(caught.value.__context__, IntegrityError)
    session.rollback()
    assert list_names(session) == ["Birthday"]


def test_route_recovers_when_the_index_catches_a_duplicate(client, session, monkeypatch):
    signup(client)
    add(client, "Birthday")
    monkeypatch.setattr(present_lists.func, "lower", lambda value: value, raising=False)
    response = add(client, "BIRTHDAY")
    assert response.status_code == 400
    assert "You already have a list with that name." in response.text
    assert "Birthday</h3>" in response.text  # the lists still load after the rollback


def test_creating_a_list_leaves_the_commit_to_the_caller(client, session):
    signup(client)
    create_list(session, session.exec(select(User)).one(), PresentListCreate(name="Birthday"))
    session.rollback()
    assert list_names(session) == []


def test_lists_are_private_to_their_owner_and_names_can_repeat(client, session):
    signup(client, "andy")
    add(client, "Birthday")
    add(client, "Secret plans")
    signup(client, "sarah")
    assert "Secret plans" not in client.get("/").text
    assert add(client, "Birthday").status_code == 200
    assert sorted(list_names(session)) == ["Birthday", "Birthday", "Secret plans"]


def test_lists_show_present_counts_newest_first(client, session):
    signup(client)
    add(client, "Birthday")
    add(client, "Christmas")
    birthday = session.exec(select(PresentList).where(PresentList.name == "Birthday")).one()
    session.add(Present(present_list_id=birthday.id, name="Socks"))
    session.commit()

    page = client.get("/").text
    assert "1 present<" in page
    assert "0 presents<" in page
    assert page.index("Christmas</h3>") < page.index("Birthday</h3>")


def test_list_name_is_escaped(client):
    signup(client)
    response = add(client, "<script>alert(1)</script>")
    assert "<script>alert" not in response.text
    assert "&lt;script&gt;" in response.text


def test_logged_out_visitor_cannot_add_lists(client, session):
    response = add(client, "Birthday", htmx=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    response = add(client, "Birthday")
    assert response.status_code == 401
    assert response.headers["HX-Redirect"] == "/login"
    assert list_names(session) == []


def remove(client, list_id, htmx=True):
    return client.post(f"/lists/{list_id}/delete", headers=HTMX if htmx else {}, follow_redirects=False)


def list_id(session, name):
    return session.exec(select(PresentList.id).where(PresentList.name == name)).one()


def test_delete_list_with_htmx_returns_only_the_section(client, session):
    signup(client)
    add(client, "Birthday")
    add(client, "Christmas")
    response = remove(client, list_id(session, "Birthday"))
    assert response.status_code == 200
    assert response.text.lstrip().startswith("<section")
    assert "Deleted “Birthday”" in response.text
    assert "Birthday</h3>" not in response.text
    assert list_names(session) == ["Christmas"]


def test_deleting_the_last_list_shows_the_empty_state(client, session):
    signup(client)
    add(client, "Birthday")
    assert "No lists yet" in remove(client, list_id(session, "Birthday")).text


def test_delete_list_without_javascript_redirects_home(client, session):
    signup(client)
    add(client, "Birthday")
    response = remove(client, list_id(session, "Birthday"), htmx=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert list_names(session) == []


def test_deleted_name_can_be_used_again(client, session):
    signup(client)
    add(client, "Birthday")
    remove(client, list_id(session, "Birthday"))
    assert add(client, "Birthday").status_code == 200


def test_deleting_removes_presents_and_purchases_without_reading_purchases(client, session, engine):
    signup(client, "sarah")
    sarah = session.exec(select(User)).one()
    signup(client, "andy")
    add(client, "Birthday")
    add(client, "Christmas")
    for name in ["Birthday", "Christmas"]:
        present = Present(present_list_id=list_id(session, name), name=f"{name} socks")
        session.add(present)
        session.flush()
        session.add(Purchase(present_id=present.id, bought_by_id=sarah.id))
    session.commit()
    birthday_id = list_id(session, "Birthday")
    session.rollback()

    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql))
    assert remove(client, birthday_id).status_code == 200
    assert not [sql for sql in statements if "purchase" in sql.lower()]

    assert [present.name for present in session.exec(select(Present))] == ["Christmas socks"]
    assert len(session.exec(select(Purchase)).all()) == 1


def test_deleting_a_list_that_is_gone(client, session):
    signup(client)
    add(client, "Birthday")
    birthday_id = list_id(session, "Birthday")
    remove(client, birthday_id)

    response = remove(client, birthday_id)
    assert response.status_code == 404
    assert response.headers["HX-Refresh"] == "true"

    response = remove(client, birthday_id, htmx=False)
    assert response.status_code == 404
    assert "That list isn't here" in response.text


def test_cannot_delete_someone_elses_list(client, session):
    signup(client, "andy")
    add(client, "Birthday")
    birthday_id = list_id(session, "Birthday")
    signup(client, "sarah")
    theirs, missing = remove(client, birthday_id), remove(client, 9999)
    assert theirs.status_code == missing.status_code == 404
    assert theirs.text == missing.text
    assert list_names(session) == ["Birthday"]


def test_logged_out_visitor_cannot_delete_lists(client, session):
    signup(client)
    add(client, "Birthday")
    client.cookies.clear()
    assert remove(client, list_id(session, "Birthday")).headers["HX-Redirect"] == "/login"
    assert list_names(session) == ["Birthday"]


def test_deleting_leaves_the_commit_to_the_caller(client, session):
    signup(client)
    add(client, "Birthday")
    delete_list(session, session.exec(select(User)).one(), list_id(session, "Birthday"))
    session.rollback()
    assert list_names(session) == ["Birthday"]
