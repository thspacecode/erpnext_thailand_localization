"""Move additional filing form amounts to the shared PP30 fields."""

import frappe


def execute():
	"""Preserve draft and submitted additional amounts without recalculating filings."""
	table = frappe.qb.DocType("PP30 Filing")
	columns = set(frappe.db.get_table_columns("PP30 Filing"))
	mapping = {
		"sales_amount": "sales_amount",
		"zero_rated_sales": "zero_rated_sales",
		"exempt_sales": "exempt_sales",
		"taxable_sales": "taxable_sales",
		"output_vat": "output_vat",
		"purchase_amount": "purchase_amount",
		"input_vat": "input_vat",
		"vat_payable": "vat_payable_before_credit",
		"excess_vat": "excess_vat_before_credit",
		"net_vat_payable": "vat_payable",
		"net_excess_vat": "excess_vat",
		"surcharge": "surcharge",
		"penalty": "penalty",
		"total_payable": "total_payable",
		"total_excess": "total_excess",
	}
	for old, new in mapping.items():
		legacy = "additional_form_" + old
		if legacy in columns:
			frappe.qb.update(table).set(table[new], table[legacy]).where(
				table.filing_type == "Additional Filing"
			).run()
