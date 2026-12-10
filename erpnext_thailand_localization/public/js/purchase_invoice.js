frappe.ui.form.on("Purchase Invoice", {
	create_tax_invoice(frm) {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Save the Purchase Invoice before creating a Tax Invoice."));
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Purchase VAT Entry"),
			fields: [
				{
					fieldname: "tax_invoice_number",
					label: __("Tax Invoice No"),
					fieldtype: "Data",
					reqd: 1,
				},
				{
					fieldname: "tax_invoice_date",
					label: __("Tax Invoice Date"),
					fieldtype: "Date",
					reqd: 1,
					onchange() {
						dialog.set_value("tax_posting_date", dialog.get_value("tax_invoice_date"));
					},
				},
				{
					fieldname: "tax_posting_date",
					label: __("Tax Posting Date"),
					fieldtype: "Date",
					reqd: 1,
				},
			],
			primary_action_label: __("Submit"),
			async primary_action(values) {
				dialog.disable_primary_action();
				try {
					await frm.call({
						doc: frm.doc,
						method: "create_purchase_vat_entry",
						args: values,
						freeze: true,
						freeze_message: __("Creating Purchase VAT Entry..."),
					});
					dialog.hide();
					await frm.reload_doc();
					frappe.show_alert({
						message: __("Purchase VAT Entry created."),
						indicator: "green",
					});
				} finally {
					dialog.enable_primary_action();
				}
			},
		});
		dialog.show();
	},
	refresh(frm) {
		frm.set_df_property("custom_vat_posting_date", "read_only", true);
		for (const fieldname of ["bill_no", "bill_date"]) {
			frm.set_df_property(
				fieldname,
				"read_only",
				Boolean(frm.doc.__onload?.has_purchase_vat_entry)
			);
		}
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.__onload?.can_create_tax_invoice &&
			frappe.model.can_write("Purchase Invoice") &&
			frappe.model.can_create("Purchase VAT Entry") &&
			frappe.model.can_submit("Purchase VAT Entry")
		) {
			frm.add_custom_button(
				__("Purchase VAT Entry"),
				() => frm.events.create_tax_invoice(frm),
				__("Create")
			);
		}
	},
});
