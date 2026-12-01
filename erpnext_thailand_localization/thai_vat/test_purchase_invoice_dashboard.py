import frappe
from frappe import _
from frappe.tests import UnitTestCase

from erpnext_thailand_localization.thai_vat.purchase_invoice_dashboard import get_dashboard_data


class TestPurchaseInvoiceDashboard(UnitTestCase):
	def test_get_dashboard_data(self):
		"""Add the Tax link without replacing existing dashboard sections or filters."""
		# Arrange: Preserve another section and its link configuration.
		data = frappe._dict(
			fieldname="purchase_invoice",
			non_standard_fieldnames={"Payment Entry": "reference_name"},
			dynamic_links={"reference_name": ["Purchase Invoice", "reference_doctype"]},
			transactions=[{"label": _("Payment"), "items": ["Payment Entry"]}],
		)

		# Act: Extend the existing dashboard.
		result = get_dashboard_data(data)

		# Assert: Keep existing links and scope VAT entries by number and source type.
		self.assertIs(result, data)
		self.assertEqual(result.fieldname, "purchase_invoice")
		self.assertEqual(
			result.non_standard_fieldnames,
			{"Payment Entry": "reference_name", "Purchase VAT Entry": "voucher_no"},
		)
		self.assertEqual(
			result.dynamic_links,
			{
				"reference_name": ["Purchase Invoice", "reference_doctype"],
				"voucher_no": ["Purchase Invoice", "voucher_type"],
			},
		)
		self.assertEqual(
			result.transactions,
			[
				{"label": _("Payment"), "items": ["Payment Entry"]},
				{"label": _("Tax"), "items": ["Purchase VAT Entry"]},
			],
		)
