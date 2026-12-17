from unittest.mock import patch

import frappe
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

from erpnext_thailand_localization.tests.factories import SalesInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.vat_entry import find_entries
from erpnext_thailand_localization.thai_vat.service.vat_source import on_submit


class TestPaymentEntryVAT(ERPNextThaiTestSuite):
	def make_invoice(self):
		"""Create transaction-scoped undue VAT settings using approved development masters."""
		# Arrange: Clone the existing tax ledger, not an unrelated Company or party.
		account = frappe.copy_doc(frappe.get_doc("Account", "Output VAT - DM"))
		account.account_name = "Test Undue Output VAT"
		account.insert()
		template = frappe.get_doc(
			doctype="Sales Taxes and Charges Template",
			title="Test Undue VAT",
			company="Dunder Mifflin",
			taxes=[dict(charge_type="On Net Total", account_head=account.name, description="VAT", rate=7)],
		).insert()
		company = frappe.get_doc("Company", "Dunder Mifflin")
		company.custom_sales_value_added_tax_account = "Output VAT - DM"
		company.custom_undue_sales_value_added_tax_account = account.name
		company.set("custom_undue_sales_value_added_tax_templates", [dict(tax_template=template.name)])
		company.save()
		frappe.db.set_value("Item", "WAREHOUSE-RENT", "custom_allow_undue_sales_value_added_tax", "Allow")
		frappe.db.set_value("Address", "Vance Refrigeration-Billing", "custom_branch_code", "00000")
		frappe.clear_document_cache("Address", "Vance Refrigeration-Billing")
		return SalesInvoiceFactory.create(
			company_address="Dunder Mifflin-Billing",
			customer_address="Vance Refrigeration-Billing",
			taxes_and_charges=template.name,
			taxes=[dict(charge_type="On Net Total", account_head=account.name, description="VAT", rate=7)],
			items=[dict(item_code="WAREHOUSE-RENT", qty=1, rate=100)],
			submit=True,
		)

	def make_payment(self, invoice, amount):
		"""Build a standard customer payment using ERPNext's invoice mapper."""
		payment = get_payment_entry("Sales Invoice", invoice.name, bank_account="Cash - DM")
		payment.custom_is_tax_invoice = 1
		payment.paid_amount = amount
		payment.received_amount = amount
		payment.references[0].allocated_amount = amount
		return payment

	def test_prepare_vat_conversion(self):
		"""Post partial and final conversions once, submit entries, and cancel safely."""
		invoice = self.make_invoice()
		self.assertEqual(find_entries(invoice), [])

		# Act: Settle half of 107; recognize 3.50 VAT and a base of 50.
		payment = self.make_payment(invoice, 53.5)
		payment.insert()
		payment.submit()
		self.assertEqual(sum(row.credit for row in payment.custom_vat_conversions), 3.5)
		entry = find_entries(payment)[0]
		self.assertEqual((entry.docstatus, entry.tax_base, entry.tax_amount), (1, 50, 3.5))
		self.assertEqual(entry.tax_invoice_number, payment.name)
		gl = frappe.get_all(
			"GL Entry",
			filters=dict(voucher_type="Sales VAT Entry", voucher_no=entry.name, is_cancelled=0),
			fields=["account", "debit", "credit"],
		)
		self.assertEqual(sum(row.credit for row in gl if row.account == "Output VAT - DM"), 3.5)
		self.assertEqual(sum(row.debit for row in gl if row.account == invoice.taxes[0].account_head), 3.5)
		self.assertFalse(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type="Payment Entry",
					voucher_no=payment.name,
					account="Output VAT - DM",
					is_cancelled=0,
				),
			)
		)
		on_submit(payment)
		self.assertEqual(len(find_entries(payment)), 1)

		# The final payment must recognize only the outstanding VAT share.
		final = self.make_payment(invoice, 53.5)
		final.insert()
		final.submit()
		self.assertEqual(find_entries(final)[0].tax_amount, 3.5)
		final.cancel()
		self.assertEqual(find_entries(final), [])
		payment.cancel()
		self.assertEqual(find_entries(payment), [])
		self.assertFalse(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type="Sales VAT Entry",
					voucher_no=entry.name,
					is_cancelled=0,
				),
			)
		)

	def test_validate_tax_invoice(self):
		"""Reject non-undue invoices and unsupported reference types before posting."""
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.validate_tax_invoice()
		payment.references[0].reference_doctype = "Sales Order"
		with self.assertRaisesRegex(frappe.ValidationError, "only allows Sales Invoice"):
			payment.validate_tax_invoice()
		payment.references[0].reference_doctype = "Sales Invoice"
		company = frappe.get_doc("Company", invoice.company)
		company.set("custom_undue_sales_value_added_tax_templates", [])
		company.save()
		with self.assertRaisesRegex(frappe.ValidationError, "configured undue VAT template"):
			payment.validate_tax_invoice()

	def test_validate_undue_vat_items(self):
		"""Reject an ineligible Item through the Sales Invoice save lifecycle."""
		invoice = self.make_invoice()
		frappe.db.set_value("Item", "WAREHOUSE-RENT", "custom_allow_undue_sales_value_added_tax", "Disallow")
		# Arrange: Keep the configured template, but remove both Item and group eligibility.
		item = frappe.get_doc("Item", "WAREHOUSE-RENT")
		frappe.db.set_value(
			"Item Group", item.item_group, "custom_allow_undue_sales_value_added_tax", "Disallow"
		)
		frappe.clear_document_cache("Item Group", item.item_group)
		new_invoice = SalesInvoiceFactory.build(
			taxes_and_charges=invoice.taxes_and_charges,
			taxes=[
				dict(
					charge_type="On Net Total",
					account_head=invoice.taxes[0].account_head,
					description="VAT",
					rate=7,
				)
			],
		)
		with self.assertRaisesRegex(frappe.ValidationError, "does not allow undue sales VAT"):
			new_invoice.insert()

	def test_on_submit_disabled(self):
		"""Disable automatic register creation and its conversion GL posting."""
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.insert()
		# Mock only the optional hook; all conversion and posting behavior is real.
		original = frappe.get_hooks

		def hooks(name=None, *args, **kwargs):
			"""Enable the register opt-out while preserving every other framework hook."""
			if name == "disable_payment_entry_auto_sales_vat_entry":
				return [True]
			return original(name, *args, **kwargs)

		with patch("frappe.get_hooks", side_effect=hooks):
			payment.submit()
		self.assertEqual(find_entries(payment), [])
		self.assertEqual(sum(row.credit for row in payment.custom_vat_conversions), 7)
		self.assertFalse(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type="Payment Entry",
					voucher_no=payment.name,
					account="Output VAT - DM",
					is_cancelled=0,
				),
			)
		)

	def test_sales_vat_conversion_cancel(self):
		"""Reverse only the VAT voucher while leaving the customer payment submitted."""
		# Arrange: Recognize 7 VAT through an automatically submitted Sales VAT Entry.
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.insert()
		payment.submit()
		entry = find_entries(payment)[0]
		# Act and assert: Cancellation reverses conversion, not the cash receipt.
		entry.cancel()
		payment.reload()
		self.assertEqual(payment.docstatus, 1)
		self.assertFalse(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type=entry.doctype,
					voucher_no=entry.name,
					is_cancelled=0,
				),
			)
		)
		# Recreate the register without duplicating the cancelled conversion.
		on_submit(payment)
		replacement = find_entries(payment)[0]
		self.assertNotEqual(replacement.name, entry.name)
		self.assertEqual(replacement.tax_amount, 7)
		self.assertTrue(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type=replacement.doctype,
					voucher_no=replacement.name,
					is_cancelled=0,
				),
			)
		)

	def test_sales_vat_conversion_legacy(self):
		"""Do not post or reverse payment-owned legacy VAT when replacing its register."""
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.insert()
		payment.submit()
		entry = find_entries(payment)[0]
		# Arrange: Simulate historical GL ownership. This does not exercise the old posting code.
		for name in frappe.get_all(
			"GL Entry",
			filters=dict(
				voucher_type=entry.doctype,
				voucher_no=entry.name,
			),
			pluck="name",
		):
			frappe.db.set_value("GL Entry", name, dict(voucher_type="Payment Entry", voucher_no=payment.name))
		entry.cancel()
		on_submit(payment)
		replacement = find_entries(payment)[0]
		# Act and assert: The new register must not duplicate the already recognized VAT.
		self.assertFalse(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type=replacement.doctype,
					voucher_no=replacement.name,
				),
			)
		)
		self.assertTrue(
			frappe.db.exists(
				"GL Entry",
				dict(
					voucher_type="Payment Entry",
					voucher_no=payment.name,
					account="Output VAT - DM",
					is_cancelled=0,
				),
			)
		)

	def test_validate_sales_vat_conversion(self):
		"""Reject a manually rebuilt register with altered payment allocation details."""
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.insert()
		payment.submit()
		entry = find_entries(payment)[0]
		entry.tax_amount = 8
		with self.assertRaisesRegex(frappe.ValidationError, "must match the payment VAT allocation"):
			entry.validate_conversion()
		entry.tax_amount = 7
		entry.auto_generated = 0
		with self.assertRaisesRegex(frappe.ValidationError, "requires a generated customer"):
			entry.validate_conversion()

	def test_sales_vat_conversion_cost_centers(self):
		"""Preserve separate cost-center allocations when the VAT voucher posts GL."""
		invoice = self.make_invoice()
		payment = self.make_payment(invoice, 107)
		payment.insert()
		# Arrange: Split the calculated snapshot. The mock changes allocation only;
		# submission, VAT creation, validation, and GL posting remain real.
		prepare = payment.prepare_vat_conversion
		other = frappe.copy_doc(frappe.get_doc("Cost Center", "Main - DM"))
		other.cost_center_name = "VAT Conversion Test"
		other.insert()

		def prepare_split():
			"""Allocate half of each account to a second cost center."""
			prepare()
			for row in list(payment.custom_vat_conversions):
				row.debit /= 2
				row.credit /= 2
				row.tax_base /= 2
				values = {
					key: row.get(key)
					for key in (
						"reference_doctype",
						"reference_name",
						"account",
						"debit",
						"credit",
						"tax_base",
						"tax_rate",
					)
				}
				payment.append("custom_vat_conversions", {**values, "cost_center": other.name})

		with patch.object(payment, "prepare_vat_conversion", side_effect=prepare_split):
			payment.submit()
		entry = find_entries(payment)[0]
		gl = frappe.get_all(
			"GL Entry",
			filters=dict(
				voucher_type=entry.doctype,
				voucher_no=entry.name,
				account="Output VAT - DM",
				is_cancelled=0,
			),
			fields=["cost_center", "credit"],
		)
		self.assertEqual({row.cost_center for row in gl}, {"Main - DM", other.name})
		self.assertEqual(sum(row.credit for row in gl), 7)
