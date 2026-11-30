import pytest

from app.users.credentials import (
    hash_password,
    normalize_email,
    verify_password,
)


def test_email_normalization() -> None:
    """Verify that email normalization trims surrounding spaces
    and lowercases the address.

    Check that `"  DEMO@EXAMPLE.COM  "` becomes `"demo@example.com"`,
    with both the local part and the domain in lowercase.
    """
    assert normalize_email("  DEMO@EXAMPLE.COM  ") == "demo@example.com"


def test_invalid_email_is_rejected() -> None:
    """Verify that `normalize_email` rejects a malformed email address.

    Check that passing `"not-an-email"` raises a `ValueError` whose message
    contains the word `email`.
    """
    with pytest.raises(ValueError, match="email"):
        normalize_email("not-an-email")


def test_password_hash_uses_random_salt_and_verifies() -> None:
    """Verify that the same password produces two distinct, verifiable hashes.

    Check that the first hash starts with `$argon2id$` and that hashing the
    same password again produces a different value. Verify that the original
    password matches both hashes and that checking an incorrect password
    against the first hash returns `False`.
    """
    password = "A long phrase for testing 2026"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash.startswith("$argon2id$")
    assert first_hash != second_hash
    assert verify_password(password, first_hash)
    assert verify_password(password, second_hash)
    assert not verify_password("Another incorrect password", first_hash)


def test_password_spaces_are_preserved() -> None:
    """Verify that leading and trailing spaces are part of the password.

    Check that the original password matches the stored hash and that
    verification returns `False` after `strip()` removes those spaces.
    """
    password = "  A phrase with significant spaces  "
    stored_hash = hash_password(password)

    assert verify_password(password, stored_hash)
    assert not verify_password(password.strip(), stored_hash)


@pytest.mark.parametrize("password", ["x" * 14, "x" * 129])
def test_password_length_limits(password: str) -> None:
    """Verify that passwords just outside the 15–128 character range are rejected.

    Check that each case raises a `ValueError` whose message contains
    the text `15 and 128`.

    Args:
        password: A string of 14 or 129 characters, depending on the
            parameterized test case.
    """
    with pytest.raises(ValueError, match="15 and 128"):
        hash_password(password)
