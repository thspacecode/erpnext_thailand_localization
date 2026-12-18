from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.extend.journal_entry.journal_entry import (
	JournalEntryVATMixin,
)


class TestJournalEntryVATMixin(TestCase):
	def test_before_cancel(self):
		"""Run VAT and PP30 guards in their original hook order after the parent."""
		# Arrange: Isolate dispatch from accounting persistence and its separate tests.
		calls = []
		module = "erpnext_thailand_localization.thai_vat.extend.journal_entry.journal_entry"
		with (
			patch(f"{module}.DocumentMixin.before_cancel", side_effect=lambda: calls.append("parent")),
			patch(f"{module}.journal_entry.before_cancel", side_effect=lambda doc: calls.append("vat")),
			patch(
				f"{module}.pp30_adjustment_accounting.before_cancel_journal_entry",
				side_effect=lambda doc: calls.append("adjustment"),
			),
			patch(
				f"{module}.pp30_payment.before_cancel_payment",
				side_effect=lambda doc: calls.append("payment"),
			),
		):
			# Act: Invoke the extension directly without a saved Journal Entry.
			JournalEntryVATMixin({"doctype": "Journal Entry"}).before_cancel()
		# Assert: Preserve the original sequence of cancellation guards.
		self.assertEqual(calls, ["parent", "vat", "adjustment", "payment"])

	def test_before_cancel_rejects(self):
		"""Stop later cancellation guards when the VAT guard rejects cancellation."""
		module = "erpnext_thailand_localization.thai_vat.extend.journal_entry.journal_entry"
		# Arrange: Simulate a real validation failure, not real ledger calculations.
		with (
			patch(f"{module}.DocumentMixin.before_cancel"),
			patch(
				f"{module}.journal_entry.before_cancel",
				side_effect=frappe.ValidationError("Cancel the linked VAT Entry"),
			),
			patch(f"{module}.pp30_adjustment_accounting.before_cancel_journal_entry") as adjustment,
			patch(f"{module}.pp30_payment.before_cancel_payment") as payment,
		):
			# Act and assert: Propagate the guard failure without later side effects.
			with self.assertRaisesRegex(frappe.ValidationError, "Cancel the linked VAT Entry"):
				JournalEntryVATMixin({"doctype": "Journal Entry"}).before_cancel()
			adjustment.assert_not_called()
			payment.assert_not_called()
