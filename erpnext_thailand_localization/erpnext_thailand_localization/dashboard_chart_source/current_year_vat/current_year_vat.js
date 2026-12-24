frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Current Year VAT"] = {
	method: "erpnext_thailand_localization.erpnext_thailand_localization.dashboard_chart_source.current_year_vat.current_year_vat.get",
	filters: [],
};
