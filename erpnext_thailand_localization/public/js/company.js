frappe.ui.form.on("Company", {
	setup(frm) {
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
