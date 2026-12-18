# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

from frappe import _


def get_data():
	return {
		"fieldname": "name",
		"internal_links": {
			"Sales VAT Entry": ["sales_entries", "vat_entry"],
			"Purchase VAT Entry": ["purchase_entries", "vat_entry"],
			"Journal Entry": "payment_journal_entry",
		},
		"transactions": [
			{"label": _("VAT Entry"), "items": ["Sales VAT Entry", "Purchase VAT Entry"]},
			{"label": _("Payment"), "items": ["Journal Entry"]},
		],
	}
