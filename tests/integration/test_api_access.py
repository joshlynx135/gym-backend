import base64

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from main import create_app
from services.passwords import PasswordHasher

BOSS = ("boss", "boss-password")


@pytest.fixture
def api(engine, database_url, clean_tables):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM users"))
    app = create_app(
        database_url,
        hasher=PasswordHasher(n=16, r=1, p=1),
        admin_login=BOSS[0],
        admin_password=BOSS[1],
    )
    with TestClient(app) as client:
        yield client


def signup(api, login):
    password = f"{login}-password"
    response = api.post("/api/auth/register", json={"login": login, "password": password})
    assert response.status_code == 201, response.text
    return response.json()["id"], (login, password)


def create_member(api, auth, name="Vera", member_type="BASIC"):
    response = api.post("/api/members", json={"name": name, "type": member_type}, auth=auth)
    assert response.status_code == 201, response.text
    return response.json()


def create_class(api, name="Yoga", capacity=5):
    response = api.post("/api/classes", json={"name": name, "max_capacity": capacity}, auth=BOSS)
    assert response.status_code == 201, response.text
    return response.json()


def create_trainer(api, name="Anna"):
    response = api.post("/api/trainers", json={"name": name}, auth=BOSS)
    assert response.status_code == 201, response.text
    return response.json()


def book(api, auth, class_id, member_id):
    return api.post(f"/api/classes/{class_id}/bookings", json={"member_id": member_id}, auth=auth)


PROTECTED = [
    ("GET", "/api/auth/me"),
    ("GET", "/api/members"),
    ("POST", "/api/members"),
    ("GET", "/api/members/m-1"),
    ("PUT", "/api/members/m-1"),
    ("DELETE", "/api/members/m-1"),
    ("GET", "/api/classes"),
    ("POST", "/api/classes"),
    ("GET", "/api/classes/c-1"),
    ("PUT", "/api/classes/c-1"),
    ("DELETE", "/api/classes/c-1"),
    ("PUT", "/api/classes/c-1/trainer"),
    ("DELETE", "/api/classes/c-1/trainer"),
    ("POST", "/api/classes/c-1/bookings"),
    ("DELETE", "/api/classes/c-1/bookings/m-1"),
    ("POST", "/api/bookings/transfer"),
    ("GET", "/api/trainers"),
    ("POST", "/api/trainers"),
    ("GET", "/api/trainers/t-1"),
    ("PUT", "/api/trainers/t-1"),
    ("DELETE", "/api/trainers/t-1"),
    ("GET", "/api/users"),
    ("GET", "/api/users/u-1"),
    ("PUT", "/api/users/u-1/role"),
    ("DELETE", "/api/users/u-1"),
    ("POST", "/api/users/u-1/reassign-members"),
]


@pytest.mark.parametrize("method, path", PROTECTED)
def test_every_protected_endpoint_requires_credentials(api, method, path):
    body = {} if method in ("POST", "PUT") else None

    response = api.request(method, path, json=body)

    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Basic")
    assert response.json() == {"error": "Authentication is required."}


@pytest.mark.parametrize(
    "authorization",
    [
        "Bearer abc",
        "Basic",
        "Basic !!!not-base64!!!",
        "Basic " + base64.b64encode(b"no-colon-here").decode(),
        "Basic " + base64.b64encode(b"\xff\xfe:password").decode(),
    ],
)
def test_malformed_credentials_are_rejected(api, authorization):
    response = api.get("/api/members", headers={"Authorization": authorization})

    assert response.status_code == 401


def test_an_unknown_login_and_a_wrong_password_get_the_same_answer(api):
    signup(api, "alice")

    unknown = api.get("/api/members", auth=("nobody", "whatever-password"))
    wrong = api.get("/api/members", auth=("alice", "wrong-password-1"))

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


def test_registration_creates_a_regular_user_and_never_returns_secrets(api):
    response = api.post("/api/auth/register", json={"login": "Alice", "password": "alice-password"})

    assert response.status_code == 201
    body = response.json()
    assert (body["login"], body["role"]) == ("alice", "USER")
    assert set(body) == {"id", "login", "role"}
    assert "alice-password" not in response.text
    assert "scrypt" not in response.text


