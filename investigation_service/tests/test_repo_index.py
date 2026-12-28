import unittest
from investigation_service.github_source import SourceSnapshot,SourceFile
from investigation_service.repo_index import build_index,search_index

class IndexTests(unittest.TestCase):
    def test_python_typescript_symbol_import_and_calls(self):
        files=(
            SourceFile("payments.py","a"*40,"def total(items):\n    return sum(items)\n"),
            SourceFile("tests/test_billing.py","b"*40,"from payments import total\ndef test_total():\n    assert total([1]) == 1\n"),
            SourceFile("billing.ts","c"*40,"export function total(items: number[]) { return items.reduce((a,b)=>a+b,0); }"),
            SourceFile("billing.test.ts","d"*40,"import {total} from './billing'; export function test_total(){ total([1]); }"),
        )
        idx=build_index(SourceSnapshot("owner/repo","e"*40,"f"*40,files,2))
        self.assertEqual(idx["skipped_supported_files"],2)
        self.assertEqual(idx["files"][1]["edges"],[{"import":"payments","target":"payments.py"}])
        self.assertEqual(idx["files"][3]["edges"],[{"import":"./billing","target":"billing.ts"}])
        self.assertIn({"caller":"test_total","callee":"total","line":1},idx["files"][3]["calls"])
        results=search_index(idx,"total")
        self.assertEqual(len(results),4)
        self.assertEqual(sum(r["is_test"] for r in results),2)
        self.assertTrue(all(r["git_sha"] and r["source"] for r in results))
        for match in results:
            self.assertEqual(match["end_line"]-match["line"]+1,len(match["source"].splitlines()))

    def test_parse_error_and_query_limit(self):
        idx=build_index(SourceSnapshot("owner/repo","e"*40,"f"*40,(SourceFile("bad.py","a"*40,"def"),),0))
        self.assertEqual(idx["files"][0]["parse_errors"],1)
        self.assertEqual(search_index(idx,"anything"),[])
