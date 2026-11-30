import pytest
from sqlmodel import select

from app.models import Family, FamilyMember, Present, PresentList, Purchase, User
from app.services.purchases import AlreadyBought, PurchaseNotFound, get_buyers, mark_bought, undo_purchase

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


def get_user(session, username):
    return session.exec(select(User).where(User.username == username)).one()


def bought(session):
    """Every purchase, as (present name, buyer's username)."""
    session.rollback()
    return session.exec(
        select(Present.name, User.username)
        .join(Purchase, Purchase.present_id == Present.id)
        .join(User, User.id == Purchase.bought_by_id)
        .order_by(Present.id)
    ).all()


def post(client, url, htmx=True):
    return client.post(url, headers=HTMX if htmx else {}, follow_redirects=False)


@pytest.fixture
def family_id(client, session):
    """Zoe, Bob and Andy."""
    for username in ["zoe", "bob", "andy"]:
        signup(client, username)
    users = session.exec(select(User).order_by(User.id)).all()
    family = Family(name="Lowmans", owner_id=users[0].id)
    session.add(family)
    session.flush()
    session.add_all(FamilyMember(family_id=family.id, user_id=user.id) for user in users)
    session.commit()
    return family.id


@pytest.fixture
def list_url(client, session, family_id):
    """Zoe's list of Lego and Socks. Andy is logged in."""
    zoe = get_user(session, "zoe")
    present_list = PresentList(owner_id=zoe.id, name="Birthday")
    session.add(present_list)
    session.flush()
    for name in ["Lego", "Socks"]:
        session.add(Present(present_list_id=present_list.id, name=name))
        session.flush()
    session.commit()
    return f"/families/{family_id}/members/{zoe.id}/lists/{present_list.id}"


@pytest.fixture
def lego(session, list_url):
    present_id = session.exec(select(Present.id).where(Present.name == "Lego")).one()
    return f"{list_url}/presents/{present_id}"


def rows(text):
    return text.split("<li")[1:]


def test_unbought_presents_have_a_buy_form(client, list_url, lego):
    lego_row, socks_row = rows(client.get(list_url, headers=HTMX).text)
    body = f"#member-list-{list_url.rsplit('/', 1)[1]}-body"
    assert f'action="{lego}/buy"' in lego_row
    assert f'hx-post="{lego}/buy" hx-target="{body}" hx-swap="outerHTML"' in lego_row
    for row in (lego_row, socks_row):
        assert row.count("Mark as bought") == 1
        assert "Bought by" not in row and "Undo" not in row


def test_buying_and_undoing_with_htmx(client, session, list_url, lego):
    response = post(client, f"{lego}/buy")
    assert response.status_code == 200
    assert response.text.count(f'<div id="member-list-{list_url.rsplit("/", 1)[1]}-body">') == 1
    assert "<html" not in response.text and "<dialog" not in response.text
    lego_row, socks_row = rows(response.text)
    assert "Bought by you" in lego_row and "Mark as bought" not in lego_row
    assert f'hx-post="{lego}/undo"' in lego_row
    assert "Mark as bought" in socks_row and "Bought by" not in socks_row
    assert response.text.count(" autofocus") == lego_row.count(" autofocus") == 1
    assert bought(session) == [("Lego", "andy")]

    response = post(client, f"{lego}/undo")
    assert response.status_code == 200
    lego_row, _ = rows(response.text)
    assert "Mark as bought" in lego_row and "Bought by" not in lego_row
    assert response.text.count(" autofocus") == lego_row.count(" autofocus") == 1
    assert bought(session) == []


def test_buying_and_undoing_without_javascript(client, session, list_url, lego):
    for action, text in [("buy", "Bought by you"), ("undo", "Mark as bought")]:
        response = post(client, f"{lego}/{action}", htmx=False)
        assert response.status_code == 303
        assert response.headers["location"] == list_url
        page = client.get(list_url).text
        assert text in page
        assert page.count('class="modal" open>') == 1
        assert page.count(" autofocus") == 1
    assert bought(session) == []


def test_others_see_who_bought_it_and_cannot_undo_it(client, session, list_url, lego):
    post(client, f"{lego}/buy")
    login(client, "bob")
    lego_row, _ = rows(client.get(list_url, headers=HTMX).text)
    assert "Bought by Andy" in lego_row
    assert "<form" not in lego_row
    assert post(client, f"{lego}/undo").headers["HX-Refresh"] == "true"
    response = post(client, f"{lego}/undo", htmx=False)
    assert response.status_code == 404
    assert "That purchase isn't here" in response.text
    assert bought(session) == [("Lego", "andy")]


