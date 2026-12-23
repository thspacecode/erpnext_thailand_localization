frappe.provide("erpnext_thailand_localization.entry_filing");

erpnext_thailand_localization.entry_filing.get_indicator = function (doc) {
	const status = doc.filing_status || "Submitted";
	const colors = { Submitted: "blue", Filed: "green", "Non-Deductible": "gray" };
	return [__(status), colors[status], `filing_status,=,${status}`];
};

erpnext_thailand_localization.entry_filing.set_indicator = function (frm) {
	if (frm.doc.docstatus !== 1) return;
	const [label, color] = erpnext_thailand_localization.entry_filing.get_indicator(frm.doc);
	frm.page.set_indicator(label, color);
};
