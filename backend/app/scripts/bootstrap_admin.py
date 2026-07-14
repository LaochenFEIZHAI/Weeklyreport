import os

from sqlalchemy import select

from app.constants import Role
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import User


def bootstrap_admin(*, reset_password: bool = False) -> dict[str, object]:
    settings = get_settings()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == settings.admin_username))
        created = False
        password_reset = False
        if user is None:
            user = User(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                role=Role.ADMIN,
                is_active=True,
            )
            db.add(user)
            created = True
        else:
            user.role = Role.ADMIN
            user.is_active = True
            if reset_password:
                user.password_hash = hash_password(settings.admin_password)
                password_reset = True
        db.commit()
        return {
            "username": user.username,
            "created": created,
            "password_reset": password_reset,
        }


def main() -> None:
    settings = get_settings()
    reset_password = (
        settings.environment == "local"
        or os.getenv("ADMIN_RESET_PASSWORD", "").lower() in {"1", "true", "yes"}
    )
    result = bootstrap_admin(reset_password=reset_password)
    print(
        "Admin ready: "
        f"username={result['username']}, "
        f"created={result['created']}, "
        f"password_reset={result['password_reset']}"
    )


if __name__ == "__main__":
    main()
