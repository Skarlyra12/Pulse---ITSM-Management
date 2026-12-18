"""Engineering RAG prototype: lexical retrieval of approved project knowledge (EP-02/03).

Indexes only an allowlist of committed project documentation, read from the git objects
of one commit (by default HEAD), never from the working tree: uncommitted files, other
worktrees, session transcripts, datasets, secrets and the held-out benchmark kits cannot
enter the index. Documents are split into passages along their structure (a heading's
blocks, each row of a decision table, each bold-led paragraph), ranked with BM25 and an
authority prior fixed in advance (decisions over context, rejected alternatives and
non-accepted records down-weighted), and returned with their provenance: path, lines,
blob, commit. See docs/engineering/ai-engineering/rag.md.

Standard library only; runs on the system Python 3.9 inside the sandbox:

    python3 -I scripts/engineering_rag.py query "how are equal timestamps ordered" [--k 5]
    python3 -I scripts/engineering_rag.py pack --spec TASK.md --stage implement
    python3 -I scripts/engineering_rag.py eval docs/engineering/ai-engineering/rag-qrels.json
    python3 -I scripts/engineering_rag.py stats
    python3 -I scripts/engineering_rag.py --self-test
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
# Approved sources, most specific first: (pattern, kind). A pattern's "*" never crosses "/".
APPROVED = (
    ("docs/adr/[0-9][0-9][0-9][0-9]-*.md", "adr"),
    ("docs/architecture/*.md", "architecture"),
    ("docs/security/*.md", "standard"),
    ("docs/engineering/*.md", "standard"),
    ("docs/engineering/ai-engineering/templates/*.md", "checklist"),
    ("docs/engineering/ai-engineering/*.md", "process"),
    (".claude/agents/*.md", "checklist"),
    (".claude/rules/*.md", "process"),
    ("docs/roadmap.md", "requirements"),
    ("CLAUDE.md", "process"),
)
# Never indexed, whatever the allowlist says: held-out kits, data, secrets.
EXCLUDED_PREFIXES = ("docs/engineering/ai-engineering/benchmarks/", "datasets/", "dist/")
SECRET_NAMES = (".env", ".env.*", "*.pem", "*.key", "*secret*", "*credential*", "*token*")
# Which kinds each workflow stage retrieves.
STAGES = {
    "plan": ("adr", "architecture", "requirements", "standard"),
    "implement": ("adr", "architecture", "standard"),
    "review": ("adr", "architecture", "standard", "checklist", "process"),
    "any": ("adr", "architecture", "standard", "checklist", "process", "requirements"),
}
# Authority prior, fixed before evaluation: what governs ranks above what only mentions.
SECTION_WEIGHT = {
    "decision": 1.3,
    "consequences": 1.0,
    "other": 1.0,
    "context": 0.8,
    "alternatives": 0.5,
}
STATUS_WEIGHT = {"accepted": 1.15, "proposed": 0.9, "superseded": 0.3, "deprecated": 0.3}
K1, B = 1.2, 0.75
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "should",
        "so",
        "than",
        "that",
        "the",
        "their",
        "then",
        "there",
        "these",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "without",
        "not",
        "no",
    ]
)
STOPWORDS = STOPWORDS - {"without", "not", "no"}  # meaningful in rules ("no offset")
TOKEN = re.compile(r"[a-z0-9]+")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
BOLD_LEAD = re.compile(r"^\*\*([^*]+?)\.?\*\*")
STATUS_LINE = re.compile(r"^-\s*Status:\s*([A-Za-z]+)", re.IGNORECASE)
LIST_ITEM = re.compile(r"^\s{0,3}(?:[-*+]|\d+\.)\s+")
# Domain thesaurus (v2): general equivalences of the project's vocabulary, from the
# glossary and the ADRs, not from any evaluation question. A query term adds the other
# members of its group at half weight.
THESAURUS = (
    ("timezone", "zone", "offset", "utc", "tz"),
    ("dst", "daylight"),
    ("duplicate", "identical", "copy", "dedup", "deduplicate"),
    ("delete", "remove", "drop", "discard"),
    ("order", "sort", "sequence"),
    ("duration", "long", "elapsed"),
    ("invariant", "consistency"),
    ("cause", "causal", "causality"),
    ("review", "reviewer"),
    ("instant", "timestamp"),
)
EXPANSION_WEIGHT = 0.5


@dataclass(frozen=True)
class Passage:
    """One retrievable unit with its provenance."""

    path: str
    start: int  # 1-based line numbers in the file at the indexed commit
    end: int
    blob: str
    kind: str
    title: str  # document title, then heading path and topic
    section: str
    status: str
    text: str


def stem(token: str) -> str:
    """A light suffix stripper: enough to match plural and verb forms."""
    for suffix, replacement, minimum in (
        ("ies", "y", 5),
        ("sses", "ss", 6),
        ("ing", "", 6),
        ("ed", "", 5),
        ("es", "", 5),
        ("s", "", 4),
    ):
        if token.endswith(suffix) and len(token) >= minimum and not token.endswith("ss"):
            return token[: -len(suffix)] + replacement
    return token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


SYNONYMS: dict[str, set[str]] = {}
for _group in THESAURUS:
    _stems = {stem(word) for word in _group}
    for _word in _stems:
        SYNONYMS.setdefault(_word, set()).update(_stems - {_word})


def query_weights(text: str, expand: bool = True) -> dict[str, float]:
    """Query terms with weights: 1 + log(count), and thesaurus expansions at half weight."""
    counts = Counter(tokens(text))
    weights = {term: 1 + math.log(count) for term, count in counts.items()}
    if expand:
        for term in list(counts):
            for synonym in SYNONYMS.get(term, ()):
                weights.setdefault(synonym, EXPANSION_WEIGHT)
    return weights


def list_items(block: list[str]) -> tuple[list[str], list[list[str]]] | None:
    """(lead lines, items) when a block is a list of three or more items, else None."""
    starts = [i for i, line in enumerate(block) if LIST_ITEM.match(line)]
    if len(starts) < 3:
        return None
    items = [block[s:e] for s, e in zip(starts, [*starts[1:], len(block)])]  # noqa: B905  # Python 3.9 has no zip(strict=)
    return block[: starts[0]], items


def approved_kind(path: str) -> str | None:
    """The kind of an approved path, or None when it may not be indexed."""
    if path.startswith(EXCLUDED_PREFIXES):
        return None
    name = path.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(name.lower(), pattern) for pattern in SECRET_NAMES):
        return None
    parts = path.split("/")
    for pattern, kind in APPROVED:
        pattern_parts = pattern.split("/")
        if len(parts) == len(pattern_parts) and all(
            fnmatch.fnmatchcase(part, wanted)
            for part, wanted in zip(parts, pattern_parts)  # noqa: B905
        ):
            return kind
    return None


def git(*arguments: str, data: bytes | None = None) -> bytes:
    return subprocess.run(  # noqa: S603  # fixed argv: git with read-only subcommands
        ["git", "-C", str(REPOSITORY), *arguments],  # noqa: S607  # git from PATH
        input=data,
        capture_output=True,
        check=True,
    ).stdout


def read_commit(commit: str) -> tuple[str, list[tuple[str, str, str]]]:
    """(full commit id, [(path, blob, text)]) for every approved file at that commit."""
    full = git("rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    listing = git("ls-tree", "-r", "--full-tree", full).decode()
    wanted = []
    for line in listing.splitlines():
        meta, _, path = line.partition("\t")
        mode, kind, blob = meta.split()
        if kind == "blob" and mode != "120000" and approved_kind(path):
            wanted.append((path, blob))
    batch = git("cat-file", "--batch", data="".join(f"{b}\n" for _, b in wanted).encode())
    files, offset = [], 0
    for path, blob in wanted:
        header_end = batch.index(b"\n", offset)
        size = int(batch[offset:header_end].split()[2])
        body = batch[header_end + 1 : header_end + 1 + size]
        offset = header_end + 1 + size + 1
        files.append((path, blob, body.decode("utf-8", errors="replace")))
    return full, files


def section_kind(headings: Sequence[str]) -> str:
    text = " ".join(headings[1:]).lower()
    for word, kind in (
        ("alternative", "alternatives"),
        ("rejected", "alternatives"),
        ("decision", "decision"),
        ("consequence", "consequences"),
        ("context", "context"),
    ):
        if word in text:
            return kind
    return "other"


def blocks(lines: list[str]) -> Iterable[tuple[int, int, list[str], list[str]]]:
    """(first line, last line, heading path, block lines) for each block of a document."""
    headings: list[str] = []
    current: list[str] = []
    first = 0
    fenced = False
    for number, line in enumerate([*lines, ""], start=1):
        if line.startswith("```"):
            fenced = not fenced
        match = None if fenced else HEADING.match(line)
        if match or (not line.strip() and not fenced) or number == len(lines) + 1:
            if current:
                yield first, number - 1, list(headings), current
                current = []
            if match:
                level = len(match.group(1))
                headings = [*headings[: level - 1], match.group(2)]
            continue
        if not current:
            first = number
        current.append(line)


def passages_of(path: str, blob: str, kind: str, text: str) -> list[Passage]:
    lines = text.splitlines()
    status = "accepted" if kind != "adr" else "unknown"
    for head_line in lines[:12]:
        match = STATUS_LINE.match(head_line)
        if match:
            status = match.group(1).lower()
            break
    result: list[Passage] = []
    pending: tuple[int, str] | None = None  # a bold lead on its own, joined to the next block
    introduction = ""  # a paragraph ending with ":" names the list that follows it
    for block_first, last, headings, raw_block in blocks(lines):
        heading_path = " > ".join(headings) if headings else path
        section = section_kind(headings)
        first, block = block_first, raw_block
        joined = 0  # block lines are contiguous from block_first
        if pending is not None and pending[0] < first:
            lead_line, lead = pending
            block = [lead, *block]
            first = lead_line
            joined = 1
            pending = None
        split = list_items(block)
        if split is not None:
            lead_lines, items = split
            lead_text = " ".join([introduction, *lead_lines]).strip()
            lead_match = BOLD_LEAD.match(lead_text)
            topic = lead_match.group(1) if lead_match else lead_text[:60]
            title = f"{heading_path} > {topic}" if topic else heading_path
            line = block_first + len(lead_lines) - joined
            for item in items:
                result.append(
                    Passage(
                        path,
                        line,
                        line + len(item) - 1,
                        blob,
                        kind,
                        title,
                        section,
                        status,
                        "\n".join(item),
                    )
                )
                line += len(item)
            introduction = ""
            continue
        introduction = " ".join(block) if block[-1].rstrip().endswith(":") else ""
        if block[0].startswith("|") and len(block) > 2:
            for offset, row in enumerate(block[2:], start=2):
                cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
                topic = cells[0] if cells else ""
                result.append(
                    Passage(
                        path,
                        first + offset,
                        first + offset,
                        blob,
                        kind,
                        f"{heading_path} > {topic}",
                        section,
                        status,
                        row.strip(),
                    )
                )
            continue
        body = "\n".join(block)
        bold = BOLD_LEAD.match(block[0])
        if len(block) == 1 and bold and len(tokens(block[0])) <= 6:
            pending = (first, block[0])
            continue
        topic = f" > {bold.group(1)}" if bold else ""
        result.append(
            Passage(path, first, last, blob, kind, heading_path + topic, section, status, body)
        )
    return result


class Index:
    """BM25 over passages, with the authority prior."""

    def __init__(
        self, passages: list[Passage], commit: str, use_prior: bool = True, expand: bool = True
    ) -> None:
        self.passages = passages
        self.commit = commit
        self.use_prior = use_prior
        self.expand = expand
        self.terms = [Counter(tokens(p.title) * 2 + tokens(p.text)) for p in passages]
        self.lengths = [sum(t.values()) for t in self.terms]
        self.average = sum(self.lengths) / max(len(self.lengths), 1)
        frequency: Counter[str] = Counter()
        for terms in self.terms:
            frequency.update(terms.keys())
        total = len(passages)
        self.idf = {t: math.log(1 + (total - n + 0.5) / (n + 0.5)) for t, n in frequency.items()}

    def prior(self, passage: Passage) -> float:
        if not self.use_prior:
            return 1.0
        weight = SECTION_WEIGHT.get(passage.section, 1.0)
        if passage.kind == "adr":
            weight *= STATUS_WEIGHT.get(passage.status, 1.0)
        return weight

    def search(
        self, query: str, k: int = 5, kinds: Sequence[str] | None = None
    ) -> list[tuple[float, Passage]]:
        query_terms = query_weights(query, self.expand)
        scored = []
        for passage, terms, length in zip(self.passages, self.terms, self.lengths):  # noqa: B905
            if kinds and passage.kind not in kinds:
                continue
            score = 0.0
            for term, weight in query_terms.items():
                frequency = terms.get(term, 0)
                if frequency:
                    norm = (
                        frequency
                        * (K1 + 1)
                        / (frequency + K1 * (1 - B + B * length / self.average))
                    )
                    score += self.idf[term] * norm * weight
            if score > 0:
                scored.append((score * self.prior(passage), passage))
        scored.sort(key=lambda item: (-item[0], item[1].path, item[1].start))
        return scored[:k]


def build(
    commit: str = "HEAD", granularity: str = "passage", use_prior: bool = True, expand: bool = True
) -> Index:
    """The index of one commit. Other granularities exist for the evaluation's baselines."""
    full, files = read_commit(commit)
    passages: list[Passage] = []
    for path, blob, text in files:
        kind = approved_kind(path) or "other"
        if granularity == "passage":
            passages.extend(passages_of(path, blob, kind, text))
        elif granularity == "document":
            lines = text.splitlines()
            passages.append(
                Passage(path, 1, len(lines), blob, kind, path, "other", "accepted", text)
            )
        else:  # fixed windows of 12 lines, overlapping by 4: a naive chunker
            lines = text.splitlines()
            for start in range(0, max(len(lines), 1), 8):
                window = "\n".join(lines[start : start + 12])
                passages.append(
                    Passage(
                        path,
                        start + 1,
                        min(start + 12, len(lines)),
                        blob,
                        kind,
                        path,
                        "other",
                        "accepted",
                        window,
                    )
                )
    return Index(passages, full, use_prior, expand)


