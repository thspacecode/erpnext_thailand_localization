from unittest.mock import MagicMock, patch

import frappe

from erpnext_thailand_localization.patches.store_pp30_company_address import execute
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestStorePP30CompanyAddress(ERPNextThaiTestSuite):
	def test_execute(self):
		"""Copy the legacy register address once, without changing submitted filing details."""
		# Arrange: Model a legacy submitted filing and its stored VAT Entry address.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			name="PP30-OLD",
			docstatus=1,
			company_tax_address="Office",
			purchase_entries=[dict(vat_entry="VAT-OLD")],
		)
		query = MagicMock()
		query.select.return_value.where.return_value.run.return_value = [("Historical Road",)]
		with (
			patch("frappe.reload_doc"),
			patch("frappe.get_all", return_value=[doc.name]),
			patch("frappe.get_doc", return_value=doc),
			patch("frappe.db.has_column", return_value=True),
			patch("frappe.qb.from_", return_value=query),
			patch("frappe.db.set_value") as save,
		):
			# Act and assert: Backfill only the new address field, then skip an existing snapshot.
			execute()
			save.assert_called_once_with(
				"PP30 Filing", "PP30-OLD", "company_address_display", "Historical Road", update_modified=False
			)
			doc.company_address_display = "Historical Road"
			save.reset_mock()
			execute()
			save.assert_not_called()
			# Conflicting historical headers require review, not an arbitrary choice.
			doc.company_address_display = None
			query.select.return_value.where.return_value.run.return_value = [("Road A",), ("Road B",)]
			with self.assertRaisesRegex(frappe.ValidationError, "conflicting stored company addresses"):
				execute()
			save.assert_not_called()
