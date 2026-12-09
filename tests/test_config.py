import json
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestMekleConfig(unittest.TestCase):
    def test_config_json_valid(self):
        cfg_path = ROOT / "config.json"
        self.assertTrue(cfg_path.exists(), "config.json must exist")
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)

    def test_project_files_present(self):
        self.assertTrue((ROOT / "main.py").exists())
        self.assertTrue((ROOT / "requirements.txt").exists())


if __name__ == "__main__":
    unittest.main()
