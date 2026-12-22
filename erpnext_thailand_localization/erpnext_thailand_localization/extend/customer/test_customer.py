from unittest.mock import patch

import frappe

from erpnext_thailand_localization.erpnext_thailand_localization.extend.customer.customer import CustomerMixin
from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestCustomerTaxID(ERPNextThaiTestSuite):
	def test_validate(self):
		"""Check optional Tax IDs only when the Thai withholding tax category is set."""
		# Arrange: Isolate the custom rule from parent validation and linked records.
		doc = CustomerMixin(
			{
				"doctype": "Customer",
				"country": "Singapore",
				"custom_thai_withholding_tax_category": "Individual",
				"tax_id": "0105550000015",
			}
		)
		with patch.object(DocumentMixin, "validate"):
			# Act and assert: Category enables the check even outside Thailand.
			doc.validate()
			doc.tax_id = "0105550000014"
			with self.assertRaisesRegex(frappe.ValidationError, "Tax ID: Invalid Tax ID checksum"):
				doc.validate()
			doc.tax_id = "123"
			with self.assertRaisesRegex(frappe.ValidationError, "Tax ID must contain exactly 13 digits"):
				doc.validate()
			# Without a category, country does not enable the check.
			doc.custom_thai_withholding_tax_category = ""
			doc.country = "Thailand"
			doc.validate()
			doc.custom_thai_withholding_tax_category = "Individual"
			doc.tax_id = ""
			doc.validate()