@pytest.mark.parametrize("login", ["alice", "ALICE"])
def test_a_login_can_be_registered_only_once(api, login):
    signup(api, "alice")

    response = api.post("/api/auth/register", json={"login": login, "password": "another-password"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"login": "ab", "password": "long-enough-password"},
        {"login": "has space", "password": "long-enough-password"},
        {"login": "alice", "password": "short"},
        {"login": "alice"},
        {"password": "long-enough-password"},
        {"login": 5, "password": "long-enough-password"},
    ],
)
def test_invalid_registrations_are_rejected_and_create_nothing(api, payload):
    response = api.post("/api/auth/register", json=payload)

    assert response.status_code == 400
    assert "error" in response.json()
    assert [user["login"] for user in api.get("/api/users", auth=BOSS).json()] == ["boss"]


def test_passwords_with_non_ascii_characters_work(api):
    password = "пароль-для-входа"
    api.post("/api/auth/register", json={"login": "alice", "password": password})

    assert api.get("/api/auth/me", auth=("alice", password)).status_code == 200


def test_the_account_endpoint_describes_the_caller(api):
    alice_id, alice = signup(api, "alice")

    assert api.get("/api/auth/me", auth=alice).json() == {"id": alice_id, "login": "alice", "role": "USER"}
    assert api.get("/api/auth/me", auth=BOSS).json()["role"] == "ADMIN"


def test_users_work_only_with_their_own_members(api):
    alice_id, alice = signup(api, "alice")
    _, bob = signup(api, "bob")
    vera = create_member(api, alice)

    denied = api.get(f"/api/members/{vera['id']}", auth=bob)

    assert vera["owner_id"] == alice_id
    assert api.get(f"/api/members/{vera['id']}", auth=alice).status_code == 200
    assert denied.status_code == 403
    assert denied.json() == {"error": "This member belongs to another user."}
    assert api.get("/api/members", auth=bob).json() == []
    assert [m["id"] for m in api.get("/api/members", auth=alice).json()] == [vera["id"]]
    assert [m["id"] for m in api.get("/api/members", auth=BOSS).json()] == [vera["id"]]


def test_denied_member_operations_change_nothing(api):
    _, alice = signup(api, "alice")
    bob_id, bob = signup(api, "bob")
    vera = create_member(api, alice)
    workout = create_class(api)
    url = f"/api/members/{vera['id']}"

    attempts = [
        api.put(url, json={"name": "Hacked"}, auth=bob),
        api.put(url, json={"type": "PREMIUM"}, auth=bob),
        api.put(url, json={"owner_id": bob_id}, auth=bob),
        api.delete(url, auth=bob),
        book(api, bob, workout["id"], vera["id"]),
        api.get("/api/members", params={"owner_id": vera["owner_id"]}, auth=bob),
    ]

    assert [response.status_code for response in attempts] == [403] * 6
    assert api.get(url, auth=alice).json() == vera
    assert api.get(f"/api/classes/{workout['id']}", auth=alice).json()["enrolled"] == 0


def test_only_admins_create_members_for_other_users(api):
    _, alice = signup(api, "alice")
    bob_id, bob = signup(api, "bob")
    payload = {"name": "Vera", "type": "BASIC", "owner_id": bob_id}

    denied = api.post("/api/members", json=payload, auth=alice)
    allowed = api.post("/api/members", json=payload, auth=BOSS)
    unknown_owner = api.post("/api/members", json={**payload, "owner_id": "u-nobody"}, auth=BOSS)

    assert denied.status_code == 403
    assert allowed.status_code == 201
    assert allowed.json()["owner_id"] == bob_id
    assert unknown_owner.status_code == 404
    assert api.get("/api/members", auth=alice).json() == []
    assert len(api.get("/api/members", auth=bob).json()) == 1


def test_an_admin_can_give_a_member_to_another_user(api):
    _, alice = signup(api, "alice")
    bob_id, bob = signup(api, "bob")
    vera = create_member(api, alice)

    response = api.put(f"/api/members/{vera['id']}", json={"owner_id": bob_id}, auth=BOSS)

    assert response.status_code == 200
    assert api.get(f"/api/members/{vera['id']}", auth=bob).status_code == 200
    assert api.get(f"/api/members/{vera['id']}", auth=alice).status_code == 403


CATALOG_WRITES = [
    ("POST", "/api/classes", {"name": "Hacked", "max_capacity": 5}),
    ("PUT", "/api/classes/{class_id}", {"name": "Hacked"}),
    ("DELETE", "/api/classes/{class_id}", None),
    ("POST", "/api/trainers", {"name": "Hacked"}),
    ("PUT", "/api/trainers/{trainer_id}", {"name": "Hacked"}),
    ("DELETE", "/api/trainers/{trainer_id}", None),
    ("PUT", "/api/classes/{class_id}/trainer", {"trainer_id": "{trainer_id}"}),
    ("DELETE", "/api/classes/{class_id}/trainer", None),
]


