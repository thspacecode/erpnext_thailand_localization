// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

/* global erpnext */

frappe.provide("erpnext_thailand_localization");

erpnext_thailand_localization.PNDFilingController = class PNDFilingController extends (
	frappe.ui.form.Controller
) {
	setup() {
		this.set_queries();
	}

	onload() {
		this.set_default_tax_period();
	}

	refresh() {
		const frm = this.frm;
		this.add_get_withholding_tax_entries_button();
		if (frm.doc.docstatus === 1 && frm.perm.some((permission) => permission.read)) {
			frm.add_custom_button(__("Export for RDPrep"), () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Save your changes before exporting."));
					return;
				}
				frappe.confirm(
					__(
						"Use pipe-delimited input with a header in RDPrep. Select Gregorian YYYY-MM-DD dates. Map columns by header name. Leave addressLine1Reference and addressLine2Reference unmapped. Review the street address in RDPrep before filing. Continue?"
					),
					() => {
						const params = new URLSearchParams({
							doctype: frm.doc.doctype,
							name: frm.doc.name,
						});
						window.open(
							`/api/method/erpnext_thailand_localization.thai_wht.service.rdprep_export.download_rdprep?${params}`,
							"_blank",
							"noopener"
						);
					}
				);
			});
		}
	}

	company() {
		this.clear_company_address();
	}

	items_remove() {
		this.calculate_totals();
	}

	set_queries() {
		const frm = this.frm;
		frm.set_query("company_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company },
		}));
	}

	set_default_tax_period() {
		const frm = this.frm;
		if (
			frm.is_new() &&
			(!frm.doc.tax_period || frm.doc.tax_period === frappe.datetime.get_today())
		) {
			frm.set_value("tax_period", frappe.datetime.month_start());
		}
	}

	add_get_withholding_tax_entries_button() {
		const frm = this.frm;
		if (frm.doc.docstatus !== 0) {
			return;
		}

		frm.add_custom_button(
			__("Purchase WHT Entry"),
			() => this.get_items(),
			__("Get Items From")
		);
	}

	clear_company_address() {
		const frm = this.frm;
		if (frm.doc.company_address) {
			frm.set_value("company_address", null);
		}
	}

	get_items() {
		const frm = this.frm;
		if (!frm.doc.company || !frm.doc.tax_period) {
			frappe.msgprint(__("Please set Company and Tax Period first."));
			return;
		}

		erpnext.utils.map_current_doc({
			method: "erpnext_thailand_localization.thai_wht.service.pnd_filing.add_purchase_withholding_tax_entry_to_filing",
			source_doctype: "Purchase WHT Entry",
			target: frm,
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
					fieldname: "payment_date",
					fieldtype: "Date Range",
					label: __("Payment Date"),
					default: [
						frm.doc.tax_period,
						frappe.datetime.add_days(
							frappe.datetime.add_months(frm.doc.tax_period, 1),
							-1
						),
					],
				},
				{
					fieldname: "supplier",
					fieldtype: "Link",
					label: __("Supplier"),
					options: "Supplier",
				},
			],
			get_query_method:
				"erpnext_thailand_localization.thai_wht.service.pnd_filing.get_unfiled_purchase_withholding_tax_entries",
			get_query_filters: {
				return_doctype: frm.doc.doctype,
				company: frm.doc.company,
				tax_period: frm.doc.tax_period,
				docstatus: 1,
			},
		});
	}

	calculate_totals() {
		const frm = this.frm;
		const items = frm.doc.items || [];
		const recipients = new Set(
			items
				.filter((item) => item.recipient_tax_id)
				.map((item) => `${item.recipient_tax_id}:${item.recipient_branch_code || "00000"}`)
		);
		const total_tax_amount = items.reduce((total, item) => total + flt(item.tax_amount), 0);
		return frm.set_value({
			recipient_count: recipients.size,
			attachment_page_count: recipients.size ? Math.ceil(recipients.size / 6) : 0,
			total_base_amount: items.reduce((total, item) => total + flt(item.base_amount), 0),
			total_tax_amount,
			grand_total: total_tax_amount + flt(frm.doc.surcharge_amount),
		});
	}
};
