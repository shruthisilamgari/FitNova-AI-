"""The interface translations, used on the server.

The library is stored in English. These tables let a member search it in their own language, and let FitNova answer from it in
that language when no AI model is connected.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

TABLES = Path(__file__).resolve().parents[3] / "frontend" / "i18n"
OTHERS = ("hi", "te", "fr", "es")
WORD = re.compile(r"[^\W_]+(?:[\u0900-\u0D7F]+)*", re.UNICODE)


def fold(text: str) -> str:
    """Lower case, and without accents on Latin letters. Vowel signs in Indian scripts are part of the word and stay."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not "\u0300" <= c <= "\u036f")


def singular(word: str) -> str:
    return word.rstrip("sx") if word.isascii() and len(word) > 3 else word


@lru_cache
def table(language: str) -> dict[str, str]:
    path = TABLES / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8")) if language in OTHERS and path.exists() else {}


@lru_cache
def _folded(language: str) -> list[tuple[str, str]]:
    return [(" " + fold(other), english) for english, other in table(language).items() if len(english) <= 200]


@lru_cache
def _single_words() -> dict[str, str]:
    """One-word translations of short names, such as पालक for Spinach."""
    out: dict[str, str] = {}
    for language in OTHERS:
        for english, other in table(language).items():
            word = fold(other)
            if len(english.split()) <= 2 and WORD.fullmatch(word):
                out.setdefault(singular(word), english)
    return out


def say(text: str, language: str) -> str:
    return table(language).get(text, text)


def english(word: str, language: str) -> list[str]:
    """The English texts whose translation contains this word. In Latin scripts the word must start one of theirs."""
    word = fold(word).strip()
    if len(word) < 2 or not table(language):
        return []
    look_for = f" {word}" if word.isascii() else word
    return [text for other, text in _folded(language) if look_for in other]


def hints(question: str) -> str:
    """English names for the words of a question asked in another language."""
    known = _single_words()
    asked = [singular(w) for w in WORD.findall(fold(question)) if len(w) > 2]
    return " ".join(dict.fromkeys(known[w] for w in asked if w in known))
