"""Exercise adjustments through the actual invoice and VAT lifecycle."""

import frappe

from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory, SalesInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestTaxAdjustment(ERPNextThaiTestSuite):
	def make_adjustment(self, factory, note_type):
		"""Create an original and a linked draft using approved bootstrap masters."""
		template = frappe.get_doc(
			"Sales Taxes and Charges Template"
			if factory == SalesInvoiceFactory
			else "Purchase Taxes and Charges Template",
			"Thai VAT Regular - DM",
		)
		original = factory.create(
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
			bill_no=frappe.generate_hash(length=20),
			submit=True,
		)
		doc = factory.build(
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
			bill_no=frappe.generate_hash(length=20),
			custom_is_tax_adjustment_note=1,
			custom_tax_adjustment_type=note_type,
			custom_tax_adjustment_reason=(
				"The original price was calculated too high."
				if note_type == "Credit Note"
				else "The original price was calculated too low."
			),
			custom_tax_adjustment_against=original.name,
		)
		doc.items[0].qty = -1 if note_type == "Credit Note" else 1
		doc.items[0].rate = 100
		doc.items[0].price_list_rate = 100
		return original, doc

	def check_adjustment(self, factory, note_type, entry_type, party_field):
		"""Check signed VAT, summary, flag synchronization, and cancellation."""
		# Arrange: Use an actual submitted source with regular VAT.
		original, doc = self.make_adjustment(factory, note_type)
		# Act: Server-side validation must set flags before ERPNext validates returns.
		doc.insert()
		doc.submit()
		entry = frappe.get_doc(entry_type, {"voucher_type": doc.doctype, "voucher_no": doc.name})
		# Assert: Both types use the original party and only the adjustment VAT.
		sign = -1 if note_type == "Credit Note" else 1
		self.assertEqual(doc.is_return, int(sign == -1))
		self.assertFalse(doc.return_against)
		self.assertEqual(doc.custom_tax_adjustment_against, original.name)
		self.assertEqual(entry.vat_entry_type, note_type)
		self.assertEqual(entry.original_document_type, original.doctype)
		self.assertEqual(entry.original_document, original.name)
		original_entry = frappe.get_doc(
			entry_type, {"voucher_type": original.doctype, "voucher_no": original.name}
		)
		self.assertEqual(original_entry.vat_entry_type, "Tax Invoice")
		self.assertFalse(original_entry.original_document)
		self.assertEqual(entry.tax_amount, sign * 7)
		self.assertEqual(entry.docstatus, 1)
		self.assertEqual(doc.custom_tax_adjustment_vat_difference, sign * 7)
		self.assertEqual(doc.custom_tax_adjustment_original_value, original.net_total)
		self.assertEqual(doc.custom_tax_adjustment_value_difference, sign * 100)
		self.assertEqual(doc.custom_tax_adjustment_corrected_value, original.net_total + sign * 100)
		self.assertEqual(doc.get(party_field), original.get(party_field))
		doc.cancel()
		self.assertEqual(frappe.get_doc(entry_type, entry.name).docstatus, 2)

	def test_sales_credit_note(self):
		"""Reduce output VAT using standard negative-quantity return validation."""
		self.check_adjustment(SalesInvoiceFactory, "Credit Note", "Sales VAT Entry", "customer")

	def test_sales_debit_note(self):
		"""Increase output VAT without using the native rate-adjustment flag."""
		self.check_adjustment(SalesInvoiceFactory, "Debit Note", "Sales VAT Entry", "customer")

	def test_purchase_credit_note(self):
		"""Reduce input VAT for a supplier credit note."""
		self.check_adjustment(PurchaseInvoiceFactory, "Credit Note", "Purchase VAT Entry", "supplier")

	def test_purchase_debit_note(self):
		"""Increase input VAT using a positive Purchase Invoice."""
		self.check_adjustment(PurchaseInvoiceFactory, "Debit Note", "Purchase VAT Entry", "supplier")

	def test_validate_adjustment(self):
		"""Reject reasons of the other type and references to a different party."""
		# Arrange: A valid debit note is the baseline.
		_, doc = self.make_adjustment(SalesInvoiceFactory, "Debit Note")
		doc.insert()
		# Act and assert: Changing only the reason must fail.
		doc.custom_tax_adjustment_reason = "The original price was calculated too high."
		with self.assertRaisesRegex(frappe.ValidationError, "Reason must match"):
			doc.save()
		doc.reload()
		doc.custom_tax_adjustment_reason = "The original price was calculated too low."
		doc.customer = "Lackawanna County"
		doc.customer_address = None
		doc.shipping_address_name = None
		doc.contact_person = None
		with self.assertRaisesRegex(frappe.ValidationError, "same company, party and currency"):
			doc.save()

	def test_different_item_code(self):
		"""Save sales and purchase value credits without original-item warnings."""
		for factory, item_code in [
			(SalesInvoiceFactory, "INSTALLATION-SERVICE"),
			(PurchaseInvoiceFactory, "WAREHOUSE-RENT"),
		]:
			with self.subTest(doctype=factory.doctype):
				# Arrange: Change only the adjustment item, not the original invoice.
				original, doc = self.make_adjustment(factory, "Credit Note")
				self.assertNotEqual(original.items[0].item_code, item_code)
				doc.items[0].item_code = item_code
				frappe.clear_messages()
				# Act and assert: Value-only credits retain their tax reference without a return reference.
				doc.insert()
				self.assertFalse(doc.return_against)
				self.assertEqual(doc.custom_tax_adjustment_against, original.name)
				self.assertEqual(doc.net_total, -100)
				self.assertNotIn("Returned Item", str(frappe.message_log))

	def test_set_adjustment_flags(self):
		"""Keep the original return reference when stock actually moves."""
		from erpnext_thailand_localization.thai_vat.service.tax_adjustment import set_adjustment_flags

		# Arrange: This checks reference selection only, not stock posting.
		original, doc = self.make_adjustment(SalesInvoiceFactory, "Credit Note")
		doc.update_stock = 1
		# Act and assert: Physical returns still enter ERPNext's original-item validation.
		set_adjustment_flags(doc)
		self.assertEqual(doc.return_against, original.name)
