frappe.listview_settings["PP30 Filing"] = {
	formatters: {
		filing_type(value) {
			const colors = {
				"Regular Filing": "blue",
				"Additional Filing": "amber",
			};
			const label = frappe.utils.escape_html(__(value || ""));
			const color = colors[value];
			return color ? `<span class="indicator-pill ${color}">${label}</span>` : label;
		},
	},
};
