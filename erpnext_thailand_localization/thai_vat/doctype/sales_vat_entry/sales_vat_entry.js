frappe.ui.form.on("Sales VAT Entry", {
	setup(frm) {
		frm.script_manager.make(erpnext_thailand_localization.VATEntryController);
		frm.cscript.setup();
	},
});
