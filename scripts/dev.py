#!/usr/bin/env python3
"""Cross-platform project launcher. Run with: python scripts/dev.py"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
IS_WINDOWS = os.name == "nt"
VENV_PYTHON = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
COMPOSE = ["docker", "compose", "-f", str(ROOT / "docker-compose.yml")]
DEMO = [str(VENV_PYTHON), "-B", str(ROOT / "demo/realistic.py")]

# Valeurs du docker-compose.yml standard. Pour la démo réaliste, exporter soi-même
# DATABASE_URL (…@127.0.0.1:55432/pharmacy_demo) et KAFKA_BOOTSTRAP (127.0.0.1:59092).
DEFAULT_DATABASE_URL = "postgresql://pharma:pharma@localhost:5432/pharmacy"
DEFAULT_KAFKA_BOOTSTRAP = "localhost:9092"


def run(command: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print("+", subprocess.list2cmdline(command) if IS_WINDOWS else " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)


def ensure_venv() -> None:
    if not VENV_PYTHON.exists():
        run([sys.executable, "-m", "venv", str(VENV)])
    run([str(VENV_PYTHON), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])


def bootstrap() -> None:
    ensure_venv()
    print("Python environment is ready.")


def compose(action: str) -> None:
    if shutil.which("docker") is None:
        raise RuntimeError("Docker is not installed or is not on PATH.")
    if action == "up":
        # Wait on long-running services; kafka-init is a one-shot container, so
        # run it explicitly after the broker reports healthy.
        run(COMPOSE + ["up", "--detach", "--build", "--wait", "--wait-timeout", "180", "db", "kafka"])
        run(COMPOSE + ["run", "--rm", "kafka-init"])
    elif action == "down":
        run(COMPOSE + ["down"])
    elif action == "status":
        run(COMPOSE + ["ps"])
    elif action == "logs":
        run(COMPOSE + ["logs", "--follow"])
    elif action == "seed":
        run(COMPOSE + ["--profile", "tools", "run", "--rm", "seed"])


def make_demo_population() -> None:
    script = "\n".join((
        "import json, sys",
        "from pathlib import Path",
        "sys.path.insert(0, 'tests')",
        "from test_realistic_demo import population",
        "p = Path('.local-demo/osm-fictif.json')",
        "p.parent.mkdir(parents=True, exist_ok=True)",
        "p.write_text(json.dumps(population()), encoding='utf-8')",
    ))
    run([str(VENV_PYTHON), "-B", "-c", script])


def seed_demo() -> None:
    ensure_venv()
    run(DEMO + ["start"])
    make_demo_population()
    run(DEMO + ["import", "--file", ".local-demo/osm-fictif.json"])
    run(DEMO + ["refresh"])
    run(DEMO + ["status"])


def server_env() -> dict[str, str]:
    """Même base et même Kafka pour l'API et le consumer : sinon les signalements se perdent."""
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", DEFAULT_DATABASE_URL)
    env.setdefault("KAFKA_BOOTSTRAP", DEFAULT_KAFKA_BOOTSTRAP)
    return env


def backend() -> None:
    ensure_venv()
    run([str(VENV_PYTHON), "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0",
         "--port", "8001", "--no-access-log"], env=server_env())


def confirmations_consumer() -> None:
    """Écrit en base les signalements « ouverte / fermée » lus dans Kafka. À laisser tourner."""
    ensure_venv()
    run([str(VENV_PYTHON), "-m", "confirm.consumer"], env=server_env())


def lan_ip() -> str:
    # The UDP socket discovers the default-route address without sending a packet.
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        address = sock.getsockname()[0]
        if address and not address.startswith("127."):
            return address
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def set_env_value(contents: str, key: str, value: str) -> str:
    lines = [line for line in contents.splitlines() if not line.lstrip().startswith(key + "=")]
    lines.append(f"{key}={value}")
    return "\n".join(lines) + "\n"


def mobile() -> None:
    mobile_dir = ROOT / "mobile"
    env_file = mobile_dir / ".env.local"
    example = mobile_dir / ".env.example"
    command = "npm.cmd" if IS_WINDOWS else "npm"
    if not (mobile_dir / "node_modules").is_dir():
        run(["cmd", "/c", "npm", "ci"], cwd=mobile_dir) if IS_WINDOWS else run(
            [command, "ci"], cwd=mobile_dir
        )
    if env_file.exists():
        contents = env_file.read_text(encoding="utf-8")
    else:
        contents = example.read_text(encoding="utf-8") if example.exists() else ""
    # DATABASE_URL is server-only and must never be copied into the mobile app.
    contents = "\n".join(line for line in contents.splitlines()
                         if not line.lstrip().startswith("DATABASE_URL="))
    address = lan_ip()
    contents = set_env_value(contents, "EXPO_PUBLIC_API_URL", f"http://{address}:8001")
    env_file.write_text(contents, encoding="utf-8")
    print(f"Mobile API address set to http://{address}:8001 in mobile/.env.local")
    run(["cmd", "/c", "npm", "start"], cwd=mobile_dir) if IS_WINDOWS else run(
        [command, "start"], cwd=mobile_dir
    )


def benchmark() -> None:
    ensure_venv()
    run([str(VENV_PYTHON), "-B", str(ROOT / "benchmarks/nearest.py")])


def choose(prompt: str, choices: dict[str, str]) -> str:
    print(f"\n{prompt}")
    for key, label in choices.items():
        print(f"  {key}) {label}")
    while True:
        answer = input("> ").strip().lower()
        if answer in choices:
            return answer
        print("Choose one of the listed numbers.")


def menu() -> None:
    actions = {
        "1": ("Bootstrap Python environment", bootstrap),
        "2": ("Docker Compose: start and wait for healthy services", lambda: compose("up")),
        "3": ("Docker Compose: stop services", lambda: compose("down")),
        "4": ("Docker Compose: show service status", lambda: compose("status")),
        "5": ("Docker Compose: follow logs", lambda: compose("logs")),
        "6": ("Docker Compose: run SQL seed", lambda: compose("seed")),
        "7": ("Seed the isolated realistic demo", seed_demo),
        "8": ("Run backend", backend),
        "9": ("Run Expo Go", mobile),
        "10": ("Run nearest benchmark", benchmark),
        "11": ("Run confirmations consumer", confirmations_consumer),
        "0": ("Exit", None),
    }
    while True:
        selection = choose("Project launcher", {key: label for key, (label, _) in actions.items()})
        if selection == "0":
            return
        try:
            actions[selection][1]()  # type: ignore[misc]
        except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
            print(f"\nCould not complete that action: {exc}")


def main() -> None:
    if len(sys.argv) == 1:
        menu()
        return
    commands = {
        "setup": bootstrap,
        "bootstrap": bootstrap,
        "compose": lambda: compose("up"),
        "up": lambda: compose("up"),
        "down": lambda: compose("down"),
        "status": lambda: compose("status"),
        "logs": lambda: compose("logs"),
        "sql-seed": lambda: compose("seed"),
        "seed": seed_demo,
        "back": backend,
        "backend": backend,
        "expo": mobile,
        "mobile": mobile,
        "bench": benchmark,
        "confirm-consumer": confirmations_consumer,
        "benchmark": benchmark,
    }
    if sys.argv[1] in ("-h", "--help"):
        print("Usage: python scripts/dev.py [" + "|".join(commands) + "]")
        return
    try:
        commands[sys.argv[1]]()
    except KeyError:
        raise SystemExit(f"Unknown action {sys.argv[1]!r}. Use --help for available actions.")


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
