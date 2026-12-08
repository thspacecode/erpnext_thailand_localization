from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.patches.prefix_custom_fields import execute, update_references


class TestPrefixCustomFields(TestCase):
	def test_execute(self):
		"""Use Frappe's column rename and skip fields that already have the prefix."""
		# Arrange: Mock persistence; this does not prove database value preservation.
		fields = [
			frappe._dict(name="Address-branch_code", dt="Address", fieldname="branch_code"),
			frappe._dict(name="Address-custom_existing", dt="Address", fieldname="custom_existing"),
		]
		with (
			patch("frappe.get_all", return_value=fields),
			patch("erpnext_thailand_localization.patches.prefix_custom_fields.rename_fieldname") as rename,
			patch("frappe.rename_doc") as rename_doc,
			patch("erpnext_thailand_localization.patches.prefix_custom_fields.update_references") as update,
			patch("frappe.clear_cache"),
		):
			# Act and assert: Rename once and update references only for that field.
			execute()
			rename.assert_called_once_with("Address-branch_code", "custom_branch_code")
			rename_doc.assert_called_once_with(
				"Custom Field", "Address-branch_code", "Address-custom_branch_code", force=True
			)
			update.assert_called_once_with("Address", "branch_code", "custom_branch_code")

	def test_update_references(self):
		"""Replace complete field tokens without adding a second prefix."""
		# Arrange: Use an unsaved field with an expression and an existing prefixed token.
		field = frappe.get_doc(
			doctype="Custom Field",
			dt="Company",
			fieldname="custom_example",
			depends_on="eval:doc.enable_sales_withholding_tax && doc.custom_enable_sales_withholding_tax",
		)
		with (
			patch("frappe.get_all", return_value=["field"]),
			patch("frappe.get_doc", return_value=field),
			patch.object(field, "save") as save,
		):
			# Act and assert: Keep both references valid and persist the changed expression.
			update_references(
				"Company", "enable_sales_withholding_tax", "custom_enable_sales_withholding_tax"
			)
			self.assertEqual(
				field.depends_on,
				"eval:doc.custom_enable_sales_withholding_tax && doc.custom_enable_sales_withholding_tax",
			)
			save.assert_called_once_with()
