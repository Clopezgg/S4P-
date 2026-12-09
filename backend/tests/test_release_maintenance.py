"""Real PG DDL transactions: recovery must never stamp or lose business rows."""
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import release_maintenance as maintenance
from alembic import command
from app.core.config import get_settings
from app.services.bootstrap_service import bootstrap_admin_if_needed


@pytest.fixture
def recovery_database():
    base = make_url(get_settings().database_url)
    if base.host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("Recovery tests require local PostgreSQL")
    name = "nexora_recovery_" + uuid.uuid4().hex
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(base.set(database=name))
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, maintenance.PARENT)
        # The historical schema predates ROOT PIN and MFA columns. Seed a real
        # legacy identity with SQL, then use the normal catalog/RBAC bootstrap.
        from app.security.passwords import hash_password
        settings = get_settings()
        user_id = uuid.uuid4()
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO users(id,email,full_name,password_hash,is_active,failed_login_attempts) "
                "VALUES (:id,:email,'Recovery QA',:password,true,0)"
            ), {"id": user_id, "email": settings.bootstrap_admin_email,
                "password": hash_password(settings.bootstrap_admin_password)})
        with Session(engine) as session:
            bootstrap_admin_if_needed(session)
            session.execute(text(
                "INSERT INTO user_roles(id,user_id,role_id) "
                "SELECT :id,:user_id,id FROM roles WHERE name='Administrator'"
            ), {"id": uuid.uuid4(), "user_id": user_id})
            session.commit()
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}"'))
        admin.dispose()


def snapshot(engine):
    with engine.connect() as connection:
        return (maintenance.revision(connection), maintenance.fingerprint(connection),
                connection.scalar(text("SELECT character_maximum_length FROM information_schema.columns "
                                       "WHERE table_name='customer_invoices' AND column_name='status'")))


def test_real_rehearsal_and_controlled_migration_preserve_all_rows(recovery_database):
    engine = recovery_database
    before = snapshot(engine)
    assert maintenance.schema_roundtrip(engine)
    assert snapshot(engine) == before
    assert maintenance.change_source(engine, "migrate", rehearsal_passed=True) == maintenance.TARGET
    widened = snapshot(engine)
    assert widened == (maintenance.TARGET, before[1], 32)
    assert maintenance.change_source(engine, "rollback", rehearsal_passed=True) == maintenance.PARENT
    assert snapshot(engine) == before


def test_additive_project_migration_keeps_existing_rows_and_new_links_on_rollback(recovery_database):
    engine = recovery_database
    company, root, child = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO companies(id,name) VALUES (:id,'Migration QA')"), {"id": company})
        for project_id, name in ((root, "Casa"), (child, "Techo")):
            connection.execute(text("INSERT INTO projects(id,company_id,name,status) VALUES (:id,:company,:name,'PLANNING')"),
                               {"id": project_id, "company": company, "name": name})
    before = snapshot(engine)
    assert maintenance.schema_roundtrip(engine)
    assert snapshot(engine) == before
    maintenance.change_source(engine, "migrate", rehearsal_passed=True)
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM projects WHERE parent_project_id IS NOT NULL")) == 0
        connection.execute(text("UPDATE projects SET parent_project_id=:root WHERE id=:child"), {"root": root, "child": child})
    linked = snapshot(engine)[1]
    maintenance.change_source(engine, "rollback", rehearsal_passed=True)
    assert snapshot(engine)[1] == linked
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT parent_project_id FROM projects WHERE id=:id"), {"id": child}) == root
    maintenance.change_source(engine, "migrate", rehearsal_passed=True)
    assert snapshot(engine)[1] == linked


def test_verification_failure_rolls_back_actual_ddl_and_revision(recovery_database, monkeypatch):
    engine = recovery_database
    before = snapshot(engine)
    actual = maintenance.fingerprint
    calls = 0

    def failed_verification(connection):
        nonlocal calls
        calls += 1
        result = actual(connection)
        return b"injected verification failure" if calls == 2 else result

    with monkeypatch.context() as scoped:
        scoped.setattr(maintenance, "fingerprint", failed_verification)
        with pytest.raises(RuntimeError, match="SourceRowsChanged"):
            maintenance.change_source(engine, "migrate", rehearsal_passed=True)
    # New connection: real ALTER and Alembic revision update both rolled back.
    assert snapshot(engine) == before


def test_missing_rehearsal_and_changed_revision_refuse_source_mutation(recovery_database):
    engine = recovery_database
    before = snapshot(engine)
    with pytest.raises(RuntimeError, match="SourceMutationNotAuthorized"):
        maintenance.change_source(engine, "migrate", rehearsal_passed=False)
    with pytest.raises(RuntimeError, match="SourceRevisionChanged"):
        maintenance.change_source(engine, "rollback", rehearsal_passed=True)
    assert snapshot(engine) == before