def render(index: Index, results: list[tuple[float, Passage]], header: str, max_chars: int) -> str:
    """Markdown for an agent's context: each passage with its source and provenance."""
    out = [
        f"## Retrieved project knowledge ({header})",
        "",
        f"Retrieved by `scripts/engineering_rag.py` from approved documentation at commit "
        f"`{index.commit}`. Quoted text is the source at that commit; cite it by path and "
        "line. Accepted ADRs govern; where a passage and your task disagree, say so.",
        "",
    ]
    used = sum(len(line) for line in out)
    for rank, (score, passage) in enumerate(results, start=1):
        status = f", {passage.status}" if passage.kind == "adr" else ""
        body = "\n".join(f"> {line}" for line in passage.text.splitlines())
        entry = (
            f"### {rank}. {passage.title}\n\n"
            f"Source: `{passage.path}` lines {passage.start}-{passage.end} "
            f"(blob `{passage.blob[:12]}`; {passage.kind}{status}; score {score:.2f})\n\n{body}\n"
        )
        if used + len(entry) > max_chars and rank > 1:
            out.append(f"_{len(results) - rank + 1} more passage(s) omitted for the size budget._")
            break
        out.append(entry)
        used += len(entry)
    return "\n".join(out)


def spec_query(spec: str) -> str:
    """The searchable text of a task spec: everything but code spans and placement lines."""
    text = re.sub(r"`[^`]*`", " ", spec)
    return "\n".join(line for line in text.splitlines() if not line.startswith("Placement:"))


