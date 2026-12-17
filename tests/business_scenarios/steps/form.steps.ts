import { expect } from "@playwright/test";
import { defineParameterType } from "playwright-bdd";
import { When, Then } from "../fixtures";
import type { Field } from "../pages/doctype-form";

defineParameterType({
	name: "formField",
	regexp: /"[^"\n]+"(?: \[fieldname=[a-zA-Z0-9_]+\])?/,
	transformer(text: string): Field {
		const match = text.match(/^"([^"]+)"(?: \[fieldname=([^\]]+)\])?$/)!;
		return { label: match[1], fieldname: match[2] };
	},
});

When("I add {string}", async ({ desk, bddForm }, doctype: string) => {
	await desk.goToNew(doctype);
	await bddForm.settle();
});
When(
	"I select {string} in link field {formField}",
	async ({ bddForm }, value: string, field: Field) => {
		await bddForm.select(field, value);
	}
);
When(
	"I enter today's date in field {formField}",
	async ({ bddForm }, field: Field) => {
		const date = await bddForm.page.evaluate((date) => {
			const desk = window as unknown as {
				frappe: { datetime: { str_to_user(date: string): string } };
			};
			return desk.frappe.datetime.str_to_user(date);
		}, await bddForm.today());
		await bddForm.enter(field, date);
	}
);
When(
	"I select {string} in field {formField} of row {int} in {formField}",
	async (
		{ bddForm },
		value: string,
		field: Field,
		index: number,
		table: Field
	) => {
		await bddForm.select(field, value, await bddForm.row(table, index));
	}
);
When(
	"I enter {string} in field {formField} of row {int} in {formField}",
	async (
		{ bddForm },
		value: string,
		field: Field,
		index: number,
		table: Field
	) => {
		await bddForm.enter(field, value, await bddForm.row(table, index));
	}
);
When(
	"I save and submit {string}",
	async ({ page, bddForm }, doctype: string) => {
		expect((await bddForm.document()).doctype).toBe(doctype);
		await page.getByRole("button", { name: "Save", exact: true }).click();
		await bddForm.settle();
		await page.getByRole("button", { name: "Submit", exact: true }).click();
		await page
			.getByRole("dialog")
			.getByRole("button", { name: "Yes", exact: true })
			.click();
		await bddForm.settle();
	}
);
Then(
	"the current document is a submitted {string}",
	async ({ bddForm }, doctype: string) => {
		await expect
			.poll(async () => {
				const doc = await bddForm.document();
				return [doc.doctype, doc.docstatus];
			})
			.toEqual([doctype, 1]);
	}
);
When(
	"I remember this document as {string}",
	async ({ bddForm }, alias: string) => {
		bddForm.remembered.set(alias, (await bddForm.document()).name);
	}
);
When("I click the {string} tab", async ({ page }, label: string) => {
	await page.getByRole("tab", { name: label, exact: true }).click();
});
When(
	"I click {string} in the connections",
	async ({ page, bddForm }, doctype: string) => {
		await page
			.locator(".form-dashboard")
			.getByText(doctype, { exact: true })
			.click();
		await bddForm.settle();
	}
);
When("I open row {int} in the list", async ({ page }, index: number) => {
	await page
		.locator(".list-row-container .list-row .level-left .list-subject a")
		.nth(index - 1)
		.click();
});
Then(
	"field {formField} is filled with {string}",
	async ({ bddForm }, field: Field, value: string) => {
		await bddForm.expectValue(field, value);
	}
);
Then(
	"field {formField} is filled with remembered document {string}",
	async ({ bddForm }, field: Field, alias: string) => {
		await bddForm.expectValue(field, bddForm.rememberedName(alias));
	}
);
Then("field {formField} is today's date", async ({ bddForm }, field: Field) => {
	await bddForm.expectValue(field, await bddForm.today());
});
Then(
	"field {formField} has numeric value {float}",
	async ({ bddForm }, field: Field, value: number) => {
		await bddForm.expectValue(field, value);
	}
);
Then(
	"table {formField} has {int} row(s)",
	async ({ bddForm }, table: Field, count: number) => {
		await expect(
			(await bddForm.control(table)).locator(".grid-body .grid-row")
		).toHaveCount(count);
	}
);
Then(
	"field {formField} in row {int} of {formField} is filled with {string}",
	async (
		{ bddForm },
		field: Field,
		index: number,
		table: Field,
		value: string
	) => {
		await bddForm.expectValue(field, value, await bddForm.row(table, index));
	}
);
Then(
	"field {formField} in row {int} of {formField} has numeric value {float}",
	async (
		{ bddForm },
		field: Field,
		index: number,
		table: Field,
		value: number
	) => {
		await bddForm.expectValue(field, value, await bddForm.row(table, index));
	}
);

