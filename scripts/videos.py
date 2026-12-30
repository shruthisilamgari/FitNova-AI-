"""Exercise videos: see which are missing, or put one in the right place.

python scripts/videos.py                              which exercises have a video, and the file names still missing
python scripts/videos.py add "C:\\my video.mp4" push-up  copies it to frontend/videos under the right name
"""
import project_python  # noqa: F401  (first: the packages live in the project's own Python)

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.catalog import AREAS  # noqa: E402
from app.seed.loader import parse_exercises  # noqa: E402
from app.services import videos  # noqa: E402


def show(moves: dict) -> None:
    have = {slug for slug, e in moves.items() if videos.find(slug, e["areas"])}
    for area, title in AREAS.items():
        here = [slug for slug, e in moves.items() if e["areas"][0] == area]
        print(f"\n{title}: {sum(s in have for s in here)} of {len(here)}")
        for slug in here:
            print(f"  {'ready  ' if slug in have else 'missing'}  frontend/videos/{videos.standard_name(slug, [area])}")
    print(f"\n{len(have)} of {len(moves)} exercises have a video.")
    waiting = [slug for slug in sorted(have) if videos.unconfirmed(slug)]
    if waiting:
        print(f"Not shown on the public app until you have the maker's permission: {', '.join(waiting)}")


def add(moves: dict, source: str, slug: str) -> None:
    file = Path(source)
    if slug not in moves:
        raise SystemExit(f"There is no exercise called {slug}. Run this script without anything after it to see all the names.")
    if not file.is_file() or file.suffix.lower() not in videos.VIDEO | videos.POSTER:
        raise SystemExit(f"{file} is not an MP4, WebM or picture file.")
    target = videos.FOLDER / Path(videos.standard_name(slug, moves[slug]["areas"])).with_suffix(file.suffix.lower())
    if target.exists():
        raise SystemExit(f"{target} is already there. Remove it first if you want to replace it.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file, target)
    print(f"Added {target}")


if __name__ == "__main__":
    library = {e["slug"]: e for e in parse_exercises()}
    if sys.argv[1:2] == ["add"] and len(sys.argv) == 4:
        add(library, sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 1:
        show(library)
    else:
        raise SystemExit(__doc__)
