import frappe

from erpnext_thailand_localization.thai_vat.service.pp30_status import update_status


def execute():
	for name in frappe.get_all("PP30 Filing", pluck="name"):
		update_status(frappe.get_doc("PP30 Filing", name))
