// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

const pp30_selection = "erpnext_thailand_localization.thai_vat.doctype.pp30_filing.selection";

frappe.ui.form.on("PP30 Filing", {
	async onload(frm) {
		if (!frm.is_new()) return;
		const { message } = await frappe.call({
			method: `${pp30_selection}.get_defaults`,
			args: { company: frm.doc.company },
		});
		const values = Object.fromEntries(
			Object.entries(message).filter(([field]) => !frm.doc[field])
		);
		if (values.company_tax_address) values.branch_no = message.branch_no || "";
		await frm.set_value(values);
	},
	async company(frm) {
		if (frm.doc.docstatus !== 0 || !frm.doc.company) return;
		const company = frm.doc.company;
		const { message } = await frappe.call({
			method: `${pp30_selection}.get_defaults`,
			args: { company },
		});
		if (frm.doc.company !== company) return;
		await frm.set_value({
			taxpayer_name: message.taxpayer_name,
			tax_id: message.tax_id,
			company_tax_address: message.company_tax_address || "",
			branch_no: message.branch_no || "",
		});
	},
	async company_tax_address(frm) {
		if (frm.doc.docstatus !== 0) return;
		const address = frm.doc.company_tax_address;
		if (!address) {
			await frm.set_value("branch_no", "");
			return;
		}
		const { message } = await frappe.db.get_value("Address", address, "custom_branch_code");
		if (frm.doc.company_tax_address === address) {
			await frm.set_value("branch_no", message.custom_branch_code || "");
		}
	},
	get_purchase_vat_entry(frm) {
		return select_vat_entries(frm, "purchase");
	},
	get_sales_vat_entry(frm) {
		return select_vat_entries(frm, "sales");
	},
	setup(frm) {
		frm.set_query("adjustment_journal_entry", () => ({
			filters: { company: frm.doc.company, docstatus: 1 },
		}));
		frm.set_query("original_filing", () => ({
			filters: {
				company: frm.doc.company,
				tax_year: frm.doc.tax_year,
				tax_month: frm.doc.tax_month,
				company_tax_address: frm.doc.company_tax_address,
				docstatus: 1,
				filing_type: "Regular Filing",
			},
		}));
		for (const [field, direction] of [
			["sales_vat_adjustment", "Sales"],
			["purchase_vat_adjustment", "Purchase"],
		]) {
			frm.set_query("source_name", field, () => ({
				filters: {
					company: frm.doc.company,
					docstatus: 1,
					...(frm.doc.combined_filing
						? {}
						: { company_tax_address: frm.doc.company_tax_address }),
				},
			}));
			frm.set_query("source_doctype", field, () => ({
				filters: { name: direction + " VAT Entry" },
			}));
			for (const category of [
				"source_tax_category",
				"before_tax_category",
				"after_tax_category",
			]) {
				frm.fields_dict[field].grid.update_docfield_property(
					category,
					"hidden",
					direction === "Purchase"
				);
			}
			frm.fields_dict[field].grid.update_docfield_property("direction", "read_only", 1);
			frm.fields_dict[field].grid.update_docfield_property("source_doctype", "read_only", 1);
		}
		frm.set_query("company_tax_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company, disabled: 0 },
		}));
		frm.set_query("company_tax_address", "branches", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company, disabled: 0 },
		}));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.vat_payable > 0) {
			if (frappe.model.can_create("Journal Entry")) {
				frm.add_custom_button(
					__("Payment Journal Entry"),
					() => {
						frappe.prompt(
							[
								{
									fieldname: "bank_account",
									fieldtype: "Link",
									options: "Account",
									label: __("Bank Account"),
									reqd: 1,
									get_query: () => ({
										filters: {
											company: frm.doc.company,
											account_type: "Bank",
											account_currency: "THB",
											is_group: 0,
											disabled: 0,
										},
									}),
								},
								{
									fieldname: "reference_no",
									fieldtype: "Data",
									label: __("Payment Reference"),
									reqd: 1,
								},
								{
									fieldname: "reference_date",
									fieldtype: "Date",
									label: __("Reference Date"),
									reqd: 1,
									default: frappe.datetime.get_today(),
								},
							],
							async ({ bank_account, reference_no, reference_date }) => {
								const { message } = await frappe.call({
									method: "erpnext_thailand_localization.thai_vat.service.pp30_payment.make_payment",
									args: {
										source_name: frm.doc.name,
										bank_account,
										reference_no,
										reference_date,
									},
								});
								await frm.reload_doc();
								const [doc] = frappe.model.sync(message);
								frappe.set_route("Form", doc.doctype, doc.name);
							},
							__("Pay PP30"),
							__("Create")
						);
					},
					__("Create")
				);
			}
		}
		if (!frm.is_new() && frm.doc.docstatus > 0 && frm.doc.filing_type === "Regular Filing") {
			frm.add_custom_button(
				__("Accounting Ledger"),
				() => {
					frappe.route_options = {
						company: frm.doc.company,
						voucher_no: frm.doc.name,
						from_date: frm.doc.filing_date,
						to_date: frm.doc.filing_date,
						categorize_by: "",
						show_cancelled_entries: frm.doc.docstatus === 2,
					};
					frappe.set_route("query-report", "General Ledger");
				},
				__("View")
			);
		}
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
		if (
			frm.doc.docstatus === 0 &&
			frm.doc.filing_type === "Regular Filing" &&
			frm.doc.combined_filing
		) {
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
		});
	} finally {
		delete frm.purchase_allocation_updates[cdn];
	}
}

