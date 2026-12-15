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
	values = {}
	for name in INPUTS:
		values[name] = amount(doc.get("additional_form_" + name))
		if values[name] < 0:
			frappe.throw(
				_(
					"Official additional filing amounts must be non-negative; use signed deltas only in Adjustments."
				)
			)
		doc.set("additional_form_" + name, values[name])
	taxable = values["sales_amount"] - values["zero_rated_sales"] - values["exempt_sales"]
	if taxable < 0:
		frappe.throw(_("Additional form boxes 2 and 3 must not exceed box 1."))
	doc.additional_form_taxable_sales = taxable
	difference = values["output_vat"] - values["input_vat"]
	payable, excess = max(difference, Decimal(0)), max(-difference, Decimal(0))
	doc.additional_form_vat_payable = doc.additional_form_net_vat_payable = payable
	doc.additional_form_excess_vat = doc.additional_form_net_excess_vat = excess
	net = difference + values["surcharge"] + values["penalty"]
	doc.additional_form_total_payable = max(net, Decimal(0))
	doc.additional_form_total_excess = max(-net, Decimal(0))
	if require_complete:
		validate_form_choices(doc, values)


def validate_form_choices(doc, values):
	"""Require the original filing's timeliness and reason boxes for populated amounts."""
	if doc.original_filing_timeliness not in ("Within Deadline", "After Deadline"):
		frappe.throw(_("Select whether the original filing was within or after the deadline."))
	if not any(doc.get("additional_" + reason) for reason in REASONS):
		frappe.throw(_("Select at least one official additional filing reason."))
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
			doc.get("additional_" + reason) for reason in reasons
		):
			frappe.throw(_("Select the official additional filing reason for each populated form amount."))
