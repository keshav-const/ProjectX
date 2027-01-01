"""Bounded, two-revision planning context from operator-verified source snapshots.

A blob hash verifies its bytes, not membership in a commit. The existing
GitHub App acquisition adapter (or a trusted fixture builder) establishes
commit/tree membership before constructing SourceSnapshot. This is not a
browser input format and does not acquire source or fetch a model.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import re

from investigation_service.github_source import (
    SourceSnapshot, MAX_FILES, MAX_FILE_BYTES, MAX_SOURCE_BYTES, SUPPORTED,
)
from investigation_service.repo_index import build_index
from investigator.snapshot import _canonical

SHA = re.compile(r"[a-f0-9]{40}")
REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
MAX_ISSUE_BYTES = 4096
MAX_SPANS_PER_ROLE = 4
MAX_SPAN_LINES = 24
MAX_SPAN_BYTES = 2048
STOP = set("a an and are as at be but by for from has have in is it of on or that the this to was were will with".split())


def canonical_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def blob_identity(source: str) -> str:
    raw = source.encode("utf-8")
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()


@dataclass(frozen=True)
class CitationSpan:
    id: str
    role: str
    commit: str
    path: str
    git_sha: str
    symbol: str
    line: int
    end_line: int
    source: str


@dataclass(frozen=True)
class PlanningContext:
    repository: str
    known_good_commit: str
    known_good_tree: str
    suspect_commit: str
    suspect_tree: str
    issue: str
    known_good_skipped: int
    suspect_skipped: int
    spans: tuple[CitationSpan, ...]

    def payload(self):
        return {"schema_version": "planning-context-1", **asdict(self)}

    @property
    def sha256(self):
        return digest(self.payload())


def verified_index(snapshot: SourceSnapshot):
    if (not REPO.fullmatch(snapshot.repository) or not SHA.fullmatch(snapshot.commit)
            or not SHA.fullmatch(snapshot.tree) or type(snapshot.skipped) is not int
            or not 0 <= snapshot.skipped <= 10000 or len(snapshot.files) > MAX_FILES):
        raise ValueError("Invalid snapshot identity or bounds")
    total = 0
    paths = set()
    for file in snapshot.files:
        path = _canonical(file.path)
        if path in paths or not file.path.endswith(SUPPORTED):
            raise ValueError("Unsupported or colliding snapshot path")
        paths.add(path)
        raw = file.source.encode("utf-8")
        total += len(raw)
        if len(raw) > MAX_FILE_BYTES or total > MAX_SOURCE_BYTES:
            raise ValueError("Snapshot exceeds planner source budget")
        if not SHA.fullmatch(file.git_sha) or blob_identity(file.source) != file.git_sha:
            raise ValueError("Snapshot blob digest mismatch")
    return build_index(snapshot)


def _terms(value: str) -> set[str]:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return {term for term in re.findall(r"[a-z0-9]+", value.lower())
            if len(term) >= 2 and term not in STOP}


def _span(role, commit, file, symbol):
    # Preserve complete, original numbered lines. Never claim a citation
    # covering partially truncated lines. Oversized single lines are omitted.
    # Python and TypeScript have different rules for nonstandard line
    # terminators. Omit ambiguous files rather than report inaccurate lines.
    if re.search(r"\r(?!\n)|[\v\f\x1c-\x1e\x85\u2028\u2029]", file["source"]):
        return None
    lines = file["source"].splitlines()
    first, last = symbol["line"], symbol["end_line"]
    if type(first) is not int or type(last) is not int or not 1 <= first <= last <= len(lines):
        return None
    selected = []
    for line in lines[first - 1:min(last, first + MAX_SPAN_LINES - 1)]:
        if len("\n".join([*selected, line]).encode("utf-8")) > MAX_SPAN_BYTES:
            break
        selected.append(line)
    if not selected:
        return None
    fields = dict(role=role, commit=commit, path=file["path"], git_sha=file["git_sha"],
                  symbol=symbol["name"], line=first, end_line=first + len(selected) - 1,
                  source="\n".join(selected))
    return CitationSpan(digest(fields), **fields)


def _retrieve(index, role, terms):
    matches = []
    for file in index["files"]:
        if file["parse_errors"]:
            continue
        for symbol in file["symbols"]:
            span = _span(role, index["commit"], file, symbol)
            if span is None:
                continue
            score = (5 * len(terms & _terms(span.symbol)) +
                     3 * len(terms & _terms(span.path)) +
                     len(terms & _terms(span.source)))
            if score:
                matches.append((score, span))
    matches.sort(key=lambda entry: (-entry[0], entry[1].path, entry[1].line, entry[1].id))
    unique = {}
    for _, span in matches:
        unique.setdefault(span.id, span)
        if len(unique) == MAX_SPANS_PER_ROLE:
            break
    return tuple(unique.values())


def build_context(known_good: SourceSnapshot, suspect: SourceSnapshot, issue: str) -> PlanningContext:
    if (not isinstance(issue, str) or not issue.strip()
            or len(issue.encode("utf-8")) > MAX_ISSUE_BYTES):
        raise ValueError("Invalid issue text or budget")
    if known_good.repository != suspect.repository or known_good.commit == suspect.commit:
        raise ValueError("Require distinct revisions of the same repository")
    good_index, suspect_index = verified_index(known_good), verified_index(suspect)
    terms = _terms(issue)
    return PlanningContext(
        known_good.repository, known_good.commit, known_good.tree, suspect.commit, suspect.tree,
        issue, known_good.skipped, suspect.skipped,
        _retrieve(good_index, "known_good", terms) + _retrieve(suspect_index, "suspect", terms),
    )