def catalog(api):
    return api.get("/api/classes", auth=BOSS).json(), api.get("/api/trainers", auth=BOSS).json()


@pytest.mark.parametrize("method, path, body", CATALOG_WRITES)
def test_users_cannot_change_the_catalog(api, method, path, body):
    _, alice = signup(api, "alice")
    trainer = create_trainer(api)
    workout = api.post(
        "/api/classes",
        json={"name": "Yoga", "max_capacity": 5, "trainer_id": trainer["id"]},
        auth=BOSS,
    ).json()
    ids = {"class_id": workout["id"], "trainer_id": trainer["id"]}
    before = catalog(api)
    payload = (
        {key: value.format(**ids) if isinstance(value, str) else value for key, value in body.items()} if body else None
    )

    response = api.request(method, path.format(**ids), json=payload, auth=alice)

    assert response.status_code == 403
    assert catalog(api) == before


def test_users_can_read_the_catalog_and_admins_can_change_it(api):
    _, alice = signup(api, "alice")
    trainer = create_trainer(api)
    workout = create_class(api)

    assert api.get("/api/classes", auth=alice).status_code == 200
    assert api.get(f"/api/classes/{workout['id']}", auth=alice).status_code == 200
    assert api.get("/api/trainers", auth=alice).status_code == 200
    assert api.get(f"/api/trainers/{trainer['id']}", auth=alice).status_code == 200
    assigned = api.put(f"/api/classes/{workout['id']}/trainer", json={"trainer_id": trainer["id"]}, auth=BOSS)
    assert assigned.json()["trainer_id"] == trainer["id"]


def test_a_user_books_transfers_and_cancels_their_own_member(api):
    _, alice = signup(api, "alice")
    vera = create_member(api, alice)
    source = create_class(api, "Source")
    target = create_class(api, "Target")

    booked = book(api, alice, source["id"], vera["id"])
    moved = api.post(
        "/api/bookings/transfer",
        json={"member_id": vera["id"], "from_class_id": source["id"], "to_class_id": target["id"]},
        auth=alice,
    )
    cancelled = api.delete(f"/api/classes/{target['id']}/bookings/{vera['id']}", auth=alice)

    assert booked.status_code == 201
    assert moved.status_code == 200
    assert (moved.json()["from_class"]["enrolled"], moved.json()["to_class"]["enrolled"]) == (0, 1)
    assert cancelled.status_code == 200
    assert cancelled.json()["class"]["enrolled"] == 0


def test_a_denied_transfer_or_cancellation_changes_nothing(api):
    _, alice = signup(api, "alice")
    _, bob = signup(api, "bob")
    vera = create_member(api, alice)
    source = create_class(api, "Source")
    target = create_class(api, "Target")
    book(api, alice, source["id"], vera["id"])

    transfer = api.post(
        "/api/bookings/transfer",
        json={"member_id": vera["id"], "from_class_id": source["id"], "to_class_id": target["id"]},
        auth=bob,
    )
    cancel = api.delete(f"/api/classes/{source['id']}/bookings/{vera['id']}", auth=bob)

    assert (transfer.status_code, cancel.status_code) == (403, 403)
    assert api.get(f"/api/classes/{source['id']}", auth=alice).json()["enrolled"] == 1
    assert api.get(f"/api/classes/{target['id']}", auth=alice).json()["enrolled"] == 0


def test_class_details_show_each_user_only_their_own_members(api):
    _, alice = signup(api, "alice")
    _, bob = signup(api, "bob")
    trainer = create_trainer(api)
    workout = api.post(
        "/api/classes",
        json={"name": "Yoga", "max_capacity": 5, "trainer_id": trainer["id"]},
        auth=BOSS,
    ).json()
    vera = create_member(api, alice)
    sam = create_member(api, bob, "Sam")
    book(api, alice, workout["id"], vera["id"])
    book(api, bob, workout["id"], sam["id"])

    for_alice = api.get("/api/classes", params={"include": "details"}, auth=alice).json()[0]
    for_admin = api.get("/api/classes", params={"include": "details"}, auth=BOSS).json()[0]

    assert [m["id"] for m in for_alice["members"]] == [vera["id"]]
    assert for_alice["enrolled"] == 2
    assert for_alice["trainer"]["name"] == "Anna"
    assert {m["id"] for m in for_admin["members"]} == {vera["id"], sam["id"]}


