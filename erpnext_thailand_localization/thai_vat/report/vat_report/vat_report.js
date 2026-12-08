frappe.query_reports["VAT Report"] = {
	set_pp30_filter_state(report) {
		const read_only = Boolean(report.get_filter_value("pp30_filing"));
		for (const fieldname of ["company", "from_date", "to_date"]) {
			const filter = report.get_filter(fieldname);
			filter.df.read_only = read_only;
			if (["from_date", "to_date"].includes(fieldname)) {
				filter.df.reqd = !read_only;
			}
			filter.refresh();
		}
	},
	onload(report) {
		report.report_settings.set_pp30_filter_state(report);
		if (report.get_filter_value("pp30_filing")) {
			report.set_filter_value({ from_date: "", to_date: "" });
		}
		const render_summary = report.render_summary.bind(report);
		report.render_summary = (summary) => {
			report.vat_summary = summary;
			render_summary(summary);
		};
	},
	filters: [
		{
			fieldname: "pp30_filing",
			label: __("PP30 Filing"),
			fieldtype: "Link",
			options: "PP30 Filing",
			on_change(report) {
				report.report_settings.set_pp30_filter_state(report);
				const name = report.get_filter_value("pp30_filing");
				if (!name) {
					report.refresh();
					return;
				}
				frappe.db.get_doc("PP30 Filing", name).then((filing) => {
					return report.set_filter_value({
						company: filing.company,
						company_tax_address: filing.combined_filing
							? ""
							: filing.company_tax_address,
						from_date: "",
						to_date: "",
					});
				});
			},
		},
		{
			fieldname: "vat_type",
			label: __("Direction"),
			fieldtype: "Select",
			options: "Sales\nPurchase",
			default: "Purchase",
			reqd: 1,
		},
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
			on_change(report) {
				if (!report.get_filter_value("pp30_filing")) {
					report.set_filter_value("company_tax_address", "");
				}
				report.refresh();
			},
		},
		{
			fieldname: "company_tax_address",
			label: __("Company Address"),
			fieldtype: "Link",
			options: "Address",
			get_query() {
				return {
					query: "frappe.contacts.doctype.address.address.address_query",
					filters: {
						link_doctype: "Company",
						link_name: frappe.query_report.get_filter_value("company"),
					},
				};
			},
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
	],
};
