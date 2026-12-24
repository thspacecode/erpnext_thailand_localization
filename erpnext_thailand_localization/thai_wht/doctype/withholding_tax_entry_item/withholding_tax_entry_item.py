# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class WithholdingTaxEntryItem(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		agreed_income: DF.Currency
		base_amount: DF.Currency
		income_type: DF.Link | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		payer_borne_tax: DF.Currency
		reference_doc: DF.DynamicLink | None
		reference_doc_doctype: DF.Link | None
		reference_doc_item: DF.DynamicLink | None
		reference_doc_item_doctype: DF.Link | None
		tax_amount: DF.Currency
		tax_payment_condition: DF.Literal[
			"Withheld", "Payer Bears Tax One Time", "Payer Bears Tax Continuously"
		]
		tax_rate: DF.Percent
	# end: auto-generated types

	pass
