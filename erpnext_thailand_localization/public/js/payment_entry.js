frappe.ui.form.on("Payment Entry", {
	setup(frm) {
		$(frm.wrapper).on("grid-row-render", (event, grid_row) => {
			if (grid_row.grid.df.fieldname === "deductions") {
				frm.events.lock_payer_borne_tax_row(frm, grid_row);
			}
		});
		frm.make_methods = {
			...(frm.make_methods || {}),
			"Sales WHT Entry": () => frm.trigger("open_sales_withholding_tax_entry"),
			"Purchase WHT Entry": () => frm.trigger("open_purchase_withholding_tax_entry"),
		};
		frm.can_make_methods = {
			...(frm.can_make_methods || {}),
			"Sales WHT Entry": () =>
				frm.events.can_create_withholding_tax_entry(frm, "Sales WHT Entry") &&
				!frm.has_existing_withholding_tax_entry,
			"Purchase WHT Entry": () =>
				frm.events.can_create_withholding_tax_entry(frm, "Purchase WHT Entry") &&
				!frm.has_existing_withholding_tax_entry,
		};
	},

	can_create_withholding_tax_entry(frm, doctype) {
		const requirements = {
			"Sales WHT Entry": {
				payment_type: "Receive",
				party_type: "Customer",
			},
			"Purchase WHT Entry": {
				payment_type: "Pay",
				party_type: "Supplier",
			},
		}[doctype];

		return Boolean(
			requirements &&
				frm.doc.docstatus === 1 &&
				frm.doc.payment_type === requirements.payment_type &&
				frm.doc.party_type === requirements.party_type &&
				frappe.model.can_create(doctype)
		);
	},

	async refresh(frm) {
		await frm.trigger("toggle_withholding_tax_entry_buttons");
	},

	async toggle_withholding_tax_entry_buttons(frm) {
		frm.has_existing_withholding_tax_entry = false;

		const can_create_purchase_entry = frm.events.can_create_withholding_tax_entry(
			frm,
			"Purchase WHT Entry"
		);
		const can_create_sales_entry = frm.events.can_create_withholding_tax_entry(
			frm,
			"Sales WHT Entry"
		);

		if (!can_create_purchase_entry && !can_create_sales_entry) {
			return;
		}

		const { message: has_existing_entry } = await frappe.call({
			method: "erpnext_thailand_localization.thai_wht.service.payment_entry.has_existing_withholding_tax_entry",
			args: { payment_entry: frm.doc.name },
		});
		frm.has_existing_withholding_tax_entry = has_existing_entry;
		if (has_existing_entry) {
			return;
		}

		frm.trigger("add_purchase_withholding_tax_entry_button");
		frm.trigger("add_sales_withholding_tax_entry_button");
	},

	async custom_tax_payment_condition(frm) {
		if (
			frm.doc.docstatus === 0 &&
			(frm.doc.deductions || []).some((row) => row.custom_is_withholding_tax_entry)
		) {
			await frm.events.recalculate_withholding_tax(frm);
		}
	},

	lock_payer_borne_tax_row(frm, grid_row) {
		if (!grid_row.doc.custom_is_payer_borne_tax) return;
		for (const df of grid_row.docfields) {
			if (!frappe.model.no_value_type.includes(df.fieldtype)) {
				df.read_only = 1;
				grid_row.toggle_editable(df.fieldname, false);
			}
		}
	},

	async custom_get_withholding_tax_from_references(frm) {
		await frm.events.get_withholding_tax_from_references(frm);
	},

	add_purchase_withholding_tax_entry_button(frm) {
		if (frm.events.can_create_withholding_tax_entry(frm, "Purchase WHT Entry")) {
			frm.add_custom_button(
				__("Purchase WHT Entry"),
				() => frm.make_new("Purchase WHT Entry"),
				__("Create")
			);
		}
	},

	add_sales_withholding_tax_entry_button(frm) {
		if (frm.events.can_create_withholding_tax_entry(frm, "Sales WHT Entry")) {
			frm.add_custom_button(
				__("Sales WHT Entry"),
				() => frm.make_new("Sales WHT Entry"),
				__("Create")
			);
		}
	},

	open_purchase_withholding_tax_entry(frm) {
		return frappe.model.open_mapped_doc({
			method: "erpnext_thailand_localization.thai_wht.doctype.purchase_wht_entry.purchase_wht_entry.make_purchase_withholding_tax_entry",
			frm,
		});
	},

	open_sales_withholding_tax_entry(frm) {
		return frappe.model.open_mapped_doc({
			method: "erpnext_thailand_localization.thai_wht.doctype.sales_wht_entry.sales_wht_entry.make_sales_withholding_tax_entry",
			frm,
		});
	},

	async recalculate_withholding_tax(frm, refresh_allocations = false) {
		if (frm.doc.docstatus !== 0) return;
		await frm.events.get_withholding_tax_from_references(frm, true, refresh_allocations);
	},

	async get_withholding_tax_from_references(
		frm,
		recalculate = false,
		refresh_allocations = false
	) {
		const has_existing_withholding_tax = (frm.doc.deductions || []).some(
			(row) => row.custom_is_withholding_tax_entry
		);

		if (has_existing_withholding_tax && !recalculate) {
			const should_override = await new Promise((resolve) => {
				frappe.confirm(
					__(
						"This will override the existing withholding tax entries. Do you want to continue?"
					),
					() => resolve(true),
					() => resolve(false)
				);
			});

			if (!should_override) {
				return;
			}
		}

		const requested_values = JSON.stringify(frm.doc);
		const request_id = (frm.wht_request_id || 0) + 1;
		frm.wht_request_id = request_id;
		const { message: deductions = [] } = await frappe.call({
			method: recalculate
				? "erpnext_thailand_localization.thai_wht.service.payment_entry.recalculate_withholding_tax"
				: "erpnext_thailand_localization.thai_wht.service.payment_entry.get_withholding_tax_from_references",
			args: { doc: frm.doc, ...(recalculate ? { refresh_allocations } : {}) },
			freeze: true,
			freeze_message: __("Getting Withholding Tax from References..."),
		});

		if (frm.wht_request_id !== request_id || JSON.stringify(frm.doc) !== requested_values) {
			return;
		}

		const old_tax = (frm.doc.deductions || [])
			.filter((row) => row.custom_is_withholding_tax_entry)
			.reduce(
				(total, row) =>
					total + Math.abs(flt(row.amount)) - flt(row.custom_payer_borne_tax),
				0
			);
		const new_tax = deductions
			.filter((row) => row.custom_is_withholding_tax_entry)
			.reduce(
				(total, row) =>
					total + Math.abs(flt(row.amount)) - flt(row.custom_payer_borne_tax),
				0
			);

		for (const row of [...(frm.doc.deductions || [])]) {
			if (
				(!recalculate && row.custom_is_withholding_tax_entry) ||
				row.custom_is_payer_borne_tax
			) {
				frappe.model.clear_doc(row.doctype, row.name);
			}
		}
		for (const deduction of deductions) {
			const existing =
				recalculate && deduction.custom_is_withholding_tax_entry
					? (frm.doc.deductions || []).find((row) => row.name === deduction.name)
					: null;
			if (existing) {
				Object.assign(existing, deduction);
			} else {
				frm.add_child("deductions", deduction);
			}
		}

		const tax_difference = new_tax - old_tax;
		frm.doc.paid_amount = flt(
			flt(frm.doc.paid_amount) - tax_difference / (flt(frm.doc.source_exchange_rate) || 1),
			precision("paid_amount")
		);
		frm.doc.received_amount = flt(
			flt(frm.doc.received_amount) -
				tax_difference / (flt(frm.doc.target_exchange_rate) || 1),
			precision("received_amount")
		);
		frm.doc.base_paid_amount = flt(
			frm.doc.paid_amount * flt(frm.doc.source_exchange_rate),
			precision("base_paid_amount")
		);
		frm.doc.base_received_amount = flt(
			frm.doc.received_amount * flt(frm.doc.target_exchange_rate),
			precision("base_received_amount")
		);
		frm.events.set_total_allocated_amount(frm);
		frm.refresh_fields();
		frm.dirty();

		const wht_count = deductions.filter((row) => row.custom_is_withholding_tax_entry).length;
		if (wht_count) {
			frappe.show_alert({
				message: __("Added {0} withholding tax deduction row(s).", [wht_count]),
				indicator: "green",
			});
		} else {
			frappe.msgprint(__("No withholding tax was found in the selected references."));
		}
	},
});

