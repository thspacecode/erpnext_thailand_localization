// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

/* global erpnext */

frappe.provide("erpnext.utils");

frappe.ui.form.on("Sales WHT Entry", {
	setup(frm) {
		frm.trigger("set_queries");
	},

	refresh(frm) {
		frm.trigger("add_get_items_from_payment_entry_button");
		if (frm.add_wht_detail_action) {
			frm.add_wht_detail_action.closest("li").remove();
			frm.add_wht_detail_action = null;
		}
		for (const fieldname of [
			"certificate_number",
			"certificate_date",
			"certificate_attachment",
		]) {
			frm.set_df_property(fieldname, "read_only", frm.doc.docstatus === 1);
		}
		if (frm.doc.docstatus === 1 && frm.doc.certificate_status === "Certificate Pending") {
			if (frm.perm.some((permission) => permission.write)) {
				frm.add_wht_detail_action = frm.page.add_action_item(__("Add WHT Detail"), () =>
					frm.trigger("add_wht_detail")
				);
			}
		}
	},

	add_wht_detail(frm) {
		if (frm.doc.docstatus !== 1 || frm.doc.certificate_status !== "Certificate Pending") {
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Add WHT Detail"),
			fields: [
				{
					fieldname: "certificate_number",
					label: __("Certificate Number"),
					fieldtype: "Data",
				},
				{
					fieldname: "certificate_date",
					label: __("Certificate Date"),
					fieldtype: "Date",
				},
				{
					fieldname: "certificate_attachment",
					label: __("Certificate Attachment"),
					fieldtype: "Attach",
				},
			].map((field) => ({
				...field,
				reqd: 1,
				default: frm.doc[field.fieldname],
				read_only: Boolean(frm.doc[field.fieldname]),
			})),
			primary_action_label: __("Submit"),
			async primary_action(values) {
				dialog.disable_primary_action();
				try {
					await frm.set_value(values);
					await frm.save("Update");
					dialog.hide();
					await frm.reload_doc();
				} finally {
					dialog.enable_primary_action();
				}
			},
		});
		dialog.show();
	},

	items_remove(frm) {
		frm.trigger("calculate_totals");
	},

	set_queries(frm) {
		frm.set_query("customer_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Customer", link_name: frm.doc.customer },
		}));
		frm.set_query("income_type", "items", () => ({ filters: { disabled: 0 } }));
	},

	add_get_items_from_payment_entry_button(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.company) {
			frm.add_custom_button(
				__("Payment Entry"),
				() => frm.trigger("get_items_from_payment_entry"),
				__("Get Items From")
			);
		}
	},

	get_items_from_payment_entry(frm) {
		erpnext.utils.map_current_doc({
			method: "erpnext_thailand_localization.thai_wht.doctype.sales_wht_entry.sales_wht_entry.make_sales_withholding_tax_entry",
			source_doctype: "Payment Entry",
			target: frm,
			date_field: "posting_date",
			setters: [
				{
					fieldname: "company",
					fieldtype: "Link",
					label: __("Company"),
					options: "Company",
					default: frm.doc.company,
					read_only: 1,
				},
				{
					fieldname: "party",
					fieldtype: "Link",
					label: __("Customer"),
					options: "Customer",
					default: frm.doc.customer || undefined,
					read_only: Boolean(frm.doc.customer),
				},
			],
			get_query_method:
				"erpnext_thailand_localization.thai_wht.service.payment_entry.get_payment_entries_with_pending_withholding_tax",
			get_query_filters: {
				docstatus: 1,
				payment_type: "Receive",
				party_type: "Customer",
			},
		});
	},

	calculate_totals(frm) {
		frm.set_value({
			total_base_amount: (frm.doc.items || []).reduce(
				(total, row) => total + flt(row.base_amount),
				0
			),
			total_tax_amount: (frm.doc.items || []).reduce(
				(total, row) => total + flt(row.tax_amount),
				0
			),
		});
	},
});
