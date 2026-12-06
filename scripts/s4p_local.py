"""Start S4P on loopback with persistent PostgreSQL and private attachments."""

import argparse
import base64
import getpass
import hashlib
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".s4p-local" / "config.env"


def encoded(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def configure() -> None:
    if CONFIG.is_file():
        return
    CONFIG.parent.mkdir(mode=0o700, exist_ok=True)
    while True:
        code = getpass.getpass("Crea la clave secundaria para autorizar operaciones (mínimo 8 caracteres): ")
        if 8 <= len(code) <= 256 and code == getpass.getpass("Confirma la clave secundaria: "):
            break
        print("Revisa la longitud y la confirmación.")
    salt = secrets.token_bytes(24)
    values = {
        "S4P_SESSION_KEY": secrets.token_urlsafe(48),
        "S4P_DB_PASSWORD": secrets.token_urlsafe(32),
        "S4P_APP_PASSWORD": secrets.token_urlsafe(32),
        "S4P_BLOB_KEY": base64.b64encode(secrets.token_bytes(64)).decode(),
        "S4P_EDIT_SALT": encoded(salt),
        "S4P_EDIT_DIGEST": encoded(hashlib.pbkdf2_hmac("sha256", code.encode(), salt, 250_000)),
    }
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False, mode="w") as stream:
        for key, value in values.items():
            print(f"{key}={value}", file=stream)
    try:
        os.link(stream.name, CONFIG)
    except FileExistsError:
        pass  # A concurrent first launch already installed the complete configuration.
    finally:
        Path(stream.name).unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status"], default="start", nargs="?")
    action = parser.parse_args().action
    try:
        subprocess.run(["docker", "compose", "version"], stdout=subprocess.DEVNULL, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise SystemExit("Se necesita Docker con Docker Compose v2.")
    if action == "start":
        configure()
    elif not CONFIG.exists():
        raise SystemExit("Aún no se ha inicializado esta instalación.")
    env = os.environ.copy()
    for line in CONFIG.read_text().splitlines():
        env.pop(line.partition("=")[0], None)
    try:
        env["S4P_GIT_SHA"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        env["S4P_GIT_SHA"] = "unknown"
    compose = ["docker", "compose", "--project-name", "s4p_local", "--env-file", str(CONFIG),
               "--file", str(ROOT / "compose.local.yaml")]

    def run(*args: str) -> None:
        subprocess.run([*compose, *args], cwd=ROOT, env=env, check=True)

    if action == "start":
        run("up", "--build", "--detach", "--wait", "app")
        run("exec", "app", "python", "-m", "scripts.local_admin")
        print("S4P disponible en http://127.0.0.1:8000")
    elif action == "stop":
        run("stop")
    else:
        run("ps", "--all")


if __name__ == "__main__":
    main()
