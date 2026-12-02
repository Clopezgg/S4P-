#!/usr/bin/env python3
"""Read-only Render PG16 -> *empty* Aiven PG17 clone with full-row parity.

Never changes Render source, application's DATABASE_URL or deploys production.
Refuses an occupied target, an unexpected host, unverified TLS, or missing
backups/maintenance gates. Run ONLY from the private Render network.
Secrets come from environment, never command arguments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

SOURCE_HOST_PREFIX = "dpg-dbh8j41srm7s73f3u1b0-a"
SOURCE_DB = "s4p_postgres_staging"
TABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


@dataclass(frozen=True)
class Connection:
    host: str
    port: int
    username: str
    password: str
    database: str
    sslmode: str


def parse_connection(uri: str) -> Connection:
    parsed = urlsplit(uri.replace("postgresql+psycopg://", "postgresql://", 1))
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError("PostgreSQL connection string required")
    if not all((parsed.hostname, parsed.username, parsed.password, parsed.path.lstrip("/"))):
        raise RuntimeError("Incomplete PostgreSQL connection")
    query = parse_qs(parsed.query)
    if parsed.fragment or set(query) - {"sslmode"}:
        raise RuntimeError("Unsupported PostgreSQL URI options")
    return Connection(
        host=parsed.hostname, port=parsed.port or 5432,
        username=unquote(parsed.username), password=unquote(parsed.password),
        database=unquote(parsed.path.lstrip("/")),
        sslmode=query.get("sslmode", ["prefer"])[0],
    )


def validate_endpoints(source: Connection, target: Connection, expected_target_host: str) -> None:
    # Only the known private-network Render hostname may be read. Prefix-only
    # matching could accept an attacker-controlled host such as
    # dpg-...-a.attacker.example, even when the database name matches.
    private_source_hosts = {SOURCE_HOST_PREFIX, f"{SOURCE_HOST_PREFIX}.internal"}
    if source.host not in private_source_hosts or source.database != SOURCE_DB:
        raise RuntimeError("Unrecognized Render PostgreSQL source")
    if (not expected_target_host or target.host != expected_target_host
            or not target.host.endswith(".aivencloud.com")
            or target.database != "defaultdb"):
        raise RuntimeError("Unapproved or unexpected Aiven PostgreSQL target")
    if (source.host, source.port, source.database) == (target.host, target.port, target.database):
        raise RuntimeError("Source and target must differ")
    if target.sslmode != "verify-full":
        raise RuntimeError("Aiven TLS verify-full is mandatory")


def pg_environment(connection: Connection, *, ca_file: str | None = None,
                   source: bool = False) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    env.update(
        PGHOST=connection.host, PGPORT=str(connection.port),
        PGUSER=connection.username, PGPASSWORD=connection.password,
        PGDATABASE=connection.database, PGSSLMODE=connection.sslmode,
        PGCONNECT_TIMEOUT="12", PGAPPNAME="s4p_cutover_clone",
    )
    if source:
        env["PGOPTIONS"] = "-c default_transaction_read_only=on"
    else:
        if not ca_file or not pathlib.Path(ca_file).is_file():
            raise RuntimeError("Aiven project CA certificate is required")
        env["PGSSLROOTCERT"] = ca_file
    return env


def run_sql(env: dict[str, str], sql: str) -> list[str]:
    output = subprocess.run(
        ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-c", sql],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=True, timeout=120, text=True,
    ).stdout
    return [line for line in output.splitlines() if line]


def one(env: dict[str, str], sql: str) -> str:
    values = run_sql(env, sql)
    if len(values) != 1:
        raise RuntimeError("Unexpected result row count")
    return values[0]


def tables(env: dict[str, str]) -> list[str]:
    names = run_sql(env, "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    if any(not TABLE.fullmatch(name) for name in names):
        raise RuntimeError("Unrecognized table identifier")
    return names


def nonempty_objects(env: dict[str, str]) -> int:
    return int(one(env, """
        SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('r','p','S','v','m','f')
    """))


def financial_integrity(env: dict[str, str]) -> None:
    if one(env, "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated") != "0":
        raise RuntimeError("Unvalidated foreign keys")
    if one(env, """
        SELECT count(*) FROM (
          SELECT d.id FROM accounting_documents d
          LEFT JOIN journal_lines l ON l.accounting_document_id=d.id
          WHERE d.status IN ('POSTED','REVERSED')
          GROUP BY d.id
          HAVING coalesce(sum(l.debit_amount),0)<>coalesce(sum(l.credit_amount),0)
             OR coalesce(sum(l.debit_amount),0)<=0
        ) bad
    """) != "0":
        raise RuntimeError("Unbalanced posted financial ledger")
    for name in ("users", "roles"):
        if one(env, f"SELECT count(*) FROM {name}") == "0":
            raise RuntimeError("Required identity records missing")


def fingerprint_table(env: dict[str, str], name: str) -> tuple[int, str]:
    quoted = '"' + name.replace('"', '""') + '"'
    query = f"COPY (SELECT to_jsonb(t)::text FROM public.{quoted} t ORDER BY to_jsonb(t)::text) TO STDOUT"
    process = subprocess.Popen(
        ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-c", query],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    digest = hashlib.sha256()
    rows = 0
    assert process.stdout is not None
    with process.stdout:
        while chunk := process.stdout.read(65536):
            digest.update(chunk)
            rows += chunk.count(b"\n")
    if process.wait(timeout=120) != 0:
        raise RuntimeError("Unable to fingerprint all records")
    return rows, digest.hexdigest()


def fingerprint_all(env: dict[str, str]) -> tuple[list[str], dict[str, tuple[int, str]]]:
    names = tables(env)
    return names, {name: fingerprint_table(env, name) for name in names}


def recovery_target_environment() -> dict[str, str]:
    uri = os.environ.get("S4P_AIVEN_RECOVERY_DATABASE_URL")
    host = os.environ.get("S4P_AIVEN_EXPECTED_HOST")
    ca_file = os.environ.get("S4P_AIVEN_CA_FILE")
    if not all((uri, host, ca_file)):
        raise RuntimeError("MissingAivenRecoveryConfiguration")
    target = parse_connection(uri)
    if (target.host != host or not host.endswith(".aivencloud.com")
            or target.database != "s4p_recovery" or target.sslmode != "verify-full"):
        raise RuntimeError("UnapprovedAivenRecoveryTarget")

    return pg_environment(target, ca_file=ca_file)


def check_recovery_target() -> None:
    env = recovery_target_environment()
    env["PGOPTIONS"] = "-c default_transaction_read_only=on"
    details = one(env, """
        SELECT current_database(), current_setting('server_version_num')::int / 10000,
               current_setting('transaction_read_only'), ssl::int
        FROM pg_stat_ssl WHERE pid = pg_backend_pid()
    """)
    if details != "s4p_recovery|17|on|1":
        raise RuntimeError("UnexpectedAivenRecoverySession")
    if int(one(env, RECOVERY_OBJECTS)):
        raise RuntimeError("AivenRecoveryDatabaseNotEmpty")
    print(json.dumps({
        "phase": "aiven_recovery_preflight", "targetPG": 17, "targetEmpty": True,
        "tlsVerified": True, "readOnly": True,
    }), flush=True)


RECOVERY_OBJECTS = """
    SELECT count(*) FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND n.nspname NOT LIKE 'pg_%' AND c.relkind IN ('r','p','S','v','m','f')
