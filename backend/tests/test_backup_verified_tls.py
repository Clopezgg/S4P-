import sys
from importlib import import_module
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
db_environment = import_module("s4p_backup").db_environment


def test_verified_tls_backup_preserves_certificate_path():
    env, _ = db_environment(
        "postgresql://operator:secret@db.example.test:5432/s4p"
        "?sslmode=verify-full&sslrootcert=%2Fetc%2Fsecrets%2Fca.pem"
    )
    assert env["PGSSLMODE"] == "verify-full"
    assert env["PGSSLROOTCERT"] == "/etc/secrets/ca.pem"


@pytest.mark.parametrize("mode", ["disable", "allow", "prefer"])
def test_remote_backup_rejects_unverified_encryption(mode):
    with pytest.raises(RuntimeError, match="requires PostgreSQL TLS"):
        db_environment(f"postgresql://operator:secret@db.example.test:5432/s4p?sslmode={mode}")


def test_verified_tls_requires_a_certificate():
    with pytest.raises(RuntimeError, match="requires sslrootcert"):
        db_environment("postgresql://operator:secret@db.example.test:5432/s4p?sslmode=verify-full")
