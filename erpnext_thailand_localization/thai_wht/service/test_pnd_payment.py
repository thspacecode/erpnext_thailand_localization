import uuid

import frappe

from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_wht.service import pnd_ledger, pnd_payment
from erpnext_thailand_localization.thai_wht.service.journal_entry import add_pnd_filing_to_journal_entry


class TestPNDPayment(ERPNextThaiTestSuite):
	def create_filing(self, doctype="PND3 Filing", surcharge_amount=0):
		"""Insert a submitted filing stub to isolate payment from tax selection rules."""
		filing = frappe.get_doc(
			{
				"doctype": doctype,
				"name": f"_TEST-PND-{uuid.uuid4().hex[:10]}",
				"docstatus": 1,
				"company": "Dunder Mifflin",
				"currency": "THB",
				"filed_date": "2026-09-07",
				"filing_reference": "RD-TEST",
				"total_tax_amount": 30,
				"surcharge_amount": surcharge_amount,
				"grand_total": 30 + surcharge_amount,
			}
		)
		filing.db_insert()
		return filing

	def get_bank(self):
		"""Use an approved active THB bank ledger from the test Company."""
		return frappe.db.get_value(
			"Account",
			{
				"company": "Dunder Mifflin",
				"account_type": "Bank",
				"account_currency": "THB",
				"is_group": 0,
				"disabled": 0,
			},
		)

	def test_make_payment(self):
		"""Pay both forms once, including surcharge, and track reversals."""
		for doctype in ("PND3 Filing", "PND53 Filing"):
			with self.subTest(doctype=doctype):
				# Arrange: Post 30 tax plus 5 surcharge to the Revenue Department.
				filing = self.create_filing(doctype, surcharge_amount=5)
				journal = add_pnd_filing_to_journal_entry(doctype, filing.name)
				journal.accounts[1].account = frappe.db.get_value(
					"Account", {"company": "Dunder Mifflin", "root_type": "Expense", "is_group": 0}
				)
				journal.insert().submit()
				# Act: The action saves one draft and reuses it on a second call.
				payment = pnd_payment.make_payment(
					doctype, filing.name, self.get_bank(), "PND-TEST", "2026-09-07"
				)
				self.assertEqual(payment.docstatus, 0)
				filing.reload()
				self.assertFalse(filing.payment_journal_entry)
				self.assertEqual(filing.pending_payment_journal_entry, payment.name)
				self.assertEqual(payment.accounts[0].debit_in_account_currency, 35)
				self.assertEqual(payment.accounts[0].party, "Revenue Department")
				self.assertEqual(
					pnd_payment.make_payment(
						doctype, filing.name, self.get_bank(), "PND-TEST", "2026-09-07"
					).name,
					payment.name,
				)
				payment.submit()
				filing.reload()
				self.assertEqual(filing.payment_status, "Paid")
				self.assertEqual(filing.payment_journal_entry, payment.name)
				self.assertFalse(filing.pending_payment_journal_entry)
				self.assertEqual(filing.filing_status, "Complete (Paid)")
				# Assert: Liability cannot be reversed while its payment is submitted.
				with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PND payment"):
					journal.cancel()
				payment.cancel()
				filing.reload()
				self.assertEqual(filing.payment_status, "Cancelled")
				self.assertEqual(filing.filing_status, "Submitted")
				journal.reload().cancel()

	def test_validate_payment(self):
		"""Reject partial payments on save and require a posted liability."""
		filing = self.create_filing()
		with self.assertRaisesRegex(frappe.ValidationError, "Submit the PND liability"):
			pnd_payment.make_payment(filing.doctype, filing.name, self.get_bank(), "TEST", "2026-09-07")
		journal = add_pnd_filing_to_journal_entry(filing.doctype, filing.name)
		journal.insert().submit()
		payment = pnd_payment.make_payment(filing.doctype, filing.name, self.get_bank(), "TEST", "2026-09-07")
		payment.accounts[0].debit_in_account_currency = 10
		payment.accounts[1].credit_in_account_currency = 10
		with self.assertRaisesRegex(frappe.ValidationError, "full PND tax payable"):
			payment.save()

	def test_direct_filing_payment(self):
		"""Post filing-owned GL, pay it, and reverse payment before liability."""
		for doctype in ("PND3 Filing", "PND53 Filing"):
			with self.subTest(doctype=doctype):
				# Arrange: Isolate accounting from tax item selection using a filing stub.
				filing = self.create_filing(doctype)
				pnd_ledger.post_gl_entries(filing)
				self.assertTrue(
					frappe.db.exists(
						"GL Entry", {"voucher_type": doctype, "voucher_no": filing.name, "is_cancelled": 0}
					)
				)
				# Act: Submit the Bank Entry against the filing's posted Supplier balance.
				payment = pnd_payment.make_payment(
					doctype, filing.name, self.get_bank(), "DIRECT", "2026-09-07"
				)
				payment.submit()
				filing.reload()
				self.assertEqual(filing.filing_status, "Complete (Paid)")
				with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PND payment"):
					pnd_payment.before_cancel_filing(filing)
				payment.cancel()
				# Assert: Reverse direct GL only after payment reversal.
				pnd_ledger.cancel_gl_entries(filing)
				self.assertFalse(
					frappe.db.exists(
						"GL Entry", {"voucher_type": doctype, "voucher_no": filing.name, "is_cancelled": 0}
					)
				)
