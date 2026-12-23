// Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
// For license information, please see license.txt

const pp30_selection = "erpnext_thailand_localization.thai_vat.doctype.pp30_filing.selection";

frappe.ui.form.on("PP30 Filing", {
	add_completion_actions(frm) {
		if (frm.doc.docstatus !== 1 || !frm.perm.some((perm) => perm.submit)) return;
		const service = "erpnext_thailand_localization.thai_vat.service.pp30_status";
		const payable_fields =
			frm.doc.filing_type === "Additional Filing"
				? ["total_payable"]
				: ["vat_payable", "surcharge", "penalty", "total_payable"];
		if (
			frm.doc.filing_status === "Submitted" &&
			!payable_fields.some((field) => flt(frm.doc[field]) > 0)
		) {
			frm.page.set_primary_action(__("Mark Complete"), () => {
				const fields =
					erpnext_thailand_localization.monthly_filing.confirmation_fields(frm);
				if (!fields) return;
				frappe.prompt(
					[
						...fields,
						{
							fieldname: "confirmation_date",
							fieldtype: "Date",
							label: __("Confirmation Date"),
							reqd: 1,
							default: frappe.datetime.get_today(),
						},
						{
							fieldname: "note",
							fieldtype: "Small Text",
							label: __("Confirmation Reference / Note"),
							reqd: 1,
						},
					],
					async (values) => {
						await frappe.call({
							method: `${service}.complete_no_payment`,
							args: {
								name: frm.doc.name,
								confirmation_date: values.confirmation_date,
								note: values.note,
							},
						});
						await frm.reload_doc();
					},
					__("Confirm No Payment Due"),
					__("Mark Complete")
				);
			});
		}
		if (frm.doc.filing_status === "Complete (No-Payment)") {
			frm.add_custom_button(__("Undo No-Payment Completion"), () => {
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
					async (values) => {
						await frappe.call({
							method: `${service}.undo_no_payment_completion`,
							args: { name: frm.doc.name, reason: values.reason },
						});
						await frm.reload_doc();
					}
				);
			});
		}
	},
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
		await update_allocation_visibility(frm);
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
	async original_filing(frm) {
		for (const field of ["sales_vat_adjustment", "purchase_vat_adjustment"]) {
			for (const row of frm.doc[field] || []) {
				await frappe.model.set_value(row.doctype, row.name, {
					prior_filing: "",
					prior_row_id: "",
				});
				if (row.action?.startsWith("Remove ")) {
					await frappe.model.set_value(row.doctype, row.name, "source_name", "");
				}
			}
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
		$(frm.wrapper).on("grid-row-render", (event, grid_row) => {
			if (grid_row.doc.parentfield === "purchase_entries") {
				update_purchase_allocation_editability(frm, grid_row);
			}
			const options = {
				sales_vat_adjustment: ["Add Sales VAT", "Remove Purchase VAT"],
				purchase_vat_adjustment: ["Add Purchase VAT", "Remove Sales VAT"],
			}[grid_row.doc.parentfield];
			if (!options) return;
			const action = grid_row.docfields.find((field) => field.fieldname === "action");
			action.options = options.join("\n");
			grid_row.set_field_property("action", "options", action.options);
		});
		for (const field of ["sales_vat_adjustment", "purchase_vat_adjustment"]) {
			frm.set_query("source_name", field, (doc, cdt, cdn) => {
				const row = locals[cdt][cdn];
				if (row.action?.startsWith("Remove ")) {
					return {
						query: `${pp30_selection}.get_removal_entries`,
						filters: { original_filing: doc.original_filing || "" },
					};
				}
				return {
					query: `${pp30_selection}.get_addition_entries`,
					filters: {
						company: doc.company,
						...(doc.combined_filing
							? {}
							: { company_tax_address: doc.company_tax_address }),
					},
				};
			});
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
		erpnext_thailand_localization.monthly_filing.lock_reference(frm);
		update_allocation_visibility(frm);
		frm.trigger("add_completion_actions");
		if (frm.doc.filing_status) {
			const colors = {
				Draft: "red",
				Submitted: "blue",
				"Complete (Paid)": "green",
				"Complete (No-Payment)": "green",
				Cancelled: "gray",
			};
			frm.page.set_indicator(__(frm.doc.filing_status), colors[frm.doc.filing_status]);
		}
		if (frm.payment_journal_action) {
			frm.payment_journal_action.closest("li").remove();
			frm.payment_journal_action = null;
		}
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.filing_status === "Submitted" &&
			(frm.doc.filing_type === "Additional Filing"
				? frm.doc.total_payable
				: frm.doc.vat_payable) > 0
		) {
			if (frappe.model.can_create("Journal Entry")) {
				frm.payment_journal_action = frm.page.add_action_item(__("Make Payment"), () => {
					const fields =
						erpnext_thailand_localization.monthly_filing.confirmation_fields(frm);
					if (!fields) return;
					frappe.prompt(
						[
							...fields,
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
						__("Make Payment")
					);
				});
			}
		}
		if (!frm.is_new() && frm.doc.docstatus > 0) {
			frm.add_custom_button(
				__("Accounting Ledger"),
				() => {
					if (
						frm.doc.filing_type === "Additional Filing" &&
						!frm.doc.adjustment_journal_entry
					) {
						frappe.msgprint(__("This filing has no accounting entry."));
						return;
					}
					frappe.route_options = {
						company: frm.doc.company,
						voucher_no:
							frm.doc.filing_type === "Additional Filing"
								? frm.doc.adjustment_journal_entry
								: frm.doc.name,
						from_date:
							frm.doc.filing_type === "Additional Filing" ? "" : frm.doc.filing_date,
						to_date:
							frm.doc.filing_type === "Additional Filing" ? "" : frm.doc.filing_date,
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
	form_render(frm, cdt, cdn) {
		return update_purchase_allocation_editability(
			frm,
			frm.fields_dict.purchase_entries.grid.grid_rows_by_docname[cdn]
		);
	},
	purchase_entries_remove(frm) {
		return update_entry_summary(frm);
	},
	async vat_entry(frm, cdt, cdn) {
		await update_purchase_allocation_editability(
			frm,
			frm.fields_dict.purchase_entries.grid.grid_rows_by_docname[cdn]
		);
		return update_purchase_allocation(frm, cdt, cdn, "allocation_percentage");
	},
	allocation_percentage(frm, cdt, cdn) {
		return update_purchase_allocation(frm, cdt, cdn, "allocation_percentage");
	},
	claimable_vat(frm, cdt, cdn) {
		return update_purchase_allocation(frm, cdt, cdn, "claimable_vat");
	},
});

async function update_purchase_allocation_editability(frm, grid_row) {
	if (!grid_row) return;
	const entry_name = grid_row.doc.vat_entry;
	const fields = ["allocation_percentage", "claimable_vat"];
	for (const field of fields) {
		grid_row.docfields.find((df) => df.fieldname === field).read_only = 1;
		grid_row.toggle_editable(field, false);
	}
	if (!entry_name) {
		grid_row.doc.pending_allocation = 0;
		return;
	}
	const { message } = await frappe.db.get_value(
		"Purchase VAT Entry",
		entry_name,
		"allocate_purchase_vat"
	);
	if (grid_row.doc.vat_entry !== entry_name) return;
	grid_row.doc.pending_allocation = message?.allocate_purchase_vat ? 1 : 0;
	grid_row.refresh_field("pending_allocation");
	for (const field of fields) {
		const editable = frm.doc.docstatus === 0 && Boolean(message?.allocate_purchase_vat);
		grid_row.docfields.find((df) => df.fieldname === field).read_only = editable ? 0 : 1;
		grid_row.toggle_editable(field, editable);
	}
}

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
	await update_entry_summary(frm);
}

async function update_entry_summary(frm) {
	if (frm.doc.docstatus !== 0 || frm.doc.filing_type !== "Regular Filing") return;
	frm.entry_summary_queue = (frm.entry_summary_queue || Promise.resolve())
		.catch(() => {})
		.then(() => frm.call("preview_entry_summary"))
		.then(() => frm.refresh_fields());
	return frm.entry_summary_queue;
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
		return initialize_adjustment(cdt, cdn, "Sales");
	},
	purchase_vat_adjustment_add(frm, cdt, cdn) {
		return initialize_adjustment(cdt, cdn, "Purchase");
	},
	async action(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const direction = row.action?.includes("Sales") ? "Sales" : "Purchase";
		await frappe.model.set_value(cdt, cdn, {
			direction,
			source_doctype: direction + " VAT Entry",
			source_name: "",
			prior_filing: "",
			prior_row_id: "",
		});
		await update_adjustment_summary(frm);
	},
	sales_vat_adjustment_remove(frm) {
		return update_adjustment_summary(frm);
	},
	purchase_vat_adjustment_remove(frm) {
		return update_adjustment_summary(frm);
	},
	async source_name(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		await frappe.model.set_value(cdt, cdn, "prior_row_id", "");
		if (!row.source_name || !row.action?.startsWith("Remove ")) {
			await update_adjustment_summary(frm);
			return;
		}
		const source = row.source_name;
		const action = row.action;
		const original = frm.doc.original_filing;
		const { message } = await frm.call("get_adjustment_prior_row", {
			action,
			source_name: source,
			parentfield: row.parentfield,
		});
		if (
			row.source_name === source &&
			row.action === action &&
			frm.doc.original_filing === original
		) {
			await frappe.model.set_value(cdt, cdn, "prior_row_id", message);
			await update_adjustment_summary(frm);
		}
	},
});

async function update_adjustment_summary(frm) {
	if (frm.doc.docstatus !== 0 || frm.doc.filing_type !== "Additional Filing") return;
	frm.adjustment_summary_queue = (frm.adjustment_summary_queue || Promise.resolve())
		.catch(() => {})
		.then(() => frm.call("preview_adjustment_summary"))
		.then(() => frm.refresh_fields());
	return frm.adjustment_summary_queue;
}

async function initialize_adjustment(cdt, cdn, direction) {
	await frappe.model.set_value(cdt, cdn, {
		action: `Add ${direction} VAT`,
		direction,
		source_doctype: `${direction} VAT Entry`,
	});
}

async function update_allocation_visibility(frm) {
	const grid = frm.fields_dict.purchase_entries.grid;
	const company = frm.doc.company;
	for (const field of ["allocation_percentage", "claimable_vat"]) {
		grid.toggle_display(field, false);
	}
	if (!company) return;
	const { message } = await frappe.db.get_value(
		"Company",
		company,
		"custom_enable_purchase_vat_pending_allocation"
	);
	if (frm.doc.company !== company) return;
	const enabled = Boolean(message?.custom_enable_purchase_vat_pending_allocation);
	for (const field of ["allocation_percentage", "claimable_vat"]) {
		grid.toggle_display(field, enabled);
	}
}
