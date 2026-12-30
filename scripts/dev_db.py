"""A private PostgreSQL for development, kept in .pgdata and listening on 127.0.0.1:5439 only.

It uses the PostgreSQL programs already on this computer and never touches a server that is already running.
Usage: python scripts/dev_db.py start | stop | status
"""
import glob
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA, PORT = ROOT / ".pgdata", "5439"


def program(name: str) -> str:
    exe = name + (".exe" if os.name == "nt" else "")
    places = [os.environ.get("PG_BIN", ""), *sorted(glob.glob(r"C:\Program Files\PostgreSQL\*\bin"), reverse=True),
              *sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True), "/opt/homebrew/bin", "/usr/local/bin"]
    found = next((os.path.join(p, exe) for p in places if p and os.path.exists(os.path.join(p, exe))), None) or shutil.which(name)
    if not found:
        sys.exit("PostgreSQL programs were not found. Install PostgreSQL, or set PG_BIN to its bin folder.")
    return found


def run(*args, check=True, quiet=False, apart=False):
    """apart: on Windows, give the program its own hidden console, so Ctrl-C in this window does not reach it."""
    flags = subprocess.CREATE_NO_WINDOW if apart and os.name == "nt" else 0
    return subprocess.run(args, check=check, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL if quiet else None,
                          stderr=subprocess.DEVNULL if quiet else None, creationflags=flags).returncode


def running() -> bool:
    return DATA.exists() and run(program("pg_ctl"), "-D", str(DATA), "status", check=False, quiet=True) == 0


def listening() -> bool:
    try:
        socket.create_connection(("127.0.0.1", int(PORT)), 2).close()
        return True
    except OSError:
        return False


def answers(seconds: int) -> bool:
    end = time.monotonic() + seconds
    while run(program("pg_isready"), "-q", "-h", "127.0.0.1", "-p", PORT, "-t", "3", check=False, quiet=True) != 0:
        if time.monotonic() > end:
            return False
        time.sleep(.5)
    return True


def start():
    if listening() and not answers(12):
        # Happens when Windows or another app ends some of its processes but not all. PostgreSQL recovers saved data when it starts again.
        print("The database is stuck after a sudden stop. Restarting it; this can take a minute, and saved data is kept.", flush=True)
        run(program("pg_ctl"), "-D", str(DATA), "-m", "immediate", "-w", "-t", "60", "stop", check=False, quiet=True)
        if listening():
            sys.exit(f"Something on port {PORT} does not answer and could not be stopped. Restart the computer, then try again.")
    if not DATA.exists():
        run(program("initdb"), "-D", str(DATA), "-U", "fitnova", "-E", "UTF8", "--locale=C", "-A", "trust", quiet=True)
    if not listening():
        run(program("pg_ctl"), "-D", str(DATA), "-l", str(DATA / "server.log"), "-w", "-t", "180", "-o", f"-p {PORT} -c listen_addresses=127.0.0.1", "start", quiet=True, apart=True)
    for name in ("fitnova", "fitnova_test"):
        run(program("createdb"), "-h", "127.0.0.1", "-p", PORT, "-U", "fitnova", name, check=False, quiet=True)
    print(f"PostgreSQL is ready at postgresql+psycopg://fitnova@127.0.0.1:{PORT}/fitnova")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "start"
    if command == "start":
        start()
    elif command == "stop" and running():
        run(program("pg_ctl"), "-D", str(DATA), "-m", "fast", "stop")
    else:
        print("running" if running() else "stopped")
