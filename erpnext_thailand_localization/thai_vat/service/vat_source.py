"""Map source events to the localization register service, never GL events."""

import frappe
from frappe import _
from frappe.utils import flt

from erpnext_thailand_localization.thai_vat.service.vat_entry import (
	cancel_entries,
	create_entries,
)


def source_details(invoice):
	if invoice.doctype == "Purchase Invoice":
		return dict(
			direction="Purchase",
			party=invoice.supplier,
			party_name=invoice.get("supplier_name"),
			tax_id=invoice.get("tax_id"),
			branch_code=(
				frappe.get_cached_value("Address", invoice.supplier_address, "custom_branch_code")
				if invoice.get("supplier_address")
				else None
			),
			company_tax_address=invoice.get("billing_address"),
			tax_invoice_number=invoice.get("bill_no"),
			tax_invoice_date=invoice.get("bill_date"),
			posting_date=invoice.posting_date,
		)
	return dict(
		direction="Sales",
		party=invoice.get("customer"),
		party_name=invoice.get("customer_name"),
		tax_id=invoice.get("tax_id"),
		branch_code=(
			frappe.get_cached_value("Address", invoice.customer_address, "custom_branch_code")
			if invoice.get("customer_address")
			else None
		),
		company_tax_address=invoice.get("company_address"),
		tax_invoice_number=invoice.name,
		tax_invoice_date=invoice.posting_date,
		report_date=invoice.posting_date,
	)


def invoice_rows(invoice):
	"""Create rows only for configured sales VAT templates, using actual item tax amounts."""
	if invoice.doctype not in ("Sales Invoice", "Purchase Invoice"):
		return []
	company = frappe.get_cached_doc("Company", invoice.company)
	direction = "sales" if invoice.doctype == "Sales Invoice" else "purchase"
	templates = {row.tax_template for row in company.get(f"custom_{direction}_vat_templates") or []}
	if direction == "purchase":
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import get_templates

		templates |= get_templates(company)
	if not invoice.get("taxes_and_charges") or invoice.taxes_and_charges not in templates:
		return []
	account = company.get(f"custom_{direction}_value_added_tax_account")
	if direction == "purchase" and invoice.taxes_and_charges in get_templates(company):
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import get_pending_account

		account = get_pending_account(company)
	taxes = [row for row in invoice.taxes if row.account_head == account]
	if not taxes:
		return []
	rows = []
	used = set()
	for tax in taxes:
		details = [row for row in invoice.get("item_wise_tax_details") or [] if row.tax_row == tax.name]
		for item in invoice.items:
			category = invoice_vat_category(invoice, item, account)
			item_details = [detail for detail in details if detail.item_row == item.name]
			if category == "Exempt" and not item_details:
				if item.name in used:
					frappe.throw(_("Multiple VAT charges on one item are not supported."))
				used.add(item.name)
				if flt(item.base_net_amount):
					row = source_details(invoice)
					row.update(
						field_name="items",
						row_name=item.name,
						vat_category="Exempt",
						rate=0,
						tax_base=item.base_net_amount,
						tax_amount=0,
					)
					rows.append(row)
				continue
			if not item_details:
				frappe.throw(_("Item VAT amounts are unavailable."))
			for detail in item_details:
				if detail.item_row in used:
					frappe.throw(_("Multiple VAT charges on one item are not supported."))
				used.add(detail.item_row)
				if not flt(detail.taxable_amount):
					continue
				if category == "Exempt" and (flt(detail.rate) or flt(detail.amount)):
					frappe.throw(_("Exempt VAT source details must have zero rate and amount."))
				if not flt(detail.rate):
					category = "Exempt" if category == "Exempt" else "Zero Rated"
				else:
					category = "Taxable"
				row = source_details(invoice)
				row.update(
					field_name="items",
					row_name=detail.item_row,
					vat_category=category,
					rate=detail.rate,
					tax_base=detail.taxable_amount,
					tax_amount=detail.amount,
				)
				rows.append(row)
	return rows


def invoice_vat_category(invoice, item, account):
	"""Use the sales item's explicit exemption flag, not a zero tax amount."""
	if invoice.doctype == "Sales Invoice" and item.item_tax_template:
		template = frappe.get_cached_doc("Item Tax Template", item.item_tax_template)
		if any(row.tax_type == account and row.not_applicable for row in template.taxes):
			return "Exempt"
	return "Taxable"


