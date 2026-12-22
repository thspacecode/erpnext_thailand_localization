import { expect } from "@playwright/test";
import type { DataTable } from "playwright-bdd";
import { Given, When } from "../fixtures";
import type { Field } from "../pages/doctype-form";

Given(
	"these {word} bootstrap VAT invoices exist for the {word} month:",
	async ({ request, bddForm }, status: string, month: string, table: DataTable) => {
		expect(["filed", "unfiled"]).toContain(status);
		const date = new Date(`${await bddForm.today()}T12:00:00Z`);
		date.setUTCDate(1);
		expect(["previous", "current", "three-months-ago"]).toContain(month);
		const offset = month === "three-months-ago" ? 3 : month === "previous" ? 1 : 0;
		date.setUTCMonth(date.getUTCMonth() - offset);
		const period = date.toISOString().slice(0, 7);
		const filedEntries: string[] = [];
		for (const row of table.hashes()) {
			const purchase = row.Doctype === "Purchase Invoice";
			expect(["Sales Invoice", "Purchase Invoice"]).toContain(row.Doctype);
			const response = await request.get(`/api/resource/${row.Doctype}`, {
				params: {
					filters: JSON.stringify({ [purchase ? "bill_no" : "po_no"]: `DM-VAT-${period}-${row.Reference}` }),
					fields: JSON.stringify(["name", "docstatus", "company", purchase ? "supplier" : "customer", "base_net_total", "base_total_taxes_and_charges"]),
				},
			});
			expect(response.ok()).toBeTruthy();
			const invoices = (await response.json()).data;
			expect(invoices).toHaveLength(1);
			const invoice = invoices[0];
			expect(invoice.docstatus).toBe(1);
			expect(invoice.company).toBe("Dunder Mifflin");
			expect(invoice[purchase ? "supplier" : "customer"]).toBe(row.Party);
			expect(invoice.base_net_total).toBe(Number(row.Base));
			expect(invoice.base_total_taxes_and_charges).toBe(Number(row.VAT));
			const doctype = `${purchase ? "Purchase" : "Sales"} VAT Entry`;
			let voucherType = row.Doctype;
			let voucherNo = invoice.name;
			if (row.Reference === "PAYMENT") {
				const payments = await request.get("/api/resource/Payment Entry", {
					params: { filters: JSON.stringify([
						["Payment Entry", "docstatus", "=", 1],
						["Payment Entry Reference", "reference_name", "=", invoice.name],
					]) },
				});
				expect(payments.ok()).toBeTruthy();
				const records = (await payments.json()).data;
				expect(records).toHaveLength(1);
				voucherType = "Payment Entry";
				voucherNo = records[0].name;
			}
			const entries = await request.get(`/api/resource/${doctype}`, {
				params: {
					filters: JSON.stringify({ voucher_type: voucherType, voucher_no: voucherNo, docstatus: 1 }),
					fields: JSON.stringify(["name", "company_tax_address", "tax_base", "tax_amount"]),
				},
			});
			expect(entries.ok()).toBeTruthy();
			const records = (await entries.json()).data;
			expect(records).toHaveLength(1);
			const entry = records[0];
			expect(entry.company_tax_address).toBe("Dunder Mifflin-Billing");
			expect(entry.tax_base).toBe(Number(row.Base));
			expect(entry.tax_amount).toBe(Number(row.VAT));
			const filings = await request.get("/api/resource/PP30 Filing", {
				params: { filters: JSON.stringify([
					["PP30 Filing", "docstatus", "=", 1],
					[purchase ? "PP30 Purchase Entry" : "PP30 Sales Entry", "vat_entry", "=", entry.name],
				]) },
			});
			expect(filings.ok()).toBeTruthy();
			if ((await filings.json()).data.length) filedEntries.push(entry.name);
			bddForm.remembered.set(row["VAT Entry Alias"], entry.name);
		}
		const expected = status === "filed"
			? table.hashes().map((row) => bddForm.rememberedName(row["VAT Entry Alias"]))
			: [];
		expect(filedEntries, `Bootstrap VAT entries must be ${status}`).toEqual(expected);
	}
);

Given(
	"a submitted regular filing exists for the previous month and I remember it as {string}",
	async ({ request, bddForm }, alias: string) => {
		const date = new Date(`${await bddForm.today()}T12:00:00Z`);
		date.setUTCDate(1);
		date.setUTCMonth(date.getUTCMonth() - 1);
		const response = await request.get("/api/resource/PP30 Filing", {
			params: {
				filters: JSON.stringify({
					company: "Dunder Mifflin", company_tax_address: "Dunder Mifflin-Billing",
					tax_year: date.getUTCFullYear() + 543,
					tax_month: String(date.getUTCMonth() + 1).padStart(2, "0"),
					filing_type: "Regular Filing", docstatus: 1, reference_no: "BDD-PP30-REGULAR",
				}),
				fields: JSON.stringify(["name", "filing_timeliness"]),
			},
		});
		expect(response.ok()).toBeTruthy();
		const records = (await response.json()).data;
		expect(records).toHaveLength(1);
		expect(records[0].filing_timeliness).toBe("Within Deadline");
		bddForm.remembered.set(alias, records[0].name);
	}
);

When(
	"I enter the Buddhist year from {int} months ago in field {formField}",
	async ({ bddForm }, months: number, field: Field) => {
		const date = new Date(`${await bddForm.today()}T12:00:00Z`);
		date.setUTCDate(1);
		date.setUTCMonth(date.getUTCMonth() - months);
		await bddForm.enter(field, String(date.getUTCFullYear() + 543));
	}
);

When(
	"I select the month from {int} months ago in select field {formField}",
	async ({ bddForm }, months: number, field: Field) => {
		const date = new Date(`${await bddForm.today()}T12:00:00Z`);
		date.setUTCDate(1);
		date.setUTCMonth(date.getUTCMonth() - months);
		await (await bddForm.input(field)).selectOption(String(date.getUTCMonth() + 1).padStart(2, "0"));
		await bddForm.settle();
	}
);

When(
	"I enter the date range from {int} months ago in field {formField} in the dialog",
	async ({ page, bddForm }, months: number, field: Field) => {
		const date = new Date(`${await bddForm.today()}T12:00:00Z`);
		date.setUTCDate(1);
		date.setUTCMonth(date.getUTCMonth() - months);
		const start = date.toISOString().slice(0, 10);
		date.setUTCMonth(date.getUTCMonth() + 1);
		date.setUTCDate(0);
		const end = date.toISOString().slice(0, 10);
		const value = await page.evaluate(({ start, end }) => {
			const desk = window as unknown as {
				frappe: { datetime: { str_to_user(value: string): string } };
			};
			return `${desk.frappe.datetime.str_to_user(start)},${desk.frappe.datetime.str_to_user(end)}`;
		}, { start, end });
		await bddForm.enter(field, value, page.getByRole("dialog"));
	}
);
