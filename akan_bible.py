#!/usr/bin/env python3
"""Akan (Twi) Bible corpus tool.

Uses the openly licensed Biblica® Twi Bibles from eBible.org (CC BY-SA 4.0), in two
dialects, Asante Twi and Akuapem Twi, aligned verse by verse. The first run downloads
both (about 8 MB, two requests) and saves them; later runs load them instantly. Then
it shows a menu:

  1  Corpus overview          size, tokens, types, (standardised) TTR, top words
  2  Read a passage           "Genesis 1", "gen 1:1-5", "nnwom 23", "1 yoh 4:8"
  3  Search / concordance     word, regex, or POS tag like [NOUN], with references
  4  Frequencies & n-grams
  5  Collocations             PMI, t-score, Dice
  6  POS-tag a passage
  7  Compare dialects         parallel passages, distinctive words, word lookup
  8  Switch dialect           Asante <-> Akuapem
  9  Change scope             whole Bible / Old Testament / New Testament / chosen books
  10 Toggle stopword removal
  11 Export corpus files
  0  Exit

Usage:
    python akan_bible.py                       # start in Asante Twi
    python akan_bible.py --dialect akuapem
    python akan_bible.py --data-dir DIR
"""
from __future__ import annotations

import argparse
import io
import json
import math
import pickle
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import regex
import requests

SCRIPT_DIR = Path(__file__).resolve().parent
N_OT_BOOKS = 39  # books 1-39 Old Testament, 40-66 New Testament

EDITIONS = {
    "asante": {
        "ebible_id": "twiasante",
        "label": "Asante Twi",
        "title": "Biblica® Wɔnhia ɛho kwamma nwoma Asante Twi Nkwa Asɛm",
    },
    "akuapem": {
        "ebible_id": "twi",
        "label": "Akuapem Twi",
        "title": "Biblica® Wonhia ɛho kwamma nhoma Akuapem Twi Nkwa Asɛm",
    },
}
ZIP_URL = "https://eBible.org/Scriptures/{id}_vpl.zip"
ATTRIBUTION = ("Text: {title}, © 1996, 2020 Biblica, Inc. Licensed under CC BY-SA 4.0 "
               "(https://creativecommons.org/licenses/by-sa/4.0/). Source: eBible.org. "
               "Files derived from it (e.g. stopword-removed text) are modified versions and "
               "must be shared under the same licence, without the Biblica® trademark in their title.")

