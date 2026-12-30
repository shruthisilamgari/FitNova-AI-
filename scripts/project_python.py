"""Import this first in a script that needs the installed packages: it starts the script again with the project's own Python."""
import subprocess
import sys
from pathlib import Path

from dev import python

if not Path(python()).exists():
    sys.exit("Please run this first: python scripts/dev.py setup")
if Path(sys.prefix).resolve() != Path(python()).resolve().parents[1]:
    sys.exit(subprocess.run([python(), *sys.argv]).returncode)
