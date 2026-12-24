frappe.listview_settings["PND53 Filing"] = {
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
};