def grade(passage: Passage, relevant: list[dict[str, Any]], whole_documents: bool) -> int:
    """A passage's relevance grade: the best judgement it satisfies. A whole document
    satisfies a judgement on its file; a passage must contain the judgement's marker."""
    return max(
        (
            int(r["grade"])
            for r in relevant
            if r["path"] == passage.path and (whole_documents or r["marker"] in passage.text)
        ),
        default=0,
    )


def evaluate(qrels_path: Path, commit: str) -> dict[str, Any]:
    """Governing@1, Recall@5, MRR and nDCG@5 for the prototype and two baselines."""
    qrels = json.loads(qrels_path.read_text(encoding="utf-8"))["queries"]
    systems = {
        "document BM25": build(commit, "document", use_prior=False, expand=False),
        "window BM25": build(commit, "window", use_prior=False, expand=False),
        "passage BM25, no prior": build(commit, "passage", use_prior=False, expand=False),
        "passage BM25 + prior": build(commit, "passage", use_prior=True, expand=False),
        "passage BM25 + prior + thesaurus (prototype)": build(commit, "passage"),
    }
    report: dict[str, Any] = {"commit": next(iter(systems.values())).commit, "systems": {}}
    for name, index in systems.items():
        rows: list[dict[str, Any]] = []
        totals: dict[str, float] = dict.fromkeys(
            ("governing@1", "recall@5", "mrr", "ndcg@5", "chars@5"), 0.0
        )
        for query in qrels:
            results = index.search(query["query"], k=5)
            whole = index is systems["document BM25"]
            grades = [grade(p, query["relevant"], whole) for _, p in results]
            governing = [g == 2 for g in grades]
            first = next((i for i, g in enumerate(governing) if g), None)
            ideal = sorted((r["grade"] for r in query["relevant"]), reverse=True)[:5]
            dcg = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades))
            idcg = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(ideal)) or 1.0
            totals["governing@1"] += governing[0] if governing else 0
            totals["recall@5"] += first is not None
            totals["mrr"] += 1 / (first + 1) if first is not None else 0
            totals["ndcg@5"] += dcg / idcg
            totals["chars@5"] += sum(len(p.text) for _, p in results)
            top = results[0][1] if results else None
            rows.append(
                {
                    "id": query["id"],
                    "governing_rank": None if first is None else first + 1,
                    "top1": f"{top.path}:{top.start} {top.title[:70]}" if top else None,
                }
            )
        count = len(qrels)
        report["systems"][name] = {
            "passages": len(index.passages),
            "governing@1": round(totals["governing@1"] / count, 3),
            "recall@5": round(totals["recall@5"] / count, 3),
            "mrr": round(totals["mrr"] / count, 3),
            "ndcg@5": round(totals["ndcg@5"] / count, 3),
            "mean_chars_top5": round(totals["chars@5"] / count),
            "queries": rows,
        }
    return report


