import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from customization_markdown import cell, check, generate, render


class TestCustomizationMarkdown(unittest.TestCase):
	def test_fields_use_fieldname_and_sort_alphabetically(self):
		result = render({
			"doctype": "Payment Entry",
			"custom_fields": [
				{"name": "ignored", "fieldname": "z_field", "fieldtype": "Data"},
				{"fieldname": "a_field", "fieldtype": "Dynamic Link", "insert_after": "type", "permlevel": 2},
			],
		})
		self.assertLess(result.index("a_field"), result.index("z_field"))
		self.assertIn("| a_field | Dynamic Link | type | 2 |", result)
		self.assertIn("| z_field | Data |  | 0 |", result)
		self.assertNotIn("ignored", result)

	def test_permissions_show_only_enabled_flags(self):
		result = render({"doctype": "Example", "custom_perms": [
			{"role": "Z Role", "read": 0},
			{"role": "A Role", "permlevel": 1, "if_owner": "1", "read": 1, "write": "0", "mask": 1},
		]})
		self.assertIn("| A Role | 1 | Yes | Read, Mask |", result)
		self.assertIn("| Z Role | 0 | No | None |", result)
		self.assertLess(result.index("A Role"), result.index("Z Role"))

	def test_setter_targets_values_and_sort_order(self):
		result = render({"doctype": "Example", "property_setters": [
			{"doctype_or_field": "DocType", "property": "title_field", "value": "title"},
			{"doctype_or_field": "DocField", "field_name": "amount", "property": "reqd", "property_type": "Check", "value": 0},
			{"doctype_or_field": "DocType Link", "row_name": "row-1", "property": "hidden", "value": "1"},
		]})
		self.assertIn("| DocField | amount | reqd | Check | 0 |", result)
		self.assertIn("| DocType | — | title_field |  | title |", result)
		self.assertIn("| DocType Link | row-1 | hidden |  | 1 |", result)
		self.assertLess(result.index("| DocField"), result.index("| DocType |"))

	def test_escaping_and_empty_sections(self):
		self.assertEqual(cell('<b>a|b</b>\r\nc'), '&lt;b&gt;a&#124;b&lt;/b&gt;<br>c')
		self.assertEqual(cell(None), "")
		self.assertEqual(render({"doctype": "Empty"}).count("None exported."), 3)

	def test_scan_preserves_module_paths_and_ignores_other_json(self):
		with tempfile.TemporaryDirectory() as directory:
			root = Path(directory)
			source = root / "app"
			for module in ("one", "two"):
				folder = source / module / "custom"
				folder.mkdir(parents=True)
				(folder / "example.json").write_text(json.dumps({"doctype": "Example"}))
			(source / "ignored.json").write_text("invalid")
			(source / "one/custom/README.md").write_text("Keep this file")
			output = source
			self.assertEqual(generate(source), 2)
			self.assertEqual(len(list(output.rglob("*.md"))), 3)
			self.assertTrue((output / "one/custom/example.md").is_file())
			first = (output / "one/custom/example.md").read_bytes()
			generate(source)
			self.assertEqual((output / "one/custom/example.md").read_bytes(), first)

	def test_check_detects_missing_changed_and_stale_files(self):
		with tempfile.TemporaryDirectory() as directory:
			root = Path(directory)
			source = root / "app"
			folder = source / "module/custom"
			folder.mkdir(parents=True)
			export = folder / "example.json"
			export.write_text(json.dumps({"doctype": "Example"}))
			output = source
			relative = Path("module/custom/example.md")
			self.assertEqual(check(source), [output / relative])
			generate(source)
			self.assertEqual(check(source), [])
			(output / relative).write_text("changed")
			self.assertEqual(check(source), [output / relative])
			self.assertEqual((output / relative).read_text(), "changed")
			command = [sys.executable, str(Path(__file__).with_name("customization_markdown.py")),
				"--source", str(source), "--check"]
			result = subprocess.run(command, capture_output=True, text=True, timeout=10)
			self.assertEqual(result.returncode, 1)
			self.assertIn("commit the generated files", result.stderr)
			generate(source)
			self.assertEqual(subprocess.run(command, capture_output=True, timeout=10).returncode, 0)
			export.unlink()
			self.assertEqual(check(source), [output / relative])
			generate(source)
			self.assertEqual(check(source), [])
			self.assertFalse((output / relative).exists())
			(folder / "README.md").write_text("Keep this file")
			generate(source)
			self.assertEqual(check(source), [])
			self.assertEqual((folder / "README.md").read_text(), "Keep this file")

	def test_invalid_export_fails(self):
		with self.assertRaises(KeyError):
			render({})


if __name__ == "__main__":
	unittest.main()
