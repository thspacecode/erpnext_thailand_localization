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
	"""Validate one source category and its link to a previously reported row."""
	doctype = "Sales VAT Entry" if row.direction == "Sales" else "Purchase VAT Entry"
	if row.direction not in ("Sales", "Purchase") or row.source_doctype != doctype:
		frappe.throw(_("Source DocType must match the adjustment direction."))
	entry = frappe.get_doc(doctype, row.source_name, for_update=True)
	entry.check_permission("read")
	addresses = (
		[r.company_tax_address for r in doc.branches] if doc.combined_filing else [doc.company_tax_address]
	)
	if entry.docstatus != 1 or entry.company != doc.company or entry.company_tax_address not in addresses:
		frappe.throw(_("Adjustment source must be submitted and match the Company and establishment."))
	if entry.company_currency != "THB":
		frappe.throw(_("Adjustment source must use THB."))
	entry.validate_report_details()
	if row.reason in ("Other", "Wrong Tax Period") and not row.explanation:
		frappe.throw(_("Explain the adjustment reason and any tax-period transfer."))
	if row.direction == "Sales" and row.reason in ("Disallowed Input VAT", "Incorrect Input VAT Allocation"):
		frappe.throw(_("Input VAT reasons can only be used for purchases."))
	if row.direction == "Purchase":
		row.source_tax_category = ""
		row.before_tax_category = ""
		row.after_tax_category = ""
		if row.reason == "Incorrect Tax Category":
			frappe.throw(_("Tax category corrections can only be used for sales."))
	key = (doctype, row.source_name, row.source_tax_category)
	if key in seen:
		frappe.throw(_("Adjust each source VAT category only once per filing."))
	seen.add(key)
	before = get_before(doc, row, entry)
	row.before_tax_category = before.get("category") or row.source_tax_category
	for name in AMOUNTS:
		row.set("before_" + name, amount(before.get(name)))
		row.set("after_" + name, amount(row.get("after_" + name)))
		row.set(name + "_delta", row.get("after_" + name) - row.get("before_" + name))
	if row.direction == "Sales" and (row.before_claimable_vat or row.after_claimable_vat):
		frappe.throw(_("Sales adjustments cannot contain claimable input VAT."))
	if row.direction == "Purchase":
		if not min(0, row.after_vat) <= row.after_claimable_vat <= max(0, row.after_vat):
			frappe.throw(_("Claimable VAT must be between zero and the VAT amount."))
	if row.reason in ("Disallowed Input VAT", "Incorrect Input VAT Allocation"):
		if row.before_tax_category != row.after_tax_category or any(
			row.get("before_" + name) != row.get("after_" + name) for name in ("tax_base", "vat")
		):
			frappe.throw(
				_("Input VAT entitlement corrections must preserve the document category, base and VAT.")
			)
		if row.reason == "Disallowed Input VAT" and row.after_claimable_vat:
			frappe.throw(_("Disallowed input VAT must have zero claimable VAT after correction."))
	if row.reason == "Omitted Document":
		values = get_category_amounts(entry, entry.tax_amount if row.direction == "Purchase" else None)
		source = values.get(row.source_tax_category)
		if (
			not source
			or row.after_tax_category != row.source_tax_category
			or any(row.get("after_" + name) != amount(source[name]) for name in ("tax_base", "vat"))
		):
			frappe.throw(_("An omitted document must use its source VAT category and amounts."))
	if row.reason == "Duplicate Reporting" and any(row.get("after_" + name) for name in AMOUNTS):
		frappe.throw(_("A duplicate reporting correction must remove the selected occurrence."))


def get_before(doc, row, entry):
	"""Follow a correction chain using the original submitted source and filed allocation."""
	if row.reason == "Omitted Document":
		if row.prior_filing or row.prior_row_id:
			frappe.throw(_("An omitted document must not reference a previously filed row."))
		if doc.get_other_return(row.source_doctype, row.source_name):
			frappe.throw(_("Omitted document is already included in a submitted filing."))
		assert_unused(
			doc,
			{
				"source_doctype": row.source_doctype,
				"source_name": row.source_name,
				**({"source_tax_category": row.source_tax_category} if row.direction == "Sales" else {}),
			},
		)
		return {}
	if not row.prior_filing or not row.prior_row_id:
		frappe.throw(_("Select a previously filed row for this correction."))
	prior = frappe.get_doc("PP30 Filing", row.prior_filing)
	validate_context(doc, prior)
	if prior.name != doc.original_filing and prior.original_filing != doc.original_filing:
		frappe.throw(_("Previously filed row must belong to the same Original Filing."))
	if (
		prior.filing_type == "Additional Filing"
		and prior.additional_filing_number >= doc.additional_filing_number
	):
		frappe.throw(_("Previously filed row must precede this additional filing."))
	assert_unused(
		doc,
		{
			"prior_filing": prior.name,
			"prior_row_id": row.prior_row_id,
			**({"source_tax_category": row.source_tax_category} if row.direction == "Sales" else {}),
		},
	)
	if prior.filing_type == "Additional Filing":
		previous = next((r for r in get_adjustment_rows(prior) if r.name == row.prior_row_id), None)
		if not previous or (
			previous.source_doctype,
			previous.source_name,
			(previous.after_tax_category if row.direction == "Sales" else ""),
		) != (
			row.source_doctype,
			row.source_name,
			row.source_tax_category,
		):
			frappe.throw(_("Previously filed adjustment does not match the selected source and category."))
		return {
			**{name: previous.get("after_" + name) for name in AMOUNTS},
			"category": previous.after_tax_category if row.direction == "Sales" else "",
		}
	table = prior.sales_entries if row.direction == "Sales" else prior.purchase_entries
	previous = next((r for r in table if r.name == row.prior_row_id and r.vat_entry == entry.name), None)
	if not previous:
		frappe.throw(_("Previously filed row does not match the selected source."))
	values = get_filed_category_amounts(entry, previous, row.direction).get(row.source_tax_category)
	if values is None:
		frappe.throw(_("Selected VAT category is not present in the previously filed row."))
	return values


def assert_unused(doc, filters):
	"""Reject a second correction of the same baseline; the original filing lock serializes submit."""
	parents = frappe.get_all(
		"PP30 Adjustment", filters={**filters, "parenttype": "PP30 Filing"}, pluck="parent"
	)
	if parents and frappe.db.exists("PP30 Filing", {"name": ["in", parents], "docstatus": 1}):
		frappe.throw(_("This baseline is already corrected. Select the latest submitted adjustment."))


def get_adjustment_rows(doc):
	"""Read both tables and enforce the source direction selected by each table."""
	rows = []
	for field, direction in (
		("sales_vat_adjustment", "Sales"),
		("purchase_vat_adjustment", "Purchase"),
	):
		for row in doc.get(field) or []:
			if row.direction and row.direction != direction:
				frappe.throw(_("Adjustment direction must match its Sales or Purchase table."))
			row.direction = direction
			if not row.source_doctype:
				row.source_doctype = direction + " VAT Entry"
			rows.append(row)
	return rows
