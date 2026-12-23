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

	async onload() {
		await this.set_default_tax_period();
		await this.set_default_company_address();
	}

	refresh() {
		const frm = this.frm;
		erpnext_thailand_localization.monthly_filing.lock_reference(frm);
		this.add_payment_button();
		this.add_adjustment_ledger_button();
		this.add_accounting_ledger_button();
		this.add_completion_actions();
		this.set_status_indicator();
		if (this.rdprep_export_action) {
			this.rdprep_export_action.closest("li").remove();
			this.rdprep_export_action = null;
		}
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.filing_status === "Submitted" &&
			frm.perm.some((permission) => permission.read)
		) {
			this.rdprep_export_action = frm.page.add_action_item(__("Export for RDPrep"), () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Save your changes before exporting."));
					return;
				}
				frappe.confirm(
					`<p>${__(
						"Use these settings when importing the exported file into RDPrep."
					)}</p>
					<div class="table-responsive">
						<table class="table table-bordered table-sm">
							<thead>
								<tr><th scope="col">${__("Setting")}</th><th scope="col">${__("Value")}</th></tr>
							</thead>
							<tbody>
								<tr><th scope="row">${__("Delimiter")}</th><td>${__("Pipe")} (<code>|</code>)</td></tr>
								<tr><th scope="row">${__("Header row")}</th><td>${__("Included")}</td></tr>
								<tr><th scope="row">${__("Date format")}</th><td>${__(
						"Gregorian"
					)} <code>YYYY-MM-DD</code></td></tr>
								<tr><th scope="row">${__("Column mapping")}</th><td>${__("Map columns by header name.")}</td></tr>
							</tbody>
						</table>
					</div>
					<p>${__("Continue with the export?")}</p>`,
					async () => {
						await frappe.call({
							method: "erpnext_thailand_localization.thai_wht.service.rdprep_export.validate_rdprep_export",
							args: { doctype: frm.doc.doctype, name: frm.doc.name },
							freeze: true,
							freeze_message: __("Checking RDPrep export..."),
						});
						const params = new URLSearchParams({
							doctype: frm.doc.doctype,
							name: frm.doc.name,
						});
						window.location.assign(
							`/api/method/erpnext_thailand_localization.thai_wht.service.rdprep_export.download_rdprep?${params}`
						);
					}
				);
			});
		}
		if (
			["Complete (Paid)", "Complete (No-Payment)"].includes(frm.doc.filing_status) ||
			!frm.page.actions.find("li > a.dropdown-item").length
		) {
			frm.page.hide_actions_menu();
		}
	}

	add_adjustment_ledger_button() {
		const frm = this.frm;
		if (frm.is_new() || frm.doc.docstatus !== 0 || frm.doc.filing_type !== "Additional Filing")
			return;
		frm.add_custom_button(__("Make Additional Filing Ledger"), async () => {
			if (frm.is_dirty()) await frm.save();
			const { message } = await frappe.call({
				method: "erpnext_thailand_localization.thai_wht.service.pnd_adjustment_accounting.make_adjustment_journal",
				args: { filing_doctype: frm.doctype, source_name: frm.doc.name },
			});
			await frm.reload_doc();
			const [journal] = frappe.model.sync(message);
			frappe.set_route("Form", journal.doctype, journal.name);
		});
	}

	add_accounting_ledger_button() {
		const frm = this.frm;
		if (frm.is_new() || frm.doc.docstatus === 0) return;
		frm.add_custom_button(
			__("Accounting Ledger"),
			() => {
				const additional = frm.doc.filing_type === "Additional Filing";
				if (additional && !frm.doc.adjustment_journal_entry) {
					frappe.msgprint(__("This filing has no accounting entry."));
					return;
				}
				frappe.route_options = {
					company: frm.doc.company,
					voucher_no: additional ? frm.doc.adjustment_journal_entry : frm.doc.name,
					from_date: additional ? "" : frm.doc.filed_date,
					to_date: additional ? "" : frm.doc.filed_date,
					categorize_by: "",
					show_cancelled_entries: frm.doc.docstatus === 2,
				};
				frappe.set_route("query-report", "General Ledger");
			},
			__("View")
		);
	}

	add_completion_actions() {
		const frm = this.frm;
		if (frm.doc.docstatus !== 1 || !frm.perm.some((perm) => perm.submit)) return;
		const service = "erpnext_thailand_localization.thai_wht.service.pnd_status";
		const payable_fields = ["total_tax_amount", "surcharge_amount", "grand_total"];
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
								doctype: frm.doc.doctype,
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
							args: {
								doctype: frm.doc.doctype,
								name: frm.doc.name,
								reason: values.reason,
							},
						});
						await frm.reload_doc();
					}
				);
			});
		}
	}

	set_status_indicator() {
		const colors = {
			Draft: "red",
			Submitted: "blue",
			"Complete (Paid)": "green",
			"Complete (No-Payment)": "green",
			Cancelled: "gray",
		};
		if (this.frm.doc.filing_status) {
			this.frm.page.set_indicator(
				__(this.frm.doc.filing_status),
				colors[this.frm.doc.filing_status]
			);
		}
	}

	add_payment_button() {
		const frm = this.frm;
		if (this.payment_journal_action) {
			this.payment_journal_action.closest("li").remove();
			this.payment_journal_action = null;
		}
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.filing_status === "Submitted" &&
			frm.doc.grand_total > 0
		) {
			if (frappe.model.can_create("Journal Entry")) {
				this.payment_journal_action = frm.page.add_action_item(__("Make Payment"), () => {
					if (frm.is_dirty()) {
						frappe.msgprint(__("Save your changes before creating a payment."));
						return;
					}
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
								method: "erpnext_thailand_localization.thai_wht.service.pnd_payment.make_payment",
								args: {
									filing_doctype: frm.doc.doctype,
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
						__("Pay PND"),
						__("Make Payment")
					);
				});
			}
		}
	}

	async company() {
		if (this.frm.doc.docstatus !== 0) return;
		await this.clear_company_address();
		await this.clear_original_filing();
		await this.set_default_company_address();
	}

	filing_type() {
		if (this.frm.doc.filing_type !== "Additional Filing") {
			return this.frm.set_value({ original_filing: null, additional_filing_no: 0 });
		}
	}

	company_address() {
		this.clear_original_filing();
	}

	clear_original_filing() {
		if (this.frm.doc.docstatus === 0 && this.frm.doc.original_filing) {
			return this.frm.set_value("original_filing", null);
		}
	}

	items_remove() {
		this.calculate_totals();
	}

	set_queries() {
		this.frm.set_query("adjustment_journal_entry", () => ({
			filters: { company: this.frm.doc.company, docstatus: 1 },
		}));
		const frm = this.frm;
		frm.set_query("original_filing", () => ({
			filters: {
				company: frm.doc.company,
				company_address: frm.doc.company_address,
				tax_period: frm.doc.tax_period,
				filing_type: "Regular Filing",
				docstatus: 1,
			},
		}));
		frm.set_query("surcharge_account", () => ({
			filters: {
				company: frm.doc.company,
				root_type: "Expense",
				account_currency: "THB",
				is_group: 0,
				disabled: 0,
			},
		}));
		frm.set_query("company_address", () => ({
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "Company", link_name: frm.doc.company },
		}));
	}

	set_default_tax_period() {
		const frm = this.frm;
		const period =
			frm.doc.tax_period || frappe.datetime.add_months(frappe.datetime.month_start(), -1);
		const [year, month] = period.split("-");
		const values = {};
		if (!frm.doc.tax_year) values.tax_year = Number(year) + 543;
		if (!frm.doc.tax_month) values.tax_month = month;
		if (frm.doc.docstatus === 0) {
			return frm.set_value(values).then(() => this.update_tax_period());
		}
		// Display legacy periods without changing submitted records in the database.
		Object.assign(frm.doc, values);
		frm.refresh_field("tax_year");
		frm.refresh_field("tax_month");
	}

	tax_year() {
		this.clear_original_filing();
		return this.update_tax_period();
	}

	tax_month() {
		this.clear_original_filing();
		return this.update_tax_period();
	}

	update_tax_period() {
		const frm = this.frm;
		if (frm.doc.docstatus !== 0) return;
		const year = Number(frm.doc.tax_year);
		const month = frm.doc.tax_month;
		if (
			!Number.isInteger(year) ||
			year < 2400 ||
			year > 2999 ||
			!/^(0[1-9]|1[0-2])$/.test(month || "")
		) {
			return frm.set_value("tax_period", null);
		}
		return frm.set_value("tax_period", `${year - 543}-${month}-01`);
	}

	get_purchase_wht_entry() {
		if (this.frm.doc.docstatus !== 0) return;
		return this.get_items();
	}

	async set_default_company_address() {
		const frm = this.frm;
		if (frm.doc.docstatus !== 0 || !frm.doc.company || frm.doc.company_address) return;
		const company = frm.doc.company;
		const { message } = await frappe.call({
			method: "erpnext_thailand_localization.thai_wht.service.pnd_filing.get_default_company_address",
			args: { return_doctype: frm.doc.doctype, company },
		});
		if (
			frm.doc.docstatus === 0 &&
			frm.doc.company === company &&
			!frm.doc.company_address &&
			message
		) {
			await frm.set_value("company_address", message);
		}
	}

	clear_company_address() {
		const frm = this.frm;
		if (frm.doc.company_address) {
			return frm.set_value("company_address", null);
		}
	}

	get_items() {
		const frm = this.frm;
		if (!frm.doc.company || !frm.doc.tax_period) {
			frappe.msgprint(__("Please set Company, Tax Year and Tax Month first."));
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
