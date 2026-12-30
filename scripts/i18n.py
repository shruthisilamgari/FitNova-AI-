"""Finds every sentence the app can show and keeps the translations in frontend/i18n complete.

python scripts/i18n.py check                    every language has every sentence, with the same {values}
python scripts/i18n.py missing fr words.txt     writes the untranslated sentences, one per line
python scripts/i18n.py add fr words.txt fr.txt  adds a translated copy of that file (same lines, same order)

English text is the key, so new text in the code is picked up here by itself.
"""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS, APP, OUT = ROOT / "frontend" / "js", ROOT / "backend" / "app", ROOT / "frontend" / "i18n"
LANGUAGES = ("hi", "te", "fr", "es")
STR = r"""'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)\""""
HUMAN = re.compile(r"^(?:[A-Z][a-z]|[A-Z] |AI |\{|\d)[^<>=;]*$")
# Words in code that look like sentences but are never shown, or are names that stay as they are.
KEEP = {"Accept", "Accept-Language", "Content-Type", "Escape", "Enter", "ArrowLeft", "ArrowRight", "End", "Tab", "FitNova", "FitNova AI",
        "GET", "Asia/Kolkata", "MacIntel", "PushManager", "English", "Español", "Français", "Lunch could not be found.", "Authorization",
        "USDA FoodData Central, SR Legacy", "2-digit", "AbortError", "Backspace", "NotAllowedError", "NotFoundError", "Idempotency-Key",
        "Idempotency-Replay", "Service worker not registered", "1 1/2 cups", "NotSupportedError", "300px"}

# A letter from the other Indian script looks right to nobody who reads it, and is easy to miss.
WRONG_SCRIPT = {"hi": re.compile("[\u0c00-\u0c7f]"), "te": re.compile("[\u0900-\u0963\u0966-\u097f]"),
                "fr": re.compile("[\u0900-\u0d7f]"), "es": re.compile("[\u0900-\u0d7f]")}


