import frappe


def execute():
	moved_sidebars = []
	for doctype in ("Module Onboarding", "Sidebar", "Custom Sidebar"):
		for name in frappe.get_all(doctype, filters={"module": "Thai Setup"}, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			if doctype == "Sidebar":
				doc.db_set("module", "ERPNext Thailand Localization")
				moved_sidebars.append(name)
			else:
				doc.module = "ERPNext Thailand Localization"
				doc.save(ignore_permissions=True)

	if frappe.db.exists("Module Def", "Thai Setup"):
		frappe.delete_doc("Module Def", "Thai Setup", ignore_permissions=True)

	for name in moved_sidebars:
		frappe.get_doc("Sidebar", name).save(ignore_permissions=True)

	frappe.clear_cache()
