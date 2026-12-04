import frappe
from frappe import _
from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_customization, layer_arrangement


def setup_accounts_sidebar():
	"""Add localization settings to Accounts Taxes without replacing site navigation."""
	arrangement = layer_arrangement("Accounts", None)
	if any(row.get("link_to") == "Thai Localization Settings" for row in arrangement):
		return

	section = None
	insert_at = None
	for index, row in enumerate(arrangement):
		if not row.get("child"):
			if section == "Taxes":
				insert_at = index
				break
			section = row.get("label")
	if section == "Taxes" and insert_at is None:
		insert_at = len(arrangement)
	if insert_at is None:
		frappe.throw(_("Accounts sidebar has no Taxes section."))

	arrangement.insert(
		insert_at,
		{
			"label": "Thai Localization Settings",
			"type": "Link",
			"link_type": "DocType",
			"link_to": "Thai Localization Settings",
			"child": 1,
			"added": 1,
		},
	)
	sidebar = get_customization("Accounts", None) or frappe.new_doc("Custom Sidebar")
	sidebar.module = "Accounts"
	fields = {field.fieldname for field in frappe.get_meta("Sidebar Item").fields}
	sidebar.set(
		"sidebar_items",
		[
			{
				key: value
				for key, value in row.items()
				if key in (fields if row.get("added") else {"key", "child", "hidden", "label", "icon"})
			}
			for row in arrangement
		],
	)
	sidebar.save()