def unescape(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def js_strings() -> list[str]:
    """Text passed to t() or plural(), and other literals that read like interface text, page by page."""
    out = []
    for path in sorted(JS.rglob("*.js")):
        if path.name.startswith("_"):
            continue
        src = path.read_text(encoding="utf-8")
        found = [(m.start(), m[1] or m[2] or "") for m in re.finditer(r"\bt\(\s*(?:" + STR + ")", src)]
        for m in re.finditer(r"\bplural\([^'\"]*?(?:" + STR + r")\s*,\s*(?:" + STR + ")", src):
            found += [(m.start(), m[1] or m[2] or ""), (m.start(), m[3] or m[4] or "")]
        for m in re.finditer(STR, src):
            s = unescape(m[1] or m[2] or "")
            if HUMAN.match(s) and re.search(r"[a-z]{2}", s):
                found.append((m.start(), m[1] or m[2]))
        out += [unescape(s) for _, s in sorted(found, key=lambda x: x[0])]
    return out


def py_strings() -> list[str]:
    out = []
    catalog = ast.parse((APP / "catalog.py").read_text(encoding="utf-8"))
    for node in catalog.body:
        if isinstance(node, ast.Assign) and node.targets[0].id != "LANGUAGES":
            for d in [n for n in ast.walk(node.value) if isinstance(n, ast.Dict)]:
                out += [v.value for k, v in zip(d.keys, d.values) if isinstance(v, ast.Constant) and k.value != "area"]
    for path in [*sorted((APP / "routers").glob("*.py")), *sorted((APP / "services").rglob("*.py")), APP / "deps.py", APP / "main.py", APP / "errors.py"]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                at = {"ApiError": 2, "failure": 2, "locked": 0}.get(name)
                if at is not None and len(node.args) > at and isinstance(node.args[at], ast.Constant):
                    out.append(node.args[at].value)
                if name == "not_found":
                    out.append(f"{node.args[0].value if node.args else 'That item'} could not be found.")
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value in ("title", "why", "effect", "text", "body", "label", "message") \
                            and isinstance(v, ast.Constant) and isinstance(v.value, str) and HUMAN.match(v.value):
                        out.append(v.value)
            if isinstance(node, ast.FunctionDef) and node.name == "field_message":
                out += [r.value.value for r in ast.walk(node) if isinstance(r, ast.Return) and isinstance(r.value, ast.Constant)]
                out += [c.value for r in ast.walk(node) if isinstance(r, ast.IfExp) for c in (r.body, r.orelse)]
    # These modules hold sentences in tables and tuples, so every sentence in them counts.
    for name in ("services/reviews.py", "services/planner.py", "services/devices.py", "services/nutrition.py", "routers/ai.py"):
        tree = ast.parse((APP / name).read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        parts = {id(c) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for c in ast.walk(n)}
        out += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs | parts
                and HUMAN.match(n.value) and re.search("[a-z]{2}", n.value) and not re.match(r"[A-Z][a-z]+(-[A-Z][a-z]+)+$|That \w+$|Bearer", n.value)]
    for c in json.loads((APP / "seed" / "challenges.json").read_text(encoding="utf-8")):
        out += [c["title"], c["summary"], c["badge"], *c["tasks"]]
    return out


def library_strings() -> list[str]:
    """Foods, recipes, exercises and help articles. Only the names of recipes stay as they are."""
    sys.path.insert(0, str(ROOT / "backend"))
    from app.seed.loader import parse_exercises, parse_knowledge, parse_recipes
    foods = json.loads((APP / "seed" / "foods.json").read_text(encoding="utf-8"))["foods"]
    recipes, moves = parse_recipes(), parse_exercises()
    out = [f["aisle"] for f in foods] + [f["name"] for f in foods] + [f["proxy"] for f in foods if f["proxy"]]
    out += [i["label"] for r in recipes for i in r["ingredients"] if i["label"]]
    out += [m[0].upper() + m[1:] for e in moves for m in e["muscles"]]
    out += [r["summary"] for r in recipes]
    out += [text for r in recipes for text in (*r["steps"], *r["swaps"], r["rest_note"], r["serving_note"]) if text]
    out += [e["name"] for e in moves] + [text for k in parse_knowledge() for text in (k["title"], k["text"])]
    for e in moves:
        out += [e["summary"], e["start"], *e["steps"], e["inhale"], e["exhale"], *e["cues"], *e["mistakes"], *e["benefits"], e["easier"], e["harder"], e["safety"]]
    return out


def everything() -> list[str]:
    return [s for s in dict.fromkeys([*js_strings(), *py_strings(), *library_strings()]) if s not in KEEP and re.search(r"[A-Za-z]{2}|\} \w", s)]


def load(code: str) -> dict:
    path = OUT / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def values(s: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}", s))


def problems(code: str, wanted: list[str]) -> list[str]:
    table = load(code)
    out = [f"{code}: not translated: {s}" for s in wanted if not table.get(s)]
    out += [f"{code}: values differ: {s} -> {table[s]}" for s in wanted if table.get(s) and values(s) != values(table[s])]
    out += [f"{code}: letters of another script: {s}" for s in table if (bad := WRONG_SCRIPT.get(code)) and bad.search(table[s])]
    return out + [f"{code}: no longer used: {s}" for s in table.keys() - set(wanted)]


def lines(path: str, english: list[str] | None = None) -> list[str]:
    """In a translated file, "= English sentence" says which sentence comes next, so a skipped line is noticed close by."""
    out = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if english and line.startswith("= "):
            if line[2:] not in english:
                raise SystemExit(f"{path}:{n}: no such sentence: {line[2:]}")
            if (at := english.index(line[2:])) != len(out):
                raise SystemExit(f"{path}:{n}: {len(out) - at:+d} lines before this mark")
        elif line:
            out.append(line)
    return out


def tidy(code: str, s: str) -> str:
    if code == "fr":  # French puts a space that cannot break before these signs
        s = re.sub(r" ([?!;])", "\u202f\\1", s)
        s = s.replace(" :", "\u00a0:").replace("« ", "«\u00a0").replace(" »", "\u00a0»")
    return s


def main(args: list[str]) -> int:
    wanted = everything()
    if args[:1] == ["missing"]:
        table = load(args[1])
        todo = [s for s in wanted if not table.get(s)]
        Path(args[2]).write_text("".join(f"{s}\n" for s in todo), encoding="utf-8", newline="\n")
        print(f"{len(todo)} sentences, {sum(map(len, todo))} characters")
        return 0
    if args[:1] == ["add"]:
        english = lines(args[2])
        other = [tidy(args[1], s) for s in lines(args[3], english)]
        if len(english) < len(other):
            raise SystemExit(f"{len(english)} sentences but {len(other)} translations")
        table = {**load(args[1]), **dict(zip(english, other))}
        OUT.mkdir(exist_ok=True)
        (OUT / f"{args[1]}.json").write_text(json.dumps({s: table[s] for s in wanted if s in table}, ensure_ascii=False, indent=0) + "\n",
                                             encoding="utf-8", newline="\n")
        wrong = [f"{s} -> {table[s]}" for s in english[:len(other)] if values(s) != values(table[s])]
        print(f"{args[1]}: {len(other)} added, {sum(s in table for s in wanted)} of {len(wanted)} done", *wrong, sep="\n")
        return bool(wrong)
    found = [p for code in LANGUAGES for p in problems(code, wanted)]
    print("\n".join(found[:40]) or f"{len(wanted)} sentences in {len(LANGUAGES)} languages: complete")
    if len(found) > 40:
        print(f"... and {len(found) - 40} more")
    return bool(found)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
