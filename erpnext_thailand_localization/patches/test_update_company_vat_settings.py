from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from erpnext_thailand_localization.patches.update_company_vat_settings import remove_default_template


class TestCompanyVATMigration(TestCase):
	def test_remove_default_template(self):
		"""Preserve a legacy default once before removing its Custom Field."""
		fieldname = "default_undue_sales_value_added_tax_template"
		templates = "custom_undue_sales_value_added_tax_templates"
		for existing in (False, True):
			with self.subTest(existing=existing):
				# Arrange: Mock Company persistence, not the real database migration.
				company = Mock()
				company.get.side_effect = {
					fieldname: "Thai Undue VAT",
					templates: [frappe._dict(tax_template="Thai Undue VAT")] if existing else [],
				}.get
				with (
					patch("frappe.db.exists", return_value=f"Company-{fieldname}"),
					patch("frappe.get_all", return_value=["Company"]),
					patch("frappe.get_doc", return_value=company),
					patch("frappe.delete_doc") as delete,
				):
					# Act: Keep the old choice in the table and remove the default field.
					remove_default_template("sales", templates)

					# Assert: Do not add a duplicate or save an unchanged Company.
					if existing:
						company.append.assert_not_called()
						company.save.assert_not_called()
					else:
						company.append.assert_called_once_with(templates, {"tax_template": "Thai Undue VAT"})
						company.save.assert_called_once_with()
					delete.assert_called_once_with("Custom Field", f"Company-{fieldname}")
