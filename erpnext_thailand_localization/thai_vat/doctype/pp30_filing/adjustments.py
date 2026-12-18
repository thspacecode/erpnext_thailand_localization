"""Store correction evidence without applying unverified tax-form or posting rules."""

from decimal import Decimal, InvalidOperation

import frappe
from frappe import _

AMOUNTS = ("tax_base", "vat", "claimable_vat")


def amount(value):
	"""Accept finite signed correction amounts at currency precision."""
	try:
		value = Decimal(str(value or 0))
		if not value.is_finite():
			raise InvalidOperation
		return value.quantize(Decimal("0.01"))
	except (InvalidOperation, ValueError):
		frappe.throw(_("Adjustment amounts must be finite numbers."))


def get_category_amounts(entry, claim=None):
	"""Group sales by category; keep purchases and their filed claim as one total."""
	if entry.get("doctype") == "Purchase VAT Entry":
		return {
			"": {
				"tax_base": sum((amount(d.tax_base) for d in entry.vat_details), Decimal(0)),
				"vat": sum((amount(d.tax_amount) for d in entry.vat_details), Decimal(0)),
				"claimable_vat": amount(claim),
			}
		}
	categories = {}
	for detail in entry.vat_details:
		values = categories.setdefault(detail.vat_category, dict(tax_base=0, vat=0, claimable_vat=0))
		values["tax_base"] += amount(detail.tax_base)
		values["vat"] += amount(detail.tax_amount)
	if claim is not None:
		total = sum((values["vat"] for values in categories.values()), Decimal(0))
		remaining = amount(claim)
		items = list(categories.values())
		for index, values in enumerate(items):
			allocated = (
				remaining
				if index == len(items) - 1
				else amount(amount(claim) * values["vat"] / total)
				if total
				else Decimal(0)
			)
			values["claimable_vat"] = allocated
			remaining -= allocated
	return categories


def get_filed_category_amounts(entry, filed_row, direction):
	"""Read only the submitted source linked by the original filing row."""
	entry.check_permission("read")
	if entry.docstatus != 1 or entry.name != filed_row.vat_entry:
		frappe.throw(_("Previously filed VAT Entry must remain submitted and match the filed row."))
	return get_category_amounts(entry, filed_row.claimable_vat if direction == "Purchase" else None)


def validate_context(doc, prior):
	"""Require a submitted filing in the same taxpayer period and establishment scope."""
	prior.check_permission("read")
	fields = ("company", "tax_year", "tax_month", "company_tax_address", "combined_filing")
	if prior.docstatus != 1 or any(prior.get(key) != doc.get(key) for key in fields):
		frappe.throw(
			_("Referenced filing must be submitted and match the Company, period and establishment.")
		)
	if doc.combined_filing and {r.company_tax_address for r in doc.branches} != {
		r.company_tax_address for r in prior.branches
	}:
		frappe.throw(_("Referenced filing must have the same combined establishments."))


def validate_adjustments(doc):
	"""Validate evidence, load prior filed amounts and calculate signed deltas."""
	if doc.sales_entries or doc.purchase_entries:
		frappe.throw(_("Additional filings must use Adjustments, not regular VAT entry tables."))
	if not doc.original_filing:
		frappe.throw(_("Select Original Filing for an additional filing."))
	original = frappe.get_doc("PP30 Filing", doc.original_filing, for_update=True)
	validate_context(doc, original)
	if original.filing_type != "Regular Filing":
		frappe.throw(_("Original Filing must be a regular filing."))
	other_filings = frappe.get_all(
		"PP30 Filing",
		filters={"original_filing": original.name, "docstatus": 1, "name": ["!=", doc.name or ""]},
		fields=["name", "additional_filing_number"],
	)
	if any(f.additional_filing_number >= doc.additional_filing_number for f in other_filings):
		frappe.throw(_("Additional Filing Number must follow all submitted additional filings."))
	seen = set()
	for row in get_adjustment_rows(doc):
		validate_row(doc, row, seen)


