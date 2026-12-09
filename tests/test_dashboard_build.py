"""Dashboard build cache and output boundary regression tests."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("builder", ROOT / "scripts/build-dashboard.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BuildTests(unittest.TestCase):
    def test_input_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            for name in builder.INPUTS:
                (source / name).write_text(name)
            (source / "src").mkdir()
            module = source / "src/main.ts"
            module.write_text("one")
            before = builder.fingerprint(source)
            self.assertEqual(before, builder.fingerprint(source))
            module.write_text("two")
            self.assertNotEqual(before, builder.fingerprint(source))
            (source / "src/unsafe").symlink_to(module)
            with self.assertRaises(ValueError):
                builder.fingerprint(source)

    def test_dist_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "assets").mkdir()
            (path / "index.html").write_text("<html></html>")
            (path / "assets/main-123.js").write_text("export {};")
            self.assertFalse(builder.valid_dist(path))
            (path / "assets/main-123.css").write_text("body {}")
            self.assertTrue(builder.valid_dist(path))
            (path / "assets/secret.txt").touch()
            self.assertFalse(builder.valid_dist(path))


if __name__ == "__main__":
    unittest.main()
