frappe.provide("erpnext_thailand_localization");

erpnext_thailand_localization.VATEntryController = class VATEntryController extends (
	frappe.ui.form.Controller
) {
	setup() {
		this.frm.set_query("voucher_type", () => ({
			filters: { name: "Journal Entry" },
		}));
	}

	refresh() {
		erpnext_thailand_localization.entry_filing.set_indicator(this.frm);
	}

	vat_details() {
		this.update_totals();
	}

	update_totals() {
		const rows = this.frm.doc.vat_details || [];
		this.frm.set_value(
			"tax_base",
			rows.reduce((total, row) => total + flt(row.tax_base), 0)
		);
		this.frm.set_value(
			"tax_amount",
			rows.reduce((total, row) => total + flt(row.tax_amount), 0)
		);
	}
};

frappe.ui.form.on("VAT Entry Detail", {
	tax_base(frm) {
		frm.cscript.update_totals();
	},
	tax_amount(frm) {
		frm.cscript.update_totals();
	},
	vat_details_remove(frm) {
		frm.cscript.update_totals();
	},
});
