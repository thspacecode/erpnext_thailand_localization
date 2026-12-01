import frappe
from frappe import _


def get_dashboard_data(data: frappe._dict) -> frappe._dict:
	"""Add purchase VAT entries linked to this source invoice."""
	data.setdefault("non_standard_fieldnames", {})["Purchase VAT Entry"] = "voucher_no"
	data.setdefault("dynamic_links", {})["voucher_no"] = ["Purchase Invoice", "voucher_type"]
	data.setdefault("transactions", []).append({"label": _("Tax"), "items": ["Purchase VAT Entry"]})
	return data
