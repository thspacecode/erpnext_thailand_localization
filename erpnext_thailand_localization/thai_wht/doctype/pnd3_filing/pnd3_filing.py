# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

from typing import TYPE_CHECKING

import frappe

from erpnext_thailand_localization.thai_wht.controller.pnd_filing import PNDFiling
from erpnext_thailand_localization.thai_wht.service.journal_entry import (
	add_pnd_filing_to_journal_entry,
)

if TYPE_CHECKING:
	from erpnext.accounts.doctype.journal_entry.journal_entry import JournalEntry


class PND3Filing(PNDFiling):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_thailand_localization.thai_wht.doctype.thai_pnd_3_filing_item.thai_pnd_3_filing_item import (
			ThaiPND3FilingItem,
		)

		additional_filing_no: DF.Int
		adjustment_journal_entry: DF.Link | None
		adjustment_without_accounting_entry: DF.Check
		amended_from: DF.Link | None
		attachment_page_count: DF.Int
		company: DF.Link
		company_address: DF.Link
		company_address_display: DF.SmallText | None
		company_address_line1: DF.Data | None
		company_address_line2: DF.Data | None
		company_branch_code: DF.Data
		company_district: DF.Data | None
		company_name: DF.Data
		company_postal_code: DF.Data | None
		company_province: DF.Data | None
		company_subdistrict: DF.Data | None
		company_tax_id: DF.Data
		completion_date: DF.Date | None
		completion_note: DF.SmallText | None
		currency: DF.Link
		filed_date: DF.Date
		filing_notes: DF.SmallText | None
		filing_reference: DF.Data | None
		filing_status: DF.Literal[
			"Draft", "Submitted", "Complete (Paid)", "Complete (No-Payment)", "Cancelled"
		]
		filing_timeliness: DF.Literal["", "Within Deadline", "After Deadline"]
		filing_title: DF.Data | None
		filing_type: DF.Literal["Regular Filing", "Additional Filing"]
		grand_total: DF.Currency
		items: DF.Table[ThaiPND3FilingItem]
		legal_basis: DF.Literal["Section 3 Tredecim", "Section 48 Bis", "Section 50 (3), (4), (5)"]
		naming_series: DF.Literal["PND3-.YYYY.-.#####"]
		no_accounting_entry_reason: DF.SmallText | None
		no_payment_confirmed_by: DF.Link | None
		no_payment_confirmed_on: DF.Datetime | None
		original_filing: DF.Link | None
		payment_journal_entry: DF.Link | None
		payment_status: DF.Literal["Unpaid", "Draft", "Paid", "Cancelled"]
		pending_payment_journal_entry: DF.Link | None
		recipient_count: DF.Int
		remarks: DF.SmallText | None
		surcharge_account: DF.Link | None
		surcharge_amount: DF.Currency
		tax_month: DF.Literal["", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]
		tax_period: DF.Date | None
		tax_year: DF.Data | None
		total_base_amount: DF.Currency
		total_tax_amount: DF.Currency
	# end: auto-generated types

	pnd_type = "PND 3"
	item_doctype = "Thai PND 3 Filing Item"
	legal_bases = ("Section 3 Tredecim", "Section 48 Bis", "Section 50 (3), (4), (5)")


@frappe.whitelist()
def make_journal_entry(source_name: str, target_doc: "str | JournalEntry | None" = None) -> "JournalEntry":
	return add_pnd_filing_to_journal_entry("PND3 Filing", source_name, target_doc)
