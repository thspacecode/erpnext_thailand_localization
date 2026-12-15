# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class PP30PurchaseEntry(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		allocation_percentage: DF.Percent
		claimable_vat: DF.Currency
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		report_snapshot: DF.Code | None
		vat_entry: DF.Link
	# end: auto-generated types

	pass
