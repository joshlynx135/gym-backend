from services.passwords import PasswordHasher


def make_hasher() -> PasswordHasher:
    return PasswordHasher(n=16, r=1, p=1)


def test_a_hash_verifies_only_the_original_password():
    hasher = make_hasher()
    stored = hasher.hash("correct horse")

    assert hasher.verify("correct horse", stored)
    assert not hasher.verify("correct horse ", stored)
    assert not hasher.verify("Correct horse", stored)


def test_the_same_password_gets_a_different_hash_each_time():
    hasher = make_hasher()

    assert hasher.hash("same password") != hasher.hash("same password")


def test_the_hash_does_not_contain_the_password():
    assert "secret-password" not in make_hasher().hash("secret-password")


def test_missing_or_broken_hashes_never_verify():
    hasher = make_hasher()

    assert not hasher.verify("anything", None)
    assert not hasher.verify("anything", "garbage")
    assert not hasher.verify("anything", "scrypt$16$1$1$not-base64$also-not")


def test_verification_uses_the_cost_stored_in_the_hash():
    stored = PasswordHasher(n=16, r=1, p=1).hash("migrating password")

    assert PasswordHasher(n=32, r=1, p=1).verify("migrating password", stored)
