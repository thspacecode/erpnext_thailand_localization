from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestPurchaseInvoiceVATMixin(TestCase):
	def test_create_purchase_vat_entry(self):
		"""Reject the manual action before any mutation when an app disables undue VAT."""
		# Arrange: An unsaved invoice is enough to test the early feature guard.
		invoice = PurchaseInvoiceFactory.build()
		with patch("frappe.get_hooks", return_value=[False, True]), patch("frappe.get_doc") as load:
			# Act and assert: A server call cannot bypass the disabled UI action.
			with self.assertRaisesRegex(frappe.ValidationError, "Purchase undue VAT is disabled"):
				invoice.create_purchase_vat_entry("VAT-1", "2026-12-01", "2026-12-01")
			load.assert_not_called()

	def test_set_vat_flags(self):
		"""Hide the undue action without unlocking existing recognized tax details."""
		# Arrange: Mock persisted Company/account and register lookups only.
		invoice = PurchaseInvoiceFactory.build(
			docstatus=1, taxes_and_charges="Undue VAT", taxes=[dict(account_head="Undue VAT")]
		)
		company = frappe._dict(
			custom_undue_purchase_value_added_tax_account="Undue VAT",
			custom_undue_purchase_value_added_tax_templates=[frappe._dict(tax_template="Undue VAT")],
		)
		with (
			patch("frappe.get_cached_doc", return_value=company),
			patch("frappe.db.exists", return_value=False),
			patch("frappe.get_hooks") as hooks,
		):
			# Act and assert: Missing or false hooks allow the action; any true hook hides it.
			for values in ([], [False], [True], [False, True], [True, False]):
				with self.subTest(hooks=values):
					hooks.return_value = values
					invoice.set_vat_flags()
					self.assertEqual(invoice.get_onload("can_create_tax_invoice"), not any(values))
					self.assertFalse(invoice.get_onload("has_purchase_vat_entry"))
			# An undue account alone cannot enable unlisted or absent templates.
			hooks.return_value = []
			for template in ("Other", None):
				with self.subTest(template=template):
					invoice.taxes_and_charges = template
					invoice.set_vat_flags()
					self.assertFalse(invoice.get_onload("can_create_tax_invoice"))
			invoice.taxes_and_charges = "Undue VAT"
			company.custom_undue_purchase_value_added_tax_templates = []
			invoice.set_vat_flags()
			self.assertFalse(invoice.get_onload("can_create_tax_invoice"))

		with (
			patch("frappe.get_cached_doc", return_value=company),
			patch("frappe.db.exists", return_value=True),
			patch("frappe.get_hooks", return_value=[True]),
		):
			invoice.set_vat_flags()
			self.assertTrue(invoice.get_onload("has_purchase_vat_entry"))
			self.assertFalse(invoice.get_onload("can_create_tax_invoice"))

	def test_validate_vat_invoice_details(self):
		"""Require supplier bill fields for normal VAT, but not undue or unrelated templates."""
		# Arrange: Mock only Company configuration; exercise the real custom validation.
		invoice = PurchaseInvoiceFactory.build(
			taxes_and_charges="Regular VAT", custom_vat_posting_date="2026-12-01"
		)
		company = frappe._dict(custom_purchase_vat_templates=[frappe._dict(tax_template="Regular VAT")])
		with patch("frappe.get_cached_doc", return_value=company):
			# Act and assert: A complete invoice passes; each missing bill field blocks submission.
			invoice.validate_vat_invoice_details()
			for field in ("bill_no", "bill_date"):
				with self.subTest(field=field):
					previous = invoice.get(field)
					invoice.set(field, None)
					with self.assertRaisesRegex(frappe.ValidationError, "required before submission"):
						invoice.validate_vat_invoice_details()
					invoice.set(field, previous)
			# Arrange: Neither overdue recognition nor unrelated templates need bill details yet.
			invoice.bill_no = invoice.bill_date = invoice.custom_vat_posting_date = None
			for template in ("Undue VAT", "Other", None):
				with self.subTest(template=template):
					invoice.taxes_and_charges = template
					invoice.validate_vat_invoice_details()


