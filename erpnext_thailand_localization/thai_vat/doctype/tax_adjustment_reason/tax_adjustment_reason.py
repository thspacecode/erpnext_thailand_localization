# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class TaxAdjustmentReason(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		note_type: DF.Literal["Credit Note", "Debit Note"]
		reason: DF.Text
	# end: auto-generated types

	pass
