import logging
import secrets
from uuid import UUID

from anyio import CapacityLimiter, to_thread
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from sqlalchemy import select

from app.auth.schemas import LoginAccount
from app.core.exceptions import InvalidCredentialsError
from app.db.session import Database
from app.users.credentials import (
    hash_password,
    normalize_email,
    verify_password,
)
from app.users.models import User

logger = logging.getLogger(__name__)


class AuthService:
    """Authenticate users by email and password.

    Look up the account, close the database session, and verify the password
    in a worker thread. Before accepting the credentials, query the account
    again to confirm that it is still active and that its stored password hash
    matches the one used for verification.
    """

    def __init__(
        self,
        database: Database,
        dummy_hash: str,
    ) -> None:
        self._database = database
        self._dummy_hash = dummy_hash
        self._password_limiter = CapacityLimiter(2)

    @classmethod
    async def create(cls, database: Database) -> "AuthService":
        """Create a service instance with a dummy password hash.

        Generate a random secret and hash it in a worker thread. The service
        reuses this hash to perform password verification even when the email
        lookup finds no matching account.

        Args:
            database: Object that provides database sessions.

        Returns:
            AuthService: The service initialized with the database and the dummy
                password hash.
        """
        dummy_hash = await to_thread.run_sync(
            hash_password,
            secrets.token_urlsafe(32),
        )
        return cls(database, dummy_hash)

    async def _find_account(self, email: str) -> LoginAccount | None:
        """Look up the account details needed to verify credentials by email.

        Args:
            email: Normalized email address to match against `User.email`.

        Returns:
            LoginAccount | None: The account details, including its ID, password
                hash, and active status, or `None` if no account matches the email
                address. The lookup includes inactive accounts.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the database query fails.
        """
        async with self._database.session_factory() as session:
            user = await session.scalar(select(User).where(User.email == email))

            if user is None:
                return None

            return LoginAccount(
                id=user.id,
                password_hash=user.password_hash,
                is_active=user.is_active,
            )

    async def authenticate(self, email: str, password: str) -> UUID:
        """Verify the credentials and return the ID of an active account.

        Normalize the email address and look up the account. If no account matches,
        verify the password against the dummy hash before rejecting the login
        attempt. Password verification runs in a worker thread after the database
        session used for the lookup has closed.

        If the password matches and the account was active at the time of the
        lookup, open a new session to confirm that the account still exists,
        is still active, and has the same password hash.

        Args:
            email: Email address provided for login.
            password: Plaintext password to verify.

        Returns:
            UUID: The authenticated user's ID.

        Raises:
            ValueError: If `normalize_email` rejects the email address.
            InvalidCredentialsError: If the account is missing or inactive, the
                password is incorrect, or the verifier cannot recognize or verify
                the hash. Also raised if the final lookup shows that the account
                was deleted or deactivated, or that its password hash changed.
            sqlalchemy.exc.SQLAlchemyError: If either database query fails.
        """
        normalized_email = normalize_email(email)

        # This query terminates before Argon2 is executed.
        account = await self._find_account(normalized_email)

        stored_hash = account.password_hash if account is not None else self._dummy_hash

        try:
            password_matches = await to_thread.run_sync(
                verify_password,
                password,
                stored_hash,
                limiter=self._password_limiter,
            )
        except (UnknownHashError, HashVerificationError):
            logger.error("Authentication password hash verification failed")
            raise InvalidCredentialsError from None

        if account is None or not password_matches or not account.is_active:
            raise InvalidCredentialsError

        # Verify that the account remains active and that the
        # password has not changed while Argon2 was running.
        async with self._database.session_factory() as session:
            user_id = await session.scalar(
                select(User.id).where(
                    User.id == account.id,
                    User.is_active.is_(True),
                    User.password_hash == account.password_hash,
                )
            )

        if user_id is None:
            raise InvalidCredentialsError

        return user_id