async function select_vat_entries(frm, direction) {
	if (frm.doc.docstatus !== 0 || frm.doc.filing_type !== "Regular Filing") return;
	if (
		!frm.doc.company ||
		!frm.doc.company_tax_address ||
		!frm.doc.tax_year ||
		!frm.doc.tax_month
	) {
		frappe.msgprint(__("Select Company, Company Tax Address and filing period first."));
		return;
	}
	const doctype = direction === "purchase" ? "Purchase VAT Entry" : "Sales VAT Entry";
	await frappe.model.with_doctype(doctype);
	const previous = frappe.datetime.add_months(frappe.datetime.get_today(), -1);
	const context = {
		company: frm.doc.company,
		company_tax_address: frm.doc.company_tax_address,
		period_start: `${frm.doc.tax_year - 543}-${frm.doc.tax_month}-01`,
	};
	const selector = new frappe.ui.form.MultiSelectDialog({
		doctype,
		target: frm,
		size: "extra-large",
		primary_action_label: __("Get Entries"),
		columns: ["name", "tax_invoice_date", "party", "tax_base", "tax_amount"],
		setters: [
			{
				fieldname: "invoice_range",
				fieldtype: "DateRange",
				label: __("Tax Invoice Date"),
				default: [
					moment(previous).startOf("month").format("YYYY-MM-DD"),
					moment(previous).endOf("month").format("YYYY-MM-DD"),
				],
			},
			{
				fieldname: "party",
				fieldtype: "Link",
				label: direction === "purchase" ? __("Supplier") : __("Customer"),
				options: direction === "purchase" ? "Supplier" : "Customer",
			},
		],
		get_query: () => ({ query: `${pp30_selection}.get_entries`, filters: context }),
		async action(entries) {
			if (!entries.length) return;
			if (
				frm.doc.company !== context.company ||
				frm.doc.company_tax_address !== context.company_tax_address ||
				`${frm.doc.tax_year - 543}-${frm.doc.tax_month}-01` !== context.period_start
			) {
				frappe.throw(__("Filing details changed. Open the selector again."));
			}
			await frm.call("add_vat_entries", { direction, entries });
			frm.dirty();
			frm.refresh_fields();
			selector.dialog.hide();
		},
	});
}

frappe.ui.form.on("PP30 Adjustment", {
	sales_vat_adjustment_add(frm, cdt, cdn) {
		return frappe.model.set_value(cdt, cdn, {
			direction: "Sales",
			source_doctype: "Sales VAT Entry",
		});
	},
	purchase_vat_adjustment_add(frm, cdt, cdn) {
		return frappe.model.set_value(cdt, cdn, {
			direction: "Purchase",
			source_doctype: "Purchase VAT Entry",
		});
	},
	async direction(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		await frappe.model.set_value(cdt, cdn, {
			source_doctype: row.direction === "Sales" ? "Sales VAT Entry" : "Purchase VAT Entry",
			source_name: "",
			prior_filing: "",
			prior_row_id: "",
		});
	},
	async prior_filing(frm, cdt, cdn) {
		await frappe.model.set_value(cdt, cdn, "prior_row_id", "");
	},
	async select_prior_row(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.prior_filing || !row.direction) {
			frappe.msgprint(__("Select Direction and Prior Filing first."));
			return;
		}
		const prior = row.prior_filing;
		const { message: rows } = await frm.call("get_prior_adjustment_rows", {
			prior_filing: prior,
			direction: row.direction,
		});
		if (!rows.length) {
			frappe.msgprint(__("No filed VAT rows are available."));
			return;
		}
		frappe.prompt(
			[
				{
					fieldname: "selection",
					fieldtype: "Select",
					label: __("Filed Row"),
					reqd: 1,
					options: rows.map((r, i) => ({
						label: [r.source, r.category, r.id].filter(Boolean).join(" / "),
						value: String(i),
					})),
				},
			],
			async ({ selection }) => {
				if (row.prior_filing !== prior) return;
				const selected = rows[Number(selection)];
				await frappe.model.set_value(cdt, cdn, {
					prior_row_id: selected.id,
					source_doctype:
						row.direction === "Sales" ? "Sales VAT Entry" : "Purchase VAT Entry",
					source_name: selected.source,
					source_tax_category: selected.category,
					after_tax_category: selected.category,
				});
			},
			__("Select Previously Filed Row")
		);
	},
});