class TestPurchaseInvoiceVATLifecycle(ERPNextThaiTestSuite):
	def make_invoice(self, template_name):
		"""Build a supplier invoice with approved masters and complete reporting addresses."""
		address = "Hammermill Paper Company-Billing"
		frappe.db.set_value("Address", address, "custom_branch_code", "00000")
		frappe.clear_document_cache("Address", address)
		template = frappe.get_doc("Purchase Taxes and Charges Template", template_name)
		return PurchaseInvoiceFactory.build(
			supplier="Hammermill Paper Company",
			billing_address="Dunder Mifflin-Billing",
			supplier_address=address,
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
		)

	def test_normal_vat_lifecycle(self):
		"""Allow incomplete drafts, require details on submit, then link and clear the VAT entry."""
		# Arrange: A normal VAT draft may be saved before its tax details are complete.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.bill_no = invoice.bill_date = invoice.custom_vat_posting_date = None
		invoice.insert()
		with self.assertRaisesRegex(frappe.ValidationError, "required before submission"):
			invoice.submit()
		invoice.reload()
		invoice.bill_no = "NORMAL-VAT-UX"
		invoice.bill_date = invoice.posting_date
		invoice.custom_vat_posting_date = None
		invoice.save()
		# Act: Submission automatically submits the VAT register in the same transaction.
		invoice.submit()
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		self.assertEqual(entry.docstatus, 1)
		self.assertEqual(entry.posting_date, invoice.posting_date)
		# Assert: Cancelling the register clears both the link and all supplier bill details.
		entry.cancel()
		invoice.reload()
		for field in ("custom_purchase_vat_entry", "bill_no", "bill_date", "custom_vat_posting_date"):
			self.assertFalse(invoice.get(field), field)

	def test_undue_vat_lifecycle(self):
		"""Recognize undue VAT after invoice submission, keeping existing bill details unchanged."""
		# Arrange: Undue invoices can be submitted without supplier tax details.
		invoice = self.make_invoice("Thai Undue VAT - DM")
		invoice.bill_no = invoice.bill_date = None
		invoice.insert()
		invoice.submit()
		invoice.reload()
		self.assertFalse(invoice.custom_purchase_vat_entry)
		# Act: The dialog action fills the blank source fields and submits the conversion.
		names = invoice.create_purchase_vat_entry("UNDUE-VAT-UX", invoice.posting_date, invoice.posting_date)
		invoice.reload()
		self.assertEqual(invoice.custom_purchase_vat_entry, names[0])
		self.assertEqual(invoice.bill_no, "UNDUE-VAT-UX")
		entry = frappe.get_doc("Purchase VAT Entry", names[0])
		self.assertEqual(entry.docstatus, 1)
		# Assert: Cancellation clears the source and allows a replacement through the same action.
		entry.cancel()
		invoice.reload()
		for field in ("custom_purchase_vat_entry", "bill_no", "bill_date", "custom_vat_posting_date"):
			self.assertFalse(invoice.get(field), field)
		replacement = invoice.create_purchase_vat_entry(
			"UNDUE-VAT-NEW", invoice.posting_date, invoice.posting_date
		)
		invoice.reload()
		self.assertEqual(invoice.custom_purchase_vat_entry, replacement[0])
		self.assertNotEqual(names[0], replacement[0])

	def test_create_purchase_vat_entry_matches_bill_details(self):
		"""Reject replacement of existing supplier invoice details through the dialog action."""
		# Arrange: Submit an undue invoice that already has a supplier bill number and date.
		invoice = self.make_invoice("Thai Undue VAT - DM")
		invoice.insert()
		invoice.submit()
		# Act and assert: Only matching details may recognize the existing supplier tax invoice.
		with self.assertRaisesRegex(frappe.ValidationError, "must match the supplier invoice"):
			invoice.create_purchase_vat_entry("DIFFERENT-BILL", invoice.bill_date, invoice.posting_date)
		self.assertFalse(frappe.db.get_value("Purchase Invoice", invoice.name, "custom_purchase_vat_entry"))

	def test_create_purchase_vat_entry_requires_listed_template(self):
		"""Reject direct conversion calls for an unlisted template even with the undue account."""
		# Arrange: Start with a submitted invoice that has real undue VAT tax rows.
		invoice = self.make_invoice("Thai Undue VAT - DM")
		invoice.insert()
		invoice.submit()
		# Act and assert: Removing membership blocks both the button and the server action.
		company = frappe.get_cached_doc("Company", invoice.company).as_dict()
		company.custom_undue_purchase_value_added_tax_templates = []
		with patch("frappe.get_cached_doc", return_value=company):
			invoice.set_vat_flags()
			self.assertFalse(invoice.get_onload("can_create_tax_invoice"))
			with self.assertRaisesRegex(
				frappe.ValidationError, "Select a configured Undue Purchase VAT template"
			):
				invoice.create_purchase_vat_entry(invoice.bill_no, invoice.bill_date, invoice.posting_date)
		invoice.reload()
		self.assertFalse(invoice.custom_purchase_vat_entry)
		self.assertFalse(invoice.custom_vat_posting_date)

	def test_undue_conversion_posting_date(self):
		"""Post conversion after the invoice date without moving the original ledger."""
		from frappe.utils import add_days, getdate

		# Arrange: Submit an undue invoice without its supplier tax invoice details.
		invoice = self.make_invoice("Thai Undue VAT - DM")
		invoice.bill_no = invoice.bill_date = None
		invoice.insert()
		invoice.submit()
		later = add_days(invoice.posting_date, 5)
		# Act: Recognize VAT five days later through the real conversion service.
		names = invoice.create_purchase_vat_entry("LATER-VAT", invoice.posting_date, later)
		entry = frappe.get_doc("Purchase VAT Entry", names[0])
		self.assertEqual(getdate(entry.posting_date), getdate(later))
		# Assert: Conversion GL uses the selected date; invoice GL stays on its date.
		conversion_dates = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "Purchase VAT Entry", "voucher_no": entry.name, "is_cancelled": 0},
			pluck="posting_date",
		)
		self.assertTrue(conversion_dates)
		self.assertEqual(set(conversion_dates), {getdate(later)})
		invoice_dates = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "Purchase Invoice", "voucher_no": invoice.name, "is_cancelled": 0},
			pluck="posting_date",
		)
		self.assertTrue(invoice_dates)
		self.assertEqual(set(invoice_dates), {getdate(invoice.posting_date)})
