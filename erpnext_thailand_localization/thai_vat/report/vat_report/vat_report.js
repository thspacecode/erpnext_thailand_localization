frappe.query_reports["VAT Report"] = {
	onload(report) {
		const render_summary = report.render_summary.bind(report);
		report.render_summary = (summary) => {
			report.vat_summary = summary;
			render_summary(summary);
		};
	},
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
			on_change(report) {
				report.set_filter_value("company_tax_address", "");
				report.refresh();
			},
		},
		{
			fieldname: "vat_type",
			label: __("VAT Type"),
			fieldtype: "Select",
			options: "Purchase\nSales",
			default: "Purchase",
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1,
		},
		{
			fieldname: "company_tax_address",
			label: __("Company Tax Address"),
			fieldtype: "Link",
			options: "Address",
			get_query() {
				return {
					filters: {
						link_doctype: "Company",
						link_name: frappe.query_report.get_filter_value("company"),
					},
				};
			},
		},
	],
};
