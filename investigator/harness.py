"""Execute exactly one explicitly selected unittest inside a trusted local snapshot.

This is a subprocess boundary, NOT a security sandbox. Never expose it as a
hosted arbitrary-code execution endpoint.
"""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback
import unittest


class WitnessResult(unittest.TestResult):
    def __init__(self, test_path: Path):
        super().__init__()
        self.test_path = test_path
        self.signature = None

    def addFailure(self, test, err):
        super().addFailure(test, err)
        # Source line in the unchanged witness + error type/message, independent
        # of random temporary checkout paths. Do not treat an import error or
        # crash as an assertion failure.
        frames = traceback.extract_tb(err[2])
        witness_lines = [
            f.lineno for f in frames if Path(f.filename).resolve() == self.test_path
        ]
        if witness_lines:
            payload = [test.id(), witness_lines[-1], err[0].__name__, str(err[1])]
            self.signature = hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def main():
    checkout, witness, test_id, result_path = sys.argv[1:]
    witness_path = Path(witness).resolve()
    sys.path.insert(0, checkout)
    response = {"status": "error", "failure_signature": None, "detail": ""}
    try:
        spec = importlib.util.spec_from_file_location("projectx_witness", witness_path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Unable to load witness")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        suite = unittest.TestLoader().loadTestsFromName(test_id, module)
        if suite.countTestCases() != 1:
            raise ValueError("Select exactly one unittest method: Class.test_method")
        result = WitnessResult(witness_path)
        suite.run(result)
        if result.testsRun == 1 and result.wasSuccessful() and not (
            result.skipped or result.expectedFailures or result.unexpectedSuccesses
        ):
            response["status"] = "pass"
        elif (result.testsRun == 1 and len(result.failures) == 1 and not
              (result.errors or result.skipped or result.expectedFailures or result.unexpectedSuccesses)
              and result.signature):
            response.update(status="assertion_failed", failure_signature=result.signature,
                            detail=result.failures[0][1][-12000:])
        else:
            response["detail"] = (
                str(result.errors or result.failures or result.skipped or
                    result.expectedFailures or result.unexpectedSuccesses)
            )[-12000:]
    except Exception:
        response["detail"] = traceback.format_exc()[-12000:]
    Path(result_path).write_text(json.dumps(response), encoding="utf-8")


if __name__ == "__main__":
    main()
