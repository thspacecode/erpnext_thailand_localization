import unittest
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.controllers.t_vat_entry_controller import VATEntryControllerTest


class TestPurchaseVATEntry(VATEntryControllerTest.TestCase):
	entry_doctype = "Purchase VAT Entry"


class TestPurchaseVATLedger(unittest.TestCase):
	def test_on_submit(self):
		"""Ordinary VAT register records must not post a second input VAT ledger."""
		# Arrange: No undue account means the source already recognized input VAT.
		entry = frappe.get_doc(doctype="Purchase VAT Entry", tax_base=1000, tax_amount=70)
		with patch(
			"erpnext_thailand_localization.thai_vat.doctype.purchase_vat_entry.purchase_vat_entry.make_gl_entries"
		) as post:
			# Act and assert: Register-only submission does not call the GL service.
			entry.on_submit()
			post.assert_not_called()

	def test_validate_conversion(self):
		"""Match every detail row to the invoice before posting aggregate conversion VAT."""
		from erpnext_thailand_localization.thai_vat.service.vat_entry import generation_key

		entry = frappe.get_doc(
			doctype="Purchase VAT Entry",
			company="Company",
			party="Supplier",
			voucher_type="Purchase Invoice",
			voucher_no="PI-1",
			account="Input VAT",
			undue_vat_account="Undue VAT",
			conversion_cost_center="Main",
			tax_invoice_number="BILL-1",
			tax_invoice_date="2026-12-01",
			generation_key=generation_key("Purchase Invoice", "PI-1"),
			vat_details=[dict(vat_category="Taxable", tax_rate=7, tax_base=100, tax_amount=7)],
		)
		invoice = frappe._dict(
			doctype="Purchase Invoice",
			name="PI-1",
			supplier="Supplier",
			bill_no="BILL-1",
			bill_date="2026-12-01",
			taxes=[frappe._dict(account_head="Undue VAT")],
		)
		company = frappe._dict(default_currency="THB", undue_purchase_value_added_tax_account="Undue VAT")
		account = frappe._dict(company="Company", account_currency="THB", is_group=0, disabled=0)
		rows = [
			dict(
				source_identity="tax-1",
				vat_category="Taxable",
				rate=7,
				tax_base=100,
				tax_amount=7,
				conversion_cost_center="Main",
			)
		]
		with (
			patch("frappe.get_doc", return_value=invoice),
			patch(
				"frappe.get_cached_doc", side_effect=lambda dt, name: company if dt == "Company" else account
			),
			patch(
				"erpnext_thailand_localization.thai_vat.doctype.purchase_vat_entry.purchase_vat_entry.get_purchase_vat_rows",
				return_value=rows,
			),
		):
			entry.validate_conversion()
			entry.vat_details[0].tax_amount = 8
			with self.assertRaisesRegex(frappe.ValidationError, "match the source invoice tax amounts"):
				entry.validate_conversion()