def validate_row(doc, row, seen):
	"""Add or remove a whole entry; never accept caller-supplied correction amounts."""
	set_adjustment_source(row)
	doctype = row.source_doctype
	key = (doctype, row.source_name)
	if key in seen:
		frappe.throw(_("Adjust each whole VAT Entry only once per filing."))
	seen.add(key)
	entry = frappe.get_doc(doctype, row.source_name, for_update=True)
	if doctype == "Purchase VAT Entry" and entry.get("non_deductible"):
		frappe.throw(_("Non-deductible VAT cannot be selected in PP30."))
	entry.check_permission("read")
	addresses = (
		[r.company_tax_address for r in doc.branches] if doc.combined_filing else [doc.company_tax_address]
	)
	if entry.docstatus != 1 or entry.company != doc.company or entry.company_tax_address not in addresses:
		frappe.throw(_("Adjustment source must be submitted and match the Company and establishment."))
	if entry.company_currency != "THB":
		frappe.throw(_("Adjustment source must use THB."))
	entry.validate_report_details()
	if row.action.startswith("Add ") and entry.get("allocate_purchase_vat"):
		frappe.throw(_("Allocate pending purchase VAT in a regular PP30 Filing first."))
	if row.action.startswith("Add "):
		if row.prior_filing or row.prior_row_id:
			frappe.throw(_("Add must not reference a previously filed row."))
		if doc.get_other_return(doctype, row.source_name):
			frappe.throw(_("VAT Entry is already included in a submitted filing."))
		assert_unused(doc, {"source_doctype": doctype, "source_name": row.source_name})
		values = get_category_amounts(entry, entry.tax_amount if row.direction == "Purchase" else None)
	else:
		values = get_removal_amounts(doc, row, entry)
	set_entry_amounts(row, values)


def get_original_entry(doc, direction, source_name):
	"""Find the source occurrence only in the parent-selected original filing."""
	if not doc.original_filing:
		frappe.throw(_("Select Original Filing before removing VAT."))
	prior = frappe.get_doc("PP30 Filing", doc.original_filing)
	validate_context(doc, prior)
	if prior.filing_type != "Regular Filing":
		frappe.throw(_("Original Filing must be a regular filing."))
	table = prior.sales_entries if direction == "Sales" else prior.purchase_entries
	matches = [r for r in table if r.vat_entry == source_name]
	if len(matches) != 1:
		frappe.throw(_("Select a unique source VAT Entry from Original Filing."))
	return prior, matches[0]


def get_removal_amounts(doc, row, entry):
	"""Resolve the original filed occurrence from the source, not caller-supplied IDs."""
	prior, previous = get_original_entry(doc, row.direction, row.source_name)
	row.prior_filing = prior.name
	row.prior_row_id = previous.name
	assert_unused(doc, {"prior_filing": prior.name, "prior_row_id": previous.name})
	return get_filed_category_amounts(entry, previous, row.direction)


def set_entry_amounts(row, values):
	"""Store signed totals and sales category bases without before/after inputs."""
	sign = 1 if row.action.startswith("Add ") else -1
	totals = (
		values[""]
		if "" in values
		else {name: sum((amount(v.get(name)) for v in values.values()), Decimal(0)) for name in AMOUNTS}
	)
	for name in AMOUNTS:
		row.set(name + "_delta", sign * amount(totals.get(name)))
		row.set("before_" + name, 0)
		row.set("after_" + name, 0)
	for field, category in (
		("taxable_base_delta", "Taxable"),
		("zero_rated_base_delta", "Zero Rated"),
		("exempt_base_delta", "Exempt"),
	):
		row.set(
			field, sign * amount(values.get(category, {}).get("tax_base")) if row.direction == "Sales" else 0
		)
	row.reason = ""
	row.source_tax_category = row.before_tax_category = row.after_tax_category = ""


def assert_unused(doc, filters):
	"""Reject a second correction of the same baseline; the original filing lock serializes submit."""
	parents = frappe.get_all(
		"PP30 Adjustment", filters={**filters, "parenttype": "PP30 Filing"}, pluck="parent"
	)
	if parents and frappe.db.exists("PP30 Filing", {"name": ["in", parents], "docstatus": 1}):
		frappe.throw(_("This VAT Entry is already included in a submitted adjustment."))


def set_adjustment_source(row):
	"""Derive source direction and DocType from the single combined action."""
	actions = {
		"sales_vat_adjustment": ("Add Sales VAT", "Remove Purchase VAT"),
		"purchase_vat_adjustment": ("Add Purchase VAT", "Remove Sales VAT"),
	}
	if row.get("action") not in actions.get(row.parentfield, ()):
		frappe.throw(_("Select an allowed VAT action for this adjustment table. Change is not supported."))
	row.direction = "Sales" if "Sales" in row.action else "Purchase"
	row.source_doctype = row.direction + " VAT Entry"


def get_adjustment_rows(doc):
	"""Read both tables and enforce the combined actions allowed in each table."""
	rows = []
	for field in ("sales_vat_adjustment", "purchase_vat_adjustment"):
		for row in doc.get(field) or []:
			set_adjustment_source(row)
			rows.append(row)
	return rows
