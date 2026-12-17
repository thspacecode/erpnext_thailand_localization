from decimal import Decimal
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.pp30_ledger import get_gl_entries


class TestPP30Ledger(ERPNextThaiTestSuite):
	def setUp(self):
		"""Create temporary settlement accounts without rerunning bootstrap."""
		self.company = frappe.get_doc("Company", "Dunder Mifflin")
		for field, label, root in (
			("custom_vat_payable_account", "Test PP30 Payable", "Liability"),
			("custom_vat_credit_carried_forward_account", "Test PP30 Credit", "Asset"),
		):
			parent = frappe.db.get_value(
				"Account", {"company": self.company.name, "root_type": root, "is_group": 1}
			)
			account = frappe.get_doc(
				doctype="Account",
				account_name=label,
				company=self.company.name,
				parent_account=parent,
				account_type="Payable" if root == "Liability" else "Tax",
			).insert()
			self.company.set(field, account.name)
		self.company.save()

	def test_post_gl_entries(self):
		"""Persist balanced filing GL and reverse the stored rows without current account settings."""
		# Arrange: Simulate selected VAT register reads; actual GL posting is not mocked.
		sale = frappe._dict(account=self.company.custom_sales_value_added_tax_account, tax_amount=350)
		purchase = frappe._dict(account=self.company.custom_purchase_value_added_tax_account, tax_amount=210)
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			filing_date=frappe.utils.today(),
			input_vat=126,
			output_vat=350,
			vat_payable=224,
			excess_vat=0,
			carried_forward_credit=0,
			sales_entries=[dict(vat_entry="SALE")],
			purchase_entries=[dict(vat_entry="PURCHASE", allocation_percentage=60)],
		)
		filing.filing_type = "Regular Filing"
		filing.name = "TEST-PP30-LEDGER"
		filing.docstatus = 1
		filing.db_insert()
		original = frappe.get_doc

		def read(doctype, name=None, **kwargs):
			"""Mock register reads only, not Company, Account or GL validation."""
			if doctype == "Sales VAT Entry":
				return sale
			if doctype == "Purchase VAT Entry":
				return purchase
			return original(doctype, **kwargs) if name is None else original(doctype, name, **kwargs)

		reversal = [
			frappe._dict(account=self.company.default_expense_account, debit=84, credit=0),
			frappe._dict(account=purchase.account, debit=0, credit=84),
		]
		with (
			patch("frappe.get_doc", side_effect=read),
			patch(
				"erpnext_thailand_localization.thai_vat.service.pp30_ledger.get_reverse_vat_gl_entries",
				return_value=reversal,
			) as reverse,
		):
			# Act: Post using ERPNext's real ledger service.
			filing.on_submit()
			reverse.assert_called_once_with(purchase, Decimal("0.6"))
		rows = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "PP30 Filing", "voucher_no": filing.name, "is_cancelled": 0},
			fields=["account", "debit", "credit", "party_type", "party"],
		)
		# Assert: Gross input VAT is cleared; only 126 is claimed in the settlement.
		self.assertEqual(sum(row.debit for row in rows), 434)
		self.assertEqual(sum(row.credit for row in rows), 434)
		self.assertEqual(sum(row.credit for row in rows if row.account == purchase.account), 210)
		self.assertEqual(
			sum(row.credit for row in rows if row.account == self.company.custom_vat_payable_account), 224
		)
		payable_row = next(row for row in rows if row.account == self.company.custom_vat_payable_account)
		self.assertEqual(payable_row.party_type, "Supplier")
		self.assertEqual(payable_row.party, "Revenue Department")
		# Act: Cancel from persisted rows after the configured accounts are cleared.
		frappe.db.set_value("Company", self.company.name, "custom_vat_payable_account", None)
		filing.on_cancel()
		all_rows = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "PP30 Filing", "voucher_no": filing.name},
			fields=["debit", "credit", "is_cancelled"],
		)
		self.assertEqual(sum(row.debit - row.credit for row in all_rows), 0)
		self.assertTrue(all(row.is_cancelled for row in all_rows))

	def test_get_gl_entries(self):
		"""Carry excess input VAT into the credit asset without creating a payable."""
		# Arrange: Mock source entry reads only; run the real settlement calculation.
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			name="TEST-EXCESS",
			company=self.company.name,
			filing_date=frappe.utils.today(),
			excess_vat=60,
			vat_payable=0,
			carried_forward_credit=0,
			sales_entries=[dict(vat_entry="SALE")],
			purchase_entries=[dict(vat_entry="PURCHASE", allocation_percentage=100)],
		)
		original = frappe.get_doc

		def read(doctype, name=None, **kwargs):
			"""Supply gross VAT only for the two register entries."""
			if doctype == "Sales VAT Entry":
				return frappe._dict(account=self.company.custom_sales_value_added_tax_account, tax_amount=100)
			if doctype == "Purchase VAT Entry":
				return frappe._dict(
					account=self.company.custom_purchase_value_added_tax_account, tax_amount=160
				)
			return original(doctype, **kwargs) if name is None else original(doctype, name, **kwargs)

		with patch("frappe.get_doc", side_effect=read):
			rows = get_gl_entries(filing)
		# Assert: The 60 difference becomes an asset, not a payable.
		self.assertEqual(
			[(row.account, row.debit, row.credit) for row in rows],
			[
				(self.company.custom_sales_value_added_tax_account, 100, 0),
				(self.company.custom_purchase_value_added_tax_account, 0, 160),
				(self.company.custom_vat_credit_carried_forward_account, 60, 0),
			],
		)

	def test_carried_forward_credit(self):
		"""Use existing credit once and reject an amount above the ledger balance."""
		# Arrange: Persist a prior credit balance only; ERPNext posting is covered above.
		credit_account = self.company.custom_vat_credit_carried_forward_account
		frappe.get_doc(
			doctype="GL Entry",
			company=self.company.name,
			account=credit_account,
			posting_date=frappe.utils.today(),
			debit=50,
			credit=0,
			voucher_type="Journal Entry",
			voucher_no="TEST-PRIOR-CREDIT",
			is_cancelled=0,
		).db_insert()
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			name="TEST-CREDIT",
			company=self.company.name,
			filing_date=frappe.utils.today(),
			excess_vat=0,
			vat_payable=174,
			carried_forward_credit=50,
			sales_entries=[dict(vat_entry="SALE")],
			purchase_entries=[dict(vat_entry="PURCHASE", allocation_percentage=100)],
		)
		original = frappe.get_doc

		def read(doctype, name=None, **kwargs):
			"""Mock VAT register reads, not the credit ledger query."""
			if doctype == "Sales VAT Entry":
				return frappe._dict(account=self.company.custom_sales_value_added_tax_account, tax_amount=350)
			if doctype == "Purchase VAT Entry":
				return frappe._dict(
					account=self.company.custom_purchase_value_added_tax_account, tax_amount=126
				)
			return original(doctype, **kwargs) if name is None else original(doctype, name, **kwargs)

		with patch("frappe.get_doc", side_effect=read):
			# Act and assert: Use 50 from the asset and leave only 174 payable.
			rows = get_gl_entries(filing)
			self.assertEqual(sum(row.credit for row in rows if row.account == credit_account), 50)
			self.assertEqual(
				sum(row.credit for row in rows if row.account == self.company.custom_vat_payable_account), 174
			)
			filing.carried_forward_credit = 51
			with self.assertRaisesRegex(frappe.ValidationError, "exceeds the available ledger balance"):
				get_gl_entries(filing)

	def test_get_revenue_department(self):
		"""Require an enabled configured Supplier before posting a payable."""
		from erpnext_thailand_localization.thai_vat.service.pp30_ledger import get_revenue_department

		self.assertEqual(get_revenue_department(), "Revenue Department")
		with self.change_settings("Thai Localization Settings", revenue_department=None):
			with self.assertRaisesRegex(frappe.ValidationError, "Set Revenue Department"):
				get_revenue_department()
		frappe.db.set_value("Supplier", "Revenue Department", "disabled", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "Supplier must be enabled"):
			get_revenue_department()
