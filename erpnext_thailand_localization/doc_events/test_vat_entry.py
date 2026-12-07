from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.doc_events.vat_entry import on_submit, payment_rows


class TestVATSourceEvents(TestCase):
	def test_on_submit(self):
		"""Ignore sources that must not generate VAT entries on submission."""
		for doctype in ("Journal Entry", "Expense Claim", "Purchase Invoice"):
			with (
				self.subTest(doctype=doctype),
				patch("erpnext_thailand_localization.doc_events.vat_entry.create_entries") as create,
			):
				on_submit(frappe._dict(doctype=doctype, custom_vat_source_details=[{"tax_base": 100}]))
				create.assert_not_called()

	def test_payment_rows(self):
		"""Use persisted sales conversion shares and reject unrelated conversions."""
		company = frappe._dict(
			default_undue_sales_value_added_tax_template="Undue VAT",
			custom_undue_sales_value_added_tax_templates=[],
		)
		invoice = frappe._dict(
			doctype="Sales Invoice",
			name="SI-1",
			company="Company",
			customer="Customer",
			posting_date="2026-12-01",
			taxes_and_charges="Undue VAT",
		)
		conversion = frappe._dict(
			name="row-1",
			reference_doctype="Sales Invoice",
			reference_name="SI-1",
			account="Sales VAT",
			credit=35,
			debit=0,
			tax_base=500,
			tax_rate=7,
		)
		payment = frappe._dict(
			company="Company",
			name="PAY-1",
			posting_date="2026-12-02",
			custom_vat_conversions=[conversion],
			custom_payment_receipt_type="Sales Payment Receipt",
			custom_payment_receipt="RT-1",
		)
		receipt = frappe._dict(name="RT-1", posting_date="2026-12-02")

		def get_doc(doctype, name):
			"""Supply source documents without testing persistence or conversion calculation."""
			return receipt if doctype == "Sales Payment Receipt" else invoice

		with (
			patch("frappe.get_doc", side_effect=get_doc),
			patch("frappe.get_cached_doc", return_value=company),
			patch("frappe.get_cached_value", return_value="Sales VAT"),
		):
			rows = payment_rows(payment)
			self.assertEqual(len(rows), 1)
			self.assertEqual((rows[0]["tax_base"], rows[0]["tax_amount"]), (500, 35))
			self.assertEqual(rows[0]["tax_invoice_number"], "RT-1")
			self.assertEqual(rows[0]["rate"], 7)
			payment.custom_payment_receipt = None
			self.assertEqual(payment_rows(payment)[0]["tax_invoice_number"], "PAY-1")
			invoice.taxes_and_charges = "Regular VAT"
			self.assertEqual(payment_rows(payment), [])
			invoice.taxes_and_charges = "Undue VAT"
			conversion.account = "Unrelated"
			self.assertEqual(payment_rows(payment), [])
			conversion.account = "Sales VAT"
			conversion.reference_doctype = "Purchase Invoice"
			self.assertEqual(payment_rows(payment), [])
