"""Migrate the local installation with its owner, then grant the runtime role DML."""

import os

import psycopg
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import get_settings


def main() -> None:
    url = make_url(get_settings().database_url)
    password = os.environ["S4P_APP_PASSWORD"]
    if url.database != "s4p" or url.username != "s4p_owner":
        raise ValueError("La instalación local requiere la base s4p y el rol s4p_owner")
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn) as conn:
        # Cover concurrent launches through migration, privilege setup and commit.
        conn.execute("SELECT pg_advisory_xact_lock(812003416)")
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 's4p_app'").fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE ROLE s4p_app LOGIN PASSWORD {}").format(sql.Literal(password)))
        else:
            # A restored installation must use its original runtime credentials.
            runtime_dsn = url.set(drivername="postgresql", username="s4p_app", password=password)
            with psycopg.connect(runtime_dsn.render_as_string(hide_password=False)):
                pass
        command.upgrade(Config("alembic.ini"), "head")
        conn.execute("GRANT CONNECT ON DATABASE s4p TO s4p_app")
        conn.execute("GRANT USAGE ON SCHEMA public TO s4p_app")
        conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO s4p_app")
        conn.execute("REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM s4p_app")
        conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO s4p_app")


if __name__ == "__main__":
    main()
