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
		for status in (2, 1, 0):
			filing = frappe.get_doc(
				doctype="PP30 Filing",
				name=f"TEST-FILING-{status}",
				docstatus=status,
				tax_month="02",
				tax_year=2569,
				filing_type="Additional Filing" if status else "Regular Filing",
				additional_filing_number=status,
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
				self.assertEqual(rows[0].actions, ["File"])
				self.assertEqual(rows[0].tax_month, "02")
				self.assertEqual(rows[0].tax_year, 2569)
				self.assertEqual([r.additional_filing_number for r in rows], [0, 1, 2])
				self.assertEqual(
					[r.filing_type for r in rows],
					["Regular Filing", "Additional Filing", "Additional Filing"],
				)
				self.assertEqual(get_filings(doctype, "UNLINKED-VAT"), [])

	def test_get_filings_adjustments(self):
		"""Include adjustment sources, deduplicate links, and match the source type."""
		# Arrange: An additional filing links VAT only through its adjustment tables.
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			name="TEST-ADJUSTMENT-FILING",
			filing_type="Additional Filing",
			additional_filing_number=1,
			tax_month="02",
			tax_year=2569,
		)
		filing.db_insert()
		for table, doctype in (
			("sales_vat_adjustment", "Sales VAT Entry"),
			("purchase_vat_adjustment", "Purchase VAT Entry"),
		):
			for idx in (1, 2):
				frappe.get_doc(
					doctype="PP30 Adjustment",
					parent=filing.name,
					parenttype="PP30 Filing",
					parentfield=table,
					source_doctype=doctype,
					action="Add Sales VAT" if doctype == "Sales VAT Entry" else "Add Purchase VAT",
					source_name="TEST-ADJUSTED-VAT",
					idx=idx,
				).db_insert()
		with patch("frappe.get_doc", return_value=Mock()):
			# Act and assert: Duplicate adjustments return one filing in both directions.
			for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
				rows = get_filings(doctype, "TEST-ADJUSTED-VAT")
				self.assertEqual([row.name for row in rows], [filing.name])
				self.assertEqual(rows[0].additional_filing_number, 1)
				self.assertEqual(rows[0].actions, ["Add"])
				self.assertEqual(get_filings(doctype, "UNLINKED-VAT"), [])
			# A name match alone must not link a different source document type.
			frappe.db.set_value("PP30 Adjustment", {"parent": filing.name}, "source_doctype", "Sales Invoice")
			self.assertEqual(get_filings("Sales VAT Entry", "TEST-ADJUSTED-VAT"), [])

	def test_get_filings_cross_direction_adjustments(self):
		"""Keep original and additional links when removal uses the opposite table."""
		# Arrange: Purchase removals affect sales adjustments and sales removals affect purchases.
		for doctype, entry_table, child, adjustment_table in (
			("Purchase VAT Entry", "purchase_entries", "PP30 Purchase Entry", "sales_vat_adjustment"),
			("Sales VAT Entry", "sales_entries", "PP30 Sales Entry", "purchase_vat_adjustment"),
		):
			for number in (0, 1):
				filing = frappe.get_doc(
					doctype="PP30 Filing",
					name=f"TEST-CROSS-{doctype}-{number}",
					tax_month="11",
					tax_year=2569,
					filing_type="Additional Filing" if number else "Regular Filing",
					additional_filing_number=number,
				)
				filing.db_insert()
				row = frappe.get_doc(
					doctype="PP30 Adjustment" if number else child,
					parent=filing.name,
					parenttype="PP30 Filing",
					parentfield=adjustment_table if number else entry_table,
					idx=1,
				)
				if number:
					row.action = "Remove Sales VAT" if doctype == "Sales VAT Entry" else "Remove Purchase VAT"
					row.source_doctype = doctype
					row.source_name = "TEST-CROSS-VAT"
				else:
					row.vat_entry = "TEST-CROSS-VAT"
				row.db_insert()
			with patch("frappe.get_doc", return_value=Mock()):
				# Act and assert: Display both filings in sequence, not only the original.
				rows = get_filings(doctype, "TEST-CROSS-VAT")
				self.assertEqual([row.name for row in rows], [f"TEST-CROSS-{doctype}-{i}" for i in (0, 1)])
				self.assertEqual([row.additional_filing_number for row in rows], [0, 1])
				self.assertEqual([row.actions for row in rows], [["File"], ["Remove"]])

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