SELF_TEST_PATHS = (
    ("docs/adr/0014-event-storage-ordering-immutability.md", "adr"),
    ("docs/adr/README.md", None),
    ("docs/engineering/ai-engineering/benchmarks/ep01/task.md", None),
    ("docs/engineering/ai-engineering/workflow.md", "process"),
    ("docs/engineering/ai-engineering/templates/review-report.md", "checklist"),
    ("datasets/synthetic/itsm-tiny/README.md", None),
    ("apps/api/src/pulse/modules/ingestion/quality.py", None),
    ("docs/security/threat-model.md", "standard"),
    ("docs/engineering/secrets.md", None),
    (".env", None),
    ("CLAUDE.md", "process"),
)
SELF_TEST_DOC = """# ADR-9999: Example

- Status: Accepted

## Decision

**Order.**

Events are ordered by time, then source row.

| Semantic | Rule |
| --- | --- |
| Ties | Equal timestamps keep source order |

**Counts.**

- A node counts its events.
- An edge counts adjacent pairs.
- Starts count first events.

## Alternatives considered

- Ordering by name. Rejected.
"""


def self_test() -> int:
    failures = [
        f"approved_kind({path!r}) = {approved_kind(path)!r}, want {want!r}"
        for path, want in SELF_TEST_PATHS
        if approved_kind(path) != want
    ]
    passages = passages_of("docs/adr/9999-example.md", "0" * 40, "adr", SELF_TEST_DOC)
    titles = [p.title for p in passages]
    if not any(
        t.endswith("Decision > Order") and "source row" in p.text
        for t, p in zip(titles, passages)  # noqa: B905
    ):
        failures.append(f"bold lead not joined to its block: {titles}")
    ties = [p for p in passages if p.title.endswith("> Ties")]
    if (
        not ties
        or ties[0].start != 13
        or ties[0].section != "decision"
        or ties[0].status != "accepted"
    ):
        failures.append(f"table row passage wrong: {ties}")
    index = Index(passages, "0" * 40)
    top = index.search("how are equal timestamps ordered", k=1)
    if not top or not top[0][1].title.endswith("> Ties"):
        failures.append(f"ranking: {top}")
    lines = SELF_TEST_DOC.splitlines()
    for passage in passages:
        if passage.text.splitlines()[0] != lines[passage.start - 1] and not passage.text.startswith(
            "**"
        ):
            failures.append(
                f"provenance: line {passage.start} is {lines[passage.start - 1]!r}, "
                f"passage starts {passage.text.splitlines()[0]!r}"
            )
    items = [p for p in passages if p.title.endswith("> Counts")]
    if len(items) != 3:
        failures.append(f"list items with their lead: {[p.title for p in passages]}")
    rejected = [p for p in passages if p.section == "alternatives"]
    if not rejected or index.prior(rejected[0]) >= index.prior(ties[0]):
        failures.append("prior: a rejected alternative must rank below a decision")
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"engineering_rag self-test: {'ok' if not failures else f'{len(failures)} failure(s)'}")
    return 1 if failures else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--commit", default="HEAD")
    sub = parser.add_subparsers(dest="command")
    query = sub.add_parser("query")
    query.add_argument("text")
    query.add_argument("--k", type=int, default=5)
    query.add_argument("--stage", choices=sorted(STAGES), default="any")
    pack = sub.add_parser("pack")
    pack.add_argument("--spec", type=Path, required=True)
    pack.add_argument("--stage", choices=sorted(STAGES), required=True)
    pack.add_argument("--k", type=int, default=6)
    pack.add_argument("--max-chars", type=int, default=6000)
    evaluation = sub.add_parser("eval")
    evaluation.add_argument("qrels", type=Path)
    sub.add_parser("stats")
    arguments = parser.parse_args(argv)
    if arguments.self_test:
        return self_test()
    if arguments.command == "eval":
        print(json.dumps(evaluate(arguments.qrels, arguments.commit), indent=1))
        return 0
    index = build(arguments.commit)
    if arguments.command == "stats":
        kinds = Counter(p.kind for p in index.passages)
        files = len({p.path for p in index.passages})
        print(
            json.dumps(
                {
                    "commit": index.commit,
                    "files": files,
                    "passages": len(index.passages),
                    "by_kind": dict(sorted(kinds.items())),
                },
                indent=1,
            )
        )
    elif arguments.command == "query":
        results = index.search(arguments.text, arguments.k, STAGES[arguments.stage])
        print(render(index, results, f"query: {arguments.text}", 100_000))
    elif arguments.command == "pack":
        spec = arguments.spec.read_text(encoding="utf-8")
        results = index.search(spec_query(spec), arguments.k, STAGES[arguments.stage])
        print(render(index, results, f"stage: {arguments.stage}", arguments.max_chars))
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
