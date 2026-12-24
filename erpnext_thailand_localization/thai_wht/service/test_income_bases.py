import unittest
from unittest.mock import Mock

import frappe

from erpnext_thailand_localization.thai_wht.service.withholding_tax import get_reference_income_bases


class TestIncomeBases(unittest.TestCase):
	def test_get_reference_income_bases(self):
		"""Preserve default bases and accept only mappings to the source's own items."""
		source = frappe._dict(items=[frappe._dict(name="item-1", base_net_amount=100)])
		self.assertEqual(get_reference_income_bases(source), {})
		source.get_withholding_tax_income_bases = Mock(return_value={"item-1": 75})
		self.assertEqual(get_reference_income_bases(source), {"item-1": 75})
		source.get_withholding_tax_income_bases.return_value = []
		with self.assertRaisesRegex(frappe.ValidationError, "item-to-amount mapping"):
			get_reference_income_bases(source)
		source.get_withholding_tax_income_bases.return_value = {"foreign-item": 75}
		with self.assertRaisesRegex(frappe.ValidationError, "source document items"):
			get_reference_income_bases(source)
