frappe.provide("erpnext_thailand_localization.monthly_filing");

erpnext_thailand_localization.monthly_filing.confirmation_fields = function (frm) {
	const reference =
		frm.doc.doctype === "PP30 Filing" ? frm.doc.reference_no : frm.doc.filing_reference;
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save your changes before continuing."));
		return;
	}
	if (!reference || !reference.trim()) {
		frappe.msgprint(__("Enter Filing Reference No before continuing."));
		return;
	}
	const fields = [
		{
			fieldname: "filing_date",
			fieldtype: "Date",
			label: __("Filing Date"),
			default: frm.doc.filing_date || frm.doc.filed_date,
			read_only: 1,
		},
		{
			fieldname: "filing_reference_no",
			fieldtype: "Data",
			label: __("Filing Reference No"),
			default: reference,
			read_only: 1,
		},
	];
	if (frm.doc.filing_type === "Regular Filing") {
		fields.splice(1, 0, {
			fieldname: "filing_timeliness",
			fieldtype: "Data",
			label: __("Filing Timeliness"),
			default: frm.doc.filing_timeliness,
			read_only: 1,
		});
	}
	return fields;
};

erpnext_thailand_localization.monthly_filing.lock_reference = function (frm) {
	const field = frm.doc.doctype === "PP30 Filing" ? "reference_no" : "filing_reference";
	frm.set_df_property(field, "read_only", Boolean(frm.doc[field] && !frm.is_new()));
};
