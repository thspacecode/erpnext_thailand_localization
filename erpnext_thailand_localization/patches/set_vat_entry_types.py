import frappe


def execute():
	for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
		for entry in frappe.get_all(doctype, fields=["name", "voucher_type", "voucher_no"]):
			values = {
				"vat_entry_type": "Tax Invoice",
				"original_document_type": None,
				"original_document": None,
			}
			if entry.voucher_type in ("Sales Invoice", "Purchase Invoice"):
				source = frappe.db.get_value(
					entry.voucher_type,
					entry.voucher_no,
					[
						"custom_is_tax_adjustment_note",
						"custom_tax_adjustment_type",
						"custom_tax_adjustment_against",
					],
					as_dict=True,
				)
				if source and source.custom_is_tax_adjustment_note:
					values.update(
						vat_entry_type=source.custom_tax_adjustment_type,
						original_document_type=entry.voucher_type,
						original_document=source.custom_tax_adjustment_against,
					)
			frappe.db.set_value(doctype, entry.name, values, update_modified=False)
