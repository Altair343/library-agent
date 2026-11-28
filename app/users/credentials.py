from pwdlib import PasswordHash
from pydantic import EmailStr, TypeAdapter, ValidationError

_email_adapter = TypeAdapter(EmailStr)
_password_hasher = PasswordHash.recommended()

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128


def normalize_email(value: str) -> str:
    """Validate an email address and return it in lowercase.

    Args:
        value: Email address to normalize. Leading and trailing whitespace is
            stripped before validation.

    Returns:
        str: The address validated by `EmailStr` and converted to lowercase,
            including the local part before the `@` sign.

    Raises:
        ValueError: If `EmailStr` rejects the supplied address.
    """
    try:
        email = _email_adapter.validate_python(value.strip())
    except ValidationError:
        raise ValueError("The email address is not valid.") from None

    return str(email).lower()


def hash_password(password: str) -> str:
    """Hash a password between 15 and 128 characters long, inclusive.

    Args:
        password: Plaintext password. Spaces are part of the password and count
            toward its length.

    Returns:
        str: A hash generated with the recommended `pwdlib` settings. It can be
            stored and later passed to `verify_password`.

    Raises:
        ValueError: If the password is shorter than `MIN_PASSWORD_LENGTH` or
            longer than `MAX_PASSWORD_LENGTH`.
    """
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            "The password must be between "
            f"{MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH} characters long."
        )

    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check whether a password matches a stored hash.

    Args:
        password: Plaintext password to verify. The verifier receives it directly,
            without applying the length limits enforced by `hash_password`.
        password_hash: Stored hash against which to verify the password.

    Returns:
        bool: `True` if the password matches the hash, or `False` if verification
            completes and the password is incorrect.

    Raises:
        pwdlib.exceptions.UnknownHashError: If the configured verifier does not
            recognize the hash format.
    """
    return _password_hasher.verify(password, password_hash)
