import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ds_store import DSStore, DSStoreEntry
from ds_store.buddy import BuddyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decode_ds_store import MAX_FILE_BYTES, decode_file


def make_store(path: Path) -> None:
    entries = [
        DSStoreEntry("lab-folder", "dscl", b"bool", True),
        DSStoreEntry("unknown-folder", "ZZZZ", b"bool", False),
        DSStoreEntry("text-file", "extn", b"ustr", "txt"),
        DSStoreEntry("blob-file", "test", b"blob", b"\x00\x01"),
    ]
    with DSStore.open(str(path), "w+", entries):
        pass


class DecodeDsStoreTests(unittest.TestCase):
    def test_decodes_records_with_provenance_and_limited_interpretation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".DS_Store"
            make_store(path)
            original_hash = hashlib.sha256(path.read_bytes()).hexdigest()

            report = decode_file(path, include_entry_names=True, interpret_dscl=True)

            self.assertEqual(report["source"]["sha256"], original_hash)
            self.assertEqual(report["source"]["filename"], ".DS_Store")
            self.assertFalse(report["source"]["sourcePathIncluded"])
            self.assertEqual(report["decoder"]["mode"], "read-only")
            self.assertFalse(report["authenticationDecisionInfluence"])
            self.assertEqual(len(report["records"]), 4)
            self.assertEqual(report["records"][0]["entryName"], "blob-file")
            dscl = next(record for record in report["records"] if record["recordCode"] == "dscl")
            self.assertEqual(dscl["interpretation"]["status"],
                             "REVERSE_ENGINEERED_INTERPRETATION_NOT_APPLE_SPECIFICATION")
            uninterpreted = next(record for record in report["records"]
                                 if record["recordCode"] == "ZZZZ")
            self.assertIsNone(uninterpreted["interpretation"])
            blob = next(record for record in report["records"] if record["recordCode"] == "test")
            self.assertEqual(blob["value"]["encoding"], "base64")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), original_hash)

    def test_redacts_entry_names_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".DS_Store"
            make_store(path)
            report = decode_file(path)
            self.assertTrue(all(record["entryName"] is None for record in report["records"]))
            self.assertTrue(all(record["entryNameStatus"] == "REDACTED_BY_DEFAULT"
                                for record in report["records"]))
            self.assertTrue(all(record["interpretation"] is None for record in report["records"]))

    def test_refuses_symlinks_oversize_and_malformed_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            valid = root / ".DS_Store"
            make_store(valid)
            link = root / "link.DS_Store"
            link.symlink_to(valid)
            with self.assertRaisesRegex(ValueError, "symlink"):
                decode_file(link)

            oversized = root / "large.DS_Store"
            oversized.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "size limit"):
                decode_file(oversized)

            malformed = root / "bad.DS_Store"
            malformed.write_bytes(b"not a DS_Store file")
            with self.assertRaises((ValueError, BuddyError)):
                decode_file(malformed)

    def test_cli_writes_new_report_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".DS_Store"
            output = root / "report.json"
            make_store(source)
            script = Path(__file__).resolve().parents[1] / "decode_ds_store.py"
            first = subprocess.run(
                [sys.executable, str(script), str(source), "--interpret-dscl",
                 "--out", str(output)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            parsed = json.loads(output.read_text(encoding="utf-8"))
            self.assertFalse(parsed["authenticationDecisionInfluence"])
            second = subprocess.run(
                [sys.executable, str(script), str(source), "--out", str(output)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(second.returncode, 1)
            self.assertIn("File exists", second.stderr)


if __name__ == "__main__":
    unittest.main()
