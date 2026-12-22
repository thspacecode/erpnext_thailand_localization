from unittest.mock import patch

import frappe

from erpnext_thailand_localization.erpnext_thailand_localization.extend.company.company import CompanyMixin
from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestCompanyTaxID(ERPNextThaiTestSuite):
	def test_validate(self):
		"""Validate optional Thai master IDs without applying Thai rules to foreign IDs."""
		# Arrange: Skip parent business rules to isolate the custom master validation.
		doc = CompanyMixin({"doctype": "Company", "country": "Thailand", "tax_id": "0105550000015"})
		with patch.object(DocumentMixin, "validate"):
			# Act and assert: Valid IDs pass, invalid Thai IDs fail, foreign IDs remain unchanged.
			doc.validate()
			doc.tax_id = "0105550000014"
			with self.assertRaisesRegex(frappe.ValidationError, "Tax ID: Invalid Tax ID checksum"):
				doc.validate()
			doc.country = "Singapore"
			doc.validate()
			doc.country = "Thailand"
			doc.tax_id = ""
			doc.validate()
