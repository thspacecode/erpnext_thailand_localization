import { expect } from "@playwright/test";
import { Given, When } from "../fixtures";
import type { Field } from "../pages/doctype-form";

function periodBefore(today: string, months: number) {
	const date = new Date(`${today}T12:00:00Z`);
	date.setUTCDate(1);
	date.setUTCMonth(date.getUTCMonth() - months);
	return date.toISOString().slice(0, 10);
}

Given(
	"an unfiled {string} bootstrap certificate from {int} months ago for {string} is remembered as {string}",
	async ({ request, bddForm }, doctype: string, months: number, supplier: string, alias: string) => {
		const period = periodBefore(await bddForm.today(), months);
		const response = await request.get("/api/method/frappe.desk.search.search_link", {
			params: {
				doctype: "Purchase WHT Entry", txt: "", page_length: 100,
				query: "erpnext_thailand_localization.thai_wht.service.pnd_filing.get_unfiled_purchase_withholding_tax_entries",
				filters: JSON.stringify({ return_doctype: doctype, company: "Dunder Mifflin", tax_period: period, supplier }),
			},
		});
		expect(response.ok()).toBeTruthy();
		const entries = (await response.json()).message;
		expect(entries.length, "Bootstrap must have unfiled WHT certificates").toBeGreaterThan(0);
		bddForm.remembered.set(alias, entries[0].value);
	}
);

Given(
	"the submitted bootstrap {string} regular filing from {int} months ago is remembered as {string}",
	async ({ request, bddForm }, doctype: string, months: number, alias: string) => {
		const period = periodBefore(await bddForm.today(), months);
		const response = await request.get(`/api/resource/${encodeURIComponent(doctype)}`, {
			params: { filters: JSON.stringify({
				company: "Dunder Mifflin", company_address: "Dunder Mifflin-Billing",
				tax_period: period, filing_type: "Regular Filing", docstatus: 1,
				filing_reference: `MOCK-${doctype}-${period.slice(0, 7)}`,
			}) },
		});
		expect(response.ok()).toBeTruthy();
		const entries = (await response.json()).data;
		expect(entries).toHaveLength(1);
		bddForm.remembered.set(alias, entries[0].name);
	}
);

When(
	"I enter the first date from {int} months ago in field {formField}",
	async ({ page, bddForm }, months: number, field: Field) => {
		const date = periodBefore(await bddForm.today(), months);
		const value = await page.evaluate((date) => {
			const desk = window as unknown as { frappe: { datetime: { str_to_user(date: string): string } } };
			return desk.frappe.datetime.str_to_user(date);
		}, date);
		await bddForm.enter(field, value);
	}
);
