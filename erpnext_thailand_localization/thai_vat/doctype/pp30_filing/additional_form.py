"""Official PP30 010968 form inputs and arithmetic, separate from signed evidence deltas.

Source: https://www.rd.go.th/fileadmin/tax_pdf/vat/2568/pp30_010968.pdf
"""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import amount

REASONS = (
	"sales_underdeclared",
	"purchases_overdeclared",
	"zero_rated_sales_overdeclared",
	"exempt_sales_overdeclared",
	"purchases_underdeclared",
	"sales_overdeclared",
)
INPUTS = (
	"sales_amount",
	"zero_rated_sales",
	"exempt_sales",
	"output_vat",
	"purchase_amount",
	"input_vat",
	"surcharge",
	"penalty",
)


def calculate_additional_form(doc, require_complete=False):
	"""Use nonnegative official box amounts and page-two settlement formulas."""
	if doc.filing_type != "Additional Filing":
		return
	if amount(doc.carried_forward_credit):
		frappe.throw(_("Carried-forward VAT credit cannot be used for additional filings (PP30 box 10)."))
	calculate_reason_amounts(doc)
	values = {}
	for name in INPUTS:
		values[name] = amount(doc.get(name))
		if values[name] < 0:
			frappe.throw(
				_(
					"Official additional filing amounts must be non-negative; use signed deltas only in Adjustments."
				)
			)
		doc.set(name, values[name])
	taxable = values["sales_amount"] - values["zero_rated_sales"] - values["exempt_sales"]
	if taxable < 0:
		frappe.throw(_("Additional form boxes 2 and 3 must not exceed box 1."))
	doc.taxable_sales = taxable
	difference = values["output_vat"] - values["input_vat"]
	payable, excess = max(difference, Decimal(0)), max(-difference, Decimal(0))
	doc.vat_payable_before_credit = doc.vat_payable = payable
	doc.excess_vat_before_credit = doc.excess_vat = excess
	net = difference + values["surcharge"] + values["penalty"]
	doc.total_payable = max(net, Decimal(0))
	doc.total_excess = max(-net, Decimal(0))
	if require_complete:
		validate_form_choices(doc, values)


def validate_form_choices(doc, values):
	"""Require original timeliness and correction amounts for populated form boxes."""
	if get_original_filing_timeliness(doc) not in ("Within Deadline", "After Deadline"):
		frappe.throw(
			_(
				"Set Filing Timeliness on the original regular filing before submitting or printing the additional filing."
			)
		)
	if not any(get_reason_amount(doc, reason) > 0 for reason in REASONS):
		frappe.throw(_("Enter an amount for at least one official additional filing reason."))
	groups = (
		(
			("sales_amount", "output_vat"),
			(
				"sales_underdeclared",
				"purchases_overdeclared",
				"zero_rated_sales_overdeclared",
				"exempt_sales_overdeclared",
			),
		),
		(("zero_rated_sales",), ("zero_rated_sales_overdeclared",)),
		(("exempt_sales",), ("exempt_sales_overdeclared",)),
		(("purchase_amount", "input_vat"), ("purchases_underdeclared", "sales_overdeclared")),
	)
	for names, reasons in groups:
		if any(values[name] for name in names) and not any(
			get_reason_amount(doc, reason) > 0 for reason in reasons
		):
			frappe.throw(_("Enter a reason amount for each populated form amount."))


def calculate_reason_amounts(doc):
	"""Calculate boxes 1 and 6 from their stored additional filing components."""
	for target, reasons in (
		("sales_amount", ("sales_underdeclared", "purchases_overdeclared")),
		("purchase_amount", ("purchases_underdeclared", "sales_overdeclared")),
	):
		total = Decimal(0)
		for reason in reasons:
			field = reason + "_amount"
			value = amount(doc.get(field))
			if value < 0:
				frappe.throw(_("Additional filing reason amounts must be non-negative."))
			doc.set(field, value)
			total += value
		if target == "sales_amount":
			total += amount(doc.zero_rated_sales) + amount(doc.exempt_sales)
		doc.set(target, total)


def get_original_filing_timeliness(doc):
	"""Read the submitted original regular filing, not a duplicate on the correction."""
	if not doc.get("original_filing"):
		return None
	original = frappe.get_doc("PP30 Filing", doc.original_filing)
	original.check_permission("read")
	if original.docstatus != 1 or original.filing_type != "Regular Filing":
		frappe.throw(_("Original Filing must be a submitted regular filing."))
	return original.filing_timeliness


def get_reason_amount(doc, reason):
	"""Derive official reason marks from their stored positive currency amounts."""
	field = {
		"zero_rated_sales_overdeclared": "zero_rated_sales",
		"exempt_sales_overdeclared": "exempt_sales",
	}.get(reason, reason + "_amount")
	return amount(doc.get(field))


def calculate_adjustment_summary(doc):
	"""Map signed whole-entry corrections into positive additional PP30 components."""
	for field in (
		"sales_underdeclared_amount",
		"purchases_overdeclared_amount",
		"purchases_underdeclared_amount",
		"sales_overdeclared_amount",
		"zero_rated_sales",
		"exempt_sales",
		"output_vat",
		"input_vat",
	):
		doc.set(field, Decimal(0))
	for row in (doc.get("sales_vat_adjustment") or []) + (doc.get("purchase_vat_adjustment") or []):
		if not row.source_name:
			continue
		if row.direction == "Sales":
			base = amount(row.tax_base_delta)
			zero = amount(row.zero_rated_base_delta)
			exempt = amount(row.exempt_base_delta)
			doc.sales_underdeclared_amount += max(base, Decimal(0))
			doc.sales_overdeclared_amount += max(-amount(row.taxable_base_delta), Decimal(0))
			doc.zero_rated_sales += max(-zero, Decimal(0))
			doc.exempt_sales += max(-exempt, Decimal(0))
			vat = amount(row.vat_delta)
		else:
			base = amount(row.tax_base_delta)
			doc.purchases_underdeclared_amount += max(base, Decimal(0))
			doc.purchases_overdeclared_amount += max(-base, Decimal(0))
			vat = -amount(row.claimable_vat_delta)
		doc.output_vat += max(vat, Decimal(0))
		doc.input_vat += max(-vat, Decimal(0))
