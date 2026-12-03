import csv
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Literal


def get_csv_schema(doctype: str) -> dict[str, Callable[[str], object]]:
	"""Build available CSV converters from DocType metadata."""
	import frappe

	meta = frappe.get_meta(doctype)
	if meta.istable:
		raise ValueError("Use a parent DocType.")
	converters = {
		**dict.fromkeys(
			(
				"Data",
				"Link",
				"Dynamic Link",
				"Select",
				"Text",
				"Small Text",
				"Long Text",
				"Text Editor",
				"Code",
				"Read Only",
				"Password",
				"Attach",
				"Attach Image",
				"Color",
				"Barcode",
				"Phone",
				"Autocomplete",
				"Markdown Editor",
				"JSON",
				"Geolocation",
				"Icon",
			),
			str,
		),
		**dict.fromkeys(("Int", "Long Int", "Check"), int),
		**dict.fromkeys(("Float", "Currency", "Percent", "Duration"), float),
		"Date": date.fromisoformat,
		"Datetime": datetime.fromisoformat,
	}
	schema = {"name": str, "idx": int}
	for field in meta.fields:
		if field.fieldtype in converters:
			schema[field.fieldname] = converters[field.fieldtype]
		elif field.fieldtype in ("Table", "Table MultiSelect"):
			child_meta = frappe.get_meta(field.options)
			if not child_meta.istable:
				raise ValueError(f"{doctype}.{field.fieldname} must link to a child DocType.")
			for child_field in child_meta.fields:
				if child_field.fieldtype in converters:
					schema[f"[{field.fieldname}]{child_field.fieldname}"] = converters[child_field.fieldtype]
	return schema


def read_csv(
	path: Path,
	schema: Mapping[str, Callable[[str], object]],
	replacements: Mapping[str, str] | None = None,
	*,
	record_key: Literal["name", "idx"] = "name",
) -> list[dict]:
	"""Read records using name or idx as the parent indicator.

	Every supplied schema field must be a CSV header. A populated indicator starts
	a record. Blank parent cells continue its child rows. idx only groups CSV rows;
	it is not a document name. This function never writes to the database.
	"""
	if record_key not in ("name", "idx") or record_key not in schema:
		raise ValueError("The schema must include the selected name or idx indicator.")
	if {"name", "idx"} <= set(schema):
		raise ValueError("Use only one record indicator: name or idx.")
	child_header = re.compile(r"^\[(\w+)\](\w+)$")
	for field in schema:
		if ("[" in field or "]" in field) and not child_header.fullmatch(field):
			raise ValueError(f"Malformed child header in schema: {field}")

	def cast(field, cell, line):
		try:
			return schema[field](cell)
		except (TypeError, ValueError) as exc:
			raise ValueError(f"{path.name}:{line}: invalid {field}") from exc

	records = []
	seen = set()
	current = None
	with Path(path).open(encoding="utf-8-sig", newline="") as source:
		reader = csv.reader(source)
		headers = next(reader, [])
		if len(headers) != len(set(headers)) or set(headers) != set(schema):
			raise ValueError(f"{path.name}: expected headers {list(schema)}")
		parents = []
		tables = {}
		for header in headers:
			match = child_header.fullmatch(header)
			if match:
				table, field = match.groups()
				tables.setdefault(table, {})[field] = header
			else:
				parents.append(header)
		if set(parents) & set(tables):
			raise ValueError(f"{path.name}: a field cannot be both a parent value and a table")

		for line, cells in enumerate(reader, start=2):
			if len(cells) != len(headers):
				raise ValueError(f"{path.name}:{line}: malformed row width")
			values = {}
			for field, cell in zip(headers, cells, strict=True):
				for key, replacement in (replacements or {}).items():
					cell = cell.replace("{{ " + key + " }}", replacement)
				if re.search(r"\{\{.*?\}\}", cell):
					raise ValueError(f"{path.name}:{line}: unresolved {field}")
				values[field] = cell.strip()
			if not any(values.values()):
				raise ValueError(f"{path.name}:{line}: empty row")
			if values[record_key]:
				current = {
					field: cast(field, values[field], line)
					if values[field]
					else ("" if schema[field] is str else None)
					for field in parents
				}
				indicator = current[record_key]
				if record_key == "idx" and (not isinstance(indicator, int) or indicator <= 0):
					raise ValueError(f"{path.name}:{line}: idx must be a positive integer")
				if indicator in seen:
					raise ValueError(f"{path.name}:{line}: duplicate {record_key} {indicator}")
				seen.add(indicator)
				current.update({table: [] for table in tables})
				records.append(current)
			elif current is None or any(values[field] for field in parents):
				raise ValueError(f"{path.name}:{line}: missing {record_key} indicator")
			for table, fields in tables.items():
				if any(values[header] for header in fields.values()):
					current[table].append(
						{
							field: cast(header, values[header], line)
							for field, header in fields.items()
							if values[header]
						}
					)
	if not records:
		raise ValueError(f"{path.name}: at least one data row is required")
	return records
