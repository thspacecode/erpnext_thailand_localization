import frappe
from frappe import _
from frappe.tests import UnitTestCase

from erpnext_thailand_localization.thai_vat.invoice_dashboard import (
	get_purchase_dashboard_data,
	get_sales_dashboard_data,
)


class TestInvoiceDashboard(UnitTestCase):
	def test_add_vat_entry(self):
		"""Preserve invoice connections and add a unique dynamically filtered VAT link."""
		for direction, handler in (
			("Sales", get_sales_dashboard_data),
			("Purchase", get_purchase_dashboard_data),
		):
			with self.subTest(direction=direction):
				# Arrange: Model existing payment and tax connections from other apps.
				data = frappe._dict(
					non_standard_fieldnames={"Payment Entry": "reference_name"},
					transactions=[
						{"label": _("Payment"), "items": ["Payment Entry"]},
						{"label": _("Tax"), "items": ["Sales WHT Entry"]},
					],
				)
				# Act: Repeated composition must not duplicate the link or section.
				self.assertIs(handler(data), data)
				handler(data)
				self.assertEqual(data.transactions[0]["items"], ["Payment Entry"])
				self.assertEqual(data.transactions[1]["items"], ["Sales WHT Entry", f"{direction} VAT Entry"])
				self.assertEqual(len(data.transactions), 2)
				self.assertEqual(data.non_standard_fieldnames[f"{direction} VAT Entry"], "voucher_no")
				self.assertEqual(data.non_standard_fieldnames["Payment Entry"], "reference_name")
				self.assertEqual(data.dynamic_links["voucher_no"], [f"{direction} Invoice", "voucher_type"])
				# Assert: A dashboard without a Tax section gets one.
				empty = handler(frappe._dict())
				self.assertEqual(
					empty.transactions, [{"label": _("Tax"), "items": [f"{direction} VAT Entry"]}]
				)
