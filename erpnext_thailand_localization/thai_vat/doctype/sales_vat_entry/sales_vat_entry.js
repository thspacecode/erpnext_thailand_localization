frappe.ui.form.on("Sales VAT Entry", {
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
			async () => {
				const { message } = await frm.call("get_accounting_ledger_filters");
				frappe.route_options = message;
				frappe.set_route("query-report", "General Ledger");
			},
			__("View")
		);
	},
});
