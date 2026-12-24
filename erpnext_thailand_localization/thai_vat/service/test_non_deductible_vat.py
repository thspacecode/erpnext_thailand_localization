from decimal import Decimal

import frappe
from frappe.utils import today

from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.selection import get_entries
from erpnext_thailand_localization.thai_vat.service import test_purchase_vat_allocation
from erpnext_thailand_localization.thai_vat.service.non_deductible_vat import (
	mark_non_deductible,
	preview_non_deductible,
)


class TestNonDeductibleVAT(ERPNextThaiTestSuite):
	setUp = test_purchase_vat_allocation.TestPurchaseVATAllocation.setUp
	make_account = test_purchase_vat_allocation.TestPurchaseVATAllocation.make_account
	make_invoice = test_purchase_vat_allocation.TestPurchaseVATAllocation.make_invoice

	def test_mark_non_deductible_expense_allowed(self):
		"""Return VAT to source item expenses when the expense is allowed."""
		self.check_reclassification(1)

	def test_mark_non_deductible_expense_disallowed(self):
		"""Move VAT to the configured non-deductible expense when disallowed."""
		self.check_reclassification(0)

	def check_reclassification(self, allowed):
		"""Exercise posting, selection exclusion, duplicate rejection and cancellation."""
		# Arrange: Regular expense invoice has 70 THB of claimable input VAT.
		company = frappe.get_doc("Company", "Dunder Mifflin")
		company.custom_non_deductible_purchase_vat_account = "Non-claimable VAT Non-deductible Expense - DM"
		company.save()
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		# Act: Post through the real Journal Entry lifecycle.
		count = frappe.db.count("Journal Entry")
		preview = preview_non_deductible(entry.name, today(), allowed)
		self.assertEqual(frappe.db.count("Journal Entry"), count)
		entry.reload()
		self.assertFalse(entry.non_deductible)
		journal = frappe.get_doc("Journal Entry", mark_non_deductible(entry.name, today(), allowed))
		self.assertEqual(
			[
				(row["account"], row["debit"], row["credit"], row["cost_center"])
				for row in preview["accounts"]
			],
			[(row.account, row.debit, row.credit, row.cost_center) for row in journal.accounts],
		)
		entry.reload()
		self.assertTrue(entry.non_deductible)
		self.assertEqual(entry.expense_allowed, allowed)
		self.assertEqual(journal.docstatus, 1)
		self.assertEqual(journal.custom_adjustment_reference_document, entry.name)
		expense = (
			invoice.items[0].expense_account
			if allowed
			else company.custom_non_deductible_purchase_vat_account
		)
		balances = {}
		for row in journal.accounts:
			balances[row.account] = (
				balances.get(row.account, Decimal(0)) + Decimal(str(row.debit)) - Decimal(str(row.credit))
			)
		self.assertEqual(balances[expense], 70)
		self.assertEqual(balances[entry.account], -70)
		# Assert: Search excludes the entry and direct PP30 selection is rejected.
		rows = get_entries(
			"Purchase VAT Entry",
			entry.name,
			"name",
			0,
			20,
			dict(company=entry.company, company_tax_address=entry.company_tax_address),
		)
		self.assertFalse(rows)
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=entry.company,
			company_tax_address=entry.company_tax_address,
			filing_type="Regular Filing",
			filing_date=today(),
			tax_year=frappe.utils.getdate().year + 543,
			tax_month=f"{frappe.utils.getdate().month:02}",
			purchase_entries=[dict(vat_entry=entry.name, allocation_percentage=100)],
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Non-deductible VAT cannot be selected"):
			filing.insert()
		with self.assertRaisesRegex(frappe.ValidationError, "already non-deductible"):
			mark_non_deductible(entry.name)
		journal.cancel()
		entry.reload()
		self.assertFalse(entry.non_deductible)
		self.assertFalse(entry.expense_allowed)

	def test_mark_non_deductible_guards(self):
		"""Reject earlier dates and filed entries before posting an adjustment."""
		# Arrange: One submitted regular VAT source.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		with self.assertRaisesRegex(frappe.ValidationError, "on or after"):
			mark_non_deductible(entry.name, frappe.utils.add_days(today(), -1))
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=entry.company,
			company_tax_address=entry.company_tax_address,
			filing_type="Regular Filing",
			filing_date=today(),
			tax_year=frappe.utils.getdate().year + 543,
			tax_month=f"{frappe.utils.getdate().month:02}",
			purchase_entries=[dict(vat_entry=entry.name, allocation_percentage=100)],
		).insert()
		filing.submit()
		# Act and assert: A submitted PP30 protects its claimed VAT.
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30"):
			mark_non_deductible(entry.name)
		entry.reload()
		self.assertFalse(entry.non_deductible)


