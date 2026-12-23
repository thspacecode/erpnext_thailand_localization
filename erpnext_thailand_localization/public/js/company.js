frappe.ui.form.on("Company", {
	setup(frm) {
		for (const [fieldname, root_type] of [
			["custom_payer_borne_wht_expense_account", "Expense"],
			["custom_customer_borne_wht_income_account", "Income"],
		]) {
			frm.set_query(fieldname, () => ({
				filters: {
					company: frm.doc.name,
					root_type,
					is_group: 0,
					disabled: 0,
					account_currency: frm.doc.default_currency,
				},
			}));
		}

		frm.set_query("custom_purchase_vat_pending_allocation_account", () => ({
			filters: {
				company: frm.doc.name,
				is_group: 0,
				disabled: 0,
				root_type: "Asset",
				account_type: "Tax",
				account_currency: "THB",
			},
		}));
		frm.set_query("tax_template", "custom_purchase_vat_pending_allocation_templates", () => ({
			filters: {
				company: frm.doc.name,
				disabled: 0,
			},
		}));
		for (const [fieldname, root_type, account_type] of [
			["custom_vat_payable_account", "Liability", "Payable"],
			["custom_non_deductible_purchase_vat_account", "Expense", "Expense Account"],
			["custom_vat_credit_carried_forward_account", "Asset", "Tax"],
		]) {
			frm.set_query(fieldname, () => ({
				filters: {
					company: frm.doc.name,
					is_group: 0,
					disabled: 0,
					root_type,
					account_type,
				},
			}));
		}
		frm.set_query("custom_combined_vat_filing_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: {
				link_doctype: "Company",
				link_name: frm.doc.name,
				disabled: 0,
			},
		}));
	},
});
