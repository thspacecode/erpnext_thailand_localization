for (const doctype of ["Sales Invoice", "Purchase Invoice"]) {
	frappe.ui.form.on(doctype, {
		setup(frm) {
			frm.set_query("custom_tax_adjustment_reason", () => ({
				filters: { note_type: frm.doc.custom_tax_adjustment_type },
			}));
			frm.set_query("custom_tax_adjustment_against", () => ({
				filters: {
					docstatus: 1,
					company: frm.doc.company,
					[doctype === "Sales Invoice" ? "customer" : "supplier"]:
						frm.doc[doctype === "Sales Invoice" ? "customer" : "supplier"],
					currency: frm.doc.currency,
					is_return: 0,
					custom_is_tax_adjustment_note: 0,
				},
			}));
		},
		async custom_is_tax_adjustment_note(frm) {
			if (frm.doc.custom_is_tax_adjustment_note && !frm.doc.custom_tax_adjustment_type) {
				await frm.set_value("custom_tax_adjustment_type", "Debit Note");
			}
		},
		async custom_tax_adjustment_type(frm) {
			if (!frm.doc.custom_is_tax_adjustment_note) return;
			await frm.set_value("custom_tax_adjustment_reason", null);
			await frm.set_value(
				"is_return",
				frm.doc.custom_tax_adjustment_type === "Credit Note" ? 1 : 0
			);
			if (doctype === "Sales Invoice") await frm.set_value("is_debit_note", 0);
		},
		async update_stock(frm) {
			await frm.trigger("custom_tax_adjustment_against");
		},
		async custom_tax_adjustment_against(frm) {
			if (frm.doc.custom_is_tax_adjustment_note) {
				await frm.set_value(
					"return_against",
					frm.doc.update_stock ? frm.doc.custom_tax_adjustment_against : null
				);
			}
		},
	});
}
