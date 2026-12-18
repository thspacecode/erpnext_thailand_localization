// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

/* global erpnext */

frappe.ui.form.on("Journal Entry", {
	custom_adjustment_reference_doctype(frm) {
		frm.set_value("custom_adjustment_reference_document", null);
	},
	refresh(frm) {
		frm.trigger("add_get_pnd_filing_buttons");
		frm.trigger("add_create_vat_entry_button");
	},

	async add_create_vat_entry_button(frm) {
		if (frm.doc.docstatus !== 1) {
			return;
		}
		const { message: company } = await frappe.db.get_value("Company", frm.doc.company, [
			"custom_sales_value_added_tax_account",
			"custom_purchase_value_added_tax_account",
		]);
		if (frm.doc.docstatus !== 1) {
			return;
		}
		const types = ["Sales", "Purchase"].filter((direction) => {
			const account = company[`custom_${direction.toLowerCase()}_value_added_tax_account`];
			return account && frm.doc.accounts.some((row) => row.account === account);
		});
		types.forEach((direction) => {
			if (!frappe.model.can_create(`${direction} VAT Entry`)) {
				return;
			}
			frm.add_custom_button(
				direction === "Sales" ? __("Sales VAT Entry") : __("Purchase VAT Entry"),
				() => {
					if (types.length > 1) {
						frappe.throw(
							__(
								"Only Journal Entries with one configured VAT account are supported."
							)
						);
					}
					frappe.model.open_mapped_doc({
						method: "erpnext_thailand_localization.thai_vat.service.journal_entry.make_vat_entry",
						frm,
					});
				},
				__("Create")
			);
		});
	},

	add_get_pnd_filing_buttons(frm) {
		if (frm.doc.docstatus !== 0) {
			return;
		}

		const filing_types = [
			{
				label: __("PND 3 Filing"),
				doctype: "PND3 Filing",
				method: "erpnext_thailand_localization.thai_wht.doctype.pnd3_filing.pnd3_filing.make_journal_entry",
			},
			{
				label: __("PND 53 Filing"),
				doctype: "PND53 Filing",
				method: "erpnext_thailand_localization.thai_wht.doctype.pnd53_filing.pnd53_filing.make_journal_entry",
			},
		];

		filing_types.forEach((filing_type) => {
			if (!frappe.model.can_read(filing_type.doctype)) {
				return;
			}

			frm.add_custom_button(
				filing_type.label,
				() =>
					erpnext.utils.map_current_doc({
						method: filing_type.method,
						source_doctype: filing_type.doctype,
						target: frm,
						setters: [
							{
								fieldname: "company",
								fieldtype: "Link",
								label: __("Company"),
								options: "Company",
								default: frm.doc.company,
							},
						],
						get_query_filters: {
							docstatus: 1,
							...(frm.doc.company ? { company: frm.doc.company } : {}),
						},
					}),
				__("Get Item From")
			);
		});
	},
});
