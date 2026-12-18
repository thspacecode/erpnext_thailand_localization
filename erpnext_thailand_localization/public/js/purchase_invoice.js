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
					fieldname: "allocate_purchase_vat",
					label: __("Allocate Purchase VAT"),
					fieldtype: "Check",
					hidden: !frm.doc.__onload?.enable_purchase_vat_pending_allocation,
				},
				{
					fieldname: "tax_invoice_number",
					label: __("Tax Invoice No"),
					default: frm.doc.bill_no,
					read_only: Boolean(frm.doc.bill_no),
					fieldtype: "Data",
					reqd: 1,
				},
				{
					fieldname: "tax_invoice_date",
					label: __("Tax Invoice Date"),
					default: frm.doc.bill_date,
					read_only: Boolean(frm.doc.bill_date),
					fieldtype: "Date",
					reqd: 1,
				},
				{
					fieldname: "tax_posting_date",
					label: __("Posting Date"),
					default: frappe.datetime.get_today(),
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
		for (const fieldname of ["bill_no", "bill_date", "custom_vat_posting_date"]) {
			frm.set_df_property(fieldname, "read_only", frm.doc.docstatus !== 0);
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