class TestPendingNonDeductibleVAT(ERPNextThaiTestSuite):
	setUp = TestNonDeductibleVAT.setUp
	make_account = TestNonDeductibleVAT.make_account
	make_invoice = TestNonDeductibleVAT.make_invoice

	def test_direct_pending_expense_allowed(self):
		"""Return directly recognized pending VAT to item expenses."""
		invoice = self.make_invoice(self.template.name)
		self.check_pending_reclassification(invoice, 1)

	def test_direct_pending_expense_disallowed(self):
		"""Move directly recognized pending VAT to the prohibited expense account."""
		invoice = self.make_invoice(self.template.name)
		self.check_pending_reclassification(invoice, 0)

	def test_converted_pending_expense_allowed(self):
		"""Credit pending, not regular VAT, after an earlier conversion."""
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		conversion = test_purchase_vat_allocation.convert_to_pending_allocation(
			invoice.custom_purchase_vat_entry, today()
		)
		self.check_pending_reclassification(invoice, 1, conversion)

	def test_converted_pending_expense_disallowed(self):
		"""Preserve the pending conversion until its prohibited adjustment is cancelled."""
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		conversion = test_purchase_vat_allocation.convert_to_pending_allocation(
			invoice.custom_purchase_vat_entry, today()
		)
		self.check_pending_reclassification(invoice, 0, conversion)

	def check_pending_reclassification(self, invoice, allowed, conversion=None):
		"""Check real preview, ledger, PP30 exclusion and cancellation for 70 THB."""
		# Arrange: Keep the pending snapshot as history while prohibited VAT is active.
		self.company.custom_non_deductible_purchase_vat_account = (
			"Non-claimable VAT Non-deductible Expense - DM"
		)
		self.company.save()
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		count = frappe.db.count("Journal Entry")
		preview = preview_non_deductible(entry.name, today(), allowed)
		self.assertEqual(frappe.db.count("Journal Entry"), count)
		# Act: Submit the actual adjustment with the same accounts as the preview.
		journal = frappe.get_doc("Journal Entry", mark_non_deductible(entry.name, today(), allowed))
		self.assertEqual(
			[(row["account"], row["debit"], row["credit"]) for row in preview["accounts"]],
			[(row.account, row.debit, row.credit) for row in journal.accounts],
		)
		gl = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "Journal Entry", "voucher_no": journal.name},
			fields=["account", "debit", "credit"],
		)
		balances = {}
		for row in gl:
			balances[row.account] = balances.get(row.account, 0) + row.debit - row.credit
		expense = (
			invoice.items[0].expense_account
			if allowed
			else self.company.custom_non_deductible_purchase_vat_account
		)
		self.assertEqual(balances, {self.pending: -70, expense: 70})
		entry.reload()
		self.assertTrue(entry.non_deductible)
		self.assertTrue(entry.allocate_purchase_vat)
		self.assertEqual(entry.pending_allocation_account, self.pending)
		self.assertFalse(
			get_entries(
				"Purchase VAT Entry",
				entry.name,
				"name",
				0,
				20,
				dict(company=entry.company, company_tax_address=entry.company_tax_address),
			)
		)
		with self.assertRaisesRegex(frappe.ValidationError, "already non-deductible"):
			mark_non_deductible(entry.name)
		if conversion:
			with self.assertRaisesRegex(frappe.ValidationError, "Cancel the non-deductible VAT"):
				frappe.get_doc("Journal Entry", conversion).cancel()
		# Assert: Cancelling the adjustment restores pending eligibility and its balance.
		journal.cancel()
		entry.reload()
		self.assertFalse(entry.non_deductible)
		self.assertTrue(entry.allocate_purchase_vat)
		self.assertFalse(entry.expense_allowed)
		self.assertTrue(
			get_entries(
				"Purchase VAT Entry",
				entry.name,
				"name",
				0,
				20,
				dict(company=entry.company, company_tax_address=entry.company_tax_address),
			)
		)
		if conversion:
			frappe.get_doc("Journal Entry", conversion).cancel()
			entry.reload()
			self.assertFalse(entry.allocate_purchase_vat)

	def test_pending_conversion_date(self):
		"""Reject an adjustment before the pending balance exists."""
		# Arrange: Conversion posts one day after original VAT recognition.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		test_purchase_vat_allocation.convert_to_pending_allocation(
			invoice.custom_purchase_vat_entry, frappe.utils.add_days(today(), 1)
		)
		# Act and assert: Preview and posting both enforce conversion chronology.
		with self.assertRaisesRegex(frappe.ValidationError, "pending allocation conversion date"):
			preview_non_deductible(invoice.custom_purchase_vat_entry, today(), 1)
		with self.assertRaisesRegex(frappe.ValidationError, "pending allocation conversion date"):
			mark_non_deductible(invoice.custom_purchase_vat_entry, today(), 1)
