"""Row locking, which SQLite ignores. Runs only when TEST_DATABASE_URL points at Postgres.

Everything happens in a new schema that's dropped afterwards, so existing tables aren't touched.
"""

import os
import time
from concurrent.futures import Future, ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlmodel import Session, SQLModel, create_engine, select, text

from app.models import PresentList, User, UserSession
from app.schema.present import PresentCreate
from app.services.auth import authenticate, create_session, hash_password
from app.services.password_reset import InvalidResetToken, create_reset_token, reset_password
from app.services.presents import (
    PresentExists,
    PresentNotFound,
    add_present_to_list,
    delete_present,
    update_present,
)

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def pg():
    schema = f"hushlst_test_{uuid4().hex}"
    admin = create_engine(URL)
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(URL, connect_args={"options": f"-csearch_path={schema} -clock_timeout=10s"})
    try:
        SQLModel.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


@pytest.fixture
def user_id(pg):
    with Session(pg) as session:
        user = User(
            username="sarah", email="s@example.com", password_hash=hash_password("old-password"), first_name="Sarah"
        )
        session.add(user)
        session.commit()
        return user.id


@pytest.fixture
def pool():
    with ThreadPoolExecutor() as pool:
        yield pool


def make_token(pg, user_id):
    with Session(pg) as session:
        token = create_reset_token(session, session.get(User, user_id))
        session.commit()
        return token


def reset_in_own_session(pg, token, password):
    with Session(pg) as session:
        reset_password(session, token, password)
        session.commit()


def assert_waiting_for_lock(pg, future: Future):
    deadline = time.monotonic() + 5
    with Session(pg) as session:
        while time.monotonic() < deadline:
            waiting = session.exec(text("SELECT count(*) FROM pg_locks WHERE NOT granted")).scalar_one()
            if waiting:
                return
            assert not future.done(), "finished without waiting for the lock"
            session.rollback()
            time.sleep(0.02)
    pytest.fail("never waited for a lock")


def test_same_link_used_twice_at_once(pg, user_id, pool):
    token = make_token(pg, user_id)
    with Session(pg) as first:
        reset_password(first, token, "first-password")
        second = pool.submit(reset_in_own_session, pg, token, "second-password")
        assert_waiting_for_lock(pg, second)
        first.commit()
    with pytest.raises(InvalidResetToken):
        second.result(timeout=10)
    with Session(pg) as session:
        assert authenticate(session, "sarah", "first-password") is not None


def test_two_links_for_one_user_at_once(pg, user_id, pool):
    token, other_token = make_token(pg, user_id), make_token(pg, user_id)
    with Session(pg) as first:
        reset_password(first, token, "first-password")
        second = pool.submit(reset_in_own_session, pg, other_token, "second-password")
        assert_waiting_for_lock(pg, second)
        first.commit()
    with pytest.raises(InvalidResetToken):
        second.result(timeout=10)


def test_login_waits_for_a_reset_then_refuses_the_old_password(pg, user_id, pool):
    token = make_token(pg, user_id)

    def login():
        with Session(pg) as session:
            return authenticate(session, "sarah", "old-password") is not None

    with Session(pg) as resetting:
        reset_password(resetting, token, "new-password")
        logged_in = pool.submit(login)
        assert_waiting_for_lock(pg, logged_in)
        resetting.commit()
    assert logged_in.result(timeout=10) is False


def test_reset_waits_for_a_login_then_ends_its_session(pg, user_id, pool):
    token = make_token(pg, user_id)
    with Session(pg) as logging_in:
        create_session(logging_in, authenticate(logging_in, "sarah", "old-password"))
        logging_in.flush()
        resetting = pool.submit(reset_in_own_session, pg, token, "new-password")
        assert_waiting_for_lock(pg, resetting)
        logging_in.commit()
    resetting.result(timeout=10)
    with Session(pg) as session:
        assert session.exec(select(UserSession)).all() == []


def test_same_present_added_twice_at_once(pg, user_id, pool):
    with Session(pg) as session:
        present_list = PresentList(owner_id=user_id, name="Birthday")
        session.add(present_list)
        session.commit()
        list_id = present_list.id

    def add(session, name):
        add_present_to_list(session, session.get(User, user_id), list_id, PresentCreate(name=name))

    def add_in_own_session():
        with Session(pg) as session:
            add(session, "LEGO")
            session.commit()

    with Session(pg) as first:
        add(first, "Lego")
        second = pool.submit(add_in_own_session)
        assert_waiting_for_lock(pg, second)
        first.commit()
    with pytest.raises(PresentExists):
        second.result(timeout=10)


def test_rename_waits_for_an_add_then_sees_its_name(pg, user_id, pool):
    with Session(pg) as session:
        present_list = PresentList(owner_id=user_id, name="Birthday")
        session.add(present_list)
        session.flush()
        list_id = present_list.id
        present_id = add_present_to_list(session, session.get(User, user_id), list_id, PresentCreate(name="Socks")).id
        session.commit()

    def rename_in_own_session():
        with Session(pg) as session:
            update_present(session, session.get(User, user_id), list_id, present_id, PresentCreate(name="LEGO"))
            session.commit()

    with Session(pg) as first:
        add_present_to_list(first, first.get(User, user_id), list_id, PresentCreate(name="Lego"))
        second = pool.submit(rename_in_own_session)
        assert_waiting_for_lock(pg, second)
        first.commit()
    with pytest.raises(PresentExists):
        second.result(timeout=10)


@pytest.mark.parametrize("second_action", ["delete", "edit"])
def test_delete_or_edit_waits_for_a_delete_then_finds_nothing(pg, user_id, pool, second_action):
    with Session(pg) as session:
        present_list = PresentList(owner_id=user_id, name="Birthday")
        session.add(present_list)
        session.flush()
        list_id = present_list.id
        present_id = add_present_to_list(session, session.get(User, user_id), list_id, PresentCreate(name="Lego")).id
        session.commit()

    def act_in_own_session():
        with Session(pg) as session:
            user = session.get(User, user_id)
            if second_action == "delete":
                delete_present(session, user, list_id, present_id)
            else:
                update_present(session, user, list_id, present_id, PresentCreate(name="Socks"))
            session.commit()

    with Session(pg) as first:
        delete_present(first, first.get(User, user_id), list_id, present_id)
        second = pool.submit(act_in_own_session)
        assert_waiting_for_lock(pg, second)
        first.commit()
    with pytest.raises(PresentNotFound):
        second.result(timeout=10)
