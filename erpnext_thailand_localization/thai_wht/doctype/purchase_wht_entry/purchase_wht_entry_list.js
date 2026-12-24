frappe.listview_settings["Purchase WHT Entry"] = {
	add_fields: ["filing_status"],
	get_indicator(doc) {
		return erpnext_thailand_localization.entry_filing.get_indicator(doc);
	},
};
