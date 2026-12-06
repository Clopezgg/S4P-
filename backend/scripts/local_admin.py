"""Interactive first login for the local ERP. The password never goes into Compose."""

from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.repositories.user_repository import count_users
from app.services.bootstrap_service import bootstrap_admin_if_needed


def main() -> None:
    settings = get_settings()
    if settings.app_env != "local":
        raise ValueError("Este comando es exclusivo de la instalación local")
    with SessionLocal() as db:
        # The lock belongs to this connection while bootstrap makes its own commits.
        with SessionLocal() as lock:
            lock.execute(text("SELECT pg_advisory_xact_lock(812003417)"))
            if count_users(db):
                return
            while True:
                try:
                    email = str(TypeAdapter(EmailStr).validate_python(input("Correo del administrador: ").strip()))
                    break
                except ValidationError:
                    print("Introduce un correo válido.")
            while True:
                password = getpass("Contraseña del administrador (mínimo 12 caracteres): ")
                if len(password) >= 12 and password == getpass("Confirma la contraseña: "):
                    break
                print("Revisa la longitud y la confirmación.")
            settings.bootstrap_admin_email = email
            settings.bootstrap_admin_password = password
            try:
                bootstrap_admin_if_needed(db)
            finally:
                settings.bootstrap_admin_password = None


if __name__ == "__main__":
    main()
