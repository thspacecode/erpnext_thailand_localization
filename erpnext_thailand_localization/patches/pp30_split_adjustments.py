"""Move existing adjustment rows to separate sales and purchase table fields."""

import frappe


def execute():
	"""Keep row IDs, evidence and correction-chain links unchanged."""
	rows = frappe.get_all(
		"PP30 Adjustment",
		filters={"parenttype": "PP30 Filing", "parentfield": "adjustments"},
		fields=["name", "parent", "direction", "idx"],
		order_by="parent, idx",
	)
	positions = {}
	for row in rows:
		if row.direction not in ("Sales", "Purchase"):
			frappe.throw(f"Review adjustment direction on row {row.name} before migrating.")
		field = "sales_vat_adjustment" if row.direction == "Sales" else "purchase_vat_adjustment"
		key = (row.parent, field)
		positions[key] = positions.get(key, 0) + 1
		frappe.db.set_value(
			"PP30 Adjustment", row.name, {"parentfield": field, "idx": positions[key]}, update_modified=False
		)
