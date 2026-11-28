import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.models import Present, PresentList, User
from app.schema.present import PresentListCreate
from app.services import present_lists
from app.services.present_lists import ListNameTaken, create_list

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
