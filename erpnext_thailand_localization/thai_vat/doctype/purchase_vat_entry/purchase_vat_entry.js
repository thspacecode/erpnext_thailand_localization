// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Purchase VAT Entry", {
	setup(frm) {
		frm.script_manager.make(erpnext_thailand_localization.VATEntryController);
		frm.cscript.setup();
	},
	async refresh(frm) {
		frm.set_df_property(
			"posting_date",
			"read_only",
			Boolean(frm.doc.auto_generated) || frm.doc.docstatus !== 0
		);
		frm.remove_custom_button(__("Convert to Pending Allocation"), __("Actions"));
		frm.remove_custom_button(__("Mark as Non-Deductible"), __("Actions"));
		const company = frm.doc.company;
		let enabled = false;
		if (company) {
			const { message } = await frappe.db.get_value(
				"Company",
				company,
				"custom_enable_purchase_vat_pending_allocation"
			);
			if (frm.doc.company !== company) return;
			enabled = Boolean(message?.custom_enable_purchase_vat_pending_allocation);
		}
		for (const field of ["allocate_purchase_vat", "pending_allocation_account"]) {
			frm.toggle_display(field, enabled);
		}
		if (frm.is_new() || frm.doc.docstatus === 0) {
			return;
		}

		if (
			frm.doc.docstatus === 1 &&
			enabled &&
			!frm.doc.allocate_purchase_vat &&
			!frm.doc.non_deductible &&
			!frm.doc.__onload?.is_filed &&
			frm.doc.voucher_type === "Purchase Invoice" &&
			frappe.model.can_write("Purchase VAT Entry") &&
			frappe.model.can_create("Journal Entry") &&
			frappe.model.can_submit("Journal Entry")
		) {
			frm.add_custom_button(
				__("Convert to Pending Allocation"),
				async () => {
					if (frm.is_dirty()) {
						frappe.msgprint(__("Save the Purchase VAT Entry before conversion."));
						return;
					}
					frappe.prompt(
						{
							fieldname: "posting_date",
							fieldtype: "Date",
							label: __("Conversion Posting Date"),
							reqd: 1,
							default: frappe.datetime.get_today(),
						},
						async (values) => {
							await frappe.call({
								method: "erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation.convert_to_pending_allocation",
								args: {
									source_name: frm.doc.name,
									posting_date: values.posting_date,
								},
								freeze: true,
							});
							await frm.reload_doc();
						},
						__("Convert to Pending Allocation"),
						__("Convert")
					);
				},
				__("Actions")
			);
		}

		if (
			frm.doc.docstatus === 1 &&
			!frm.doc.allocate_purchase_vat &&
			!frm.doc.non_deductible &&
			!frm.doc.__onload?.is_filed &&
			frm.doc.voucher_type === "Purchase Invoice" &&
			frappe.model.can_write("Purchase VAT Entry") &&
			frappe.model.can_create("Journal Entry") &&
			frappe.model.can_submit("Journal Entry")
		) {
			frm.add_custom_button(
				__("Mark as Non-Deductible"),
				() => {
					if (frm.is_dirty()) {
						frappe.msgprint(
							__("Save the Purchase VAT Entry before marking it as non-deductible.")
						);
						return;
					}
					frappe.prompt(
						[
							{
								fieldname: "posting_date",
								fieldtype: "Date",
								label: __("Posting Date"),
								reqd: 1,
								default: frappe.datetime.get_today(),
							},
							{
								fieldname: "expense_allowed",
								fieldtype: "Check",
								label: __("Expense Allowed"),
								default: 0,
							},
						],
						async (values) => {
							await frappe.call({
								method: "erpnext_thailand_localization.thai_vat.service.non_deductible_vat.mark_non_deductible",
								args: { source_name: frm.doc.name, ...values },
								freeze: true,
							});
							await frm.reload_doc();
						},
						__("Mark as Non-Deductible"),
						__("Confirm")
					);
				},
				__("Actions")
			);
		}

		frm.add_custom_button(
			__("Accounting Ledger"),
			() => {
				frappe.route_options = {
					voucher_no: frm.doc.name,
					company: frm.doc.company,
					from_date: frm.doc.posting_date,
					to_date: frm.doc.posting_date,
					categorize_by: "Categorize by Voucher (Consolidated)",
					show_cancelled_entries: frm.doc.docstatus === 2,
					ignore_prepared_report: true,
				};
				frappe.set_route("query-report", "General Ledger");
			},
			__("View")
		);
	},
});
