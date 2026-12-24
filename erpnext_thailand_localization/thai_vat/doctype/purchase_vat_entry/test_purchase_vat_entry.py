import unittest
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.controllers.t_vat_entry_controller import VATEntryControllerTest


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
			auto_generated=1,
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
		company = frappe._dict(
			default_currency="THB", custom_undue_purchase_value_added_tax_account="Undue VAT"
		)
		account = frappe._dict(company="Company", account_currency="THB", is_group=0, disabled=0)
		rows = [
			dict(
				field_name="taxes",
				row_name="tax-1",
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


class TestPurchaseVATPostingDate(unittest.TestCase):
	def test_validate_posting_date(self):
		"""Allow later VAT posting but reject dates before the supplier tax invoice."""
		# Arrange: A journal-backed entry has an independent accounting date.
		entry = frappe.get_doc(
			doctype="Purchase VAT Entry",
			voucher_type="Journal Entry",
			tax_invoice_date="2026-10-31",
			posting_date="2026-11-05",
		)
		# Act and assert: Later and same-day accounting are valid.
		entry.validate_posting_date()
		entry.posting_date = "2026-10-31"
		entry.validate_posting_date()
		entry.posting_date = "2026-10-30"
		with self.assertRaisesRegex(frappe.ValidationError, "on or after Tax Invoice Date"):
			entry.validate_posting_date()

	def test_source_posting_date(self):
		"""Regular VAT follows invoice posting; undue VAT follows its conversion date."""
		# Arrange: Invoice accounting and undue conversion occur in different months.
		entry = frappe.get_doc(
			doctype="Purchase VAT Entry",
			voucher_type="Purchase Invoice",
			voucher_no="PI",
			tax_invoice_date="2026-10-31",
			posting_date="2026-10-31",
		)
		invoice = frappe._dict(posting_date="2026-10-31", custom_vat_posting_date="2026-11-05")
		with patch("frappe.get_doc", return_value=invoice):
			# Act and assert: Ordinary VAT cannot choose another ledger date.
			entry.validate_posting_date()
			entry.posting_date = "2026-11-05"
			with self.assertRaisesRegex(frappe.ValidationError, "source VAT accounting date"):
				entry.validate_posting_date()
			entry.undue_vat_account = "Undue VAT"
			entry.validate_posting_date()


class TestPurchaseVATEntrySourceLink(unittest.TestCase):
	def test_on_submit(self):
		"""Link an ordinary purchase register even when it needs no conversion GL."""
		from erpnext_thailand_localization.thai_vat.doctype.purchase_vat_entry.purchase_vat_entry import (
			PurchaseVATEntry,
		)

		# Arrange: Mock persistence; this checks lifecycle dispatch, not stored links.
		entry = PurchaseVATEntry({"doctype": "Purchase VAT Entry"})
		with patch(
			"erpnext_thailand_localization.thai_vat.doctype.purchase_vat_entry.purchase_vat_entry.vat_source.link_purchase_vat_entry"
		) as link:
			# Act and assert: The non-conversion path must still link its source.
			entry.on_submit()
			link.assert_called_once_with(entry)


class TestPurchaseVATTaxInvoice(unittest.TestCase):
	def test_validate_unique_tax_invoice(self):
		"""Check supplier, address and invoice across companies, excluding cancelled entries."""
		# Arrange: Test the query scope without relying on document permissions.
		entry = frappe.get_doc(
			doctype="Purchase VAT Entry",
			company="Company A",
			party="Supplier",
			supplier_tax_address="Supplier-Billing",
			tax_invoice_number="BILL-1",
		)
		with patch("frappe.get_doc") as lock, patch("frappe.db.get_value", return_value=None) as exists:
			# Act and assert: A valid key locks the shared supplier, not a Company.
			entry.validate_unique_tax_invoice()
			lock.assert_called_once_with("Supplier", "Supplier", for_update=True)
			filters = exists.call_args.args[1]
			self.assertNotIn("company", filters)
			self.assertEqual(filters["party"], "Supplier")
			self.assertEqual(filters["supplier_tax_address"], "Supplier-Billing")
			self.assertEqual(filters["tax_invoice_number"], "BILL-1")
			self.assertEqual(filters["docstatus"], ["!=", 2])
			exists.return_value = True
			entry.company = "Company B"
			with self.assertRaisesRegex(frappe.ValidationError, "already exists for this Supplier"):
				entry.validate_unique_tax_invoice()
			# Cancelled tombstones do not block cancellation or later amendments.
			entry.docstatus = 2
			entry.validate_unique_tax_invoice()

	def test_validate_supplier_tax_address(self):
		"""Copy the source invoice address and reject an address for another supplier."""
		entry = frappe.get_doc(
			doctype="Purchase VAT Entry",
			voucher_type="Purchase Invoice",
			voucher_no="PI-1",
			party="Supplier",
		)
		invoice = frappe._dict(supplier="Supplier", supplier_address="Supplier-Billing")
		address = frappe.get_doc(
			doctype="Address", links=[dict(link_doctype="Supplier", link_name="Supplier")]
		)
		with (
			patch("frappe.get_doc", side_effect=[invoice, address, invoice, address]),
			patch.object(address, "check_permission"),
		):
			# Act and assert: The persisted address is a source snapshot.
			entry.validate_supplier_tax_address()
			self.assertEqual(entry.supplier_tax_address, "Supplier-Billing")
			address.links[0].link_name = "Other Supplier"
			with self.assertRaisesRegex(frappe.ValidationError, "must belong to the selected Supplier"):
				entry.validate_supplier_tax_address()