BOOKS = [  # (USFM code, English, Asante Twi, Akuapem Twi)
    ("GEN", "Genesis", "1 Mose", "1 Mose"),
    ("EXO", "Exodus", "2 Mose", "2 Mose"),
    ("LEV", "Leviticus", "3 Mose", "3 Mose"),
    ("NUM", "Numbers", "4 Mose", "4 Mose"),
    ("DEU", "Deuteronomy", "5 Mose", "5 Mose"),
    ("JOS", "Joshua", "Yosua", "Yosua"),
    ("JDG", "Judges", "Atemmufoɔ", "Atemmufo"),
    ("RUT", "Ruth", "Rut", "Rut"),
    ("1SA", "1 Samuel", "1 Samuel", "1 Samuel"),
    ("2SA", "2 Samuel", "2 Samuel", "2 Samuel"),
    ("1KI", "1 Kings", "1 Ahemfo", "1 Ahemfo"),
    ("2KI", "2 Kings", "2 Ahemfo", "2 Ahemfo"),
    ("1CH", "1 Chronicles", "1 Berɛsosɛm", "1 Beresosɛm"),
    ("2CH", "2 Chronicles", "2 Berɛsosɛm", "2 Beresosɛm"),
    ("EZR", "Ezra", "Ɛsra", "Ɛsra"),
    ("NEH", "Nehemiah", "Nehemia", "Nehemia"),
    ("EST", "Esther", "Ɛster", "Ɛster"),
    ("JOB", "Job", "Hiob", "Hiob"),
    ("PSA", "Psalms", "Nnwom", "Nnwom"),
    ("PRO", "Proverbs", "Mmɛbusɛm", "Mmebusɛm"),
    ("ECC", "Ecclesiastes", "Ɔsɛnkafoɔ", "Ɔsɛnkafo"),
    ("SNG", "Song of Songs", "Nnwom Mu Dwom", "Nnwom Mu Dwom"),
    ("ISA", "Isaiah", "Yesaia", "Yesaia"),
    ("JER", "Jeremiah", "Yeremia", "Yeremia"),
    ("LAM", "Lamentations", "Kwadwom", "Kwadwom"),
    ("EZK", "Ezekiel", "Hesekiel", "Hesekiel"),
    ("DAN", "Daniel", "Daniel", "Daniel"),
    ("HOS", "Hosea", "Hosea", "Hosea"),
    ("JOL", "Joel", "Yoɛl", "Yoɛl"),
    ("AMO", "Amos", "Amos", "Amos"),
    ("OBA", "Obadiah", "Obadia", "Obadia"),
    ("JON", "Jonah", "Yona", "Yona"),
    ("MIC", "Micah", "Mika", "Mika"),
    ("NAM", "Nahum", "Nahum", "Nahum"),
    ("HAB", "Habakkuk", "Habakuk", "Habakuk"),
    ("ZEP", "Zephaniah", "Sefania", "Sefania"),
    ("HAG", "Haggai", "Hagai", "Hagai"),
    ("ZEC", "Zechariah", "Sakaria", "Sakaria"),
    ("MAL", "Malachi", "Malaki", "Malaki"),
    ("MAT", "Matthew", "Mateo", "Mateo"),
    ("MRK", "Mark", "Marko", "Marko"),
    ("LUK", "Luke", "Luka", "Luka"),
    ("JHN", "John", "Yohane", "Yohane"),
    ("ACT", "Acts", "Asomafoɔ", "Asomafo"),
    ("ROM", "Romans", "Romafoɔ", "Romafo"),
    ("1CO", "1 Corinthians", "1 Korintofoɔ", "1 Korintofo"),
    ("2CO", "2 Corinthians", "2 Korintofoɔ", "2 Korintofo"),
    ("GAL", "Galatians", "Galatifoɔ", "Galatifo"),
    ("EPH", "Ephesians", "Efesofoɔ", "Efesofo"),
    ("PHP", "Philippians", "Filipifoɔ", "Filipifo"),
    ("COL", "Colossians", "Kolosefoɔ", "Kolosefo"),
    ("1TH", "1 Thessalonians", "1 Tesalonikafoɔ", "1 Tesalonikafo"),
    ("2TH", "2 Thessalonians", "2 Tesalonikafoɔ", "2 Tesalonikafo"),
    ("1TI", "1 Timothy", "1 Timoteo", "1 Timoteo"),
    ("2TI", "2 Timothy", "2 Timoteo", "2 Timoteo"),
    ("TIT", "Titus", "Tito", "Tito"),
    ("PHM", "Philemon", "Filemon", "Filemon"),
    ("HEB", "Hebrews", "Hebrifoɔ", "Hebrifo"),
    ("JAS", "James", "Yakobo", "Yakobo"),
    ("1PE", "1 Peter", "1 Petro", "1 Petro"),
    ("2PE", "2 Peter", "2 Petro", "2 Petro"),
    ("1JN", "1 John", "1 Yohane", "1 Yohane"),
    ("2JN", "2 John", "2 Yohane", "2 Yohane"),
    ("3JN", "3 John", "3 Yohane", "3 Yohane"),
    ("JUD", "Jude", "Yuda", "Yuda"),
    ("REV", "Revelation", "Adiyisɛm", "Adiyisɛm"),
]

DEFAULT_STOPWORDS = [
    "o", "na", "ne", "enye", "dee", "mmom", "nti", "se", "a", "biara", "ho", "ha", "mu", "so",
    "me", "wo", "ono", "ye", "mo", "won", "bi", "no", "yi", "wei", "yei", "saa", "koraa", "enna",
    "anso", "nanso", "senea", "efiri", "enam", "beye", "nyinaa", "kakra", "pii", "dodo", "ara",
    "nko", "nkutoo", "paa", "ampaa", "mpo",
]

TOKEN_RE = regex.compile(r"\p{L}+(?:[’'ʼ\-]\p{L}+)*|\d+")
WORD_RE = regex.compile(r"\p{L}")
SENT_SPLIT_RE = regex.compile(r"(?<=[.!?;:])\s+")
FOLD_TABLE = str.maketrans({"ɛ": "e", "ɔ": "o"})


# ---------------------------------------------------------------- text helpers

