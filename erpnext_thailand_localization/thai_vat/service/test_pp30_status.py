from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.utils import nowdate

from erpnext_thailand_localization.thai_vat.service import pp30_status


class TestPP30Status(TestCase):
	def setUp(self):
		"""Insert a minimal submitted filing; bypass accounting to isolate status actions."""
		self.doc = frappe.get_doc(
			doctype="PP30 Filing",
			name=frappe.generate_hash(length=10),
			docstatus=1,
			filing_date=nowdate(),
			reference_no="RD-TEST",
			vat_payable=0,
			total_payable=0,
			filing_status="Submitted",
		)
		self.doc.db_insert()

	def tearDown(self):
		"""Remove the temporary filing and audit comments without committing."""
		frappe.db.rollback()
		frappe.local.request_cache.clear()

	def test_complete_no_payment(self):
		"""Persist confirmation, keep submission intact and allow a reasoned undo."""
		# Act: Confirm a zero-due filing through the same action used by Desk.
		pp30_status.complete_no_payment(self.doc.name, nowdate(), "Receipt 123")
		self.doc.reload()
		# Assert: Completion records the actor and leaves docstatus submitted.
		self.assertEqual(self.doc.filing_status, "Complete (No-Payment)")
		self.assertEqual(self.doc.docstatus, 1)
		self.assertEqual(self.doc.no_payment_confirmed_by, frappe.session.user)
		self.assertTrue(self.doc.no_payment_confirmed_on)
		self.assertEqual(self.doc.completion_note, "Receipt 123")
		with self.assertRaisesRegex(frappe.ValidationError, "Enter a reason"):
			pp30_status.undo_no_payment_completion(self.doc.name, " ")
		pp30_status.undo_no_payment_completion(self.doc.name, "Confirmation entered in error")
		self.doc.reload()
		self.assertEqual(self.doc.filing_status, "Submitted")
		self.assertFalse(self.doc.no_payment_confirmed_on)

	def test_complete_no_payment_additional_settlement(self):
		"""Use the final additional-filing settlement after charges consume excess credit."""
		# Arrange: Match the reported excess filing; charges are already netted.
		frappe.db.set_value(
			"PP30 Filing",
			self.doc.name,
			{
				"filing_type": "Additional Filing",
				"vat_payable": 0,
				"surcharge": 100,
				"penalty": 200,
				"total_payable": 0,
				"total_excess": 2759,
			},
		)
		# Act and assert: An excess settlement permits no-payment confirmation.
		pp30_status.complete_no_payment(self.doc.name, nowdate(), "Excess return confirmed")
		self.doc.reload()
		self.assertEqual(self.doc.filing_status, "Complete (No-Payment)")
		self.assertEqual(self.doc.total_excess, 2759)
		self.assertEqual(self.doc.surcharge, 100)
		self.assertEqual(self.doc.penalty, 200)
		pp30_status.undo_no_payment_completion(self.doc.name, "Test next settlement")
		# A zero settlement also permits completion after charges consume all excess.
		frappe.db.set_value("PP30 Filing", self.doc.name, "total_excess", 0)
		pp30_status.complete_no_payment(self.doc.name, nowdate(), "Zero settlement confirmed")
		pp30_status.undo_no_payment_completion(self.doc.name, "Test payable guard")
		# A positive final payable still blocks completion, even if VAT payable is zero.
		frappe.db.set_value("PP30 Filing", self.doc.name, "total_payable", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "requires no tax"):
			pp30_status.complete_no_payment(self.doc.name, nowdate(), "Receipt")

	def test_complete_no_payment_guards(self):
		"""Reject amounts due, missing evidence and non-submitted filings."""
		# Arrange and assert: Each amount must independently prevent completion.
		for field in ("vat_payable", "surcharge", "penalty", "total_payable"):
			with self.subTest(field=field):
				frappe.db.set_value("PP30 Filing", self.doc.name, field, 1)
				with self.assertRaisesRegex(frappe.ValidationError, "requires no tax"):
					pp30_status.complete_no_payment(self.doc.name, nowdate(), "Receipt")
				frappe.db.set_value("PP30 Filing", self.doc.name, field, 0)
		with self.assertRaisesRegex(frappe.ValidationError, "confirmation reference or note"):
			pp30_status.complete_no_payment(self.doc.name, nowdate(), " ")
		with self.assertRaisesRegex(frappe.ValidationError, "between the filing date and today"):
			pp30_status.complete_no_payment(self.doc.name, "2000-01-01", "Receipt")
		frappe.db.set_value("PP30 Filing", self.doc.name, "docstatus", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "Only a submitted"):
			pp30_status.complete_no_payment(self.doc.name, nowdate(), "Receipt")

	def test_get_status(self):
		"""Prioritize cancellation and require a submitted payment, not a draft."""
		# Arrange: Stub only the linked Journal Entry state, not payment accounting.
		self.doc.payment_journal_entry = "Payment"
		with patch("frappe.db.get_value", return_value=0) as state:
			self.assertEqual(pp30_status.get_status(self.doc), "Submitted")
			state.return_value = 1
			self.assertEqual(pp30_status.get_status(self.doc), "Complete (Paid)")
			state.return_value = 2
			self.assertEqual(pp30_status.get_status(self.doc), "Submitted")
			self.doc.docstatus = 2
			self.assertEqual(pp30_status.get_status(self.doc), "Cancelled")
			self.doc.docstatus = 0
			self.assertEqual(pp30_status.get_status(self.doc), "Draft")

	def test_validate_completion_fields(self):
		"""Prevent clients from editing completion details outside the audited actions."""
		# Arrange: Simulate a form edit against the saved submitted filing.
		self.doc._doc_before_save = frappe.get_doc("PP30 Filing", self.doc.name)
		self.doc.completion_note = "Forged completion"
		with self.assertRaisesRegex(frappe.ValidationError, "Use the filing completion actions"):
			pp30_status.validate_completion_fields(self.doc)

	def test_completion_permission(self):
		"""Require submit permission for both completion and undo."""
		# Arrange: Stub permission failure without changing the session user.
		with patch(
			"frappe.model.document.Document.check_permission",
			side_effect=frappe.PermissionError("No submit permission"),
		):
			with self.assertRaisesRegex(frappe.PermissionError, "No submit permission"):
				pp30_status.complete_no_payment(self.doc.name, nowdate(), "Receipt")
			with self.assertRaisesRegex(frappe.PermissionError, "No submit permission"):
				pp30_status.undo_no_payment_completion(self.doc.name, "Error")
