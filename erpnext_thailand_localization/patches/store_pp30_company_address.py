import frappe


def execute():
	frappe.reload_doc("thai_vat", "doctype", "pp30_filing")
	for name in frappe.get_all("PP30 Filing", pluck="name"):
		doc = frappe.get_doc("PP30 Filing", name)
		if doc.company_address_display:
			continue
		addresses = set()
		for table, doctype in (
			("purchase_entries", "Purchase VAT Entry"),
			("sales_entries", "Sales VAT Entry"),
		):
			if not frappe.db.has_column(doctype, "company_address_display"):
				continue
			entries = frappe.qb.DocType(doctype)
			names = [row.vat_entry for row in doc.get(table)]
			if names:
				rows = (
					frappe.qb.from_(entries)
					.select(entries.company_address_display)
					.where(entries.name.isin(names))
					.run()
				)
				addresses.update(row[0] for row in rows if row[0])
		if len(addresses) > 1:
			frappe.throw(f"Review conflicting stored company addresses on PP30 {name} before migration.")
		if addresses:
			address_display = addresses.pop()
		else:
			address = frappe.get_doc("Address", doc.company_tax_address)
			address_display = ", ".join(
				str(address.get(field))
				for field in ("address_line1", "address_line2", "city", "state", "pincode", "country")
				if address.get(field)
			)
		frappe.db.set_value(
			"PP30 Filing", name, "company_address_display", address_display, update_modified=False
		)
