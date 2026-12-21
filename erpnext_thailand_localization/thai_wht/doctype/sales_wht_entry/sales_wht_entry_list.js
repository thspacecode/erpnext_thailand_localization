frappe.listview_settings["Sales WHT Entry"] = {
	formatters: {
		certificate_status(value) {
			const colors = {
				"Certificate Received": "green",
				"Certificate Pending": "amber",
			};
			const label = frappe.utils.escape_html(__(value || ""));
			const color = colors[value];
			return color ? `<span class="indicator-pill ${color}">${label}</span>` : label;
		},
	},
};
