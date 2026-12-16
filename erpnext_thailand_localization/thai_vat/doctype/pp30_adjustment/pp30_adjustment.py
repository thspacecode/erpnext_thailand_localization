# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class PP30Adjustment(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		action: DF.Literal["Add Sales VAT", "Remove Purchase VAT", "Add Purchase VAT", "Remove Sales VAT"]
		after_claimable_vat: DF.Currency
		after_tax_base: DF.Currency
		after_tax_category: DF.Literal["Taxable", "Zero Rated", "Exempt"]
		after_vat: DF.Currency
		before_claimable_vat: DF.Currency
		before_tax_base: DF.Currency
		before_tax_category: DF.Literal["", "Taxable", "Zero Rated", "Exempt"]
		before_vat: DF.Currency
		claimable_vat_delta: DF.Currency
		direction: DF.Literal["Sales", "Purchase"]
		evidence_attachment: DF.Attach | None
		exempt_base_delta: DF.Currency
		explanation: DF.SmallText | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		prior_filing: DF.Link | None
		prior_row_id: DF.Data | None
		reason: DF.Literal[
			"Omitted Document",
			"Incorrect Reported Amount",
			"Duplicate Reporting",
			"Incorrect Tax Category",
			"Disallowed Input VAT",
			"Incorrect Input VAT Allocation",
			"Wrong Tax Period",
			"Other",
		]
		source_doctype: DF.Link
		source_name: DF.DynamicLink
		source_tax_category: DF.Literal["Taxable", "Zero Rated", "Exempt"]
		tax_base_delta: DF.Currency
		taxable_base_delta: DF.Currency
		vat_delta: DF.Currency
		zero_rated_base_delta: DF.Currency
	# end: auto-generated types

	pass
