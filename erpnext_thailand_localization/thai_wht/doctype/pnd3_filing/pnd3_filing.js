frappe.ui.form.on("PND3 Filing", {
	setup(frm) {
		frm.script_manager.make(erpnext_thailand_localization.PNDFilingController);
		frm.cscript.setup();
	},
});
