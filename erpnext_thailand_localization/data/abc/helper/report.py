from collections.abc import Iterable

from erpnext_thailand_localization.data.abc.base_importer import Report


def merge_report(reports: Iterable[Report]) -> Report:
	"""Combine reports without mutating inputs; preserve name order and duplicates."""
	merged: Report = {"created": {}, "updated": {}, "skipped": {}}
	for report in reports:
		for action in merged:
			for doctype, names in report[action].items():
				merged[action].setdefault(doctype, []).extend(names)
	return merged
