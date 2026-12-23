import frappe
from frappe import _
from frappe.utils import add_months, getdate, nowdate


@frappe.whitelist()
def get_defaults(company: str | None = None) -> dict:
	"""Return new-filing defaults and readable primary Company address details."""
	frappe.has_permission("PP30 Filing", "create", throw=True)
	previous = getdate(add_months(nowdate(), -1))
	values = frappe._dict(
		tax_year=str(previous.year + 543),
		tax_month=f"{previous.month:02}",
		filing_date=nowdate(),
	)
	if not company and frappe.db.count("Company") == 1:
		companies = frappe.get_list("Company", pluck="name", limit_page_length=2)
		company = companies[0] if len(companies) == 1 else None
	if not company:
		return values
	doc = frappe.get_doc("Company", company)
	doc.check_permission("read")
	values.update(company=company, taxpayer_name=doc.company_name, tax_id=doc.tax_id)
	addresses = frappe.qb.get_query(
		"Address",
		fields=["name", "custom_branch_code"],
		filters={
			"is_primary_address": 1,
			"disabled": 0,
			"links.link_doctype": "Company",
			"links.link_name": company,
		},
		distinct=True,
		ignore_permissions=False,
	).run(as_dict=True)
	if len(addresses) == 1:
		values.update(company_tax_address=addresses[0].name, branch_no=addresses[0].custom_branch_code)
	return values


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_entries(
	doctype: str,
	txt: str,
	searchfield: str,
	start: int,
	page_len: int,
	filters: dict | str,
	as_dict: bool = False,
) -> list:
	"""List readable, unfiled entries within Company and user-selected invoice-date limits."""
	if doctype not in ("Purchase VAT Entry", "Sales VAT Entry"):
		frappe.throw(_("Select Purchase or Sales VAT Entries."))
	frappe.has_permission("PP30 Filing", "create", throw=True)
	filters = frappe._dict(frappe.parse_json(filters) or {})
	company = frappe.get_doc("Company", filters.company)
	company.check_permission("read")
	address = frappe.get_doc("Address", filters.company_tax_address)
	address.check_permission("read")
	if address.disabled or not any(
		row.link_doctype == "Company" and row.link_name == company.name for row in address.links
	):
		frappe.throw(_("Company Tax Address must belong to the selected Company."))
	conditions = {
		"company": company.name,
		"company_tax_address": address.name,
		"docstatus": 1,
		"name": ["like", f"%{txt}%"],
	}
	if doctype == "Purchase VAT Entry":
		conditions["non_deductible"] = 0
	if filters.get("invoice_range"):
		conditions["tax_invoice_date"] = ["between", filters.invoice_range]
	if filters.get("party"):
		conditions["party"] = filters.party
	entry = frappe.qb.DocType(doctype)
	child = frappe.qb.DocType(
		"PP30 Purchase Entry" if doctype == "Purchase VAT Entry" else "PP30 Sales Entry"
	)
	filing = frappe.qb.DocType("PP30 Filing")
	filed = (
		frappe.qb.from_(child)
		.join(filing)
		.on(child.parent == filing.name)
		.select(child.vat_entry)
		.where((filing.docstatus == 1) & (child.parenttype == "PP30 Filing"))
	)
	query = frappe.qb.get_query(
		doctype,
		fields=["name", "tax_invoice_date", "party", "tax_base", "tax_amount"],
		filters=conditions,
		order_by="tax_invoice_date, name",
		limit=page_len,
		offset=start,
		ignore_permissions=False,
	)
	query = query.where(entry.name.notin(filed))
	return query.run(as_dict=as_dict)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_removal_entries(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict
) -> list:
	"""Search readable VAT sources present in the selected original regular filing."""
	if doctype not in ("Sales VAT Entry", "Purchase VAT Entry"):
		frappe.throw(_("Select a Sales or Purchase VAT Entry."))
	if not filters.get("original_filing"):
		return []
	prior = frappe.get_doc("PP30 Filing", filters["original_filing"])
	prior.check_permission("read")
	if prior.docstatus != 1 or prior.filing_type != "Regular Filing":
		frappe.throw(_("Original Filing must be a submitted regular filing."))
	table = prior.sales_entries if doctype == "Sales VAT Entry" else prior.purchase_entries
	names = [row.vat_entry for row in table]
	if not names:
		return []
	return [
		[name]
		for name in frappe.get_list(
			doctype,
			filters={"name": ["in", names], "docstatus": 1},
			or_filters={"name": ["like", f"%{txt}%"]},
			pluck="name",
			order_by="name",
			start=start,
			page_length=page_len,
		)
	]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_addition_entries(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | str
) -> list:
	"""Offer readable submitted sources absent from all submitted PP30 filings."""
	if doctype not in ("Sales VAT Entry", "Purchase VAT Entry"):
		frappe.throw(_("Select a Sales or Purchase VAT Entry."))
	frappe.has_permission("PP30 Filing", "create", throw=True)
	filters = frappe._dict(frappe.parse_json(filters) or {})
	if not filters.company:
		return []
	conditions = {"company": filters.company, "docstatus": 1, "name": ["like", f"%{txt}%"]}
	if filters.company_tax_address:
		conditions["company_tax_address"] = filters.company_tax_address
	entry = frappe.qb.DocType(doctype)
	child = frappe.qb.DocType("PP30 Sales Entry" if doctype == "Sales VAT Entry" else "PP30 Purchase Entry")
	filing = frappe.qb.DocType("PP30 Filing")
	adjustment = frappe.qb.DocType("PP30 Adjustment")
	filed = (
		frappe.qb.from_(child)
		.join(filing)
		.on(child.parent == filing.name)
		.select(child.vat_entry)
		.where((filing.docstatus == 1) & (child.parenttype == "PP30 Filing"))
	)
	adjusted = (
		frappe.qb.from_(adjustment)
		.join(filing)
		.on(adjustment.parent == filing.name)
		.select(adjustment.source_name)
		.where(
			(filing.docstatus == 1)
			& (adjustment.parenttype == "PP30 Filing")
			& (adjustment.source_doctype == doctype)
		)
	)
	query = frappe.qb.get_query(
		doctype,
		fields=["name"],
		filters=conditions,
		order_by="name",
		limit=page_len,
		offset=start,
		ignore_permissions=False,
	)
	return query.where(entry.name.notin(filed) & entry.name.notin(adjusted)).run()
