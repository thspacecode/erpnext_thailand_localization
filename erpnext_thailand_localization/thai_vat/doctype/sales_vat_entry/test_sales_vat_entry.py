from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.controllers.t_vat_entry_controller import VATEntryControllerTest


class TestSalesVATEntry(VATEntryControllerTest.TestCase):
	entry_doctype = "Sales VAT Entry"


class TestSalesVATLedgerFilters(TestCase):
	def test_get_accounting_ledger_filters(self):
		"""Select VAT-owned GL first; use the source posting date for register-only entries."""
		entry = frappe.get_doc(
			doctype="Sales VAT Entry", company="Example", voucher_type="Sales Invoice", voucher_no="INV-1"
		)
		entry.name = "VAT-1"
		entry.docstatus = 1
		source = frappe.get_doc(doctype="Sales Invoice", name="INV-1", posting_date="2026-01-01", docstatus=1)
		with (
			patch.object(entry, "check_permission"),
			patch.object(type(source), "check_permission"),
			patch("frappe.get_all", return_value=["2026-02-02"]) as dates,
			patch("frappe.get_doc", return_value=source),
		):
			# Act and assert: VAT-owned rows take priority over source rows.
			filters = entry.get_accounting_ledger_filters()
			self.assertEqual(filters["voucher_no"], "VAT-1")
			self.assertEqual(filters["from_date"], "2026-02-02")
			entry.docstatus = 2
			self.assertTrue(entry.get_accounting_ledger_filters()["show_cancelled_entries"])
			# Arrange: No VAT-owned GL; the invoice owns the accounting entries.
			dates.return_value = []
			filters = entry.get_accounting_ledger_filters()
			self.assertEqual(filters["voucher_no"], "INV-1")
			self.assertEqual(filters["from_date"], "2026-01-01")
			self.assertFalse(filters["show_cancelled_entries"])
			source.docstatus = 2
			self.assertTrue(entry.get_accounting_ledger_filters()["show_cancelled_entries"])
			entry.docstatus = 0
			with self.assertRaisesRegex(frappe.ValidationError, "Submit the VAT Entry"):
				entry.get_accounting_ledger_filters()
