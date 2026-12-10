import frappe
from frappe import _


def get_sales_dashboard_data(data: frappe._dict) -> frappe._dict:
	"""Link the sales register through its source invoice."""
	return add_vat_entry(data, "Sales")


def get_purchase_dashboard_data(data: frappe._dict) -> frappe._dict:
	"""Link the purchase register through its source invoice."""
	return add_vat_entry(data, "Purchase")


def add_vat_entry(data: frappe._dict, direction: str) -> frappe._dict:
	"""Keep existing connections and add one VAT link to the Tax section."""
	doctype = f"{direction} VAT Entry"
	data.setdefault("non_standard_fieldnames", {})[doctype] = "voucher_no"
	data.setdefault("dynamic_links", {})["voucher_no"] = [f"{direction} Invoice", "voucher_type"]
	for group in data.setdefault("transactions", []):
		if group.get("label") == _("Tax"):
			if doctype not in group["items"]:
				group["items"].append(doctype)
			break
	else:
		data["transactions"].append({"label": _("Tax"), "items": [doctype]})
	return data
