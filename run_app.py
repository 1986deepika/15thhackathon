import subprocess
import sys
import time
import urllib.request
import webbrowser
import socket
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
BACKEND_URL = "http://127.0.0.1:8000"


def python_executable() -> str:
    if PYTHON.exists():
        return str(PYTHON)
    return sys.executable


def wait_for_backend() -> None:
    health_url = f"{BACKEND_URL}/health"
    for _ in range(40):
        try:
            with urllib.request.urlopen(health_url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"Backend did not start at {health_url}")


def available_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free frontend port found between 8501 and 8520")


def main() -> int:
    py = python_executable()
    logs_dir = ROOT / "logs"
    logs_dir.mkdir(exist_ok=True)
    frontend_port = available_port(8501)
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    print(f"Starting FastAPI backend: {BACKEND_URL}")
    backend_out = (logs_dir / "backend_launcher.out.log").open("a", encoding="utf-8")
    backend_err = (logs_dir / "backend_launcher.err.log").open("a", encoding="utf-8")
    backend = subprocess.Popen(
        [
            py,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=ROOT,
        stdout=backend_out,
        stderr=backend_err,
    )

    try:
        wait_for_backend()
        print(f"Backend ready: {BACKEND_URL}/health")
        print(f"Starting frontend: {frontend_url}")
        webbrowser.open(frontend_url)
        return subprocess.call(
            [
                py,
                "-m",
                "streamlit",
                "run",
                "frontend/app.py",
                "--server.address",
                "127.0.0.1",
                "--server.port",
                str(frontend_port),
                "--browser.serverAddress",
                "127.0.0.1",
                "--browser.serverPort",
                str(frontend_port),
            ],
            cwd=ROOT,
        )
    finally:
        if backend.poll() is None:
            backend.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