frappe.ui.form.on("Payment Entry Deduction", {
	async custom_income_type(frm, cdt, cdn) {
		if (locals[cdt][cdn].custom_is_withholding_tax_entry) {
			await frm.events.recalculate_withholding_tax(frm);
		}
	},
	async custom_tax_rate(frm, cdt, cdn) {
		if (locals[cdt][cdn].custom_is_withholding_tax_entry) {
			await frm.events.recalculate_withholding_tax(frm);
		}
	},
	form_render(frm, cdt, cdn) {
		const grid_row = frm.fields_dict.deductions.grid.grid_rows_by_docname[cdn];
		if (grid_row) frm.events.lock_payer_borne_tax_row(frm, grid_row);
	},
	before_deductions_remove(frm, cdt, cdn) {
		if (locals[cdt][cdn].custom_is_payer_borne_tax) {
			frappe.throw(
				__(
					"Payer-borne tax rows are calculated automatically. Change the tax payment condition instead."
				)
			);
		}
	},
});

frappe.ui.form.on("Payment Entry Reference", {
	async allocated_amount(frm) {
		if ((frm.doc.deductions || []).some((row) => row.custom_is_withholding_tax_entry)) {
			await frm.events.recalculate_withholding_tax(frm, true);
		}
	},
	async references_remove(frm) {
		await frm.events.recalculate_withholding_tax(frm, true);
	},
});
