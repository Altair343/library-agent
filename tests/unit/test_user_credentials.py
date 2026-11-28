import pytest

from app.users.credentials import (
    hash_password,
    normalize_email,
    verify_password,
)


def test_email_normalization() -> None:
    """Verifica que se eliminan los espacios exteriores y se normaliza el correo.

    Comprueba que `"  DEMO@EXAMPLE.COM  "` se convierte en
    `"demo@example.com"`, con el nombre de usuario y el dominio en minúsculas.
    """
    assert normalize_email("  DEMO@EXAMPLE.COM  ") == "demo@example.com"


def test_invalid_email_is_rejected() -> None:
    """Verifica que `normalize_email` rechaza una dirección mal formada.

    Comprueba que `"not-an-email"` produce un `ValueError` cuyo mensaje
    contiene la palabra `email`.
    """
    with pytest.raises(ValueError, match="email"):
        normalize_email("not-an-email")


def test_password_hash_uses_random_salt_and_verifies() -> None:
    """Verifica que una misma contraseña produce dos hashes distintos y verificables.

    Comprueba que el primer hash tiene el prefijo `$argon2id$` y que generar
    otro hash de la misma contraseña produce un valor diferente. La contraseña
    original debe verificarse con ambos hashes y una contraseña incorrecta
    debe devolver `False` al verificarse con el primero.
    """
    password = "Una frase larga para pruebas 2026"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash.startswith("$argon2id$")
    assert first_hash != second_hash
    assert verify_password(password, first_hash)
    assert verify_password(password, second_hash)
    assert not verify_password("Otra contraseña incorrecta", first_hash)


def test_password_spaces_are_preserved() -> None:
    """Verifica que los espacios iniciales y finales forman parte de la contraseña.

    Comprueba que la contraseña original coincide con el hash almacenado y que
    la verificación devuelve `False` al quitar esos espacios con `strip()`.
    """
    password = "  A phrase with significant spaces  "
    stored_hash = hash_password(password)

    assert verify_password(password, stored_hash)
    assert not verify_password(password.strip(), stored_hash)


@pytest.mark.parametrize("password", ["x" * 14, "x" * 129])
def test_password_length_limits(password: str) -> None:
    """Verifica el rechazo de contraseñas justo fuera del rango de 15 a 128 caracteres.

    Comprueba que cada caso produce un `ValueError` cuyo mensaje contiene
    el texto `15 and 128`.

    Args:
        password: Cadena de 14 o 129 caracteres, según el caso parametrizado.
    """
    with pytest.raises(ValueError, match="15 and 128"):
        hash_password(password)
