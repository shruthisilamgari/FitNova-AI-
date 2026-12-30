"""Run every test and check side by side: python scripts/test.py

The backend tests are dealt out to a few processes, each with its own throwaway database, so they never affect each other. Starting
Python and PostgreSQL costs more than most tests do, so a few long-lived processes finish sooner than many short ones.
"""
import project_python  # noqa: F401  (first: the packages live in the project's own Python)

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKERS = 3


def run(name, cmd, env):
    began = time.time()
    r = subprocess.run(cmd, cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       shell=isinstance(cmd, str))
    return name, r.returncode, time.time() - began, r.stdout + r.stderr


def checks():
    """The short scripts run one after another beside the test processes."""
    out = [run("frontend", 'node --test "frontend/tests/*.test.mjs"', {})]
    out.append(run("translations", [sys.executable, "scripts/i18n.py", "check"], {}))
    return out + [run(p.stem, [sys.executable, str(p)], {}) for p in sorted((ROOT / "scripts").glob("check_*.py"))]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    began = time.time()
    total = failed = 0
    with ThreadPoolExecutor(WORKERS + 1) as pool:
        jobs = [pool.submit(lambda n=n: [run(f"backend {n}/{WORKERS}", [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "backend/tests"],
                                             {"TEST_PART": f"{n}/{WORKERS}"})]) for n in range(1, WORKERS + 1)]
        for done in as_completed([*jobs, pool.submit(checks)]):
            for name, code, seconds, out in done.result():
                total += 1
                lines = [x for x in out.strip().splitlines() if x.strip()]
                print(f"{'PASS' if code == 0 else 'FAIL'}  {name:<20}{seconds:4.0f}s  {lines[-1][:110] if lines else ''}")
                if code:
                    failed += 1
                    print("\n".join(lines[-60:]))
    print(f"{total - failed} of {total} parts passed in {time.time() - began:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
