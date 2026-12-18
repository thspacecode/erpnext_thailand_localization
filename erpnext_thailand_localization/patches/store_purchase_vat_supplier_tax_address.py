"""Copy existing invoice supplier addresses without changing historical VAT amounts."""

import frappe


def execute():
	entries = frappe.get_all(
		"Purchase VAT Entry",
		filters={"voucher_type": "Purchase Invoice", "supplier_tax_address": ["is", "not set"]},
		fields=["name", "voucher_no"],
	)
	for entry in entries:
		address = frappe.db.get_value("Purchase Invoice", entry.voucher_no, "supplier_address")
		if address:
			frappe.db.set_value(
				"Purchase VAT Entry", entry.name, "supplier_tax_address", address, update_modified=False
			)
