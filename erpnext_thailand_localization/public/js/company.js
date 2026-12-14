frappe.ui.form.on("Company", {
	setup(frm) {
		for (const [fieldname, root_type] of [
			["custom_vat_payable_account", "Liability"],
			["custom_vat_credit_carried_forward_account", "Asset"],
		]) {
			frm.set_query(fieldname, () => ({
				filters: { company: frm.doc.name, is_group: 0, disabled: 0, root_type },
			}));
		}
		frm.set_query("custom_combined_vat_filing_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: {
				link_doctype: "Company",
				link_name: frm.doc.name,
				disabled: 0,
			},
		}));
	},
});
