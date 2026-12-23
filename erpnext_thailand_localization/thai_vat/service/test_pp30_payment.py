import frappe
from erpnext.accounts.general_ledger import make_gl_entries
from frappe.utils import nowdate

from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service import pp30_payment


class TestPP30Payment(ERPNextThaiTestSuite):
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
				account_type="Payable",
			)
			.insert()
			.name
		)
		self.bank = frappe.db.get_value(
			"Account", {"company": self.company.name, "account_type": "Bank", "is_group": 0}
		)
		self.filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			vat_payable=5000,
			filing_date=nowdate(),
			reference_no="RD-TEST",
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
					party_type="Supplier" if account == self.payable else None,
					party="Revenue Department" if account == self.payable else None,
				)
			)
		make_gl_entries(rows)

	def tearDown(self):
		"""Remove all temporary accounting records after each test."""
		frappe.db.rollback()
		frappe.local.request_cache.clear()

	def make_payment(self):
		"""Create the linked draft using real master and ledger records."""
		return pp30_payment.make_payment(self.filing.name, self.bank, "TEST-RECEIPT", nowdate())

	def test_make_payment(self):
		"""Persist one draft, reuse it, and set the posted Supplier on the payable row."""
		payment = self.make_payment()
		self.assertFalse(payment.is_new())
		self.assertEqual(
			frappe.db.get_value("PP30 Filing", self.filing.name, "pending_payment_journal_entry"),
			payment.name,
		)
		self.assertEqual(self.make_payment().name, payment.name)
		self.assertEqual(payment.accounts[0].account, self.payable)
		self.assertEqual(payment.accounts[0].party_type, "Supplier")
		self.assertEqual(payment.accounts[0].party, "Revenue Department")
		self.assertFalse(payment.accounts[1].party)

	def test_validate_payment(self):
		"""Require full payment, post the Supplier ledger, and allow cancellation and replacement."""
		payment = self.make_payment()
		payment.accounts[0].debit_in_account_currency = 2000
		payment.accounts[1].credit_in_account_currency = 2000
		with self.assertRaisesRegex(frappe.ValidationError, "full PP30"):
			payment.save()
		payment.reload()
		payment.accounts[0].debit_in_account_currency = 5000
		payment.accounts[1].credit_in_account_currency = 5000
		payment.save().submit()
		self.filing.reload()
		self.assertEqual(self.filing.filing_status, "Complete (Paid)")
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30 payment"):
			pp30_payment.before_cancel_filing(self.filing)
		rows = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "Journal Entry", "voucher_no": payment.name, "account": self.payable},
			fields=["party_type", "party", "debit"],
		)
		self.assertEqual(rows[0].party, "Revenue Department")
		self.assertEqual(rows[0].party_type, "Supplier")
		self.assertEqual(rows[0].debit, 5000)
		payment.cancel()
		self.filing.reload()
		self.assertEqual(self.filing.filing_status, "Submitted")
		pp30_payment.before_cancel_filing(self.filing)
		replacement = self.make_payment()
		self.assertNotEqual(replacement.name, payment.name)

	def test_validate_bank(self):
		"""Reject non-bank accounts before creating any draft."""
		with self.assertRaisesRegex(frappe.ValidationError, "active THB Bank"):
			pp30_payment.make_payment(self.filing.name, self.payable, "TEST", nowdate())

	def test_get_filing(self):
		"""Reject draft filings and callers without creation access."""
		frappe.db.set_value("PP30 Filing", self.filing.name, "docstatus", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "submitted PP30 Filing"):
			self.make_payment()
		user = frappe.session.user
		try:
			frappe.set_user("Guest")
			with self.assertRaisesRegex(frappe.PermissionError, "Journal Entry"):
				self.make_payment()
		finally:
			frappe.set_user(user)

	def test_validate_party(self):
		"""Reject changes to the Supplier originally posted by PP30."""
		payment = self.make_payment()
		payment.accounts[0].party = None
		with self.assertRaisesRegex(frappe.ValidationError, "Supplier must match"):
			pp30_payment.validate_payment(payment)

	def test_delete_draft(self):
		"""Delete the linked draft and allow a new payment without leaving a broken link."""
		payment = self.make_payment()
		frappe.delete_doc("Journal Entry", payment.name)
		self.assertFalse(frappe.db.get_value("PP30 Filing", self.filing.name, "payment_journal_entry"))
		replacement = self.make_payment()
		self.assertTrue(frappe.db.exists("Journal Entry", replacement.name))
		self.assertEqual(
			frappe.db.get_value("PP30 Filing", self.filing.name, "pending_payment_journal_entry"),
			replacement.name,
		)

	def test_validate_payment_link(self):
		"""Reject direct changes to the payment link on submitted PP30."""
		self.make_payment()
		self.filing.reload()
		self.filing._doc_before_save = frappe.get_doc("PP30 Filing", self.filing.name)
		self.filing.pending_payment_journal_entry = None
		with self.assertRaisesRegex(frappe.ValidationError, "Use Create Payment"):
			pp30_payment.validate_payment_link(self.filing)

	def test_get_liability_voucher(self):
		"""Pay an additional filing from its submitted adjustment, not the original return."""
		# Arrange: The fixture bypasses filing validation. The journal and its GL are real.
		journal = (
			frappe.get_doc(
				doctype="Journal Entry",
				company=self.company.name,
				posting_date=nowdate(),
				accounts=[
					dict(
						account=self.company.default_expense_account,
						debit_in_account_currency=5000,
						cost_center=self.company.cost_center,
					),
					dict(
						account=self.payable,
						credit_in_account_currency=5000,
						party_type="Supplier",
						party="Revenue Department",
					),
				],
			)
			.insert()
			.submit()
		)
		frappe.db.set_value(
			"PP30 Filing",
			self.filing.name,
			{
				"filing_type": "Additional Filing",
				"total_payable": 5000,
				"adjustment_journal_entry": journal.name,
			},
		)
		self.filing.reload()
		# Act: Select the adjustment voucher and submit its linked payment.
		self.assertEqual(
			pp30_payment.get_liability_voucher(self.filing),
			{
				"voucher_type": "Journal Entry",
				"voucher_no": journal.name,
			},
		)
		payment = self.make_payment()
		payment.submit()
		# Assert: The adjustment Supplier receives the full payment.
		self.assertEqual(payment.accounts[0].account, self.payable)
		self.assertEqual(payment.accounts[0].party, "Revenue Department")
		self.assertEqual(payment.accounts[0].debit_in_account_currency, 5000)
		payment.cancel()
		# Assert: An unsubmitted adjustment cannot supply a payable ledger.
		frappe.db.set_value("Journal Entry", journal.name, "docstatus", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "must be submitted and belong"):
			pp30_payment.get_liability_voucher(self.filing)
		frappe.db.set_value("Journal Entry", journal.name, "docstatus", 1)
		frappe.db.set_value("PP30 Filing", self.filing.name, "adjustment_journal_entry", None)
		self.filing.reload()
		with self.assertRaisesRegex(frappe.ValidationError, "requires a submitted Adjustment"):
			pp30_payment.get_liability_voucher(self.filing)

	def test_get_payment_amount(self):
		"""Pay the final additional settlement rather than VAT before charges."""
		# Arrange: A surcharge increases the final additional settlement to 5100.
		self.filing.filing_type = "Additional Filing"
		self.filing.total_payable = 5100
		# Act and assert: A final zero settlement must not offer payment.
		self.assertEqual(pp30_payment.get_payment_amount(self.filing), 5100)
		self.filing.total_payable = 0
		self.assertEqual(pp30_payment.get_payment_amount(self.filing), 0)
