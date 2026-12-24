"""Separate value-only tax adjustments from physical stock returns."""

import frappe
from frappe import _
from frappe.utils import flt


def set_adjustment_flags(doc):
	if not doc.get("custom_is_tax_adjustment_note"):
		return
	if doc.custom_tax_adjustment_type not in ("Credit Note", "Debit Note"):
		frappe.throw(_("Select a Tax Adjustment Type."))
	doc.is_return = int(doc.custom_tax_adjustment_type == "Credit Note")
	if doc.doctype == "Sales Invoice":
		doc.is_debit_note = 0
	doc.return_against = doc.custom_tax_adjustment_against if doc.get("update_stock") else None
	if doc.is_return and not doc.get("update_stock"):
		doc.update_outstanding_for_self = 1


def validate_adjustment(doc):
	if not doc.get("custom_is_tax_adjustment_note"):
		return
	if not doc.custom_tax_adjustment_against or doc.custom_tax_adjustment_against == doc.name:
		frappe.throw(_("Select an original invoice other than this adjustment."))
	original = frappe.get_doc(doc.doctype, doc.custom_tax_adjustment_against)
	original.check_permission("read")
	party = "customer" if doc.doctype == "Sales Invoice" else "supplier"
	if (
		original.docstatus != 1
		or original.company != doc.company
		or original.get(party) != doc.get(party)
		or original.currency != doc.currency
		or original.is_return
		or original.get("custom_is_tax_adjustment_note")
	):
		frappe.throw(_("Select a submitted original invoice with the same company, party and currency."))
	if (
		frappe.get_cached_value("Tax Adjustment Reason", doc.custom_tax_adjustment_reason, "note_type")
		!= doc.custom_tax_adjustment_type
	):
		frappe.throw(_("Tax Adjustment Reason must match the Tax Adjustment Type."))
	if (doc.is_return and flt(doc.net_total) >= 0) or (not doc.is_return and flt(doc.net_total) <= 0):
		frappe.throw(_("Credit Notes must decrease value and Debit Notes must increase value."))
	doc.custom_tax_adjustment_original_value = original.net_total
	doc.custom_tax_adjustment_value_difference = doc.net_total
	doc.custom_tax_adjustment_corrected_value = flt(original.net_total) + flt(doc.net_total)
	company = frappe.get_cached_doc("Company", doc.company)
	account = company.get(
		"custom_sales_value_added_tax_account"
		if doc.doctype == "Sales Invoice"
		else "custom_purchase_value_added_tax_account"
	)
	doc.custom_tax_adjustment_vat_difference = sum(
		flt(row.tax_amount_after_discount_amount) * (-1 if row.get("add_deduct_tax") == "Deduct" else 1)
		for row in doc.taxes
		if account and row.account_head == account
	)
