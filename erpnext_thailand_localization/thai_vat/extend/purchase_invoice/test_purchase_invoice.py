from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory


class TestPurchaseInvoiceVATMixin(TestCase):
	def test_create_purchase_vat_entry(self):
		"""Reject the manual action before any mutation when an app disables undue VAT."""
		# Arrange: An unsaved invoice is enough to test the early feature guard.
		invoice = PurchaseInvoiceFactory.build()
		with patch("frappe.get_hooks", return_value=[False, True]), patch("frappe.get_doc") as load:
			# Act and assert: A server call cannot bypass the disabled UI action.
			with self.assertRaisesRegex(frappe.ValidationError, "Purchase undue VAT is disabled"):
				invoice.create_purchase_vat_entry("VAT-1", "2026-12-01", "2026-12-01")
			load.assert_not_called()

	def test_set_vat_flags(self):
		"""Hide the undue action without unlocking existing recognized tax details."""
		# Arrange: Mock persisted Company/account and register lookups only.
		invoice = PurchaseInvoiceFactory.build(docstatus=1, taxes=[dict(account_head="Undue VAT")])
		with (
			patch("frappe.get_cached_value", return_value="Undue VAT"),
			patch("frappe.db.exists", return_value=False),
			patch("frappe.get_hooks") as hooks,
		):
			# Act and assert: Missing or false hooks allow the action; any true hook hides it.
			for values in ([], [False], [True], [False, True], [True, False]):
				with self.subTest(hooks=values):
					hooks.return_value = values
					invoice.set_vat_flags()
					self.assertEqual(invoice.get_onload("can_create_tax_invoice"), not any(values))
					self.assertFalse(invoice.get_onload("has_purchase_vat_entry"))
		with (
			patch("frappe.get_cached_value", return_value="Undue VAT"),
			patch("frappe.db.exists", return_value=True),
			patch("frappe.get_hooks", return_value=[True]),
		):
			invoice.set_vat_flags()
			self.assertTrue(invoice.get_onload("has_purchase_vat_entry"))
			self.assertFalse(invoice.get_onload("can_create_tax_invoice"))