def test_worker_failure_never_publishes_exception_credentials(monkeypatch, capsys):
    def fail():
        raise RuntimeError("sensitive-dsn-and-credential")

    monkeypatch.setattr(maintenance, "recover", fail)
    monkeypatch.setattr(maintenance, "REPORT", {"status": "running"})
    maintenance.worker()
    output = capsys.readouterr().out
    assert "sensitive-dsn-and-credential" not in output
    assert '"errorType": "RuntimeError"' in output
    assert '"status": "failed"' in output


def test_authenticated_smoke_uses_real_session_and_revokes_it(client):
    from tests.conftest import BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD

    result = maintenance.authenticated_read_smoke(client, BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD)
    assert all(result.values())
    assert client.get("/api/auth/me").status_code == 401



def test_offsite_mode_bypasses_live_database_and_backup_creation(monkeypatch):
    from app.core import config
    from app.services import backup_worker

    def forbid_live_access(*args, **kwargs):
        pytest.fail("offsite mode must not open or back up the production database")

    modes = []
    monkeypatch.setenv("S4P_RELEASE_OPERATION", "offsite")
    monkeypatch.setattr(config, "get_settings", forbid_live_access)
    monkeypatch.setattr(backup_worker, "create_encrypted_backup", forbid_live_access)
    monkeypatch.setattr(maintenance, "create_engine", forbid_live_access)
    monkeypatch.setattr(maintenance, "verify_backup", modes.append)
    maintenance.recover()
    assert modes == ["offsite"]


def test_offsite_can_rehearse_an_old_snapshot_without_weakening_preflight(monkeypatch):
    from app.services import backup_worker

    class ClusterSetupReached(Exception):
        pass

    snapshot_time = datetime.now(timezone.utc) - timedelta(days=4)
    latest = {"available": True, "createdAt": snapshot_time.isoformat()}
    monkeypatch.setattr(backup_worker, "_bridge", object)
    monkeypatch.setattr(backup_worker, "_json_call", lambda bridge, op: latest)
    monkeypatch.setattr(maintenance, "REPORT", {})

    def stop_before_postgres(command, **kwargs):
        assert command[0] == "initdb"
        raise ClusterSetupReached

    monkeypatch.setattr(maintenance, "run", stop_before_postgres)
    for mode in ("preflight", "migrate", "rollback"):
        with pytest.raises(RuntimeError, match="BackupNotFresh"):
            maintenance.verify_backup(mode)
    with pytest.raises(ClusterSetupReached):
        maintenance.verify_backup("offsite")
    assert maintenance.REPORT["backupCreatedAt"] == snapshot_time.isoformat()
    assert maintenance.REPORT["sourceRevision"] is None



def test_current_upgrade_keeps_restored_schema_and_rows_after_rehearsal(recovery_database):
    engine = recovery_database
    maintenance.change_source(engine, "migrate", rehearsal_passed=True)
    before = snapshot(engine)
    with engine.connect() as connection:
        config = maintenance.migration_config(connection)
        head = ScriptDirectory.from_config(config).get_current_head()
    assert maintenance.rehearse_current_upgrade(engine) == head
    assert snapshot(engine) == before


def test_signature_upgrade_preserves_existing_rows_and_rehearses_before_commit(recovery_database):
    engine = recovery_database
    with engine.begin() as connection:
        command.upgrade(maintenance.migration_config(connection), maintenance.CURRENT_TARGET)
        columns = maintenance.existing_columns(connection)
        original = maintenance.projected_fingerprint(connection, columns)
    assert maintenance.rehearse_signature_upgrade(engine) == maintenance.SIGNATURE_TARGET
    with engine.connect() as connection:
        assert maintenance.current_task_revision(connection) == maintenance.CURRENT_TARGET
        assert maintenance.projected_fingerprint(connection, columns) == original
        assert connection.scalar(text("SELECT to_regclass('public.vehicle_profiles') IS NULL"))
    host, database = maintenance.source_identity(engine.url)
    assert maintenance.change_signature_source(
        engine, expected_host_digest=host, expected_database=database
    ) == maintenance.SIGNATURE_TARGET
    with engine.connect() as connection:
        maintenance.signature_schema(connection)
        assert maintenance.projected_fingerprint(connection, columns) == original


def test_signature_upgrade_refuses_wrong_identity(recovery_database):
    engine = recovery_database
    with engine.begin() as connection:
        command.upgrade(maintenance.migration_config(connection), maintenance.CURRENT_TARGET)
    with pytest.raises(RuntimeError, match="ProductionDatabaseIdentityChanged"):
        maintenance.change_signature_source(
            engine, expected_host_digest="unapproved", expected_database=engine.url.database
        )
    with engine.connect() as connection:
        assert maintenance.current_task_revision(connection) == maintenance.CURRENT_TARGET
