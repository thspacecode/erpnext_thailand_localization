from decimal import Decimal

import frappe
from frappe.utils import getdate, today

from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory, SalesInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.selection import get_entries


class TestCreditNoteFiling(ERPNextThaiTestSuite):
	def make_credit_entry(self, factory):
		"""Submit an original invoice and a 10,000 THB credit with real VAT lifecycle."""
		side = "Sales" if factory == SalesInvoiceFactory else "Purchase"
		template = frappe.get_doc(f"{side} Taxes and Charges Template", "Thai VAT Regular - DM")
		original = factory.create(
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
			bill_no=frappe.generate_hash(length=20),
			submit=True,
		)
		credit = factory.build(
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
			bill_no=frappe.generate_hash(length=20),
			custom_is_tax_adjustment_note=1,
			custom_tax_adjustment_type="Credit Note",
			custom_tax_adjustment_against=original.name,
			custom_tax_adjustment_reason="The original price was calculated too high.",
		)
		credit.items[0].qty = -1
		credit.items[0].rate = credit.items[0].price_list_rate = 10000
		credit.insert()
		credit.submit()
		return frappe.get_doc(
			f"{side} VAT Entry", {"voucher_type": credit.doctype, "voucher_no": credit.name}
		)

	def make_filing(self, entry):
		"""Build a current-month return and select only the credit through the PP30 service."""
		date = getdate(today())
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=entry.company,
			company_tax_address=entry.company_tax_address,
			tax_year=date.year + 543,
			tax_month=f"{date.month:02d}",
			filing_type="Regular Filing",
			filing_date=date,
			filing_timeliness="Late Filing",
		)
		# Verify that the real selector includes the negative entry.
		rows = get_entries(
			entry.doctype,
			entry.name,
			"name",
			0,
			20,
			frappe._dict(company=entry.company, company_tax_address=entry.company_tax_address),
			as_dict=True,
		)
		self.assertIn(entry.name, [row.name for row in rows])
		filing.add_vat_entries("sales" if entry.doctype == "Sales VAT Entry" else "purchase", [entry.name])
		return filing

	def ledger(self, filing):
		"""Read real active GL rows for the submitted return."""
		return frappe.get_all(
			"GL Entry",
			filters={"voucher_type": filing.doctype, "voucher_no": filing.name, "is_cancelled": 0},
			fields=["account", "debit", "credit", "party_type", "party"],
		)

	def test_sales_credit_only(self):
		"""File negative output VAT as a credit asset, then cancel its settlement."""
		# Arrange: Exclude the original invoice; only the credit belongs to this return.
		entry = self.make_credit_entry(SalesInvoiceFactory)
		filing = self.make_filing(entry)
		# Act: Save and submit through the actual PP30 and GL lifecycle.
		filing.insert()
		filing.submit()
		filing.reload()
		# Assert: Boxes 1, 4 and 5 stay negative; boxes 9 and 12 hold a positive credit.
		self.assertEqual(filing.sales_amount, -10000)
		self.assertEqual(filing.taxable_sales, -10000)
		self.assertEqual(filing.output_vat, -700)
		self.assertEqual(filing.purchase_amount, 0)
		self.assertEqual(filing.input_vat, 0)
		self.assertEqual(filing.vat_payable_before_credit, 0)
		self.assertEqual(filing.excess_vat_before_credit, 700)
		self.assertEqual(filing.carried_forward_credit, 0)
		self.assertEqual(filing.vat_payable, 0)
		self.assertEqual(filing.excess_vat, 700)
		self.assertEqual(filing.branches[0].sales_amount, -10000)
		self.assertEqual(filing.branches[0].taxable_sales, -10000)
		self.assertEqual(filing.branches[0].output_vat, -700)
		company = frappe.get_cached_doc("Company", entry.company)
		self.assertEqual(
			{row.account: (row.debit, row.credit) for row in self.ledger(filing)},
			{entry.account: (0, 700), company.custom_vat_credit_carried_forward_account: (700, 0)},
		)
		filing.cancel()
		self.assertFalse(self.ledger(filing))
		self.assertEqual(frappe.get_doc(entry.doctype, entry.name).docstatus, 1)

	def test_purchase_credit_only(self):
		"""File negative input VAT as tax payable, then cancel its settlement."""
		# Arrange: The supplier credit reverses 700 of previously claimed input VAT.
		entry = self.make_credit_entry(PurchaseInvoiceFactory)
		filing = self.make_filing(entry)
		# Act: Save and submit the return without any sales or positive purchases.
		filing.insert()
		filing.submit()
		filing.reload()
		# Assert: Boxes 6 and 7 stay negative; boxes 8 and 11 hold positive tax payable.
		self.assertEqual(filing.sales_amount, 0)
		self.assertEqual(filing.taxable_sales, 0)
		self.assertEqual(filing.output_vat, 0)
		self.assertEqual(filing.purchase_amount, -10000)
		self.assertEqual(filing.input_vat, -700)
		self.assertEqual(filing.purchase_entries[0].claimable_vat, -700)
		self.assertEqual(filing.vat_payable_before_credit, 700)
		self.assertEqual(filing.excess_vat_before_credit, 0)
		self.assertEqual(filing.carried_forward_credit, 0)
		self.assertEqual(filing.vat_payable, 700)
		self.assertEqual(filing.excess_vat, 0)
		self.assertEqual(filing.branches[0].purchase_amount, -10000)
		self.assertEqual(filing.branches[0].input_vat, -700)
		company = frappe.get_cached_doc("Company", entry.company)
		rows = self.ledger(filing)
		self.assertEqual(
			{row.account: (row.debit, row.credit) for row in rows},
			{entry.account: (700, 0), company.custom_vat_payable_account: (0, 700)},
		)
		payable = next(row for row in rows if row.account == company.custom_vat_payable_account)
		self.assertEqual((payable.party_type, payable.party), ("Supplier", "Revenue Department"))
		filing.cancel()
		self.assertFalse(self.ledger(filing))
		self.assertEqual(frappe.get_doc(entry.doctype, entry.name).docstatus, 1)

	def test_calculate_amounts(self):
		"""Offset signed VAT with non-negative prior credit without changing source signs."""
		# Arrange: Both sides contain credits; input reversal exceeds output reduction.
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			sales_amount=-10000,
			output_vat=-700,
			purchase_amount=-20000,
			input_vat=-1400,
			carried_forward_credit=200,
		)
		# Act and assert: 700 payable before credit becomes 500 after prior credit.
		filing.calculate_amounts()
		self.assertEqual(filing.output_vat, Decimal("-700.00"))
		self.assertEqual(filing.input_vat, Decimal("-1400.00"))
		self.assertEqual(filing.vat_payable_before_credit, Decimal("700.00"))
		self.assertEqual(filing.vat_payable, Decimal("500.00"))
		self.assertEqual(filing.excess_vat, 0)
		filing.input_vat = 0
		filing.calculate_amounts()
		self.assertEqual(filing.excess_vat_before_credit, Decimal("700.00"))
		self.assertEqual(filing.excess_vat, Decimal("900.00"))
		self.assertEqual(filing.vat_payable, 0)
