"""Security gates for one-way clone; no production connection in unit tests."""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pg16_to_aiven_pg17.py"
spec = importlib.util.spec_from_file_location("s4p_pg17_clone", SCRIPT)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
SOURCE = (
    "postgresql+psycopg://ops:secret@"
    "dpg-dbh8j41srm7s73f3u1b0-a.internal:5432/s4p_postgres_staging"
)
TARGET = "postgresql://user:password@pg-service.aivencloud.com:12345/defaultdb?sslmode=verify-full"


def test_rejects_any_other_source_and_destination():
    src, dst = module.parse_connection(SOURCE), module.parse_connection(TARGET)
    module.validate_endpoints(src, dst, "pg-service.aivencloud.com")
    assert src.database == "s4p_postgres_staging"
    assert dst.sslmode == "verify-full"


@pytest.mark.parametrize("target", [
    "postgresql://u:p@pg-service.aivencloud.com/defaultdb?sslmode=require",
    "postgresql://u:p@pg-service.aivencloud.com.evil/defaultdb?sslmode=verify-full",
    "postgresql://u:p@pg-service.aivencloud.com/production?sslmode=verify-full",
])
def test_rejects_unexpected_aiven_target(target):
    with pytest.raises(RuntimeError):
        module.validate_endpoints(
            module.parse_connection(SOURCE),
            module.parse_connection(target), "pg-service.aivencloud.com",
        )


def test_rejects_untrusted_source():
    with pytest.raises(RuntimeError):
        module.validate_endpoints(
            module.parse_connection("postgresql://u:p@localhost/s4p_restore_test"),
            module.parse_connection(TARGET), "pg-service.aivencloud.com",
        )


@pytest.mark.parametrize("host", [
    "dpg-dbh8j41srm7s73f3u1b0-a.attacker.example",
    "dpg-dbh8j41srm7s73f3u1b0-a.virginia-postgres.render.com",
    "dpg-dbh8j41srm7s73f3u1b0-attack.internal",
])
def test_rejects_lookalike_and_public_source_hosts(host):
    source = module.parse_connection(
        f"postgresql://ops:secret@{host}:5432/s4p_postgres_staging"
    )
    with pytest.raises(RuntimeError, match="Unrecognized Render"):
        module.validate_endpoints(
            source, module.parse_connection(TARGET), "pg-service.aivencloud.com",
        )


def test_accepts_verified_private_render_host():
    source = module.parse_connection(
        "postgresql://ops:secret@dpg-dbh8j41srm7s73f3u1b0-a:5432/s4p_postgres_staging"
    )
    module.validate_endpoints(
        source, module.parse_connection(TARGET), "pg-service.aivencloud.com",
    )


def test_requires_real_ca_file(tmp_path):
    with pytest.raises(RuntimeError, match="CA certificate"):
        module.pg_environment(module.parse_connection(TARGET), ca_file=str(tmp_path / "missing.pem"))


def test_pg_dump_source_environment_read_only():
    env = module.pg_environment(module.parse_connection(SOURCE), source=True)
    assert env["PGOPTIONS"] == "-c default_transaction_read_only=on"
    assert env["PGDATABASE"] == "s4p_postgres_staging"


def test_recovery_probe_requires_protected_configuration(monkeypatch):
    monkeypatch.delenv("S4P_AIVEN_RECOVERY_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="MissingAivenRecoveryConfiguration"):
        module.check_recovery_target()


@pytest.mark.parametrize("database, sslmode, accepted", [
    ("defaultdb", "verify-full", False),
    ("s4p_recovery", "require", False),
    ("s4p_recovery", "verify-full", True),
])
def test_recovery_probe_only_accepts_verified_dedicated_database(
    monkeypatch, tmp_path, database, sslmode, accepted,
):
    ca = tmp_path / "project-ca.pem"
    ca.touch()
    monkeypatch.setenv("S4P_AIVEN_EXPECTED_HOST", "pg-service.aivencloud.com")
    monkeypatch.setenv("S4P_AIVEN_CA_FILE", str(ca))
    monkeypatch.setenv("S4P_AIVEN_RECOVERY_DATABASE_URL",
                       f"postgresql://u:p@pg-service.aivencloud.com/{database}?sslmode={sslmode}")

    def check_query(env, sql):
        assert env["PGOPTIONS"] == "-c default_transaction_read_only=on"
        assert env["PGSSLROOTCERT"] == str(ca)
        assert env["PGSSLMODE"] == "verify-full"
        if "pg_stat_ssl" in sql:
            return "s4p_recovery|17|on|1"
        assert "pg_namespace" in sql
        return "0"

    monkeypatch.setattr(module, "one", check_query)
    if accepted:
        module.check_recovery_target()
    else:
        with pytest.raises(RuntimeError, match="UnapprovedAivenRecoveryTarget"):
            module.check_recovery_target()



def test_offsite_restore_refuses_default_database_even_with_verified_tls(tmp_path):
    with pytest.raises(RuntimeError, match="UnapprovedAivenRecoveryTarget"):
        module.restore_recovery_transaction(
            {"PGDATABASE": "defaultdb", "PGSSLMODE": "verify-full"}, tmp_path / "snapshot.sql", {},
        )


def test_offsite_restore_binds_emptiness_and_parity_to_one_transaction(tmp_path, monkeypatch):
    def run(command, **kwargs):
        assert command[0] == "psql"
        assert "--single-transaction" in command
        assert "ON_ERROR_STOP=1" in command
        assert "pg_advisory_xact_lock" in Path(command[command.index("-f") + 1]).read_text()
        guard = Path(command[command.index("-f") + 1]).read_text()
        assert "pg_stat_ssl" in guard
        assert "CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;" in guard
        assert guard.index("Invalid or occupied recovery destination") < guard.index("CREATE EXTENSION")
        assert "Recovery row fingerprint mismatch" in Path(command[-1]).read_text()
        assert "public.\"users\"" in Path(command[-1]).read_text()
        assert kwargs["check"]

    monkeypatch.setattr(module.subprocess, "run", run)
    module.restore_recovery_transaction(
        {"PGDATABASE": "s4p_recovery", "PGSSLMODE": "verify-full"},
        tmp_path / "snapshot.sql", {"users": "1:" + "a" * 64},
    )
