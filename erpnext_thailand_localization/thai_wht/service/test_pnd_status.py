import unittest
from unittest.mock import MagicMock, patch

import frappe

from erpnext_thailand_localization.thai_wht.service import pnd_status


class TestPNDStatus(unittest.TestCase):
	def test_get_status(self):
		"""Use PP30 labels; a cancelled payment returns the filing to Submitted."""
		for doctype in ("PND3 Filing", "PND53 Filing"):
			with self.subTest(doctype=doctype):
				# Arrange: Isolate status rules from accounting and bootstrap data.
				doc = frappe._dict(doctype=doctype, docstatus=0)
				# Act and assert: Only submitted payments complete a submitted filing.
				self.assertEqual(pnd_status.get_status(doc), "Draft")
				doc.docstatus = 1
				self.assertEqual(pnd_status.get_status(doc), "Submitted")
				doc.payment_journal_entry = "TEST-PAYMENT"
				with patch.object(frappe.db, "get_value", return_value=0):
					self.assertEqual(pnd_status.get_status(doc), "Submitted")
				with patch.object(frappe.db, "get_value", return_value=1):
					self.assertEqual(pnd_status.get_status(doc), "Complete (Paid)")
				with patch.object(frappe.db, "get_value", return_value=2):
					self.assertEqual(pnd_status.get_status(doc), "Submitted")
				doc.payment_journal_entry = None
				doc.no_payment_confirmed_on = "2026-12-22 10:00:00"
				self.assertEqual(pnd_status.get_status(doc), "Complete (No-Payment)")
				doc.docstatus = 2
				self.assertEqual(pnd_status.get_status(doc), "Cancelled")

	def test_complete_no_payment(self):
		"""Reject an unpaid tax liability; audit and reverse a zero-payment confirmation."""
		doc = MagicMock()
		doc.docstatus = 1
		doc.payment_journal_entry = None
		doc.filed_date = "2026-12-01"
		doc.tax_period = "2026-12-01"
		values = {
			"filing_reference": "RD-TEST",
			"grand_total": 30,
			"total_tax_amount": 30,
			"surcharge_amount": 0,
		}
		doc.get.side_effect = values.get
		with (
			patch.object(frappe, "get_doc", return_value=doc),
			patch.object(pnd_status, "nowdate", return_value="2026-12-22"),
			patch.object(pnd_status, "now_datetime", return_value="2026-12-22 10:00:00"),
		):
			# Arrange and assert: An unpaid liability cannot bypass payment.
			with self.assertRaisesRegex(frappe.ValidationError, "no tax or surcharge"):
				pnd_status.complete_no_payment("PND3 Filing", "TEST", "2026-12-02", "No tax due")
			values.update(grand_total=0, total_tax_amount=0)

			# Act: Model persistence in memory. This does not test database writes.
			def persist(field, value=None, **kwargs):
				"""Model db_set for the completion service only."""
				if isinstance(field, dict):
					values.update(field)
				else:
					values[field] = value

			doc.db_set.side_effect = persist
			pnd_status.complete_no_payment("PND3 Filing", "TEST", "2026-12-02", "No tax due")
			self.assertEqual(values["filing_status"], "Complete (No-Payment)")
			self.assertEqual(values["completion_note"], "No tax due")
			doc.check_permission.assert_called_with("submit")
			with self.assertRaisesRegex(frappe.ValidationError, "Enter a reason"):
				pnd_status.undo_no_payment_completion("PND3 Filing", "TEST", " ")
			pnd_status.undo_no_payment_completion("PND3 Filing", "TEST", "Review required")
			self.assertEqual(values["filing_status"], "Submitted")
			self.assertIsNone(values["no_payment_confirmed_on"])
