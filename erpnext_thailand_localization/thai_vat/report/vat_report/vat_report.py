import frappe
from frappe import _
from frappe.utils import flt, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filing = apply_pp30_filters(filters)
	validate_filters(filters)
	doctype = f"{filters.vat_type} VAT Entry"
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("You are not permitted to read VAT entries."), frappe.PermissionError)
	company = frappe.get_doc("Company", filters.company)
	company.check_permission("read")
	if company.default_currency != "THB":
		frappe.throw(_("VAT reporting requires Company currency THB."))

	conditions = {
		"company": filters.company,
		"docstatus": 1,
	}
	if filing:
		table = "purchase_entries" if filters.vat_type == "Purchase" else "sales_entries"
		conditions["name"] = ["in", [row.vat_entry for row in filing.get(table) or []]]

	else:
		conditions["tax_invoice_date" if filters.vat_type == "Purchase" else "report_date"] = [
			"between",
			[filters.from_date, filters.to_date],
		]

	summary = [
		{"label": _("Company"), "value": company.company_name, "datatype": "Data"},
		{"label": _("Tax ID"), "value": company.tax_id or "", "datatype": "Data"},
	]
	if filters.company_tax_address:
		address = frappe.get_doc("Address", filters.company_tax_address)
		address.check_permission("read")
		if not any(
			link.link_doctype == "Company" and link.link_name == company.name for link in address.links
		):
			frappe.throw(_("Company Tax Address must belong to the selected Company."))
		conditions["company_tax_address"] = address.name
		summary.extend(
			[
				{"label": _("Establishment"), "value": address.address_title, "datatype": "Data"},
				{
					"label": _("Branch Code"),
					"value": address.get("custom_branch_code") or "",
					"datatype": "Data",
				},
			]
		)

	rows = frappe.qb.get_query(
		doctype,
		fields=[
			"name",
			"tax_invoice_date",
			"tax_invoice_number",
			"party_name",
			"tax_id",
			"branch_code",
			"tax_base",
			"tax_amount",
			"company_currency",
			"posting_date" if filters.vat_type == "Purchase" else "report_date",
			"company_tax_address",
			"voucher_type",
			"voucher_no",
			"remarks",
		],
		filters=conditions,
		order_by="tax_invoice_date asc, tax_invoice_number asc, name asc",
		ignore_permissions=False,
	).run(as_dict=True)
	set_category_bases(rows, doctype)
	for index, row in enumerate(rows, 1):
		row.update(sequence=index, entry_type=doctype)
		branch = row.branch_code
		row.head_office = "✓" if branch and branch.isdigit() and int(branch) == 0 else ""
		row.branch = branch if branch and not row.head_office else ""

	summary.extend(
		[
			{
				"label": _("VAT Base"),
				"value": sum(row.tax_base for row in rows),
				"datatype": "Currency",
				"currency": "THB",
			},
			{
				"label": _("VAT Amount"),
				"value": sum(row.tax_amount for row in rows),
				"datatype": "Currency",
				"currency": "THB",
			},
		]
	)
	return get_columns(filters.vat_type), rows, None, None, summary


def apply_pp30_filters(filters):
	if not filters.get("pp30_filing"):
		return
	filing = frappe.get_doc("PP30 Filing", filters.pp30_filing)
	filing.check_permission("read")
	filters.company = filing.company
	if filing.get("combined_filing"):
		if filters.get("company_tax_address") and filters.company_tax_address not in {
			row.company_tax_address for row in filing.branches
		}:
			frappe.throw(_("Select an establishment included in this PP30 filing."))
	else:
		filters.company_tax_address = filing.company_tax_address
	filters.from_date, filters.to_date = filing.get_period()
	return filing