def payment_rows(payment):
	"""Read the persisted conversion share. Do not calculate VAT again."""
	rows = []
	for conversion in payment.get("custom_vat_conversions") or []:
		if conversion.reference_doctype != "Sales Invoice":
			continue
		invoice = frappe.get_doc("Sales Invoice", conversion.reference_name)
		company = frappe.get_cached_doc("Company", payment.company)
		templates = {
			row.tax_template for row in company.get("custom_undue_sales_value_added_tax_templates") or []
		}
		if invoice.company != payment.company or invoice.taxes_and_charges not in templates:
			continue
		account = frappe.get_cached_value("Company", payment.company, "custom_sales_value_added_tax_account")
		if conversion.account != account:
			continue
		amount = flt(conversion.credit) - flt(conversion.debit)
		if not amount:
			continue
		rate = conversion.get("tax_rate")
		if rate is None:
			rates = {
				flt(tax.rate)
				for tax in invoice.get("taxes") or []
				if tax.account_head == company.get("custom_undue_sales_value_added_tax_account")
			}
			if len(rates) != 1:
				frappe.throw(_("Payment VAT conversion requires one declared source VAT rate."))
			rate = rates.pop()
		row = source_details(invoice)
		row.update(
			field_name="custom_vat_conversions",
			row_name=conversion.name,
			rate=rate,
			company_tax_address=payment.get("company_address") or invoice.get("company_address"),
			party_name=payment.get("party_name") or invoice.get("customer_name"),
			vat_category="Taxable",
			tax_base=conversion.tax_base,
			tax_amount=amount,
			report_date=payment.posting_date,
			tax_invoice_number=payment.name,
			tax_invoice_date=payment.posting_date,
		)
		if (
			payment.get("custom_payment_receipt")
			and payment.get("custom_payment_receipt_type") == "Sales Payment Receipt"
		):
			receipt = frappe.get_doc(payment.custom_payment_receipt_type, payment.custom_payment_receipt)
			row.update(tax_invoice_number=receipt.name, tax_invoice_date=receipt.posting_date)
		rows.append(row)
	return rows


def on_submit(doc, method=None):
	"""Generate submitted register entries from recognized invoice or payment VAT."""
	if doc.doctype == "Sales Invoice":
		if any(frappe.get_hooks("disable_sales_invoice_auto_vat_entry")):
			return
		rows = invoice_rows(doc)
	elif doc.doctype == "Purchase Invoice":
		if any(frappe.get_hooks("disable_purchase_invoice_auto_vat_entry")):
			return
		rows = invoice_rows(doc)
	elif doc.doctype == "Payment Entry":
		if any(frappe.get_hooks("disable_payment_entry_auto_sales_vat_entry")):
			return
		rows = payment_rows(doc)
	else:
		return
	if rows:
		header_fields = (
			"direction",
			"party",
			"party_name",
			"tax_id",
			"branch_code",
			"company_tax_address",
			"tax_invoice_number",
			"tax_invoice_date",
			"posting_date" if doc.doctype == "Purchase Invoice" else "report_date",
		)
		header = {field: rows[0].get(field) for field in header_fields}
		if any(row.get(field) != header[field] for row in rows for field in header_fields):
			frappe.throw(_("VAT source must have one party, establishment and tax invoice."))
		details = [
			{
				field: row[field]
				for field in ("field_name", "row_name", "vat_category", "rate", "tax_base", "tax_amount")
			}
			for row in rows
		]
		if doc.doctype == "Purchase Invoice":
			from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
				get_pending_account,
				get_templates,
			)

			company = frappe.get_cached_doc("Company", doc.company)
			if doc.taxes_and_charges in get_templates(company):
				header.update(
					allocate_purchase_vat=True, pending_allocation_account=get_pending_account(company)
				)
		entries = create_entries(doc.doctype, doc.name, details, **header)
		if doc.doctype == "Purchase Invoice" and entries:
			doc.custom_purchase_vat_entry = entries[0].name


def before_cancel(doc, method=None):
	cancel_entries(doc)
	# ERPNext's link check must not block the generated cancellation tombstones.
	doc.ignore_linked_doctypes = (
		*getattr(doc, "ignore_linked_doctypes", ()),
		"Purchase VAT Entry",
		"Sales VAT Entry",
	)


def clear_purchase_invoice_tax_details(doc, method=None):
	"""Clear the source link and bill details after cancelling its last active VAT entry."""
	if doc.voucher_type != "Purchase Invoice":
		return
	invoice = frappe.get_doc("Purchase Invoice", doc.voucher_no, for_update=True)
	if frappe.db.exists(
		"Purchase VAT Entry",
		{"voucher_type": "Purchase Invoice", "voucher_no": invoice.name, "docstatus": ["!=", 2]},
	):
		return
	# Cancellation owns this derived cleanup, including when invoice cancellation calls it.
	frappe.db.set_value(
		"Purchase Invoice",
		invoice.name,
		{
			"bill_no": "",
			"bill_date": None,
			"custom_vat_posting_date": None,
			"custom_purchase_vat_entry": None,
		},
	)
	frappe.clear_document_cache("Purchase Invoice", invoice.name)


def link_purchase_vat_entry(doc, method=None):
	"""Link a submitted purchase register to its source Purchase Invoice."""
	if doc.voucher_type == "Purchase Invoice":
		frappe.db.set_value(
			"Purchase Invoice", doc.voucher_no, "custom_purchase_vat_entry", doc.name, update_modified=False
		)
		frappe.clear_document_cache("Purchase Invoice", doc.voucher_no)