def test_ordinary_users_cannot_use_the_user_administration(api):
    alice_id, alice = signup(api, "alice")
    bob_id, _ = signup(api, "bob")

    attempts = [
        api.get("/api/users", auth=alice),
        api.get(f"/api/users/{bob_id}", auth=alice),
        api.put(f"/api/users/{alice_id}/role", json={"role": "ADMIN"}, auth=alice),
        api.delete(f"/api/users/{bob_id}", auth=alice),
        api.post(f"/api/users/{bob_id}/reassign-members", json={"to_user_id": alice_id}, auth=alice),
    ]

    assert [response.status_code for response in attempts] == [403] * 5
    roles = {user["login"]: user["role"] for user in api.get("/api/users", auth=BOSS).json()}
    assert roles == {"boss": "ADMIN", "alice": "USER", "bob": "USER"}


def test_an_admin_sees_accounts_but_never_password_hashes(api):
    signup(api, "alice")

    response = api.get("/api/users", auth=BOSS)

    assert response.status_code == 200
    assert {user["login"] for user in response.json()} == {"boss", "alice"}
    assert all(set(user) == {"id", "login", "role"} for user in response.json())
    assert "scrypt" not in response.text


def test_promotion_and_demotion_take_effect_immediately(api):
    alice_id, alice = signup(api, "alice")
    new_class = {"name": "Yoga", "max_capacity": 5}

    before = api.post("/api/classes", json=new_class, auth=alice)
    promoted = api.put(f"/api/users/{alice_id}/role", json={"role": "admin"}, auth=BOSS)
    as_admin = api.post("/api/classes", json=new_class, auth=alice)
    demoted = api.put(f"/api/users/{alice_id}/role", json={"role": "USER"}, auth=BOSS)
    after = api.post("/api/classes", json={"name": "Boxing", "max_capacity": 5}, auth=alice)

    assert before.status_code == 403
    assert promoted.status_code == 200 and promoted.json()["role"] == "ADMIN"
    assert as_admin.status_code == 201
    assert demoted.status_code == 200
    assert after.status_code == 403


def test_the_last_administrator_is_protected(api):
    boss_id = api.get("/api/auth/me", auth=BOSS).json()["id"]

    demote = api.put(f"/api/users/{boss_id}/role", json={"role": "USER"}, auth=BOSS)
    delete = api.delete(f"/api/users/{boss_id}", auth=BOSS)

    assert (demote.status_code, delete.status_code) == (409, 409)
    assert api.get("/api/auth/me", auth=BOSS).json()["role"] == "ADMIN"


def test_an_unknown_role_is_rejected(api):
    alice_id, _ = signup(api, "alice")

    response = api.put(f"/api/users/{alice_id}/role", json={"role": "SUPERUSER"}, auth=BOSS)

    assert response.status_code == 400
    assert api.get(f"/api/users/{alice_id}", auth=BOSS).json()["role"] == "USER"


def test_a_user_with_members_is_deleted_only_after_the_members_move(api):
    alice_id, alice = signup(api, "alice")
    bob_id, bob = signup(api, "bob")
    vera = create_member(api, alice)

    refused = api.delete(f"/api/users/{alice_id}", auth=BOSS)
    moved = api.post(f"/api/users/{alice_id}/reassign-members", json={"to_user_id": bob_id}, auth=BOSS)
    deleted = api.delete(f"/api/users/{alice_id}", auth=BOSS)

    assert refused.status_code == 409
    assert (moved.status_code, moved.json()) == (200, {"moved": 1})
    assert deleted.status_code == 200
    assert [m["id"] for m in api.get("/api/members", auth=bob).json()] == [vera["id"]]
    assert api.get("/api/members", auth=alice).status_code == 401


def test_members_from_before_the_upgrade_stay_available_through_an_admin(api, engine):
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO users (id, login, password_hash, role) VALUES ('u-legacy', 'legacy', NULL, 'USER')")
        )
        connection.execute(
            text("INSERT INTO members (id, name, type, owner_id) VALUES ('m-old', 'Old member', 'PREMIUM', 'u-legacy')")
        )
    alice_id, alice = signup(api, "alice")
    workout = create_class(api)

    assert api.get("/api/members", auth=alice).json() == []
    assert api.get("/api/members/m-old", auth=alice).status_code == 403
    assert api.get("/api/members/m-old", auth=BOSS).json()["name"] == "Old member"
    for password in ("", "legacy", "password"):
        assert api.get("/api/auth/me", auth=("legacy", password)).status_code == 401

    moved = api.post("/api/users/u-legacy/reassign-members", json={"to_user_id": alice_id}, auth=BOSS)

    assert moved.json() == {"moved": 1}
    assert api.get("/api/members/m-old", auth=alice).json()["name"] == "Old member"
    assert book(api, alice, workout["id"], "m-old").status_code == 201