def set_category_bases(rows, doctype):
	entries = {row.name: row for row in rows}
	for row in rows:
		row.update(vat_regular=0, vat_zero=0, vat_exempt=0)
	if not entries:
		return
	detail = frappe.qb.DocType("VAT Entry Detail")
	details = (
		frappe.qb.from_(detail)
		.select(detail.parent, detail.vat_category, detail.tax_base)
		.where(detail.parent.isin(list(entries)))
		.where(detail.parenttype == doctype)
		.where(detail.parentfield == "vat_details")
	).run(as_dict=True)
	fields = {"Taxable": "vat_regular", "Zero Rated": "vat_zero", "Exempt": "vat_exempt"}
	for item in details:
		field = fields[item.vat_category]
		entries[item.parent][field] += flt(item.tax_base)


def validate_filters(filters):
	for field in ("company", "vat_type", "from_date", "to_date"):
		if not filters.get(field):
			frappe.throw(_("Company, VAT Type, From Date and To Date are required."))
	if filters.vat_type not in ("Purchase", "Sales"):
		frappe.throw(_("VAT Type must be Purchase or Sales."))
	filters.from_date = getdate(filters.from_date)
	filters.to_date = getdate(filters.to_date)
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date must not be after To Date."))


def get_columns(vat_type):
	return [
		{"fieldname": "sequence", "label": _("No."), "fieldtype": "Int", "width": 60},
		{"fieldname": "tax_invoice_date", "label": _("Tax Invoice Date"), "fieldtype": "Date", "width": 120},
		{
			"fieldname": "tax_invoice_number",
			"label": _("Tax Invoice Number"),
			"fieldtype": "Data",
			"width": 160,
		},
		{
			"fieldname": "party_name",
			"label": _("Supplier") if vat_type == "Purchase" else _("Customer"),
			"fieldtype": "Data",
			"width": 220,
		},
		{"fieldname": "tax_id", "label": _("Tax ID"), "fieldtype": "Data", "width": 150},
		{"fieldname": "head_office", "label": _("Head Office"), "fieldtype": "Data", "width": 90},
		{"fieldname": "branch", "label": _("Branch"), "fieldtype": "Data", "width": 90},
		{
			"fieldname": "tax_base",
			"label": _("VAT Base"),
			"fieldtype": "Currency",
			"options": "company_currency",
			"width": 160,
		},
		{
			"fieldname": "vat_regular",
			"label": _("VAT Base (Regular)"),
			"fieldtype": "Currency",
			"options": "company_currency",
			"width": 140,
		},
		{
			"fieldname": "vat_zero",
			"label": _("VAT Base (0%)"),
			"fieldtype": "Currency",
			"options": "company_currency",
			"width": 140,
		},
		{
			"fieldname": "vat_exempt",
			"label": _("VAT Base (Exempt)"),
			"fieldtype": "Currency",
			"options": "company_currency",
			"width": 140,
		},
		{
			"fieldname": "tax_amount",
			"label": _("VAT Amount"),
			"fieldtype": "Currency",
			"options": "company_currency",
			"width": 140,
		},
		{
			"fieldname": "posting_date" if vat_type == "Purchase" else "report_date",
			"label": _("Posting Date") if vat_type == "Purchase" else _("Report Date"),
			"fieldtype": "Date",
			"width": 120,
		},
		{
			"fieldname": "company_tax_address",
			"label": _("Company Tax Address"),
			"fieldtype": "Link",
			"options": "Address",
			"width": 180,
		},
		{
			"fieldname": "name",
			"label": _("VAT Entry"),
			"fieldtype": "Dynamic Link",
			"options": "entry_type",
			"width": 180,
		},
		{"fieldname": "entry_type", "label": _("Entry Type"), "fieldtype": "Data", "hidden": 1},
		{
			"fieldname": "voucher_type",
			"label": _("Source Document Type"),
			"fieldtype": "Link",
			"options": "DocType",
			"hidden": 1,
		},
		{
			"fieldname": "voucher_no",
			"label": _("Source Document"),
			"fieldtype": "Dynamic Link",
			"options": "voucher_type",
			"width": 180,
		},
		{"fieldname": "remarks", "label": _("Remarks"), "fieldtype": "Data", "width": 180},
		{
			"fieldname": "company_currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
