from datetime import date
from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.erpnext_thailand_localization.dashboard_chart_source.current_year_vat import (
	current_year_vat,
)


class TestCurrentYearVAT(TestCase):
	def setUp(self):
		"""Load timezone settings before mocking permission-filtered chart reads."""
		from frappe.utils import nowdate

		nowdate()

	def test_get(self):
		"""Combine daily totals into twelve months without sharing results between users."""
		with (
			patch.object(current_year_vat, "nowdate", return_value="2026-06-15"),
			patch.object(current_year_vat, "_", side_effect=lambda value: value),
			patch.object(frappe, "has_permission") as permission,
			patch.object(
				frappe,
				"get_list",
				side_effect=[
					[
						frappe._dict(report_date="2026-01-01", amount=100),
						frappe._dict(report_date="2026-01-31", amount=-20),
						frappe._dict(report_date="2026-12-31", amount=50),
					],
					[],
				],
			) as get_list,
		):
			# Act: Use mocked permission-filtered daily totals, not real database records.
			result = current_year_vat.get()

			# Assert: Empty months remain zero and signed adjustments are preserved.
			self.assertEqual(len(result["labels"]), 12)
			self.assertEqual(result["datasets"][0]["values"], [80] + [0] * 10 + [50])
			self.assertEqual(result["datasets"][1]["values"], [0] * 12)
			self.assertEqual(permission.call_count, 2)
			self.assertEqual(
				get_list.call_args_list[0].kwargs["filters"],
				{"docstatus": 1, "report_date": ["between", [date(2026, 1, 1), date(2026, 12, 31)]]},
			)

	def test_get_permission(self):
		"""Stop before reading amounts when the user cannot read VAT entries."""
		with (
			patch.object(frappe, "has_permission", side_effect=frappe.PermissionError("VAT access denied")),
			patch.object(frappe, "get_list") as get_list,
		):
			# Act and assert: Permission failure must not disclose even aggregated data.
			with self.assertRaisesRegex(frappe.PermissionError, "VAT access denied"):
				current_year_vat.get()
			get_list.assert_not_called()
