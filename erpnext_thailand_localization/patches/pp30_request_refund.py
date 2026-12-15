"""Preserve refund requests under the field shared by all PP30 filing types."""

import frappe


def execute():
	"""Retain existing requests without clearing a request already set on the new field."""
	if not frappe.db.has_column("PP30 Filing", "additional_refund_requested"):
		return
	table = frappe.qb.DocType("PP30 Filing")
	frappe.qb.update(table).set(table.request_refund, 1).where(table.additional_refund_requested == 1).run()
