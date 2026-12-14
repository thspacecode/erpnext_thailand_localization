from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from erpnext_thailand_localization.thai_vat.filing import get_filings


class TestVATFilings(TestCase):
	def tearDown(self):
		"""Remove uncommitted test filings after each test."""
		frappe.db.rollback()

	def test_get_filings(self):
		"""Read both link directions across all statuses without unrelated filings."""
		# Arrange: Insert only filing records; source reads are mocked, not the query.
		for status in (0, 1, 2):
			filing = frappe.get_doc(
				doctype="PP30 Filing",
				name=f"TEST-FILING-{status}",
				docstatus=status,
				tax_month="02",
				tax_year=2569,
			)
			filing.db_insert()
			for table, child in (
				("sales_entries", "PP30 Sales Entry"),
				("purchase_entries", "PP30 Purchase Entry"),
			):
				row = frappe.get_doc(
					doctype=child,
					parent=filing.name,
					parenttype="PP30 Filing",
					parentfield=table,
					vat_entry="TEST-VAT",
					idx=1,
				)
				row.db_insert()
		with patch("frappe.get_doc", return_value=Mock()):
			# Act and assert: Real permission-aware SQL selects all three parent statuses.
			for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
				rows = get_filings(doctype, "TEST-VAT")
				self.assertEqual([r.name for r in rows], [f"TEST-FILING-{i}" for i in (0, 1, 2)])
				self.assertEqual(rows[0].tax_month, "02")
				self.assertEqual(rows[0].tax_year, 2569)
				self.assertEqual(get_filings(doctype, "UNLINKED-VAT"), [])

	def test_get_filings_permissions(self):
		"""Check source access before listing filings and hide PP30 without read access."""
		# Arrange: Simulate document-level denial, then PP30 type-level denial.
		entry = Mock()
		entry.check_permission.side_effect = frappe.PermissionError("VAT access denied")
		with patch("frappe.get_doc", return_value=entry):
			# Act and assert: No filing query runs when either permission check fails.
			with self.assertRaisesRegex(frappe.PermissionError, "VAT access denied"):
				get_filings("Sales VAT Entry", "TEST-VAT")
			entry.check_permission.side_effect = None
			with patch("frappe.has_permission", return_value=False), patch("frappe.qb.get_query") as query:
				self.assertEqual(get_filings("Purchase VAT Entry", "TEST-VAT"), [])
				query.assert_not_called()
			entry.check_permission.assert_called_with("read")

	def test_get_filings_invalid_doctype(self):
		"""Reject non-VAT document types before reading a document."""
		# Act and assert: The endpoint cannot query arbitrary source documents.
		with self.assertRaisesRegex(frappe.ValidationError, "Select a Sales VAT Entry or Purchase"):
			get_filings("Sales Invoice", "TEST-INVOICE")
