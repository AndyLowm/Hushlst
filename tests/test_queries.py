"""How many queries each click makes, so fragments don't start fetching data they don't show.

If one of these fails, check whether the screen really needs the extra query before raising the number.
Every count includes 2 for checking who's logged in.
"""

import pytest
from sqlalchemy import event
from sqlmodel import select

from app.models import Family, FamilyMember, Present, PresentList, User

HTMX = {"HX-Request": "true"}


@pytest.fixture
def ids(client, session):
    """Zoe and Andy share a family and have 3 lists of 3 presents each. Andy is logged in."""
    for username in ["zoe", "andy"]:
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
    zoe, andy = session.exec(select(User.id).order_by(User.id)).all()
    family = Family(name="Lowmans", owner_id=zoe)
    session.add(family)
    session.flush()
    ids = {"family": family.id, "zoe": zoe}
    for owner in (zoe, andy):
        session.add(FamilyMember(family_id=family.id, user_id=owner))
        for n in range(3):
            present_list = PresentList(owner_id=owner, name=f"List {n}")
            session.add(present_list)
            session.flush()
            presents = [Present(present_list_id=present_list.id, name=f"Present {m}") for m in range(3)]
            session.add_all(presents)
            session.flush()
        ids["zoes_list" if owner == zoe else "list"] = present_list.id
        ids["zoes_present" if owner == zoe else "present"] = presents[0].id
    session.commit()
    return ids


@pytest.fixture
def count_queries(engine, client, ids):
    def count(path, headers=HTMX):
        statements = []

        def record(conn, cursor, sql, *args):
            statements.append(sql)

        event.listen(engine, "before_cursor_execute", record)
        response = client.get(path.format(**ids), headers=headers)
        event.remove(engine, "before_cursor_execute", record)
        assert response.status_code == 200
        return len(statements)

    return count


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/lists/{list}", 4),
        ("/add_present/{list}", 3),
        ("/lists/{list}/presents/{present}", 4),
        ("/lists/{list}/presents/{present}/edit", 4),
        ("/families", 3),
        ("/create_family", 2),
        ("/families/{family}", 4),
        ("/families/{family}/members/{zoe}", 5),
        ("/families/{family}/members/{zoe}/lists/{zoes_list}", 7),
    ],
)
def test_queries_per_click(count_queries, path, expected):
    assert count_queries(path) == expected


def test_admin_screen_counts_everything_in_one_query(session, count_queries):
    andy = session.exec(select(User).where(User.username == "andy")).one()
    andy.is_admin = True
    session.commit()
    assert count_queries("/admin", headers={}) == 3


def test_home_page_queries_do_not_grow_with_lists(client, count_queries):
    assert count_queries("/", headers={}) == 4
    for n in range(5):
        client.post("/lists", data={"name": f"Extra {n}"})
    assert count_queries("/", headers={}) == 4
