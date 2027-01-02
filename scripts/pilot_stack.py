#!/usr/bin/env python3
"""Start the six pilot services on loopback from sibling checkouts, for a local rehearsal.

    python scripts/pilot_stack.py --dir /private/dir

Required environment: MATRIX_GUARDIAN_ROOT, MATRIX_TREASURY_ROOT, MATRIX_ARCHITECT_ROOT,
MATRIX_HIVE_DRIVER_ROOT, MATRIXLAB_ROOT, MATRIX_HELLO_ROOT (checkouts), MATRIX_RUNTIME_BIN
(built matrix-runtime binary) and PILOT_PYTHON (an interpreter with fastapi, uvicorn,
jsonschema, mcp==1.12.4 and pydantic==2.13.5).

Every service gets its own random token and private database under --dir. The file
<dir>/pilot.env (mode 0600) holds what Matrix OS needs. Nothing listens beyond 127.0.0.1.
Stop with Ctrl-C. To stop new work without stopping the services, create <dir>/STOP.
This is a rehearsal harness. It is not a deployment.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

NAMES = ("guardian", "treasury", "architect", "runtime", "hive", "matrixlab")
ROOTS = {"guardian": "MATRIX_GUARDIAN_ROOT", "treasury": "MATRIX_TREASURY_ROOT",
         "architect": "MATRIX_ARCHITECT_ROOT", "hive": "MATRIX_HIVE_DRIVER_ROOT",
         "matrixlab": "MATRIXLAB_ROOT"}
URL_KEYS = {"guardian": "MATRIX_GUARDIAN_URL", "treasury": "MATRIX_TREASURY_URL",
            "architect": "MATRIX_ARCHITECT_URL", "runtime": "MATRIX_RUNTIME_URL",
            "hive": "MATRIX_HIVE_DRIVER_URL", "matrixlab": "MATRIXLAB_URL"}
HEALTH = {"guardian": "/healthz", "treasury": "/health", "architect": "/health",
          "runtime": "/v1/health", "hive": "/health", "matrixlab": "/health"}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def need(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is required")
    return value


def plan(directory: Path, tenant: str, workspace: str, review: bool) -> tuple[dict, dict]:
    """Return (service name -> (argv, env, cwd), environment for Matrix OS)."""
    python = need("PILOT_PYTHON")
    roots = {name: Path(need(key)).resolve() for name, key in ROOTS.items()}
    hello, runtime_bin = Path(need("MATRIX_HELLO_ROOT")).resolve(), need("MATRIX_RUNTIME_BIN")
    ports = {name: free_port() for name in NAMES}
    urls = {name: f"http://127.0.0.1:{ports[name]}" for name in NAMES}
    tokens = {name: secrets.token_urlsafe(32) for name in NAMES}
    stop = directory / "STOP"
    base = {"PATH": os.environ.get("PATH", os.defpath), "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost", "LANG": "C.UTF-8"}
    scope = {"MATRIX_PILOT_TENANT": tenant, "MATRIX_PILOT_WORKSPACE": workspace,
             "MATRIX_PILOT_POLICY_VERSION": "pilot-v1", "MATRIX_PILOT_STOP_FILE": str(stop)}

    def serve(name, module, path, extra):
        work = directory / name
        work.mkdir(exist_ok=True)
        env = {**base, **scope, "PYTHONPATH": str(path), "HOME": str(work),
               "MATRIX_PILOT_TOKEN": tokens[name], "MATRIX_PILOT_DB": str(work / "state.db"), **extra}
        argv = [python, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(ports[name]),
                "--log-level", "warning"]
        return argv, env, work

    services = {
        "matrixlab": serve("matrixlab", "app.hello_app:app", roots["matrixlab"] / "hf", {
            "MATRIXLAB_HELLO_PILOT": "1", "MATRIX_HELLO_ROOT": str(hello),
            "MATRIXLAB_HELLO_DB": str(directory / "matrixlab" / "observations.db"),
            "MATRIXLAB_HELLO_STOP_FILE": str(stop),
            "MATRIX_LAB_KEY_SHA256": hashlib.sha256(tokens["matrixlab"].encode()).hexdigest()}),
        "guardian": serve("guardian", "guardian.pilot_app:app", roots["guardian"] / "src", {
            "MATRIX_PILOT_ISOLATION_URL": urls["matrixlab"] + "/hello/isolation",
            "MATRIX_PILOT_ISOLATION_TOKEN": tokens["matrixlab"],
            "MATRIX_PILOT_REQUIRE_REVIEW": "1" if review else "0"}),
        "treasury": serve("treasury", "src.pilot_app:app", roots["treasury"], {}),
        "architect": serve("architect", "matrix_architect.pilot_app:app", roots["architect"], {
            "MATRIX_PILOT_GUARDIAN_URL": urls["guardian"],
            "MATRIX_PILOT_GUARDIAN_TOKEN": tokens["guardian"]}),
        "hive": serve("hive", "matrix_hive_driver.api.app:app", roots["hive"] / "src", {
            "MATRIX_PILOT_WORKER_ID": "pilot-worker",
            **{f"MATRIX_PILOT_{n.upper()}_URL": urls[n] for n in ("guardian", "treasury", "architect")},
            **{f"MATRIX_PILOT_{n.upper()}_TOKEN": tokens[n] for n in ("guardian", "treasury", "architect")},
            "MATRIX_PILOT_LAB_URL": urls["matrixlab"], "MATRIX_PILOT_LAB_TOKEN": tokens["matrixlab"]}),
    }
    work = directory / "runtime"
    work.mkdir(exist_ok=True)
    services["runtime"] = (
        [runtime_bin, "--mode", "local-dev", "--port", str(ports["runtime"])],
        {**base, "HOME": str(work), "MATRIX_RUNTIME_API_TOKEN": tokens["runtime"],
         "MATRIX_RUNTIME_DATA_DIR": str(work), "MATRIX_SHELL_ENABLED": "false",
         "MATRIX_RUNTIME_BIND": "127.0.0.1"}, work)
    client = {"MATRIX_PILOT": "1", "MATRIX_PILOT_TENANT": tenant, "MATRIX_PILOT_WORKSPACE": workspace,
              "MATRIX_PILOT_WORKER_ID": "pilot-worker", "MATRIX_PILOT_DIR": str(directory / "os"),
              "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
              **{URL_KEYS[n]: urls[n] for n in NAMES},
              **{f"MATRIX_PILOT_{n.upper()}_TOKEN": tokens[n] for n in NAMES}}
    return services, client


def wait(url: str, seconds: float = 30) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    end = time.time() + seconds
    while time.time() < end:
        try:
            with opener.open(url, timeout=2) as reply:
                if reply.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dir", required=True, type=Path, help="private directory for state and tokens")
    parser.add_argument("--tenant", default="pilot")
    parser.add_argument("--workspace", default="rehearsal")
    parser.add_argument("--no-review", action="store_true",
                        help="Guardian grants the sandbox decision without recording a reviewer")
    args = parser.parse_args()
    directory = args.dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    services, client = plan(directory, args.tenant, args.workspace, not args.no_review)
    children = {}

    def stop(*_):
        for child in children.values():
            child.terminate()
        for child in children.values():
            try:
                child.wait(5)
            except subprocess.TimeoutExpired:
                child.kill()

    signal.signal(signal.SIGTERM, lambda *_: (stop(), sys.exit(0)))
    try:
        for name in ("matrixlab", "guardian", "treasury", "architect", "runtime", "hive"):
            argv, env, work = services[name]
            log = open(directory / f"{name}.log", "ab")
            children[name] = subprocess.Popen(argv, env=env, cwd=work, stdout=log, stderr=log)
            if not wait(client[URL_KEYS[name]] + HEALTH[name]):
                print(f"{name} did not start; see {directory / (name + '.log')}", file=sys.stderr)
                stop()
                return 1
        env_file = directory / "pilot.env"
        env_file.touch(mode=0o600)
        os.chmod(env_file, 0o600)
        env_file.write_text("".join(f"{key}={value}\n" for key, value in sorted(client.items())))
        print(f"ready: {env_file}", flush=True)
        while all(child.poll() is None for child in children.values()):
            time.sleep(1)
        dead = [name for name, child in children.items() if child.poll() is not None]
        print(f"stopped: {', '.join(dead)} exited", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        stop()


if __name__ == "__main__":
    raise SystemExit(main())
