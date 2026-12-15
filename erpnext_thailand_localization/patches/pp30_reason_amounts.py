"""Populate stored additional filing reason amounts without changing submitted totals."""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import amount, get_adjustment_rows


def execute():
	"""Use adjustment evidence or an unambiguous reviewed reason for existing filings."""
	for name in frappe.get_all("PP30 Filing", filters={"filing_type": "Additional Filing"}, pluck="name"):
		doc = frappe.get_doc("PP30 Filing", name)
		if not (
			frappe.db.has_column("PP30 Filing", "additional_form_manual_mapping")
			and frappe.db.get_value("PP30 Filing", name, "additional_form_manual_mapping")
		):
			map_adjustments(doc)
		else:
			for total, reasons in (
				("sales_amount", ("sales_underdeclared", "purchases_overdeclared")),
				("purchase_amount", ("purchases_underdeclared", "sales_overdeclared")),
			):
				selected = [
					reason
					for reason in reasons
					if frappe.db.has_column("PP30 Filing", "additional_" + reason)
					and frappe.db.get_value("PP30 Filing", name, "additional_" + reason)
				]
				stored = sum(doc.get(reason + "_amount") or 0 for reason in reasons)
				if stored == doc.get(total):
					continue
				if len(selected) != 1:
					frappe.throw(
						_(
							"Review and enter separate additional reason amounts on PP30 Filing {0} before migrating."
						).format(name)
					)
				doc.set(selected[0] + "_amount", doc.get(total))
		frappe.db.set_value(
			"PP30 Filing",
			name,
			{
				reason + "_amount": doc.get(reason + "_amount") or 0
				for reason in (
					"sales_underdeclared",
					"purchases_overdeclared",
					"purchases_underdeclared",
					"sales_overdeclared",
				)
			},
			update_modified=False,
		)


def map_adjustments(doc):
	"""Recover legacy automatic mapping once during migration, not on document save."""
	mapped = dict.fromkeys(
		("sales_amount", "zero_rated_sales", "exempt_sales", "output_vat", "purchase_amount", "input_vat"),
		Decimal(0),
	)
	reason_amounts = dict.fromkeys(
		(
			reason + "_amount"
			for reason in (
				"sales_underdeclared",
				"purchases_overdeclared",
				"purchases_underdeclared",
				"sales_overdeclared",
			)
			if reason not in ("zero_rated_sales_overdeclared", "exempt_sales_overdeclared")
		),
		Decimal(0),
	)
	for row in get_adjustment_rows(doc):
		if (
			row.before_tax_category != row.after_tax_category
			or row.after_tax_category != "Taxable"
			or row.reason == "Wrong Tax Period"
		):
			frappe.throw(
				_(
					"This adjustment requires manual form mapping. Review the official amounts and enter a mapping reason."
				)
			)
		base = amount(row.tax_base_delta)
		vat = amount(row.vat_delta if row.direction == "Sales" else row.claimable_vat_delta)
		if not base and not vat:
			continue
		# Claim changes do not always have a proportional tax-base effect.
		if row.direction == "Purchase" and not base and vat:
			frappe.throw(
				_("Claim-only input VAT corrections require manual form mapping of the purchase base.")
			)
		if base * vat < 0:
			frappe.throw(_("Opposite base and VAT changes require manual form mapping."))
		increase = vat > 0 or (not vat and base > 0)
		if row.direction == "Sales":
			reason = "sales_underdeclared" if increase else "sales_overdeclared"
		else:
			reason = "purchases_underdeclared" if increase else "purchases_overdeclared"
		reason_amounts[reason + "_amount"] += abs(base)
		prefix = "sales" if reason in ("sales_underdeclared", "purchases_overdeclared") else "purchase"
		mapped[prefix + "_amount"] += abs(base)
		mapped["output_vat" if prefix == "sales" else "input_vat"] += abs(vat)
	for name, value in reason_amounts.items():
		doc.set(name, value)
	for name, value in mapped.items():
		doc.set(name, value)
