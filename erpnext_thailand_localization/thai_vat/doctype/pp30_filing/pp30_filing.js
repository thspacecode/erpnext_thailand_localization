// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("PP30 Filing", {
	setup(frm) {
		frm.set_query("company_tax_address", "branches", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company, disabled: 0 },
		}));
	},
	refresh(frm) {
		if (!frm.is_new()) {
			for (const [label, vat_type] of [
				[__("Purchase VAT Report"), "Purchase"],
				[__("Sales VAT Report"), "Sales"],
			]) {
				frm.add_custom_button(
					label,
					() => {
						if (frm.is_dirty()) {
							frappe.msgprint(__("Save the PP30 before opening the VAT Report."));
							return;
						}
						frappe.route_options = {
							pp30_filing: frm.doc.name,
							company: frm.doc.company,
							company_tax_address: frm.doc.combined_filing
								? ""
								: frm.doc.company_tax_address,
							from_date: "",
							to_date: "",
							vat_type,
						};
						frappe.set_route("query-report", "VAT Report");
					},
					__("View")
				);
			}
		}
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Get VAT Entries"), () => {
				frappe.confirm(__("Replace the current VAT entry selection?"), () => {
					frm.call("get_vat_entries").then(() => frm.refresh_fields());
				});
			});
		}
	},
});

frappe.ui.form.on("PP30 Purchase Entry", {
	vat_entry(frm, cdt, cdn) {
		return update_purchase_allocation(frm, cdt, cdn, "allocation_percentage");
	},
	allocation_percentage(frm, cdt, cdn) {
		return update_purchase_allocation(frm, cdt, cdn, "allocation_percentage");
	},
	claimable_vat(frm, cdt, cdn) {
		return update_purchase_allocation(frm, cdt, cdn, "claimable_vat");
	},
});

async function update_purchase_allocation(frm, cdt, cdn, changed_field) {
	const row = locals[cdt][cdn];
	if (!row.vat_entry || frm.doc.docstatus !== 0) return;
	frm.purchase_allocation_updates = frm.purchase_allocation_updates || {};
	if (frm.purchase_allocation_updates[cdn]) return;
	frm.purchase_allocation_updates[cdn] = true;
	try {
		const entry_name = row.vat_entry;
		const result = await frappe.db.get_value("Purchase VAT Entry", entry_name, "tax_amount");
		if (row.vat_entry !== entry_name) return;
		const total = flt(result.message.tax_amount);
		let percentage = flt(row.allocation_percentage);
		let claim = flt(row.claimable_vat, 2);
		if (changed_field === "claimable_vat") {
			if (claim < Math.min(0, total) || claim > Math.max(0, total)) {
				frappe.throw(__("Claimable VAT must be between zero and the VAT Entry amount."));
			}
			percentage = total ? (claim / total) * 100 : 100;
		} else {
			if (percentage < 0 || percentage > 100) {
				frappe.throw(__("Claimable VAT percentage must be between zero and 100."));
			}
			claim = flt((total * percentage) / 100, 2);
		}
		await frappe.model.set_value(cdt, cdn, {
			allocation_percentage: percentage,
			claimable_vat: claim,
			non_claimable_vat: flt(total - claim, 2),
		});
	} finally {
		delete frm.purchase_allocation_updates[cdn];
	}
}
