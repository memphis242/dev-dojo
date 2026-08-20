import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path

from dojo_platform.storage import DATA_FILES, JsonStore


def _increment(root: str) -> None:
    store = JsonStore(root)
    with store.transaction("state.json") as records:
        records["state.json"]["counter"] = records["state.json"].get("counter", 0) + 1


class JsonStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        data = self.root / "data"
        data.mkdir()
        for name in DATA_FILES:
            value = {"schema_version": 1}
            if name.endswith(".json") and name not in {"curriculum.json", "state.json", "capstone.json"}:
                value["dojo_id"] = "test"
                value["items"] = []
            (data / name).write_text(json.dumps(value), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_named_transaction_commits_only_requested_record_and_copies_values(self):
        store = JsonStore(self.root)
        with store.transaction("state.json") as records:
            records["state.json"]["value"] = 3
        self.assertEqual(3, store.read("state.json")["value"])
        self.assertNotIn("value", store.read("curriculum.json"))

    def test_transaction_rolls_back_and_guards_service_style_reads_and_writes(self):
        store = JsonStore(self.root)
        with self.assertRaises(RuntimeError):
            with store.transaction("state.json"):
                store.read("state.json")
        with self.assertRaises(RuntimeError):
            with store.transaction("state.json"):
                store.write("state.json", {"schema_version": 1})
        with self.assertRaises(RuntimeError):
            with store.transaction("state.json"):
                with store.transaction("state.json"):
                    pass

    def test_prepared_journal_is_recovered_before_read(self):
        store = JsonStore(self.root)
        original = store.read("state.json")
        changed = {"schema_version": 1, "recovered": True}
        journal = {
            "journal_version": 1,
            "status": "prepared",
            "before_images": {"state.json": original},
        }
        (store.data / "state.json").write_text(json.dumps(changed), encoding="utf-8")
        (store.journal_path).write_text(json.dumps(journal), encoding="utf-8")
        self.assertEqual(original, store.read("state.json"))
        self.assertFalse(store.journal_path.exists())

    def test_process_lock_serializes_writers(self):
        store = JsonStore(self.root)
        store.write("state.json", {"schema_version": 1, "counter": 0})
        context = multiprocessing.get_context("fork")
        processes = [context.Process(target=_increment, args=(str(self.root),)) for _ in range(4)]
        for process in processes:
            process.start()
        for process in processes:
            process.join(10)
            self.assertEqual(0, process.exitcode)
        self.assertEqual(4, store.read("state.json")["counter"])

    def test_default_is_returned_for_missing_allowed_file(self):
        store = JsonStore(self.root)
        (store.data / "state.json").unlink()
        self.assertEqual({"fallback": True}, store.read("state.json", {"fallback": True}))
        with self.assertRaises(ValueError):
            store.read("state.json")

    def test_explicit_filename_validation(self):
        store = JsonStore(self.root)
        for name in ("../state.json", "unknown.json", "state.json/extra"):
            with self.assertRaises(ValueError):
                store.read(name)


if __name__ == "__main__":
    unittest.main()
