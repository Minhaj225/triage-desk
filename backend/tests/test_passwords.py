from app.services.passwords import hash_password, verify_against_dummy, verify_password


def test_hash_is_salted_and_verifiable() -> None:
    first = hash_password("correct-horse-battery-staple")
    second = hash_password("correct-horse-battery-staple")

    assert first != second
    assert first.startswith("$argon2")
    assert verify_password("correct-horse-battery-staple", first)
    assert not verify_password("wrong-password", first)


def test_invalid_hash_is_rejected_without_raising() -> None:
    assert not verify_password("anything", "not-a-hash")
    assert not verify_password("anything", "")


def test_dummy_verification_does_not_raise() -> None:
    verify_against_dummy("anything")
