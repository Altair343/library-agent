from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.auth.tools import create_access_token
from app.core.config import Settings
from app.users.credentials import hash_password
from app.users.models import User, UserRole

TEST_PASSWORD = "BpViz#868BI600000000"


@pytest.fixture
def auth_user_id(clean_database: Engine) -> UUID:
    """Crea un cliente activo en la base de pruebas y devuelve su UUID.

    Registra `customer@example.com` con el rol `UserRole.CUSTOMER` y el hash
    de `TEST_PASSWORD`. La transacción se confirma antes de devolver el UUID,
    de modo que las peticiones a la API puedan consultar la cuenta.

    Args:
        clean_database: Motor de la base de pruebas donde se inserta el usuario.

    Returns:
        UUID: Identificador de la cuenta creada.
    """
    user_id = uuid4()
    password_hash = hash_password(TEST_PASSWORD)

    with Session(clean_database) as session:
        with session.begin():
            session.add(
                User(
                    id=user_id,
                    email="customer@example.com",
                    password_hash=password_hash,
                    role=UserRole.CUSTOMER.value,
                    is_active=True,
                )
            )

    return user_id


def test_login_and_current_user(
    client: TestClient,
    auth_user_id: UUID,
) -> None:
    """Verifica que un cliente puede iniciar sesión y consultar su identidad.

    Envía `CUSTOMER@example.com` aunque la cuenta está registrada en
    minúsculas. Comprueba que el login responde con HTTP 200, el encabezado
    `Cache-Control: no-store`, `token_type` igual a `bearer` y un valor
    positivo de `expires_in`.

    Usa el token recibido para consultar `GET /api/v1/auth/me` y comprueba
    que responde con HTTP 200 y un cuerpo que contiene exactamente el UUID
    de la cuenta y el rol `customer`.

    Args:
        client: Cliente de pruebas de FastAPI.
        auth_user_id: UUID del cliente activo que se espera identificar.
    """
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "CUSTOMER@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"

    payload = login.json()
    assert payload["token_type"] == "bearer"
    assert payload["expires_in"] > 0

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(auth_user_id),
        "role": "customer",
    }


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("customer@example.com", "Incorrect password"),
        ("missing@example.com", TEST_PASSWORD),
    ],
)
def test_login_rejects_invalid_credentials(
    client: TestClient,
    auth_user_id: UUID,
    email: str,
    password: str,
) -> None:
    """Verifica que ambos casos de credenciales inválidas reciben el mismo error.

    Prueba por separado una contraseña incorrecta para la cuenta registrada
    y un correo inexistente con la contraseña de prueba. En ambos casos,
    el login debe responder con HTTP 401 y el cuerpo exacto
    `{"detail": "Invalid email or password"}`.

    Args:
        client: Cliente de pruebas de FastAPI.
        auth_user_id: Fixture que crea la cuenta de referencia antes de
            cada caso. La prueba solo necesita que la cuenta exista.
        email: Correo enviado en el caso parametrizado.
        password: Contraseña enviada en el caso parametrizado.
    """
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


def test_signed_token_for_missing_user_is_rejected(
    client: TestClient,
    test_settings: Settings,
    clean_database: Engine,
) -> None:
    """Verifica que `/api/v1/auth/me` rechaza un token de un usuario inexistente.

    Firma un token de acceso con la configuración de pruebas y un UUID
    sin cuenta asociada. Comprueba que enviarlo como token Bearer al
    endpoint protegido produce HTTP 401.

    Args:
        client: Cliente de pruebas de FastAPI.
        test_settings: Configuración utilizada para firmar el token.
        clean_database: Fixture que prepara la base de datos para el caso.
    """
    token = create_access_token(uuid4(), test_settings)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_disabling_user_rejects_existing_token_and_login(
    client: TestClient,
    test_settings: Settings,
    clean_database: Engine,
    auth_user_id: UUID,
) -> None:
    """Verifica que desactivar una cuenta impide usar su token e iniciar sesión.

    Emite un token mientras la cuenta está activa y después confirma en la
    base de datos el cambio a `is_active=False`. Comprueba que tanto la
    consulta a `/api/v1/auth/me` con el token emitido previamente como un
    nuevo login con las credenciales correctas reciben HTTP 401.

    Args:
        client: Cliente de pruebas de FastAPI.
        test_settings: Configuración utilizada para firmar el token.
        clean_database: Motor utilizado para desactivar la cuenta.
        auth_user_id: UUID de la cuenta que recibe el token y luego se desactiva.
    """
    token = create_access_token(auth_user_id, test_settings)

    with Session(clean_database) as session:
        with session.begin():
            session.execute(
                update(User).where(User.id == auth_user_id).values(is_active=False)
            )

    protected_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert protected_response.status_code == 401

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 401


def test_login_validation_does_not_echo_password(
    client: TestClient,
) -> None:
    """Verifica que el error de validación del login omite la contraseña enviada.

    Envía una contraseña de 129 caracteres, uno más que el máximo admitido.
    Comprueba que la API responde con HTTP 422 y el cuerpo exacto
    `{"detail": "Invalid authentication request"}`. También verifica que
    la contraseña completa está ausente del texto de la respuesta.

    Args:
        client: Cliente de pruebas de FastAPI.
    """
    password = "x" * 129

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer@example.com",
            "password": password,
        },
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid authentication request"}
    assert password not in response.text
