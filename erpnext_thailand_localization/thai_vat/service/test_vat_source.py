from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.tests.factories import SalesInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.vat_source import invoice_rows, on_submit, payment_rows


class TestVATSourceEvents(TestCase):
	def test_invoice_rows(self):
		"""Require a listed template and preserve the invoice's recognized VAT amounts."""
		# Arrange: Mock Company settings only; use the real row mapping and submit handler.
		company = frappe._dict(
			custom_sales_vat_templates=[frappe._dict(tax_template="Sales VAT 7%")],
			custom_sales_value_added_tax_account="Sales VAT",
		)
		invoice = SalesInvoiceFactory.build(
			name="SI-1",
			company="Company",
			customer="Customer",
			posting_date="2026-12-01",
			items=[dict(name="item-1", item_tax_template=None)],
			taxes_and_charges="Sales VAT 7%",
			taxes=[frappe._dict(name="tax-1", account_head="Sales VAT")],
			item_wise_tax_details=[
				frappe._dict(tax_row="tax-1", item_row="item-1", rate=7, taxable_amount=100, amount=7)
			],
		)
		with (
			patch("frappe.get_cached_doc", return_value=company),
			patch("erpnext_thailand_localization.thai_vat.service.vat_source.create_entries") as create,
		):
			# Act and assert: A listed template creates one register payload without posting GL.
			rows = invoice_rows(invoice)
			self.assertEqual(len(rows), 1)
			self.assertEqual((rows[0]["tax_base"], rows[0]["tax_amount"], rows[0]["rate"]), (100, 7, 7))
			on_submit(invoice)
			create.assert_called_once()
			self.assertEqual(create.call_args.args[:2], ("Sales Invoice", "SI-1"))
			self.assertEqual(create.call_args.args[2][0]["tax_amount"], 7)
			create.reset_mock()

			# A matching account alone must not qualify unlisted, absent, or undue templates.
			for template in ("Other VAT", None, "Undue VAT"):
				with self.subTest(template=template):
					invoice.taxes_and_charges = template
					self.assertEqual(invoice_rows(invoice), [])
					on_submit(invoice)
					create.assert_not_called()

			# Empty Company configuration must not enable automatic creation.
			invoice.taxes_and_charges = "Sales VAT 7%"
			company.custom_sales_vat_templates = []
			self.assertEqual(invoice_rows(invoice), [])
			on_submit(invoice)
			create.assert_not_called()

			# A listed template still needs the configured recognized VAT account.
			company.custom_sales_vat_templates = [frappe._dict(tax_template="Sales VAT 7%")]
			invoice.taxes[0].account_head = "Undue Sales VAT"
			self.assertEqual(invoice_rows(invoice), [])
			on_submit(invoice)
			create.assert_not_called()

	def test_on_submit(self):
		"""Ignore sources that must not generate VAT entries on submission."""
		for doctype in ("Journal Entry", "Expense Claim"):
			with (
				self.subTest(doctype=doctype),
				patch("erpnext_thailand_localization.thai_vat.service.vat_source.create_entries") as create,
			):
				on_submit(frappe._dict(doctype=doctype, custom_vat_source_details=[{"tax_base": 100}]))
				create.assert_not_called()

	def test_on_submit_disable_sales_invoice_auto_vat_entry(self):
		"""Let any installed app stop invoice generation without stopping payment generation."""
		# Arrange: Isolate source dispatch; row mapping and persistence have separate tests.
		invoice = SalesInvoiceFactory.build(name="SI-1")
		payment = frappe._dict(doctype="Payment Entry", name="PAY-1")
		with (
			patch("frappe.get_hooks") as hooks,
			patch(
				"erpnext_thailand_localization.thai_vat.service.vat_source.invoice_rows", return_value=[]
			) as build,
			patch(
				"erpnext_thailand_localization.thai_vat.service.vat_source.payment_rows", return_value=[]
			) as pay,
			patch("erpnext_thailand_localization.thai_vat.service.vat_source.create_entries") as create,
		):
			# Act and assert: An absent or false hook preserves the normal invoice path.
			for values in ([], [False], [False, False]):
				with self.subTest(hooks=values):
					hooks.return_value = values
					on_submit(invoice)
					hooks.assert_called_with("disable_sales_invoice_auto_vat_entry")
					build.assert_called_once_with(invoice)
					build.reset_mock()

			# One app's true value must win, even if another app declares false.
			for values in ([True], [False, True], [True, False]):
				with self.subTest(hooks=values):
					hooks.return_value = values
					on_submit(invoice)
					build.assert_not_called()
			create.assert_not_called()

			# Payment dispatch consults only its own opt-out hook.
			hooks.reset_mock()
			hooks.return_value = []
			on_submit(payment)
			pay.assert_called_once_with(payment)
			hooks.assert_called_once_with("disable_payment_entry_auto_sales_vat_entry")

	def test_on_submit_header_parameters(self):
		"""Pass document fields once and reject inconsistent payment source headers."""
		source = SalesInvoiceFactory.build(name="INV-1")
		header = dict(
			direction="Sales",
			party="Customer",
			party_name="Customer Name",
			tax_id="1234567890123",
			branch_code="00000",
			company_tax_address="Company Address",
			tax_invoice_number="INV-1",
			tax_invoice_date="2026-12-01",
			report_date="2026-12-01",
		)
		detail = dict(
			field_name="items", row_name="item-1", vat_category="Taxable", rate=7, tax_base=100, tax_amount=7
		)
		with (
			patch(
				"erpnext_thailand_localization.thai_vat.service.vat_source.invoice_rows",
				return_value=[{**header, **detail}],
			) as build,
			patch("erpnext_thailand_localization.thai_vat.service.vat_source.create_entries") as create,
		):
			# Act and assert: The service receives no header fields inside the tax row.
			on_submit(source)
			create.assert_called_once_with("Sales Invoice", "INV-1", [detail], **header)
			create.reset_mock()
			# Arrange: A second source row has a different party; do not select the first silently.
			build.return_value.append({**header, **detail, "row_name": "item-2", "party": "Other"})
			with self.assertRaisesRegex(frappe.ValidationError, "one party, establishment and tax invoice"):
				on_submit(source)
			create.assert_not_called()

	def test_payment_rows(self):
		"""Use persisted sales conversion shares and reject unrelated conversions."""
		company = frappe._dict(
			custom_undue_sales_value_added_tax_templates=[frappe._dict(tax_template="Undue VAT")],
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


class TestPurchaseVATSourceEvents(TestCase):
	def test_invoice_rows(self):
		"""Require a listed purchase template and keep recognized item amounts."""
		from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory

		# Arrange: Mock only Company settings and persistence, not row mapping.
		invoice = PurchaseInvoiceFactory.build(
			name="PI-1",
			taxes_and_charges="Purchase VAT",
			taxes=[dict(name="tax-1", account_head="VAT")],
			items=[dict(name="item-1")],
			item_wise_tax_details=[
				dict(tax_row="tax-1", item_row="item-1", rate=7, taxable_amount=100, amount=7)
			],
		)
		company = frappe._dict(
			custom_purchase_vat_templates=[frappe._dict(tax_template="Purchase VAT")],
			custom_purchase_value_added_tax_account="VAT",
		)
		with (
			patch("frappe.get_cached_doc", return_value=company),
			patch("frappe.get_hooks", return_value=[]),
			patch("erpnext_thailand_localization.thai_vat.service.vat_source.create_entries") as create,
		):
			# Act and assert: Recognized VAT creates a draft payload with supplier details.
			on_submit(invoice)
			create.assert_called_once()
			self.assertEqual(create.call_args.kwargs["direction"], "Purchase")
			self.assertEqual(create.call_args.kwargs["tax_invoice_number"], invoice.bill_no)
			self.assertEqual(create.call_args.args[2][0]["tax_amount"], 7)
			create.reset_mock()
			for template in (None, "Other", "Undue VAT"):
				with self.subTest(template=template):
					invoice.taxes_and_charges = template
					on_submit(invoice)
					create.assert_not_called()

	def test_on_submit(self):
		"""Let any true app hook stop automatic purchase register generation."""
		invoice = frappe._dict(doctype="Purchase Invoice")
		with (
			patch("frappe.get_hooks") as hooks,
			patch(
				"erpnext_thailand_localization.thai_vat.service.vat_source.invoice_rows", return_value=[]
			) as rows,
		):
			# Act and assert: False values preserve dispatch; any true value stops it.
			for values in ([], [False], [False, False]):
				hooks.return_value = values
				on_submit(invoice)
				rows.assert_called_once_with(invoice)
				hooks.assert_called_with("disable_purchase_invoice_auto_vat_entry")
				rows.reset_mock()
			for values in ([True], [False, True], [True, False]):
				hooks.return_value = values
				on_submit(invoice)
				rows.assert_not_called()


class TestAutomaticVATSubmission(ERPNextThaiTestSuite):
	def test_on_submit(self):
		"""Submit generated sales and purchase registers in the source transaction."""
		from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory
		from erpnext_thailand_localization.thai_vat.service.vat_entry import find_entries

		for direction, factory, address in (
			("Sales", SalesInvoiceFactory, "Vance Refrigeration-Billing"),
			("Purchase", PurchaseInvoiceFactory, "Hammermill Paper Company-Billing"),
		):
			with self.subTest(direction=direction):
				# Arrange: Use approved masters with complete statutory invoice details.
				frappe.db.set_value("Address", address, "custom_branch_code", "00000")
				frappe.clear_document_cache("Address", address)
				template = frappe.get_doc(f"{direction} Taxes and Charges Template", "Thai VAT Regular - DM")
				invoice = factory.build(
					taxes_and_charges=template.name,
					taxes=[row.as_dict() for row in template.taxes],
				)
				if direction == "Sales":
					invoice.company_address = "Dunder Mifflin-Billing"
					invoice.customer_address = address
				else:
					invoice.custom_vat_posting_date = invoice.posting_date
					invoice.supplier = "Hammermill Paper Company"
					invoice.billing_address = "Dunder Mifflin-Billing"
					invoice.supplier_address = address
				invoice.insert()
				# Act: Source submission must submit the generated register too.
				invoice.submit()
				entries = find_entries(invoice)
				self.assertEqual(len(entries), 1)
				self.assertEqual(entries[0].docstatus, 1)
				self.assertEqual(entries[0].tax_amount, 840 if direction == "Sales" else 350)
				# Assert: Retrying does not duplicate or resubmit the register.
				on_submit(invoice)
				self.assertEqual([row.name for row in find_entries(invoice)], [entries[0].name])
				invoice.cancel()
				self.assertEqual(frappe.db.get_value(entries[0].doctype, entries[0].name, "docstatus"), 2)
				frappe.db.rollback()
				frappe.local.request_cache.clear()
