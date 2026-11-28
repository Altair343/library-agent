import argparse
import asyncio
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import Database
from app.users.credentials import hash_password, normalize_email
from app.users.models import User, UserRole


class UserAlreadyExistsError(Exception):
    """Indicate that an account already exists with the given email address."""
    pass


async def persist_user(
    *,
    settings: Settings,
    email: str,
    password_hash: str,
    role: UserRole,
) -> UUID:
    """Create a user and return their UUID after the transaction commits.

    Insert the user with the provided email address, password hash, and role.
    Call `flush()` to obtain the user ID. The transaction commits on successful
    exit from `session.begin()`. The `finally` block releases database resources
    even if the operation fails.

    Args:
        settings: Connection settings for the target database.
        email: Previously normalized email address to store for the account.
        password_hash: Password hash computed before insertion.
        role: Role to assign to the user. The database stores `role.value`.

    Returns:
        UUID: The ID of the newly created user.

    Raises:
        UserAlreadyExistsError: If PostgreSQL reports SQLSTATE `23505` for
            the `uq_users_email` unique constraint.
        IntegrityError: If another integrity violation occurs or the diagnostic
            information is insufficient to attribute it to `uq_users_email`.
        SQLAlchemyError: If the operation fails due to another database error.
    """
    database = Database(settings)

    try:
        async with database.session_factory() as session:
            try:
                async with session.begin():
                    user = User(
                        email=email,
                        password_hash=password_hash,
                        role=role.value,
                    )
                    session.add(user)
                    await session.flush()
                    user_id = user.id

            except IntegrityError as exc:
                sqlstate = getattr(exc.orig, "sqlstate", None)
                diagnostic = getattr(exc.orig, "diag", None)
                constraint = getattr(diagnostic, "constraint_name", None)

                if sqlstate == "23505" and constraint == "uq_users_email":
                    raise UserAlreadyExistsError from None

                raise

        return user_id

    finally:
        await database.close()


def read_password() -> str:
    """Prompt for a password with hidden input and verify its confirmation.

    Treat `GetPassWarning` as an exception to stop reading if the terminal
    cannot hide what the user types.

    Args:
        None.

    Returns:
        str: The password exactly as entered if both entries match.

    Raises:
        GetPassWarning: If the terminal cannot hide the input.
        ValueError: If the password and its confirmation differ.
        EOFError: If input ends before both entries are read.
        KeyboardInterrupt: If the user interrupts input.
    """
    # Prevent getpass from falling back to input that echoes the password.
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)

        password = getpass("Contraseña: ")
        confirmation = getpass("Confirm password:")

    if password != confirmation:
        raise ValueError("The passwords do not match.")

    return password


def main() -> int:
    """Create a user account from the command line.

    Require `--email` and accept an optional `--role`, which defaults to
    `UserRole.CUSTOMER.value`. Normalize the email address and display the
    target database before prompting for the password. Hash the password
    before attempting to save the account.

    On success, print the account UUID, normalized email address, and role.
    Write error messages to standard error.

    Args:
        None. Arguments are read from the command line.

    Returns:
        int: The exit code for the operation:
            0 if the account is created successfully.
            1 if the configuration or input is invalid, the terminal cannot
            hide password input, the email address is already in use, or a
            SQLAlchemy error occurs.
            130 if the operation is interrupted or input ends during the
            password prompt.

    Raises:
        SystemExit: If `argparse` displays help (`--help`, exit code 0)
            or rejects the command-line arguments (exit code 2).
    """
    parser = argparse.ArgumentParser(
        description="Crea una cuenta de LibraryAgent."
    )
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--role",
        choices=[role.value for role in UserRole],
        default=UserRole.CUSTOMER.value,
    )
    args = parser.parse_args()

    try:
        settings = get_settings()
    except ValueError:
        print(
            "The configuration is invalid. Check the LIBRARY_.* variables.",
            file=sys.stderr,
        )
        return 1

    try:
        email = normalize_email(args.email)
        role = UserRole(args.role)

        print(
            "Base de destino: "
            f"{settings.db_host}:{settings.db_port}/{settings.db_name}"
        )

        password = read_password()

        # Argon2 runs before opening the connection and the transaction.
        password_hash = hash_password(password)
        del password

        loop_factory = (
            asyncio.SelectorEventLoop if sys.platform == "win32" else None
        )

        with asyncio.Runner(loop_factory=loop_factory) as runner:
            user_id = runner.run(
                persist_user(
                    settings=settings,
                    email=email,
                    password_hash=password_hash,
                    role=role,
                )
            )

    except GetPassWarning:
        print(
            "Run the command in an interactive terminal " \
            "that allows the password to be hidden.",
            file=sys.stderr,
        )
        return 1

    except (EOFError, KeyboardInterrupt):
        print("\nOperation cancelled.", file=sys.stderr)
        return 130

    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    except UserAlreadyExistsError:
        print("An account with that email already exists.", file=sys.stderr)
        return 1

    except SQLAlchemyError:
        # We do not print the exception: it may contain SQL parameters.
        print(
            "The account could not be created. Check the " \
            "connection and the PostgreSQL migrations.",
            file=sys.stderr,
        )
        return 1

    print(f"Usuario creado: {user_id}")
    print(f"Correo: {email}")
    print(f"Rol: {role.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())