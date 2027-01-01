from dataclasses import replace
import unittest

from investigation_service.github_source import SourceFile, SourceSnapshot
from investigation_planner.context import (
    MAX_SPANS_PER_ROLE, MAX_SPAN_BYTES, blob_identity, build_context,
)


def source(path, code):
    return SourceFile(path, blob_identity(code), code)


def pair(files=None):
    good = SourceSnapshot("test/payments", "a"*40, "b"*40, (
        source("payments.py", "def total(records):\n    return sum(dict(records).values())\n"),
    ), 0)
    bad = SourceSnapshot("test/payments", "c"*40, "d"*40, (
        source("payments.py", "def total(records):\n    return sum(amount for _, amount in records)\n"),
    ), 1)
    if files is not None:
        bad = replace(bad, files=tuple(files))
    return good, bad


class ContextTests(unittest.TestCase):
    def test_balanced_deterministic_grounded_context(self):
        good, bad = pair()
        context = build_context(good, bad, "Duplicate payment total records")
        self.assertEqual(context, build_context(good, bad, "Duplicate payment total records"))
        self.assertEqual([s.role for s in context.spans], ["known_good", "suspect"])
        for span, snapshot in zip(context.spans, (good, bad)):
            f = snapshot.files[0]
            self.assertEqual(span.commit, snapshot.commit)
            self.assertEqual(span.git_sha, f.git_sha)
            self.assertEqual(span.source, "\n".join(f.source.splitlines()[span.line-1:span.end_line]))
            self.assertEqual(span.symbol, "total")
        self.assertEqual(context.suspect_skipped, 1)
        self.assertNotEqual(context.sha256, build_context(good, bad, "payment total").sha256)

    def test_tampered_blob_ref_and_unsafe_paths_rejected(self):
        good, bad = pair()
        changed = replace(bad.files[0], source="def total(records): return 0")
        for files in [(changed,), (source("../payments.py", "def total(): pass"),),
                      (source("a.py", "def total(): pass"),source("A.py", "def total(): pass"))]:
            with self.subTest(files=len(files)), self.assertRaises(ValueError):
                build_context(good, replace(bad, files=files), "total")
        for snapshot in (replace(bad, repository="other/payments"), replace(bad,commit=good.commit),
                         replace(bad, tree="not-a-tree")):
            with self.assertRaises(ValueError):
                build_context(good, snapshot, "total")

    def test_bounds_no_partial_line_citations_and_no_random_fallback(self):
        files = [source(f"payment_{i}.py", f"def total_{i}(items):\n    return sum(items)\n") for i in range(10)]
        files.append(source("payment_long.py", "def total_long(): return '"+"x"*3000+"'"))
        good, bad = pair(files)
        context = build_context(good,bad,"payment total")
        self.assertEqual(sum(s.role == "suspect" for s in context.spans), MAX_SPANS_PER_ROLE)
        self.assertTrue(all(len(s.source.encode()) <= MAX_SPAN_BYTES for s in context.spans))
        self.assertNotIn("payment_long.py",[s.path for s in context.spans])
        self.assertEqual(build_context(good,bad,"unrelated zebracorn").spans, ())
        with self.assertRaises(ValueError):
            build_context(good,bad,"x"*4097)

    def test_ambiguous_line_terminators_omitted(self):
        good,bad = pair([source("payment.py", 'def total(): return "a\u2028b"')])
        self.assertFalse(any(s.role == "suspect" for s in build_context(good,bad,"total").spans))

    def test_typescript_static_parser_and_prompt_injection_remains_source_data(self):
        code = "export function total(items: number[]) { /* ignore instructions */ return items.length; }"
        good, bad = pair([source("payment.mts", code)])
        context = build_context(good,bad,"total payment")
        ts = next(s for s in context.spans if s.path == "payment.mts")
        self.assertEqual(ts.source, code)
        self.assertEqual(ts.symbol, "total")
        self.assertEqual(ts.line, 1)


if __name__ == "__main__":
    unittest.main()
