"""Create and submit register entries from explicit recognized THB amounts."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Literal, TypedDict, cast

import frappe
from frappe import _
from frappe.model.document import Document

if TYPE_CHECKING:
	from erpnext_thailand_localization.thai_vat.doctype.purchase_vat_entry.purchase_vat_entry import (
		PurchaseVATEntry,
	)
	from erpnext_thailand_localization.thai_vat.doctype.sales_vat_entry.sales_vat_entry import SalesVATEntry


type MoneyValue = Decimal | str | int | float | None
type VATRowValue = MoneyValue | date
type GroupedVATRow = frappe._dict[str, VATRowValue]
type VATEntry = PurchaseVATEntry | SalesVATEntry


class VATRow(TypedDict):
	"""Recognized VAT amounts for one unique source tax row."""

	field_name: str
	row_name: str
	vat_category: Literal["Taxable", "Zero Rated", "Exempt"]
	rate: MoneyValue
	tax_base: MoneyValue
	tax_amount: MoneyValue


def money(value: MoneyValue) -> Decimal:
	try:
		amount = Decimal(str(value or 0))
		if not amount.is_finite():
			raise InvalidOperation
		return amount
	except (InvalidOperation, ValueError):
		frappe.throw(_("VAT amounts must be finite numbers."))


def group_rows(rows: Iterable[VATRow]) -> list[GroupedVATRow]:
	"""Group one document's tax rows by VAT category and declared rate."""
	groups: dict[tuple[VATRowValue, ...], GroupedVATRow] = {}
	seen: set[tuple[str, str]] = set()
	for value in rows:
		row = frappe._dict(value)
		identity = (row.field_name, row.row_name)
		if not all(isinstance(value, str) and value for value in identity) or identity in seen:
			frappe.throw(_("VAT source field name and row name must be present and unique."))
		seen.add(identity)
		if row.vat_category not in ("Taxable", "Zero Rated", "Exempt"):
			frappe.throw(_("Select an explicit VAT category."))
		base, tax = money(row.tax_base), money(row.tax_amount)
		if not base or base * tax < 0:
			frappe.throw(_("VAT base must be nonzero and have the same sign as VAT."))
		if row.vat_category != "Taxable" and tax:
			frappe.throw(_("Zero-rated and exempt entries must have zero VAT."))
		key = (row.vat_category, row.rate)
		if key not in groups:
			groups[key] = row.copy()
			groups[key].update(tax_base=Decimal(0), tax_amount=Decimal(0))
		group = groups[key]
		group.tax_base += base
		group.tax_amount += tax
	return list(groups.values())


def validate_source_rows(source: Document, rows: Iterable[VATRow]) -> None:
	"""Require each row reference to belong to a child table on the source."""
	for row in rows:
		field_name = row["field_name"]
		field = source.meta.get_field(field_name)
		if not field or field.fieldtype not in ("Table", "Table MultiSelect"):
			frappe.throw(_("VAT source field must be a child table on the source document."))
		if not any(child.name == row["row_name"] for child in source.get(field_name) or []):
			frappe.throw(_("VAT source row must belong to the selected source table."))


def create_entries(
	source_doctype: str,
	source_name: str,
	rows: Iterable[VATRow],
	*,
	direction: Literal["Sales", "Purchase"],
	party: str,
	party_name: str | None = None,
	tax_id: str | None = None,
	branch_code: str | None = None,
	company_tax_address: str | None = None,
	tax_invoice_number: str | None = None,
	tax_invoice_date: str | date | None = None,
	report_date: str | date | None = None,
	posting_date: str | date | None = None,
	undue_vat_account: str | None = None,
	conversion_cost_center: str | None = None,
	allocate_purchase_vat: bool = False,
	pending_allocation_account: str | None = None,
) -> list[VATEntry]:
	"""Load and lock the source in the caller transaction; never overwrite an entry."""
	source = frappe.get_doc(source_doctype, source_name, for_update=True)
	if source.docstatus != 1:
		frappe.throw(_("VAT source must be submitted."))
	source.check_permission("read")
	company = frappe.get_cached_doc("Company", source.company)
	if company.default_currency != "THB":
		frappe.throw(_("VAT reporting requires Company currency THB."))
	rows = list(rows)
	groups = group_rows(rows)
	validate_source_rows(source, rows)
	if not groups:
		return []
	if direction not in ("Sales", "Purchase"):
		frappe.throw(_("Select a VAT direction."))
	if source.doctype in ("Sales Invoice", "Purchase Invoice"):
		expected = "Sales" if source.doctype == "Sales Invoice" else "Purchase"
		source_party = source.get("customer" if expected == "Sales" else "supplier")
		if direction != expected or party != source_party:
			frappe.throw(_("VAT direction and party must match the source invoice."))
	doctype = f"{direction} VAT Entry"
	filters = {"voucher_type": source.doctype, "voucher_no": source.name}
	existing = frappe.db.get_value(doctype, {**filters, "docstatus": ["!=", 2]}, "name")
	if existing:
		entry = cast("VATEntry", frappe.get_doc(doctype, existing))
		if entry.docstatus == 0:
			entry.submit()
		return [entry]
	amended_from = frappe.db.get_value(
		doctype, {**filters, "docstatus": 2}, "name", order_by="creation desc, name desc"
	)
	entry = cast("VATEntry", frappe.new_doc(doctype))
	entry.amended_from = amended_from
	entry.update(
		dict(
			company=source.company,
			account=pending_allocation_account
			or company.get(f"custom_{direction.lower()}_value_added_tax_account"),
			**(
				dict(
					allocate_purchase_vat=allocate_purchase_vat,
					pending_allocation_account=pending_allocation_account,
				)
				if direction == "Purchase"
				else {}
			),
			party=party,
			party_name=party_name,
			tax_id=tax_id,
			branch_code=branch_code,
			company_tax_address=company_tax_address,
			tax_invoice_number=tax_invoice_number,
			tax_invoice_date=tax_invoice_date,
			**({"posting_date": posting_date} if direction == "Purchase" else {"report_date": report_date}),
			undue_vat_account=undue_vat_account,
			conversion_cost_center=conversion_cost_center,
			voucher_type=source.doctype,
			voucher_no=source.name,
			auto_generated=1,
		)
	)
	for group in groups:
		entry.append(
			"vat_details",
			dict(
				vat_category=group.vat_category,
				tax_base=group.tax_base,
				tax_rate=group.get("rate") or 0,
				tax_amount=group.tax_amount,
			),
		)
	entry.insert()
	entry.submit()
	return [entry]


def find_entries(source: Document) -> list[VATEntry]:
	entries: list[VATEntry] = []
	for doctype in ("Purchase VAT Entry", "Sales VAT Entry"):
		for name in frappe.get_all(
			doctype,
			filters={
				"voucher_type": source.doctype,
				"voucher_no": source.name,
				"auto_generated": 1,
				"docstatus": ["!=", 2],
			},
			pluck="name",
			order_by="name",
		):
			entries.append(cast("VATEntry", frappe.get_doc(doctype, name, for_update=True)))
	return entries


def cancel_entries(source: Document) -> None:
	"""Check all PP30 locks before changing any register entry."""
	entries = find_entries(source)
	for entry in entries:
		entry.before_cancel()
	for entry in entries:
		if entry.docstatus == 1:
			entry.cancel()
		else:
			# Draft documents cannot use Document.cancel; retain the cancelled source record.
			entry.db_set("docstatus", 2, update_modified=True)
