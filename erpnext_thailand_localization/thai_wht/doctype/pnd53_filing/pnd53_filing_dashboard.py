from frappe import _


def get_data():
	"""Show source WHT entries and the payment, as PP30 shows VAT entries and payment."""
	return {
		"fieldname": "name",
		"internal_links": {
			"Purchase WHT Entry": ["items", "purchase_withholding_tax_entry"],
			"Journal Entry": "payment_journal_entry",
		},
		"transactions": [
			{"label": _("Withholding Tax"), "items": ["Purchase WHT Entry"]},
			{"label": _("Payment"), "items": ["Journal Entry"]},
		],
	}
