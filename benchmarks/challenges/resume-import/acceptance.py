"""Operator-only checks for the importer."""
import unittest
import importer

class Acceptance(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(importer.parse_tags(" B|a |b||A|c "), ["b", "a", "c"])
        self.assertEqual(importer.parse_tags(""), [])

    def test_records_skip_and_order(self):
        lines = ["# header", "", "1;one;1,200;X|y", "2;two;5;", "1;uno;7;z"]
        self.assertEqual(importer.import_records(lines), [
            {"id": "1", "name": "uno", "qty": 7, "tags": ["z"]},
            {"id": "2", "name": "two", "qty": 5, "tags": []}])

    def test_error_line_number_counts_all_lines(self):
        with self.assertRaisesRegex(ValueError, "^line 3: expected 4 fields$"):
            importer.import_records(["# c", "", "1;a;2"])

    def test_finished_steps_unchanged(self):
        self.assertEqual(importer.split_fields(" a ; b;c ;d"), ["a", "b", "c", "d"])
        self.assertEqual(importer.parse_qty("1,200"), 1200)

    def test_empty(self):
        self.assertEqual(importer.import_records([]), [])

if __name__ == "__main__":
    unittest.main()
