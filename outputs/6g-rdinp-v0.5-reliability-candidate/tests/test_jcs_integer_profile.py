"""Cross-runtime JCS checks for the protocol's integer-only JSON subset."""

import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from jcs_integer_profile import canonicalize


ROOT = Path(__file__).resolve().parents[1]
CRYPTO = ROOT.parents[0] / "6g-rdinp-v0.4-draft" / "security" / "rdinp_crypto.js"


class IntegerProfileJcsTests(unittest.TestCase):
    def test_unicode_utf16_property_sort_and_scalar_encoding(self):
        item = {"😀": "emoji", "\ue000": "private", "€": "euro",
                "a": "line\nquote\"", "n": 9007199254740991}
        result = canonicalize(item).decode("utf-8")
        self.assertLess(result.index('"😀"'), result.index('"\ue000"'))
        self.assertIn('"n":9007199254740991', result)
        self.assertIn('line\\nquote\\"', result)

    def test_unsafe_number_float_and_lone_surrogate_fail_closed(self):
        for item in ({"n": 9007199254740992}, {"n": 1.5}, {"bad": "\ud800"}):
            with self.subTest(item=repr(item)):
                with self.assertRaises(ValueError):
                    canonicalize(item)

    @unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
    def test_python_bytes_match_existing_node_jcs_for_unicode_cases(self):
        values = [
            {"😀": "emoji", "\ue000": "private", "€": "euro", "a": "line\nquote\""},
            {"nested": [{"z": 0, "a": 9007199254740991}], "text": "中文/6G"},
        ]
        script = ("const {jcsCanonicalize}=require(process.argv[1]);"
                  "const v=JSON.parse(Buffer.from(process.argv[2],'base64').toString('utf8'));"
                  "process.stdout.write(jcsCanonicalize(v).toString('base64'));" )
        for value in values:
            raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
            encoded = base64.b64encode(raw).decode("ascii")
            node_output = subprocess.check_output(
                ["node", "-e", script, str(CRYPTO), encoded], timeout=10)
            self.assertEqual(canonicalize(value), base64.b64decode(node_output))


if __name__ == "__main__":
    unittest.main()
