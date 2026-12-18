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
			frm.toggle_display(
				field,
				enabled &&
					(field !== "allocate_purchase_vat" || Boolean(frm.doc.allocate_purchase_vat))
			);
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
					show_non_deductible_dialog(frm);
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

function show_non_deductible_dialog(frm) {
	let request = 0;
	let ready = false;
	let dialog;
	dialog = new frappe.ui.Dialog({
		title: __("Mark as Non-Deductible"),
		size: "large",
		fields: [
			{
				fieldname: "posting_date",
				fieldtype: "Date",
				label: __("Posting Date"),
				reqd: 1,
				default: frappe.datetime.get_today(),
				onchange: () => update_preview(),
			},
			{
				fieldname: "expense_allowed",
				fieldtype: "Check",
				label: __("Expense Allowed"),
				default: 0,
				onchange: () => update_preview(),
			},
			{
				fieldname: "accounting_preview_section",
				fieldtype: "Section Break",
				hide_border: 1,
				label: __("Accounting Preview"),
				collapsible: 1,
				collapsible_depends_on: "eval:true",
			},
			{ fieldname: "accounting_preview", fieldtype: "HTML" },
		],
		primary_action_label: __("Confirm"),
		async primary_action(values) {
			if (!ready) return;
			dialog.disable_primary_action();
			try {
				await frappe.call({
					method: "erpnext_thailand_localization.thai_vat.service.non_deductible_vat.mark_non_deductible",
					args: { source_name: frm.doc.name, ...values },
					freeze: true,
				});
				dialog.hide();
				await frm.reload_doc();
			} finally {
				if (ready) dialog.enable_primary_action();
			}
		},
	});

	async function update_preview() {
		if (!dialog) return;
		const current = ++request;
		ready = false;
		dialog.disable_primary_action();
		const wrapper = dialog.fields_dict.accounting_preview.$wrapper;
		wrapper.text(__("Loading accounting preview..."));
		const posting_date = dialog.get_value("posting_date");
		if (!posting_date) {
			wrapper.text(__("Select Posting Date to preview accounting."));
			return;
		}
		try {
			const { message } = await frappe.call({
				method: "erpnext_thailand_localization.thai_vat.service.non_deductible_vat.preview_non_deductible",
				args: {
					source_name: frm.doc.name,
					posting_date,
					expense_allowed: dialog.get_value("expense_allowed") || 0,
				},
			});
			if (current !== request) return;
			const escape = frappe.utils.escape_html;
			const money = (value) => escape(format_currency(value, message.currency));
			const rows = message.accounts
				.map(
					(row) => `<tr>
				<td>${escape(row.account)}</td>
				<td class="text-right">${money(row.debit)}</td>
				<td class="text-right">${money(row.credit)}</td></tr>`
				)
				.join("");
			const debit = message.accounts.reduce((sum, row) => sum + Number(row.debit), 0);
			const credit = message.accounts.reduce((sum, row) => sum + Number(row.credit), 0);
			wrapper.html(`<div class="table-responsive"><table class="table table-bordered">
				<thead><tr><th>${escape(__("Account"))}</th>
				<th class="text-right">${escape(__("Debit"))}</th>
				<th class="text-right">${escape(__("Credit"))}</th></tr></thead>
				<tbody>${rows}</tbody><tfoot><tr><td></td>
				<th class="text-right">${money(debit)}</th><th class="text-right">${money(credit)}</th>
				</tr></tfoot></table></div>`);
			ready = true;
			dialog.enable_primary_action();
		} catch {
			if (current === request)
				wrapper.text(
					__("Accounting preview is unavailable. Check the settings and try again.")
				);
		}
	}

	dialog.show();
	update_preview();
}
