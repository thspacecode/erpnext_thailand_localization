import csv
import inspect
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from erpnext_thailand_localization.data.abc.helper.import_csv import get_csv_schema, read_csv

ChangeType = Literal["created", "updated", "skipped"]
Report = dict[ChangeType, dict[str, list[str]]]


class BaseImporter(ABC):
	def __init__(self):
		self.report: Report = {"created": {}, "updated": {}, "skipped": {}}

	def get_assets_path(self) -> Path:
		"""Resolve the concrete implementation's adjacent assets directory on demand."""
		return Path(inspect.getfile(type(self))).resolve().parent / "assets"

	def make_from_csv(
		self,
		doctype: str,
		path: str | Path,
		replacements: Mapping[str, str] | None = None,
		*,
		mode: Literal["insert", "insert_named", "upsert", "skip_existing"] = "upsert",
		submit_after_import: bool = False,
		record_handler: Callable[[dict], None] | None = None,
	) -> Report:
		"""Insert using idx, or use stable names with insert_named.

		Adapted from bmu_core BaseImporter.make_from_csv. Named insertion preserves
		the localization master identities. skip_existing preserves editable defaults.

		Upsert skips unchanged records and rejects changes to submitted/cancelled
		documents. Insert lets Frappe assign names. Submission uses doc.submit().
		No commits occur here unless a custom record handler owns that behavior.
		"""
		if mode not in ("insert", "insert_named", "upsert", "skip_existing"):
			raise ValueError("Invalid CSV import mode.")
		path = Path(path)
		if not path.is_absolute():
			path = self.get_assets_path() / path
		with path.open(encoding="utf-8-sig", newline="") as source:
			headers = next(csv.reader(source), [])
		available = get_csv_schema(doctype)
		if not set(headers) <= set(available):
			raise ValueError(f"Unknown CSV fields for {doctype}: {set(headers) - set(available)}")
		schema = {field: available[field] for field in headers}
		rows = read_csv(path, schema, replacements, record_key="idx" if mode == "insert" else "name")
		for row in rows:
			if mode == "insert":
				row.pop("idx")
			if record_handler is not None:
				record_handler(row)
				continue
			if mode == "skip_existing":
				import frappe

				if frappe.db.exists(doctype, row["name"]):
					self.record_change("skipped", doctype, row["name"])
					continue
				self.insert_named_record(doctype, row)
			elif mode == "insert_named":
				self.insert_named_record(doctype, row, submit_after_import=submit_after_import)
			elif mode == "upsert":
				self.ensure_named(doctype, row, submit_after_import=submit_after_import)
			else:
				self.insert_record(doctype, row, submit_after_import=submit_after_import)
		return self.report

	def insert_record(self, doctype, values, *, submit_after_import=False):
		import frappe

		meta = frappe.get_meta(doctype)
		if meta.issingle or meta.istable or values.get("docstatus", 0) != 0:
			raise ValueError("Insert requires an ordinary master or draft document.")
		if submit_after_import and not meta.is_submittable:
			raise ValueError(f"Cannot submit {doctype}.")
		doc = frappe.get_doc({"doctype": doctype, **values}).insert()
		if submit_after_import:
			doc.submit()
		self.record_change("created", doctype, doc.name)
		return doc

	def insert_named_record(self, doctype, values, *, submit_after_import=False):
		"""Insert a fixed master identity without per-record existence checks."""
		import frappe

		values = dict(values)
		name = values.pop("name")
		meta = frappe.get_meta(doctype)
		if not name or meta.issingle or meta.istable or values.get("docstatus", 0) != 0:
			raise ValueError("Use a stable name and an ordinary draft document.")
		if submit_after_import and not meta.is_submittable:
			raise ValueError(f"Cannot submit {doctype}.")
		doc = frappe.get_doc({"doctype": doctype, "name": name, **values})
		doc.flags.name_set = True
		doc.insert()
		if doc.name != name:
			raise ValueError(f"Naming changed the expected identity: {doctype} {name}")
		if submit_after_import:
			doc.submit()
		self.record_change("created", doctype, doc.name)
		return doc

	def record_change(self, action: ChangeType, doctype: str, name: str):
		self.report[action].setdefault(doctype, []).append(name)

	def ensure_named(self, doctype: str, values: dict, *, submit_after_import=False):
		"""Upsert supplied fields by name; never modify non-draft documents."""
		import frappe

		values = dict(values)
		name = values.pop("name")
		if values.get("docstatus", 0) != 0:
			raise ValueError("Supply draft data; use submit_after_import to submit.")
		meta = frappe.get_meta(doctype)
		if not name or meta.issingle or meta.istable:
			raise ValueError("Use a stable name and an ordinary master or transaction.")
		if submit_after_import and not meta.is_submittable:
			raise ValueError(f"Cannot submit {doctype}.")
		for fieldname, value in values.items():
			field = meta.get_field(fieldname)
			if field is None:
				raise ValueError(f"Unknown field: {doctype}.{fieldname}")
			if field.fieldtype in ("Table", "Table MultiSelect"):
				if not isinstance(value, list):
					raise ValueError(f"Expected child rows: {doctype}.{fieldname}")
				child_meta = frappe.get_meta(field.options)
				if not child_meta.istable:
					raise ValueError(f"Expected child DocType: {field.options}")
				for row in value:
					if not isinstance(row, dict) or not row:
						raise ValueError(f"Expected a nonempty child row: {fieldname}")
					for child_fieldname, child_value in row.items():
						child_field = child_meta.get_field(child_fieldname)
						if (
							child_field is None
							or child_field.fieldtype in ("Table", "Table MultiSelect")
							or isinstance(child_value, (list, dict))
						):
							raise ValueError(f"Unsupported child field: {fieldname}.{child_fieldname}")
			elif isinstance(value, (list, dict)):
				raise ValueError(f"Unsupported scalar value: {doctype}.{fieldname}")
		autoname = meta.autoname or ""
		if autoname.startswith("field:"):
			identity_field = autoname.removeprefix("field:")
			if identity_field in values and values[identity_field] != name:
				raise ValueError(f"name must equal {identity_field}")

		if frappe.db.exists(doctype, name):
			doc = frappe.get_doc(doctype, name)

			def matches(actual, expected):
				if not isinstance(expected, list):
					if isinstance(expected, (date, datetime)) and isinstance(actual, str):
						try:
							actual = type(expected).fromisoformat(actual)
						except ValueError:
							return False
					return actual == expected
				return len(actual or []) == len(expected) and all(
					all(matches(actual_row.get(key), value) for key, value in expected_row.items())
					for actual_row, expected_row in zip(actual or [], expected, strict=True)
				)

			changed = any(
				not matches(
					(doc.get(key) or "")
					if meta.get_field(key).fieldtype in ("Link", "Dynamic Link")
					else doc.get(key),
					(value or "") if meta.get_field(key).fieldtype in ("Link", "Dynamic Link") else value,
				)
				for key, value in values.items()
			)
			if doc.docstatus != 0:
				if changed or doc.docstatus == 2:
					raise ValueError(f"Cannot overwrite non-draft {doctype}: {name}")
				self.record_change("skipped", doctype, name)
				return doc
			if changed:
				doc.update(values)
				doc.save()
			if submit_after_import:
				doc.submit()
			self.record_change("updated" if changed or submit_after_import else "skipped", doctype, name)
			return doc

		doc = frappe.get_doc({"doctype": doctype, "name": name, **values})
		doc.flags.name_set = True
		doc.insert()
		if doc.name != name:
			raise ValueError(f"Naming changed the expected identity: {doctype} {name}")
		if submit_after_import:
			doc.submit()
		self.record_change("created", doctype, doc.name)
		return doc

	@abstractmethod
	def make(self) -> Report:
		raise NotImplementedError