@pytest.mark.parametrize("htmx", [True, False])
@pytest.mark.parametrize(("username", "label"), [("bob", "Bought by Andy"), ("andy", "Bought by you")])
def test_cannot_buy_it_twice(client, session, list_url, lego, username, label, htmx):
    post(client, f"{lego}/buy")
    login(client, username)
    response = post(client, f"{lego}/buy", htmx=htmx)
    assert response.status_code == 400
    assert response.text.count("That's already been bought.") == 1
    assert label in response.text
    assert ("<html" in response.text) != htmx
    assert response.text.count(" autofocus") == 1
    assert bought(session) == [("Lego", "andy")]


def test_undone_present_can_be_bought_by_someone_else(client, session, lego):
    post(client, f"{lego}/buy")
    post(client, f"{lego}/undo")
    assert post(client, f"{lego}/undo").status_code == 404
    login(client, "bob")
    assert post(client, f"{lego}/buy").status_code == 200
    assert bought(session) == [("Lego", "bob")]


@pytest.mark.parametrize("action", ["buy", "undo"])
def test_cannot_change_presents_you_cannot_reach(client, session, family_id, list_url, lego, action):
    bob = get_user(session, "bob").id
    list_id, _, present_id = lego.rsplit("/", 3)[1:]
    members = f"/families/{family_id}/members"
    urls = [
        f"{list_url}/presents/9999",
        f"{members}/{bob}/lists/{list_id}/presents/{present_id}",
        f"{members}/9999/lists/{list_id}/presents/{present_id}",
        f"{list_url.rsplit('/', 1)[0]}/9999/presents/{present_id}",
        lego.replace(f"/families/{family_id}/", "/families/9999/"),
    ]
    for url in urls:
        assert post(client, f"{url}/{action}").status_code == 404
    signup(client, "nosy")
    assert post(client, f"{lego}/{action}").status_code == 404
    client.cookies.clear()
    assert post(client, f"{lego}/{action}").headers["HX-Redirect"] == "/login"
    assert bought(session) == []


def test_former_member_cannot_undo(client, session, family_id, lego):
    post(client, f"{lego}/buy")
    session.delete(session.get(FamilyMember, (family_id, get_user(session, "andy").id)))
    session.commit()
    assert post(client, f"{lego}/undo").status_code == 404
    assert bought(session) == [("Lego", "andy")]


def test_owner_cannot_tell_what_is_bought(client, session, family_id, list_url, lego):
    list_id, _, present_id = lego.rsplit("/", 3)[1:]
    present = f"/lists/{list_id}/presents/{present_id}"
    paths = ["/", f"/lists/{list_id}", present, f"{present}/edit", f"/families/{family_id}"]
    through_family = [list_url, list_url.rsplit("/lists/", 1)[0]]

    def what_zoe_sees():
        login(client, "zoe")
        pages = [client.get(path, headers=headers) for path in paths + through_family for headers in (HTMX, {})]
        tries = [post(client, f"{lego}/{action}", htmx) for action in ("buy", "undo") for htmx in (True, False)]
        assert [page.status_code for page in pages[-4:] + tries] == [404] * 8
        return [(response.status_code, response.text) for response in pages + tries]

    before = what_zoe_sees()
    login(client, "andy")
    post(client, f"{lego}/buy")
    assert bought(session) == [("Lego", "andy")]
    assert what_zoe_sees() == before
    assert bought(session) == [("Lego", "andy")]


def test_services_leave_the_commit_to_the_caller(session, lego):
    andy = get_user(session, "andy")
    present = session.exec(select(Present).where(Present.name == "Lego")).one()
    mark_bought(session, andy, present)
    assert get_buyers(session, present.present_list) == {present.id: andy}
    assert bought(session) == []

    mark_bought(session, andy, present)
    session.commit()
    undo_purchase(session, andy, present)
    assert bought(session) == [("Lego", "andy")]


def test_service_errors(session, lego):
    andy, bob = get_user(session, "andy"), get_user(session, "bob")
    present = session.exec(select(Present).where(Present.name == "Lego")).one()
    mark_bought(session, andy, present)
    session.commit()
    with pytest.raises(PurchaseNotFound):
        undo_purchase(session, bob, present)
    with pytest.raises(AlreadyBought):
        mark_bought(session, bob, present)
