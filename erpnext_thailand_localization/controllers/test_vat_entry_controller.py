from unittest import TestCase

import frappe


class TestVATEntryController(TestCase):
	def test_party_type(self):
		"""Derive the VAT party type from the concrete controller direction."""
		# Arrange: Build both entry types without inserting business records.
		sales = frappe.get_doc({"doctype": "Sales VAT Entry"})
		purchase = frappe.get_doc({"doctype": "Purchase VAT Entry"})

		# Act and assert: Each direction selects its matching party type.
		self.assertEqual(sales.party_type, "Customer")
		self.assertEqual(purchase.party_type, "Supplier")
