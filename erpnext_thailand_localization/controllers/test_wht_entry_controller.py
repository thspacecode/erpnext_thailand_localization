from unittest import TestCase

import frappe


class TestWHTEntryController(TestCase):
	def test_party_type(self):
		"""Derive the WHT party type from the concrete controller direction."""
		# Arrange: Build both entry types without inserting business records.
		sales = frappe.get_doc({"doctype": "Sales WHT Entry"})
		purchase = frappe.get_doc({"doctype": "Purchase WHT Entry"})

		# Act and assert: Each direction selects its matching party type.
		self.assertEqual(sales.party_type, "Customer")
		self.assertEqual(purchase.party_type, "Supplier")

	def test_party_field(self):
		"""Select the party field used by WHT validation for each direction."""
		# Arrange: Build both entry types without inserting business records.
		sales = frappe.get_doc({"doctype": "Sales WHT Entry"})
		purchase = frappe.get_doc({"doctype": "Purchase WHT Entry"})

		# Act and assert: Validation reads the matching customer or supplier.
		self.assertEqual(sales.party_field, "customer")
		self.assertEqual(purchase.party_field, "supplier")

	def test_address_field(self):
		"""Select the address field for the direction's party."""
		# Arrange: Build both entry types without inserting business records.
		sales = frappe.get_doc({"doctype": "Sales WHT Entry"})
		purchase = frappe.get_doc({"doctype": "Purchase WHT Entry"})

		# Act and assert: Address validation uses the matching party address.
		self.assertEqual(sales.address_field, "customer_address")
		self.assertEqual(purchase.address_field, "supplier_address")

	def test_payment_type(self):
		"""Match WHT entries to incoming sales or outgoing purchase payments."""
		# Arrange: Build both entry types without inserting business records.
		sales = frappe.get_doc({"doctype": "Sales WHT Entry"})
		purchase = frappe.get_doc({"doctype": "Purchase WHT Entry"})

		# Act and assert: Deduction validation requires the matching payment type.
		self.assertEqual(sales.payment_type, "Receive")
		self.assertEqual(purchase.payment_type, "Pay")
