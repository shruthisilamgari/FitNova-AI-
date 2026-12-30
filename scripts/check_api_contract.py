"""Every server address the web pages call must exist, with the right method, and no page link may lead nowhere.

Reads the server's routes from its Python syntax tree and the calls from the JavaScript, without starting either.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOLE = re.compile(r"\$\{(?:[^{}]|\{[^{}]*\})*\}")
CALLS = [
    (re.compile(r"\bget\(\s*(['`])(/[^'`]*)\1"), "GET"),
    (re.compile(r"\b(?:send|save)\(\s*'(\w+)'\s*,\s*(['`])(/[^'`]*)\2"), None),
    (re.compile(r"\b(?:upload|stream)\(\s*(['`])(/[^'`]*)\1"), "POST"),
]


def server_routes() -> set[tuple[str, str]]:
    found = set()
    for path in (ROOT / "backend/app").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        prefix = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "APIRouter":
                prefix[node.targets[0].id] = next((k.value.value for k in node.value.keywords if k.arg == "prefix"), "")
        for node in ast.walk(tree):
            for mark in getattr(node, "decorator_list", []):
                if isinstance(mark, ast.Call) and isinstance(mark.func, ast.Attribute) and mark.func.attr in ("get", "post", "put", "patch", "delete") and mark.args:
                    owner = getattr(mark.func.value, "id", "")
                    if owner in prefix or owner == "app":
                        found.add((mark.func.attr.upper(), prefix.get(owner, "") + mark.args[0].value))
    return found


def shape(path: str) -> str:
    path = HOLE.sub("*", path).split("?")[0]
    path = re.sub(r"\{[^}]*\}", "*", path)
    # A hole glued to the end of a word is a query string, such as `/recipes${filters}`.
    return re.sub(r"(?<=\w)\*$", "", path).rstrip("/")


def matches(call: str, route: str) -> bool:
    """A value filled in by the page may stand for a fixed part of an address, such as the only device's name."""
    a, b = call.split("/"), route.split("/")
    return len(a) == len(b) and all(x == y or x == "*" for x, y in zip(a, b))


def main() -> int:
    routes = {(m, shape(p)) for m, p in server_routes()}
    wrong, calls = [], 0
    pages = (ROOT / "frontend/js/routes.js", ROOT / "frontend/js/main.js", ROOT / "frontend/js/nav.js")
    known = "\n".join(p.read_text(encoding="utf-8") for p in pages if p.exists()) + (ROOT / "frontend/js/shell.js").read_text(encoding="utf-8")
    for path in sorted((ROOT / "frontend/js").rglob("*.js")):
        if "vendor" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        where = path.relative_to(ROOT).as_posix()
        for pattern, fixed in CALLS:
            for hit in pattern.finditer(text):
                method, target = (fixed, hit[2]) if fixed else (hit[1], hit[3])
                calls += 1
                if not any(method == m and matches("/api" + shape(target), r) for m, r in routes):
                    wrong.append(f"{where}: {method} /api{target}")
        for link in re.findall(r"""(?:href=|go\()["'`]+(/app/[a-z-]+)""", text):
            if link.removeprefix("/app/") not in known:
                wrong.append(f"{where}: link to {link}")
    print("\n".join(wrong) or f"{calls} calls from the pages match the server's {len(routes)} addresses")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