def fold(s: str) -> str:
    """Lower-case and strip Twi-specific letters/diacritics: 'Ɔsɛ' -> 'ose'.
    Used to match stopwords and book names regardless of ɛ/ɔ spelling."""
    s = unicodedata.normalize("NFD", s.lower().translate(FOLD_TABLE))
    return "".join(c for c in s if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


def words_only(tokens: list[str]) -> list[str]:
    return [t for t in tokens if WORD_RE.search(t)]


# ---------------------------------------------------------------- downloading

# ---------------------------------------------------------------- download

def ensure_downloaded(data_dir: Path) -> None:
    """Download each edition's verse-per-line XML once; afterwards do nothing."""
    for key, ed in EDITIONS.items():
        xml_path = data_dir / f"{key}_vpl.xml"
        if xml_path.exists():
            continue
        url = ZIP_URL.format(id=ed["ebible_id"])
        print(f"Downloading {ed['label']} Bible from eBible.org ...")
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            # read only the members we need, by exact name (never extract arbitrary paths)
            xml_path.write_bytes(z.read(f"{ed['ebible_id']}_vpl.xml"))
            about = f"{ed['ebible_id']}_about.htm"
            if about in z.namelist():
                (data_dir / f"{key}_about.htm").write_bytes(z.read(about))
        print(f"  saved {xml_path}")


def load_edition(data_dir: Path, key: str) -> dict[tuple[int, int, int], str]:
    code_to_idx = {code: i for i, (code, *_rest) in enumerate(BOOKS, 1)}
    verses = {}
    for el in ET.parse(data_dir / f"{key}_vpl.xml").getroot().iter("v"):
        b = code_to_idx.get(el.get("b"))
        if b is None:
            continue
        text = unicodedata.normalize("NFC", " ".join((el.text or "").split()))
        if text:
            # a few verses are combined in the source (v="19-22"); key them by the first number
            first = regex.match(r"\d+", el.get("v", ""))
            if first:
                verses[(b, int(el.get("c")), int(first.group()))] = text
    return verses


# ---------------------------------------------------------------- corpus

class Corpus:
    def __init__(self, data_dir: Path, dialect: str = "asante"):
        self.data_dir = data_dir
        self.results_dir = data_dir / "results"
        self.results_dir.mkdir(exist_ok=True)
        self.books = {i: {"code": code, "en": en, "names": {"asante": asa, "akuapem": aku}}
                      for i, (code, en, asa, aku) in enumerate(BOOKS, 1)}
        self.texts = {key: load_edition(data_dir, key) for key in EDITIONS}
        for i, b in self.books.items():
            b["chapters"] = max((c for (bk, c, _v) in self.texts["asante"] if bk == i), default=0)

        sw_path = data_dir / "akan_stopwords.json"
        if not sw_path.exists():
            sw_path.write_text(json.dumps(DEFAULT_STOPWORDS, ensure_ascii=False, indent=1), encoding="utf-8")
        self.stopwords = {fold(w) for w in json.loads(sw_path.read_text(encoding="utf-8"))}

        self.scope = set(self.books)
        self.remove_stopwords = True
        self._tagger = None
        self.set_dialect(dialect)

    def set_dialect(self, key: str) -> None:
        self.dialect = key
        for b in self.books.values():
            b["name"] = b["names"][key]
        self.verses = [{"book": b, "chapter": c, "verse": v, "text": t, "tokens": tokenize(t)}
                       for (b, c, v), t in sorted(self.texts[key].items())]
        self._tags: dict[int, list[str]] = {}

    def other_dialect(self) -> str:
        return next(k for k in EDITIONS if k != self.dialect)

    def label(self, key: str | None = None) -> str:
        return EDITIONS[key or self.dialect]["label"]

    def scope_name(self) -> str:
        if self.scope == set(self.books):
            return "Whole Bible"
        if self.scope == self.ot():
            return "Old Testament"
        if self.scope == self.nt():
            return "New Testament"
        names = [self.books[i]["name"] for i in sorted(self.scope)]
        return ", ".join(names) if len(names) <= 4 else f"{len(names)} books"

    def ot(self) -> set[int]:
        return {i for i in self.books if i <= N_OT_BOOKS}

    def nt(self) -> set[int]:
        return {i for i in self.books if i > N_OT_BOOKS}

    def in_scope(self):
        for i, v in enumerate(self.verses):
            if v["book"] in self.scope:
                yield i, v

    def ref(self, v: dict) -> str:
        return f"{self.books[v['book']]['name']} {v['chapter']}:{v['verse']}"

    def is_stop(self, w: str) -> bool:
        return fold(w) in self.stopwords

    def analysis_words(self, v: dict) -> list[str | None]:
        """Lower-cased words of a verse; stopwords become None when removal is on,
        so n-grams never bridge a removed word."""
        out = []
        for t in words_only(v["tokens"]):
            w = t.lower()
            out.append(None if self.remove_stopwords and self.is_stop(w) else w)
        return out

    # --- book / passage lookup
    def find_book(self, query: str) -> list[int]:
        q = fold(query).replace(" ", "")
        exact, prefix = [], []
        for i, b in self.books.items():
            keys = {fold(k).replace(" ", "") for k in (b["code"], b["en"], *b["names"].values())}
            if q in keys:
                exact.append(i)
            elif any(k.startswith(q) for k in keys):
                prefix.append(i)
        return exact or prefix

    def parse_reference(self, text: str):
        m = regex.match(r"^\s*(.+?)\s+(\d+)(?::(\d+)(?:\s*-\s*(\d+))?)?\s*$", text)
        if not m:
            return None, "Use the form: Book Chapter[:Verse[-Verse]], e.g. 'Genesis 1' or 'gen 1:1-5'."
        matches = self.find_book(m.group(1))
        if not matches:
            return None, f"No book matches '{m.group(1)}'."
        if len(matches) > 1:
            return None, "Ambiguous book: " + ", ".join(self.books[i]["name"] for i in matches)
        ch = int(m.group(2))
        v1 = int(m.group(3)) if m.group(3) else 1
        v2 = int(m.group(4)) if m.group(4) else (v1 if m.group(3) else 999)
        sel = [(i, v) for i, v in enumerate(self.verses)
               if v["book"] == matches[0] and v["chapter"] == ch and v1 <= v["verse"] <= v2]
        if not sel:
            return None, f"Nothing found for {self.books[matches[0]]['name']} {ch}" + (f":{v1}" if m.group(3) else "")
        return sel, None

    # --- POS tagger
    def tagger(self):
        if self._tagger is None:
            for p in (SCRIPT_DIR / "twi_pos_model.pkl",
                      SCRIPT_DIR.parent / "akcorp_package" / "models" / "twi_pos_model.pkl",
                      self.data_dir / "twi_pos_model.pkl"):
                if p.exists():
                    with open(p, "rb") as f:
                        self._tagger = pickle.load(f)
                    break
            else:
                self._tagger = False
        return self._tagger

    def tags_for(self, i: int) -> list[str]:
        if i not in self._tags:
            t = self.tagger()
            toks = self.verses[i]["tokens"]
            self._tags[i] = [tag for _, tag in t.tag(toks)] if (t and toks) else ["?"] * len(toks)
        return self._tags[i]

    # --- output
    def report(self, name: str, lines: list[str], show: int | None = None) -> None:
        path = self.results_dir / f"{name}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        shown = lines if show is None else lines[:show]
        print("\n".join(shown))
        if show is not None and len(lines) > show:
            print(f"... ({len(lines) - show} more lines)")
        print(f"\n[saved to {path}]")


# ---------------------------------------------------------------- menu actions

def header(c: Corpus, title: str) -> list[str]:
    return [f"{title}", f"Dialect: {c.label()} | scope: {c.scope_name()} | "
            f"stopword removal: {'on' if c.remove_stopwords else 'off'}", ""]


def overview(c: Corpus):
    verses = list(c.in_scope())
    all_words = [t.lower() for _, v in verses for t in words_only(v["tokens"])]
    content = [w for w in all_words if not c.is_stop(w)]
    n, types = len(all_words), len(set(all_words))
    counts = Counter(content if c.remove_stopwords else all_words)
    hapax = sum(1 for f in Counter(all_words).values() if f == 1)
    # standardised TTR: mean TTR over consecutive 1,000-word chunks (comparable across sizes)
    chunks = [all_words[i:i + 1000] for i in range(0, n - 999, 1000)]
    sttr = sum(len(set(ch)) / 1000 for ch in chunks) / len(chunks) if chunks else float("nan")
    chapters = {(v["book"], v["chapter"]) for _, v in verses}

    L = header(c, "CORPUS OVERVIEW")
    L += [f"Books:     {len({v['book'] for _, v in verses})}",
          f"Chapters:  {len(chapters)}",
          f"Verses:    {len(verses)}",
          f"Word tokens (all):              {n:,}",
          f"Word tokens (stopwords removed): {len(content):,}",
          f"Word types:                     {types:,}",
          f"Type-token ratio:               {types / n:.4f}" if n else "Type-token ratio: n/a",
          f"Standardised TTR (per 1,000):   {sttr:.4f}",
          f"Hapax legomena (freq = 1):      {hapax:,}",
          f"Mean verse length (words):      {n / len(verses):.1f}" if verses else "",
          "", "Top 20 words:"]
    L += [f"  {w:<20} {f:>7,}" for w, f in counts.most_common(20)]
    letters = Counter(ch for w in all_words for ch in w if ch.isalpha())
    L += ["", "Top 10 letters:", "  " + "  ".join(f"{ch}:{f:,}" for ch, f in letters.most_common(10))]
    if len(c.scope) > 1:
        L += ["", f"{'Book':<22} {'Chapters':>8} {'Verses':>7} {'Words':>8}"]
        per = Counter(v["book"] for _, v in verses)
        words_per = Counter()
        for _, v in verses:
            words_per[v["book"]] += len(words_only(v["tokens"]))
        for b in sorted(per):
            L.append(f"{c.books[b]['name']:<22} {c.books[b]['chapters']:>8} {per[b]:>7} {words_per[b]:>8,}")
    c.report("overview", L)


def read_passage(c: Corpus):
    sel, err = c.parse_reference(input("Passage (e.g. Genesis 1, nnwom 23, 1 yoh 4:7-12): "))
    if err:
        print(err)
        return
    L = [f"{c.ref(sel[0][1]).rsplit(':', 1)[0]}", ""]
    L += [f"{v['verse']:>3}  {v['text']}" for _, v in sel]
    c.report("passage", L)


def search(c: Corpus):
    q = input("Search: word, regex (e.g. .*ɛ$ or ^nyame.*), or POS tag (e.g. [NOUN]): ").strip()
    if not q:
        return
    mode = "word"
    if q.startswith("[") and q.endswith("]") and q[1:-1].isalpha():
        mode, target = "tag", q[1:-1].upper()
        if not c.tagger():
            print("POS model (twi_pos_model.pkl) not found; tag search unavailable.")
            return
        print("Tagging verses (first time takes a moment)...")
    elif any(ch in q for ch in ".*+?^$[]()|\\"):
        mode = "regex"
        try:
            rx = regex.compile(q if q.startswith("^") or q.endswith("$") else f"^(?:{q})$", regex.IGNORECASE)
        except regex.error as e:
            print(f"Invalid regex: {e}")
            return
    else:
        target = fold(q) if q == fold(q) else q.lower()  # 'nyame' also matches 'Nyame'; 'sɛ' stays exact

    window, hits = 5, []
    for i, v in c.in_scope():
        toks = v["tokens"]
        tags = c.tags_for(i) if mode == "tag" else None
        for j, t in enumerate(toks):
            if mode == "tag":
                ok = tags[j] == target
            elif mode == "regex":
                ok = bool(rx.match(t))
            else:
                ok = (fold(t) if q == fold(q) else t.lower()) == target
            if ok:
                left = " ".join(toks[max(0, j - window):j])
                right = " ".join(toks[j + 1:j + 1 + window])
                kw = f"{t}/{tags[j]}" if tags else t
                hits.append((c.ref(v), left, kw, right, t.lower()))

    L = header(c, f"CONCORDANCE for '{q}' ({mode} search)")
    L.append(f"Matches: {len(hits):,} in {len({h[0] for h in hits}):,} verses")
    if mode != "word" and hits:
        L.append("Most frequent matching forms: " +
                 ", ".join(f"{w} ({f})" for w, f in Counter(h[4] for h in hits).most_common(10)))
    L.append("")
    L += [f"{r:<20} {l[-40:]:>40}  [{k}]  {rt[:40]}" for r, l, k, rt, _ in hits]
    c.report("search_results", L, show=60)


def ngrams(c: Corpus, word: str | None = None):
    uni, bi, tri = Counter(), Counter(), Counter()
    for _, v in c.in_scope():
        ws = c.analysis_words(v)
        uni.update(w for w in ws if w)
        for k, counter in ((2, bi), (3, tri)):
            for j in range(len(ws) - k + 1):
                g = ws[j:j + k]
                if all(g):
                    counter[" ".join(g)] += 1
    if word:
        target = word.strip().lower()
        has = lambda g: target in g.split()
        bi = Counter({g: f for g, f in bi.items() if has(g)})
        tri = Counter({g: f for g, f in tri.items() if has(g)})
    L = header(c, f"FREQUENCIES & N-GRAMS" + (f" for '{word}'" if word else ""))
    if word:
        L.append(f"Frequency of '{target}': {uni.get(target, 0):,}"
                 + ("  (it is a stopword: turn stopword removal off with option 8)"
                    if c.remove_stopwords and c.is_stop(target) else ""))
    else:
        L += ["Top 20 words:"] + [f"  {w:<25} {f:>7,}" for w, f in uni.most_common(20)]
    L += ["", "Top bigrams:"] + ([f"  {g:<35} {f:>6,}" for g, f in bi.most_common(20)] or ["  none"])
    L += ["", "Top trigrams:"] + ([f"  {g:<45} {f:>6,}" for g, f in tri.most_common(20)] or ["  none"])
    c.report("ngrams" + (f"_{fold(target)}" if word else ""), L)


def collocations(c: Corpus, word: str | None = None, min_freq: int = 5):
    uni, pairs = Counter(), Counter()
    for _, v in c.in_scope():
        ws = c.analysis_words(v)
        uni.update(w for w in ws if w)
        pairs.update((a, b) for a, b in zip(ws, ws[1:]) if a and b)
    N = sum(uni.values())
    rows = []
    target = word.strip().lower() if word else None
    for (a, b), f in pairs.items():
        if f < min_freq or (target and target not in (a, b)):
            continue
        fa, fb = uni[a], uni[b]
        rows.append((f"{a} {b}", f, math.log2(f * N / (fa * fb)), (f - fa * fb / N) / math.sqrt(f), 2 * f / (fa + fb)))
    L = header(c, "COLLOCATIONS" + (f" with '{target}'" if target else "") + f" (bigram frequency ≥ {min_freq})")
    L.append("PMI favours rare, exclusive pairs; t-score favours frequent, reliable pairs.")
    for title, key in (("Top 20 by PMI", 2), ("Top 20 by t-score", 3)):
        L += ["", title, f"  {'Bigram':<30} {'Freq':>6} {'PMI':>7} {'t-score':>8} {'Dice':>6}", "  " + "-" * 61]
        top = sorted(rows, key=lambda r: r[key], reverse=True)[:20]
        L += [f"  {g:<30} {f:>6} {p:>7.2f} {t:>8.2f} {d:>6.3f}" for g, f, p, t, d in top] or ["  none"]
    c.report("collocations" + (f"_{fold(target)}" if target else ""), L)


def tag_passage(c: Corpus):
    if not c.tagger():
        print("POS model (twi_pos_model.pkl) not found. Put it next to this script.")
        return
    sel, err = c.parse_reference(input("Passage to tag (e.g. Genesis 1:1-3): "))
    if err:
        print(err)
        return
    L = ["POS TAGS (Universal Dependencies tag set)", ""]
    for i, v in sel:
        L.append(f"{c.ref(v)}: " + " ".join(f"{t}/{g}" for t, g in zip(v["tokens"], c.tags_for(i))))
    tags = Counter(g for i, _ in sel for g in c.tags_for(i))
    L += ["", "Tag counts: " + ", ".join(f"{g} {n}" for g, n in tags.most_common())]
    c.report("pos_tags", L)


def change_scope(c: Corpus):
    print("1: Whole Bible   2: Old Testament   3: New Testament   4: Choose books")
    ch = input("Choice: ").strip()
    if ch == "1":
        c.scope = set(c.books)
    elif ch == "2":
        c.scope = c.ot() or c.scope
    elif ch == "3":
        c.scope = c.nt() or c.scope
    elif ch == "4":
        ids = sorted(c.books)
        for k in range(0, len(ids), 3):
            print("   ".join(f"{j:2d} {c.books[j]['name']:<17}" for j in ids[k:k + 3]))
        raw = input("Book numbers or names, comma-separated (ranges like 40-43 allowed): ")
        new = set()
        for part in raw.split(","):
            part = part.strip()
            if regex.fullmatch(r"\d+\s*-\s*\d+", part):
                a, b = map(int, part.split("-"))
                new |= {k for k in range(a, b + 1) if k in c.books}
            elif part.isdigit() and int(part) in c.books:
                new.add(int(part))
            elif part:
                m = c.find_book(part)
                if len(m) == 1:
                    new.add(m[0])
                else:
                    print(f"  skipped '{part}' ({'ambiguous' if m else 'not found'})")
        if new:
            c.scope = new
    print(f"Scope is now: {c.scope_name()}")




def compare_dialects(c: Corpus):
    a, b = c.dialect, c.other_dialect()
    print(f"1: Parallel passage ({c.label(a)} | {c.label(b)})\n"
          "2: Distinctive words of each dialect (keyness)\n"
          "3: Look up a word: how does the other dialect render these verses?")
    ch = input("Choice: ").strip()
    if ch == "1":
        sel, err = c.parse_reference(input("Passage (e.g. Genesis 1:1-5): "))
        if err:
            print(err)
            return
        L = [f"{c.ref(sel[0][1]).rsplit(':', 1)[0]}   ({c.label(a)} / {c.label(b)})", ""]
        for _, v in sel:
            key = (v["book"], v["chapter"], v["verse"])
            L += [f"{v['verse']:>3} {c.label(a)[:3]}: {v['text']}",
                  f"    {c.label(b)[:3]}: {c.texts[b].get(key, '(missing)')}", ""]
        c.report("parallel_passage", L)
    elif ch == "2":
        keyness(c)
    elif ch == "3":
        word = input(f"Word in {c.label(a)}: ").strip().lower()
        if not word:
            return
        hits = [v for _, v in c.in_scope() if word in (t.lower() for t in v["tokens"])]
        L = header(c, f"'{word}' in {c.label(a)}, with the same verses in {c.label(b)}")
        L.append(f"{len(hits):,} verses contain '{word}'. Showing up to 25.\n")
        other_words = Counter()
        for v in hits:
            key = (v["book"], v["chapter"], v["verse"])
            other_words.update({t.lower() for t in tokenize(c.texts[b].get(key, ""))})
        for v in hits[:25]:
            key = (v["book"], v["chapter"], v["verse"])
            L += [f"{c.ref(v)}", f"  {c.label(a)[:3]}: {v['text']}", f"  {c.label(b)[:3]}: {c.texts[b].get(key, '')}", ""]
        # words that appear in the other dialect's version of these verses much more than usual:
        # a quick way to spot the other dialect's equivalent form
        base = Counter()
        for _, v in c.in_scope():
            base.update({t.lower() for t in tokenize(c.texts[b].get((v["book"], v["chapter"], v["verse"]), ""))})
        n_hits, n_all = max(len(hits), 1), max(sum(1 for _ in c.in_scope()), 1)
        # rank by p * log2(p / q): frequent in these verses AND unusual elsewhere
        cands = sorted(((w, f / n_hits, base[w] / n_all) for w, f in other_words.items() if f >= 3),
                       key=lambda x: x[1] * math.log2(x[1] / max(x[2], 1e-9)), reverse=True)[:8]
        if cands:
            L.append(f"Likely {c.label(b)} equivalents (share of these verses vs. all verses):")
            L += [f"  {w:<20} {p:6.1%} vs {q:6.1%}" for w, p, q in cands]
        c.report(f"lookup_{fold(word)}", L, show=200)


def keyness(c: Corpus, min_freq: int = 10, top: int = 25):
    """Dunning log-likelihood (G2) keyness between the two dialects over the current scope."""
    counts = {}
    for key in EDITIONS:
        cnt = Counter()
        for (bk, _c, _v), t in c.texts[key].items():
            if bk in c.scope:
                cnt.update(w.lower() for w in words_only(tokenize(t)))
        counts[key] = cnt
    a, b = c.dialect, c.other_dialect()
    na, nb = sum(counts[a].values()), sum(counts[b].values())
    rows = []
    for w in set(counts[a]) | set(counts[b]):
        fa, fb = counts[a][w], counts[b][w]
        if fa + fb < min_freq:
            continue
        ea, eb = na * (fa + fb) / (na + nb), nb * (fa + fb) / (na + nb)
        g2 = 2 * sum(o * math.log(o / e) for o, e in ((fa, ea), (fb, eb)) if o > 0)
        log_ratio = math.log2(((fa + 0.5) / na) / ((fb + 0.5) / nb))
        rows.append((w, fa, fb, g2, log_ratio))
    L = header(c, f"DISTINCTIVE WORDS: {c.label(a)} vs {c.label(b)}")
    L.append(f"Tokens: {c.label(a)} {na:,} | {c.label(b)} {nb:,}. Ranked by log-likelihood (G2); "
             f"log ratio > 0 means more frequent in {c.label(a)}. Min. combined frequency {min_freq}.")
    for side, sign in ((a, 1), (b, -1)):
        L += ["", f"Most characteristic of {c.label(side)}:",
              f"  {'word':<20} {c.label(a)[:7]:>8} {c.label(b)[:7]:>8} {'G2':>9} {'logR':>6}"]
        sel = sorted((r for r in rows if r[4] * sign > 0), key=lambda r: r[3], reverse=True)[:top]
        L += [f"  {w:<20} {fa:>8,} {fb:>8,} {g2:>9.1f} {lr:>6.2f}" for w, fa, fb, g2, lr in sel]
    c.report("dialect_keyness", L)


def switch_dialect(c: Corpus):
    c.set_dialect(c.other_dialect())
    print(f"Now using the {c.label()} Bible.")


def export(c: Corpus):
    out = c.data_dir / "exports" / c.dialect
    out.mkdir(parents=True, exist_ok=True)
    verses = list(c.in_scope())
    with open(out / "bible_verses.tsv", "w", encoding="utf-8") as f:
        f.write("book_code\tbook\tchapter\tverse\ttext\n")
        for _, v in verses:
            b = c.books[v["book"]]
            f.write(f"{b['code']}\t{b['name']}\t{v['chapter']}\t{v['verse']}\t{v['text']}\n")
    with open(out / "tokens_segmented.txt", "w", encoding="utf-8") as f:
        for _, v in verses:
            for s in SENT_SPLIT_RE.split(v["text"]):
                toks = tokenize(s)
                if toks:
                    f.write(" ".join(toks) + "\n")
    with open(out / "final_verses.txt", "w", encoding="utf-8") as f:
        for _, v in verses:
            kept = [t for t in words_only(v["tokens"]) if not c.is_stop(t)]
            if kept:
                f.write(" ".join(kept) + "\n")
    (out / "ATTRIBUTION.txt").write_text(ATTRIBUTION.format(title=EDITIONS[c.dialect]["title"]) + "\n",
                                         encoding="utf-8")
    print(f"Exported {len(verses):,} verses ({c.label()}, {c.scope_name()}) to {out}/:\n"
          "  bible_verses.tsv      one verse per line with book/chapter/verse\n"
          "  tokens_segmented.txt  one tokenised sentence per line\n"
          "  final_verses.txt      verses with stopwords removed\n"
          "  ATTRIBUTION.txt       licence notice (keep it with the files)")


def write_metadata(c: Corpus):
    path = c.data_dir / "metadata.json"
    if path.exists():
        return
    meta = {"downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "editions": {}}
    for key, ed in EDITIONS.items():
        t = c.texts[key]
        meta["editions"][key] = {
            "title": ed["title"],
            "dialect": ed["label"],
            "language": "Twi (Akan), ISO 639-3: twi",
            "publisher": "Biblica, Inc.",
            "copyright": "© 1996, 2020 Biblica, Inc.",
            "license": "CC BY-SA 4.0",
            "source_url": ZIP_URL.format(id=ed["ebible_id"]),
            "books": len({b for b, _c, _v in t}),
            "chapters": len({(b, ch) for b, ch, _v in t}),
            "verses": len(t),
            "word_tokens": sum(len(words_only(tokenize(x))) for x in t.values()),
        }
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- main

MENU = """
==============================================================
 AKAN BIBLE CORPUS | {dialect} | scope: {scope} | stopwords removed: {sw}
==============================================================
  1  Corpus overview
  2  Read a passage
  3  Search / concordance (word, regex, [POS])
  4  Frequencies & n-grams
  5  Collocations (PMI, t-score, Dice)
  6  POS-tag a passage
  7  Compare dialects (Asante vs Akuapem)
  8  Switch dialect (now: {dialect})
  9  Change scope (Bible / OT / NT / books)
 10  Toggle stopword removal
 11  Export corpus files
  0  Exit
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=SCRIPT_DIR / "data")
    ap.add_argument("--dialect", choices=list(EDITIONS), default="asante")
    args = ap.parse_args(argv)
    args.data_dir.mkdir(parents=True, exist_ok=True)

    try:
        ensure_downloaded(args.data_dir)
    except (requests.RequestException, KeyError, zipfile.BadZipFile) as e:
        print(f"Download failed: {e}\nCheck your internet connection and try again.")
        return

    print("Loading corpus...")
    c = Corpus(args.data_dir, args.dialect)
    write_metadata(c)
    print(f"Loaded {len(c.texts['asante']):,} Asante and {len(c.texts['akuapem']):,} Akuapem verses.")
    print(ATTRIBUTION.split(" Files derived")[0].format(title="Biblica® Twi Nkwa Asɛm (Asante & Akuapem)"))

    actions = {"1": overview, "2": read_passage, "3": search, "6": tag_passage,
               "7": compare_dialects, "8": switch_dialect, "9": change_scope, "11": export}
    while True:
        print(MENU.format(dialect=c.label(), scope=c.scope_name(), sw="on" if c.remove_stopwords else "off"))
        choice = input("Choose an option: ").strip()
        try:
            if choice == "0":
                print("Goodbye.")
                break
            elif choice in actions:
                actions[choice](c)
            elif choice in ("4", "5"):
                w = input("Focus on one word? Enter it, or press Enter for the whole scope: ").strip() or None
                (ngrams if choice == "4" else collocations)(c, w)
            elif choice == "10":
                c.remove_stopwords = not c.remove_stopwords
                print(f"Stopword removal is now {'on' if c.remove_stopwords else 'off'} "
                      f"(edit {args.data_dir / 'akan_stopwords.json'} to change the list).")
            else:
                print("Please choose a number from the menu.")
        except KeyboardInterrupt:
            print("\n(cancelled)")
        if choice != "0":
            input("\nPress Enter to return to the menu...")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")
        sys.exit(0)