When("I select the {formField} checkbox", async ({ bddForm }, field: Field) => {
	await (await bddForm.control(field))
		.locator("input[type=checkbox][data-fieldname]")
		.check();
	await bddForm.settle();
});

When(
	"I click {string} in the {string} menu",
	async ({ page, bddForm }, action: string, menu: string) => {
		await page.getByRole("button", { name: menu, exact: true }).click();
		await page.getByRole("menuitem", { name: action, exact: true }).click();
		await bddForm.settle();
	}
);

When(
	"I filter field {formField} by remembered document {string}",
	async ({ page, bddForm }, field: Field, alias: string) => {
		const clear = page.getByRole("button", {
			name: "Clear all filters",
			exact: true,
		});
		if (await clear.isVisible()) {
			await clear.click();
			await bddForm.settle();
		}
		const input = page.locator(
			`input[data-fieldname="${field.fieldname}"]:visible`
		);
		await input.fill(bddForm.rememberedName(alias));
		const refreshed = page.waitForResponse(
			(response) =>
				response.url().includes("frappe.desk.reportview.get") &&
				Boolean(
					response.request().postData()?.includes(bddForm.rememberedName(alias))
				)
		);
		await input.press("Enter");
		await refreshed;
		await bddForm.settle();
	}
);

When("I add a row to {formField}", async ({ bddForm }, table: Field) => {
	await (await bddForm.control(table)).locator(".grid-add-row").click();
	await bddForm.settle();
});

When(
	"I enter a unique value in field {formField} and remember it as {string}",
	async ({ bddForm }, field: Field, alias: string) => {
		const value = `BDD-${crypto.randomUUID()}`;
		await bddForm.enter(field, value);
		bddForm.remembered.set(alias, value);
	}
);

When(
	"I enter a unique value in field {formField} in the dialog and remember it as {string}",
	async ({ page, bddForm }, field: Field, alias: string) => {
		const value = `BDD-${crypto.randomUUID()}`;
		await bddForm.enter(field, value, page.getByRole("dialog"));
		bddForm.remembered.set(alias, value);
	}
);

When(
	"I enter today's date in field {formField} in the dialog",
	async ({ page, bddForm }, field: Field) => {
		const date = await page.evaluate((date) => {
			const desk = window as unknown as {
				frappe: { datetime: { str_to_user(date: string): string } };
			};
			return desk.frappe.datetime.str_to_user(date);
		}, await bddForm.today());
		await bddForm.enter(field, date, page.getByRole("dialog"));
	}
);

When("I click {string} in the dialog", async ({ page, bddForm }, label: string) => {
	await page.getByRole("dialog").getByRole("button", { name: label, exact: true }).click();
	await expect(page.getByRole("dialog")).toBeHidden();
	await bddForm.settle();
});

When(
	"I open the document in link field {formField}",
	async ({ bddForm }, field: Field) => {
		await (await bddForm.control(field)).locator(".control-value a").click();
		await bddForm.settle();
	}
);
