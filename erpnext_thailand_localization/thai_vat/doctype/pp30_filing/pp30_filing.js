// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("PP30 Filing", {
	setup(frm) {
		frm.set_query("company_tax_address", "branches", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company, disabled: 0 },
		}));
	},
	refresh(frm) {
		if (!frm.is_new()) {
			for (const [label, vat_type] of [
				[__("Purchase VAT Report"), "Purchase"],
				[__("Sales VAT Report"), "Sales"],
			]) {
				frm.add_custom_button(
					label,
					() => {
						if (frm.is_dirty()) {
							frappe.msgprint(__("Save the PP30 before opening the VAT Report."));
							return;
						}
						frappe.route_options = {
							pp30_filing: frm.doc.name,
							company: frm.doc.company,
							company_tax_address: frm.doc.combined_filing
								? ""
								: frm.doc.company_tax_address,
							from_date: "",
							to_date: "",
							vat_type,
						};
						frappe.set_route("query-report", "VAT Report");
					},
					__("View")
				);
			}
		}
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Get VAT Entries"), () => {
				frappe.confirm(__("Replace the current VAT entry selection?"), () => {
					frm.call("get_vat_entries").then(() => frm.refresh_fields());
				});
			});
		}
	},
});
