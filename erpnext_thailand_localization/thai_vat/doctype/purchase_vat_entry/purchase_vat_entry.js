// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Purchase VAT Entry", {
	setup(frm) {
		frm.script_manager.make(erpnext_thailand_localization.VATEntryController);
		frm.cscript.setup();
	},
	refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus === 0) {
			return;
		}

		frm.add_custom_button(
			__("Accounting Ledger"),
			() => {
				frappe.route_options = {
					voucher_no: frm.doc.name,
					company: frm.doc.company,
					from_date: frm.doc.report_date,
					to_date: frm.doc.report_date,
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