"""


def recovery_fingerprint_sql(table: str) -> str:
    if not TABLE.fullmatch(table):
        raise RuntimeError("Unrecognized recovery table")
    return (
        "SELECT count(*)::text || ':' || encode(sha256(convert_to("
        "coalesce(string_agg(to_jsonb(t)::text, chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"), ''),"
        f"'UTF8')), 'hex') FROM public.\"{table}\" AS t"
    )


def restore_recovery_transaction(
    target_env: dict[str, str], dump: pathlib.Path, checks: dict[str, str],
) -> None:
    """Copy into the dedicated database and commit only after SQL parity checks."""
    if (target_env["PGDATABASE"] != "s4p_recovery"
            or target_env["PGSSLMODE"] != "verify-full"):
        raise RuntimeError("UnapprovedAivenRecoveryTarget")
    guard = f"""
        SELECT pg_advisory_xact_lock(73470014);
        DO $s4p$
        BEGIN
            IF current_database() <> 's4p_recovery'
                OR current_setting('server_version_num')::int / 10000 <> 17
                OR NOT coalesce((SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()), false)
                OR ({RECOVERY_OBJECTS}) <> 0 THEN
                RAISE EXCEPTION 'Invalid or occupied recovery destination';
            END IF;
        END;
        $s4p$;
        -- Schema-filtered pg_dump omits extension definitions, but fiscal
        -- exclusion constraints require the UUID GiST operator class.
        CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
    """
    assertions = ["SET LOCAL TIME ZONE 'UTC';", "SET LOCAL DateStyle = 'ISO, YMD';",
                  "DO $s4p$ BEGIN"]
    for table, expected in checks.items():
        if not re.fullmatch(r"[0-9]+:[0-9a-f]{64}", expected):
            raise RuntimeError("Invalid recovery fingerprint")
        assertions.append(f"""
            IF ({recovery_fingerprint_sql(table)}) IS DISTINCT FROM '{expected}' THEN
                RAISE EXCEPTION 'Recovery row fingerprint mismatch';
            END IF;
        """)
    assertions.append("END; $s4p$;")
    with tempfile.TemporaryDirectory(prefix="s4p-recovery-guards-") as folder:
        path = pathlib.Path(folder)
        before, after = path / "before.sql", path / "after.sql"
        before.write_text(guard)
        after.write_text("\n".join(assertions))
        subprocess.run(
            ["psql", "-X", "-q", "--single-transaction", "-v", "ON_ERROR_STOP=1",
             "-f", str(before), "-f", str(dump), "-f", str(after)],
            env=target_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=True, timeout=300,
        )


def dump_recovery_schema(source_env: dict[str, str], folder: pathlib.Path) -> pathlib.Path:
    archive, listing, dump = (folder / name for name in ("snapshot.pgcustom", "restore.list", "recovery.sql"))
    subprocess.run(
        ["pg_dump", "--format=custom", "--schema=public", "--no-owner", "--no-acl",
         "--file", str(archive)], env=source_env, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, check=True, timeout=300,
    )
    contents = subprocess.run(
        ["pg_restore", "--list", str(archive)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, check=True, timeout=120,
    ).stdout.splitlines()
    # A new PostgreSQL database already has its public schema. Restore its
    # contents while preserving the destination schema and its owner.
    schema_entry = re.compile(r"^\d+; \d+ \d+ SCHEMA - public(?: |$)")
    listing.write_text("\n".join(line for line in contents if not schema_entry.match(line)) + "\n")
    subprocess.run(
        ["pg_restore", "--exit-on-error", "--no-owner", "--no-acl",
         "--use-list", str(listing), "--file", str(dump), str(archive)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=300,
    )
    return dump



def copy_offsite_recovery(local_url: str) -> None:
    """Transfer the certified disposable loopback copy. Production is never a source."""
    check_recovery_target()
    target_env = recovery_target_environment()
    source = parse_connection(local_url)
    if (source.host, source.port, source.database) != ("127.0.0.1", 55432, "s4p_restore_release"):
        raise RuntimeError("UnexpectedOffsiteRecoverySource")
    source_env = pg_environment(source, source=True)
    source_env["PGOPTIONS"] += " -c timezone=UTC -c datestyle=ISO,YMD"
    if int(one(source_env, "SELECT current_setting('server_version_num')")) // 10000 != 17:
        raise RuntimeError("UnexpectedOffsiteRecoveryVersion")
    names = tables(source_env)
    if not {"alembic_version", "users", "roles", "companies", "accounting_documents", "journal_lines"} <= set(names):
        raise RuntimeError("IncompleteOffsiteRecoverySource")
    financial_integrity(source_env)
    checks = {table: one(source_env, recovery_fingerprint_sql(table)) for table in names}
    with tempfile.TemporaryDirectory(prefix="s4p-offsite-transfer-") as folder:
        dump = dump_recovery_schema(source_env, pathlib.Path(folder))
        restore_recovery_transaction(target_env, dump, checks)
    financial_integrity(target_env)



def clone() -> None:
    source = parse_connection(os.environ.get("DATABASE_URL", ""))
    target = parse_connection(os.environ.get("S4P_AIVEN_TARGET_DATABASE_URL", ""))
    validate_endpoints(source, target, os.environ.get("S4P_AIVEN_EXPECTED_HOST", ""))
    source_env = pg_environment(source, source=True)
    target_env = pg_environment(target, ca_file=os.environ.get("S4P_AIVEN_CA_FILE"))
    if not all(shutil.which(program) for program in ("pg_dump", "pg_restore", "psql")):
        raise RuntimeError("PostgreSQL 17 client tools unavailable")
    if int(one(source_env, "SELECT current_setting('server_version_num')")) // 10000 != 16:
        raise RuntimeError("Expected source PostgreSQL 16")
    if int(one(target_env, "SELECT current_setting('server_version_num')")) // 10000 != 17:
        raise RuntimeError("Expected destination PostgreSQL 17")
    if nonempty_objects(target_env):
        raise RuntimeError("Target is not empty; refusing restore")
    initial_tables = tables(source_env)
    needed = {"alembic_version", "users", "roles", "companies",
              "accounting_documents", "journal_lines"}
    if not needed <= set(initial_tables):
        raise RuntimeError("Source ERP tables are incomplete")
    financial_integrity(source_env)
    for flag in ("S4P_MIGRATION_BACKUP_VERIFIED",
                 "S4P_AIVEN_IP_ALLOWLIST_RESTRICTED",
                 "S4P_MIGRATION_WRITE_FREEZE_CONFIRMED"):
        if os.environ.get(flag) != "1":
            raise RuntimeError("Operational backup, network or write-freeze gate missing")
    print(json.dumps({
        "phase": "preflight", "sourcePG": 16, "targetPG": 17,
        "sourcePublicTables": len(initial_tables), "targetEmpty": True,
        "writesToSource": False, "productionCutover": False,
    }), flush=True)
    before = fingerprint_all(source_env)
    if nonempty_objects(target_env):
        raise RuntimeError("Destination changed during preflight")
    with tempfile.TemporaryDirectory(prefix="s4p-aiven-clone-") as folder:
        os.chmod(folder, 0o700)
        archive = pathlib.Path(folder) / "snapshot.pgcustom"
        subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-acl", "--file", str(archive)],
            env=source_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=True, timeout=300,
        )
        if fingerprint_all(source_env) != before:
            raise RuntimeError("Source drifted during snapshot; destination unchanged")
        subprocess.run(
            ["pg_restore", "--exit-on-error", "--single-transaction", "--no-owner",
             "--no-acl", "--dbname", target.database, str(archive)],
            env=target_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=True, timeout=300,
        )
    src_final = fingerprint_all(source_env)
    dst_final = fingerprint_all(target_env)
    if src_final != before or src_final != dst_final:
        raise RuntimeError("Source/target row-content mismatch; NO CUTOVER")
    financial_integrity(target_env)
    if one(source_env, "SELECT version_num FROM alembic_version") != one(
        target_env, "SELECT version_num FROM alembic_version"
    ):
        raise RuntimeError("Alembic schema version mismatch")
    print(json.dumps({
        "phase": "clone_verified", "tables": len(src_final[0]),
        "allRowsEqual": True, "foreignKeysValidated": True,
        "ledgerBalanced": True, "alembicEqual": True,
        "writesToSource": False, "productionCutover": False,
    }), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Private PG16 to empty Aiven PG17 clone; never changes production connection"
    )
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--clone-to-empty-target", action="store_true")
    operation.add_argument("--check-recovery-target", action="store_true")
    args = parser.parse_args()
    if args.check_recovery_target:
        check_recovery_target()
    else:
        clone()
