frappe.listview_settings["PP30 Filing"] = {
	add_fields: ["filing_status"],
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	get_indicator(doc) {
		const colors = {
			Draft: "red",
			Submitted: "blue",
			"Complete (Paid)": "green",
			"Complete (No-Payment)": "green",
			Cancelled: "gray",
		};
		const status = doc.filing_status || "Draft";
		return [__(status), colors[status], `filing_status,=,${status}`];
	},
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
