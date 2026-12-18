import frappe

from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.adjustment_reference import validate_reference


class TestAdjustmentReference(ERPNextThaiTestSuite):
	def test_validate_reference(self):
		"""Allow general references but reject incomplete pairs and company mismatches."""
		# Arrange: A reference outside the VAT DocTypes proves there is no allowlist.
		journal = frappe.get_doc(
			doctype="Journal Entry",
			company="Dunder Mifflin",
			custom_adjustment_reference_doctype="Supplier",
			custom_adjustment_reference_document="Hammermill Paper Company",
		)
		# Act and assert: A readable non-company master is a valid general reference.
		validate_reference(journal)
		journal.custom_adjustment_reference_document = None
		with self.assertRaisesRegex(frappe.ValidationError, "Set both Adjustment Reference"):
			validate_reference(journal)
		journal.custom_adjustment_reference_document = "Hammermill Paper Company"
		journal.custom_adjustment_reference_doctype = None
		with self.assertRaisesRegex(frappe.ValidationError, "Set both Adjustment Reference"):
			validate_reference(journal)
		# Arrange: Reuse an existing account with its Company field.
		journal.custom_adjustment_reference_doctype = "Account"
		journal.custom_adjustment_reference_document = "Input VAT - DM"
		validate_reference(journal)
		journal.company = "Other Company"
		with self.assertRaisesRegex(frappe.ValidationError, "must belong to the Journal Entry Company"):
			validate_reference(journal)
