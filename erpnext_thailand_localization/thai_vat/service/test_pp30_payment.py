from unittest import TestCase

import frappe
from erpnext.accounts.general_ledger import make_gl_entries
from frappe.utils import nowdate

from erpnext_thailand_localization.thai_vat.service import pp30_payment


class TestPP30Payment(TestCase):
	def setUp(self):
		"""Use existing development masters; create only temporary filing and ledger records."""
		self.company = frappe.get_doc("Company", "Dunder Mifflin")
		parent = frappe.db.get_value(
			"Account", {"company": self.company.name, "root_type": "Liability", "is_group": 1}
		)
		self.payable = (
			frappe.get_doc(
				doctype="Account",
				account_name="Test PP30 Payment Payable",
				company=self.company.name,
				parent_account=parent,
				account_type="Tax",
			)
			.insert()
			.name
		)
		self.bank = frappe.db.get_value(
			"Account", {"company": self.company.name, "account_type": "Bank", "is_group": 0}
		)
		self.filing = frappe.get_doc(
			doctype="PP30 Filing", company=self.company.name, vat_payable=5000, filing_date=nowdate()
		)
		self.filing.name = "TEST-PP30-PAYMENT"
		self.filing.docstatus = 1
		# Arrange: Bypass VAT selection only; persist real settlement GL for payment lookup.
		self.filing.db_insert()
		rows = []
		for account, debit, credit in (
			(self.company.default_expense_account, 5000, 0),
			(self.payable, 0, 5000),
		):
			rows.append(
				frappe._dict(
					account=account,
					debit=debit,
					credit=credit,
					debit_in_account_currency=debit,
					credit_in_account_currency=credit,
					company=self.company.name,
					posting_date=nowdate(),
					voucher_type="PP30 Filing",
					voucher_no=self.filing.name,
					account_currency="THB",
					cost_center=self.company.cost_center,
					remarks="Test PP30 liability",
				)
			)
		make_gl_entries(rows)

	def tearDown(self):
		"""Remove all temporary accounting records after each test."""
		frappe.db.rollback()
		frappe.local.request_cache.clear()

	def test_make_payment(self):
		"""Create a draft payment without posting GL or changing the filing."""
		# Act: Build the real draft from the persisted liability.
		payment = pp30_payment.make_payment(self.filing.name, self.bank)
		# Assert: Use the posted account, not current Company settings.
		self.assertTrue(payment.is_new())
		self.assertEqual(payment.voucher_type, "Bank Entry")
		self.assertEqual(payment.custom_pp30_filing, self.filing.name)
		self.assertEqual(payment.accounts[0].account, self.payable)
		self.assertEqual(payment.accounts[0].debit_in_account_currency, 5000)
		self.assertEqual(payment.accounts[1].credit_in_account_currency, 5000)
		self.assertEqual(pp30_payment.get_paid_amount(self.filing), 0)

	def test_validate_payment(self):
		"""Pay partially, prevent overpayment, finish payment, then cancel safely."""
		# Arrange: Save a real partial payment. Drafts must not count as paid.
		payment = pp30_payment.make_payment(self.filing.name, self.bank)
		payment.cheque_no = "PP30-RECEIPT"
		payment.cheque_date = nowdate()
		payment.accounts[0].debit_in_account_currency = 2000
		payment.accounts[1].credit_in_account_currency = 2000
		payment.insert()
		self.assertEqual(pp30_payment.get_paid_amount(self.filing), 0)
		# Act: Submit through ERPNext's real validation and posting lifecycle.
		payment.submit()
		self.assertEqual(pp30_payment.get_paid_amount(self.filing), 2000)
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30 payment"):
			pp30_payment.before_cancel_filing(self.filing)
		remaining = pp30_payment.make_payment(self.filing.name, self.bank)
		self.assertEqual(remaining.accounts[0].debit_in_account_currency, 3000)
		remaining.accounts[0].debit_in_account_currency = 3001
		remaining.accounts[1].credit_in_account_currency = 3001
		with self.assertRaisesRegex(frappe.ValidationError, "exceeds the outstanding"):
			pp30_payment.validate_payment(remaining)
		remaining.accounts[0].debit_in_account_currency = 3000
		remaining.accounts[1].credit_in_account_currency = 3000
		remaining.cheque_no = "PP30-RECEIPT-2"
		remaining.cheque_date = nowdate()
		remaining.insert().submit()
		with self.assertRaisesRegex(frappe.ValidationError, "already fully paid"):
			pp30_payment.make_payment(self.filing.name, self.bank)
		# Assert: Cancelled payments reopen the liability and unblock filing cancellation.
		remaining.cancel()
		payment.cancel()
		self.assertEqual(pp30_payment.get_paid_amount(self.filing), 0)
		pp30_payment.before_cancel_filing(self.filing)

	def test_stale_draft(self):
		"""Recheck saved drafts at submission after another payment consumes the balance."""
		# Arrange: Two users can prepare drafts for the same outstanding amount.
		first = pp30_payment.make_payment(self.filing.name, self.bank)
		first.cheque_no = "PP30-FIRST"
		first.cheque_date = nowdate()
		first.insert()
		second = pp30_payment.make_payment(self.filing.name, self.bank)
		second.cheque_no = "PP30-SECOND"
		second.cheque_date = nowdate()
		second.insert()
		# Act and assert: Only the first payment can consume the full liability.
		first.submit()
		with self.assertRaisesRegex(frappe.ValidationError, "exceeds the outstanding"):
			second.submit()
		self.assertEqual(pp30_payment.get_paid_amount(self.filing), 5000)

	def test_validate_bank(self):
		"""Reject non-bank accounts and incorrect payment directions."""
		# Act and assert: The payable ledger is not a valid payment bank.
		with self.assertRaisesRegex(frappe.ValidationError, "active THB Bank"):
			pp30_payment.make_payment(self.filing.name, self.payable)
		payment = pp30_payment.make_payment(self.filing.name, self.bank)
		payment.accounts[0].credit_in_account_currency = 1
		with self.assertRaisesRegex(frappe.ValidationError, "debit VAT Payable and credit Bank"):
			pp30_payment.validate_payment(payment)

	def test_get_filing(self):
		"""Reject draft filings and callers without Journal Entry creation access."""
		# Arrange: A draft filing must never produce a payment.
		frappe.db.set_value("PP30 Filing", self.filing.name, "docstatus", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "submitted PP30 Filing"):
			pp30_payment.make_payment(self.filing.name, self.bank)
		# Act and assert: Guest cannot create a payment, even with a known filing name.
		user = frappe.session.user
		try:
			frappe.set_user("Guest")
			with self.assertRaisesRegex(frappe.PermissionError, "Journal Entry"):
				pp30_payment.make_payment(self.filing.name, self.bank)
		finally:
			frappe.set_user(user)
