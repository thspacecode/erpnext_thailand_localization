import unittest
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_wht.service import pnd_ledger, pnd_payment


class TestPNDLedger(unittest.TestCase):
	def test_get_gl_entries(self):
		"""Build balanced direct filing GL for both forms, including surcharge."""
		for doctype in ("PND3 Filing", "PND53 Filing"):
			with self.subTest(doctype=doctype):
				# Arrange: Isolate GL construction from master data and ERPNext posting.
				filing = frappe._dict(
					doctype=doctype,
					name="TEST",
					company="Test Company",
					currency="THB",
					filed_date="2026-12-22",
					total_tax_amount=30,
					surcharge_amount=5,
					grand_total=35,
					surcharge_account="Surcharge",
				)
				company = frappe._dict(
					default_currency="THB",
					cost_center="Main",
					custom_purchase_withholding_tax_pnd3_account="PND3",
					custom_purchase_withholding_tax_pnd53_account="PND53",
				)
				with (
					patch.object(frappe, "get_doc", return_value=company),
					patch.object(pnd_ledger, "validate_account"),
					patch.object(pnd_ledger, "get_revenue_department", return_value="Revenue Department"),
					patch.object(pnd_ledger, "get_party_account", return_value="Creditors"),
				):
					# Act and assert: Debit WHT and expense; credit Supplier payable.
					rows = pnd_ledger.get_gl_entries(filing)
					self.assertEqual(
						[row.account for row in rows],
						["PND3" if doctype == "PND3 Filing" else "PND53", "Creditors", "Surcharge"],
					)
					self.assertEqual([row.debit for row in rows], [30, 0, 5])
					self.assertEqual([row.credit for row in rows], [0, 35, 0])
					self.assertEqual(rows[1].party, "Revenue Department")
					self.assertEqual(rows[1].voucher_type, doctype)
					filing.grand_total = 34
					with self.assertRaisesRegex(frappe.ValidationError, "Grand Total must equal"):
						pnd_ledger.get_gl_entries(filing)

	def test_post_and_cancel_gl_entries(self):
		"""Delegate posting and reversal to ERPNext without testing real persistence."""
		filing = frappe._dict(doctype="PND3 Filing", name="TEST")
		with (
			patch.object(frappe.db, "exists", return_value=False),
			patch.object(pnd_ledger, "get_gl_entries", return_value=[{"account": "Test"}]),
			patch.object(pnd_ledger, "make_gl_entries") as post,
		):
			pnd_ledger.post_gl_entries(filing)
			post.assert_called_once_with([{"account": "Test"}], merge_entries=True)
		with (
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(pnd_ledger, "make_reverse_gl_entries") as reverse,
		):
			pnd_ledger.cancel_gl_entries(filing)
			reverse.assert_called_once_with(voucher_type="PND3 Filing", voucher_no="TEST")

	def test_get_liability_voucher(self):
		"""Payments use the filing voucher when direct GL exists."""
		filing = frappe._dict(doctype="PND53 Filing", name="TEST")
		with patch.object(frappe.db, "exists", return_value=True):
			self.assertEqual(
				pnd_payment.get_liability_voucher(filing),
				{"voucher_type": "PND53 Filing", "voucher_no": "TEST"},
			)
