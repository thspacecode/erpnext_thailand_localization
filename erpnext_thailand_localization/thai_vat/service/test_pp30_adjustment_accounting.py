"""Validate manual accounting choices without generating or reversing journal entries."""

from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.service.pp30_adjustment_accounting import (
	before_cancel_journal_entry,
	validate_accounting,
)


class TestPP30AdjustmentAccounting(TestCase):
	def test_validate_accounting(self):
		"""Allow incomplete drafts, but require a submitted same-company entry on submit."""
		# Arrange: A new additional filing can be saved before the accountant finishes.
		filing = frappe.get_doc(doctype="PP30 Filing", filing_type="Additional Filing", company="Example")
		validate_accounting(filing)
		with self.assertRaisesRegex(frappe.ValidationError, "Select a submitted Adjustment Journal Entry"):
			validate_accounting(filing, require_entry=True)
		filing.adjustment_journal_entry = "JV"
		journal = frappe.get_doc(doctype="Journal Entry", name="JV", company="Example", docstatus=1)
		with (
			patch("frappe.get_doc", return_value=journal),
			patch.object(type(journal), "check_permission"),
			patch("frappe.db.exists", return_value=None),
		):
			# Act and assert: Accept the reviewed entry, not a draft or cancelled entry.
			validate_accounting(filing, require_entry=True)
			for status in (0, 2):
				with self.subTest(status=status):
					journal.docstatus = status
					with self.assertRaisesRegex(frappe.ValidationError, "must be submitted and belong"):
						validate_accounting(filing, require_entry=True)
			journal.docstatus = 1
			journal.company = "Other"
			with self.assertRaisesRegex(frappe.ValidationError, "must be submitted and belong"):
				validate_accounting(filing, require_entry=True)
			journal.company = "Example"
			with patch("frappe.db.exists", return_value="OTHER-PP30"):
				with self.assertRaisesRegex(frappe.ValidationError, "already linked"):
					validate_accounting(filing, require_entry=True)
			filing.payment_journal_entry = "JV"
			with self.assertRaisesRegex(frappe.ValidationError, "must differ from the payment"):
				validate_accounting(filing, require_entry=True)

	def test_no_accounting_entry(self):
		"""Require a real explanation and prevent ambiguous accounting choices."""
		# Arrange: The accounting balances already match the corrected report.
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			adjustment_without_accounting_entry=1,
			no_accounting_entry_reason="Reporting category correction only.",
		)
		# Act and assert: The explicit exception permits submission without a journal.
		validate_accounting(filing, require_entry=True)
		filing.no_accounting_entry_reason = "  "
		with self.assertRaisesRegex(frappe.ValidationError, "Explain why no accounting entry"):
			validate_accounting(filing, require_entry=True)
		filing.no_accounting_entry_reason = "Ledger is correct."
		filing.adjustment_journal_entry = "JV"
		with self.assertRaisesRegex(frappe.ValidationError, "not both"):
			validate_accounting(filing, require_entry=True)
		filing.adjustment_journal_entry = None
		filing.adjustment_without_accounting_entry = 0
		with self.assertRaisesRegex(frappe.ValidationError, "Select Adjustment Without Accounting Entry"):
			validate_accounting(filing)

	def test_regular_filing(self):
		"""Keep the new manual accounting fields out of regular filings."""
		# Arrange and act: An unchanged regular filing keeps its existing posting path.
		filing = frappe.get_doc(doctype="PP30 Filing", filing_type="Regular Filing")
		validate_accounting(filing, require_entry=True)
		# Assert: Additional accounting data must not be silently ignored.
		filing.adjustment_without_accounting_entry = 1
		with self.assertRaisesRegex(frappe.ValidationError, "only available for additional filings"):
			validate_accounting(filing)

	def test_before_cancel_journal_entry(self):
		"""Block reversal while a submitted PP30 still relies on the manual entry."""
		# Arrange: Mock link queries, not the actual cancellation policy.
		journal = frappe.get_doc(doctype="Journal Entry", name="JV")
		with patch("frappe.get_doc", return_value=journal), patch("frappe.db.exists", return_value="PP30"):
			with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30 Filing"):
				before_cancel_journal_entry(journal)
		with (
			patch("frappe.get_doc", return_value=journal),
			patch("frappe.db.exists", side_effect=[None, "DRAFT"]),
		):
			# Act and assert: A draft audit link does not prevent journal reversal.
			before_cancel_journal_entry(journal)
			self.assertIn("PP30 Filing", journal.ignore_linked_doctypes)

	def test_on_submit(self):
		"""Do not create duplicate GL entries for manually accounted additional filings."""
		# Arrange: Mock the regular posting service to check controller routing only.
		filing = frappe.get_doc(doctype="PP30 Filing", filing_type="Additional Filing")
		with patch("erpnext_thailand_localization.thai_vat.service.pp30_ledger.post_gl_entries") as post:
			# Act and assert: Additional submission does not post; regular submission still does.
			filing.on_submit()
			post.assert_not_called()
			filing.filing_type = "Regular Filing"
			filing.on_submit()
			post.assert_called_once_with(filing)

	def test_on_cancel(self):
		"""Leave the manually linked Journal Entry intact when cancelling additional PP30."""
		# Arrange: A linked manual Journal Entry is owned by the accountant.
		filing = frappe.get_doc(
			doctype="PP30 Filing", name="PP30", filing_type="Additional Filing", adjustment_journal_entry="JV"
		)
		with patch("erpnext.accounts.general_ledger.make_reverse_gl_entries") as reverse:
			# Act and assert: PP30 neither reverses journal GL nor cancels the linked document.
			filing.on_cancel()
			reverse.assert_not_called()
			self.assertEqual(filing.adjustment_journal_entry, "JV")
			filing.filing_type = "Regular Filing"
			filing.on_cancel()
			reverse.assert_called_once_with(voucher_type="PP30 Filing", voucher_no="PP30")
