import { expect } from "@playwright/test";
import { defineParameterType, type DataTable } from "playwright-bdd";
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
		await expect.poll(async () => (await bddForm.document()).doctype).toBe(doctype);
		await page.getByRole("button", { name: "Save", exact: true }).click();
		await bddForm.settle();
		await page.getByRole("button", { name: "Submit", exact: true }).click();
		await page
			.getByRole("dialog")
			.getByRole("button", { name: "Yes", exact: true })
			.click();
		await expect(page.getByRole("dialog")).toBeHidden();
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

When(
	"I enter {string} in field {formField} in the dialog",
	async ({ page, bddForm }, value: string, field: Field) => {
		await bddForm.enter(field, value, page.getByRole("dialog"));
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

When("I click {string}", async ({ page, bddForm }, label: string) => {
	await page.getByRole("button", { name: label, exact: true }).click();
	await bddForm.settle();
});

When(
	"I select {string} in select field {formField}",
	async ({ bddForm }, value: string, field: Field) => {
		await (await bddForm.input(field)).selectOption({ label: value });
		await bddForm.settle();
	}
);

When(
	"I select {string} in link field {formField} in the dialog",
	async ({ page, bddForm }, value: string, field: Field) => {
		await bddForm.select(field, value, page.getByRole("dialog"));
	}
);

When("I submit {string}", async ({ page, bddForm }, doctype: string) => {
	await expect.poll(async () => (await bddForm.document()).doctype).toBe(doctype);
	await page.getByRole("button", { name: "Submit", exact: true }).click();
	await page.getByRole("dialog").getByRole("button", { name: "Yes", exact: true }).click();
	await bddForm.settle();
});

When(
	"I open remembered {string} document {string}",
	async ({ desk, bddForm }, doctype: string, alias: string) => {
		await desk.goToDoc(doctype, bddForm.rememberedName(alias));
		await bddForm.settle();
	}
);

Then(
	"the entry selector contains exactly these remembered documents:",
	async ({ page, bddForm }, table: DataTable) => {
		const expected = table.hashes().map(({ Alias }) => bddForm.rememberedName(Alias)).sort();
		await expect.poll(async () => {
			return page.getByRole("dialog").locator(".list-item-container").evaluateAll(
				(rows) => rows.map((row) => row.getAttribute("data-item-name")!.trim()).sort()
			);
		}).toEqual(expected);
	}
);

When("I select all entries in the entry selector", async ({ page }) => {
	await page.getByRole("dialog").locator('.list-item--head input[type="checkbox"]').check();
});

When(
	"I enter {string} in field {formField} of the row for remembered document {string} in {formField}",
	async ({ bddForm }, value: string, field: Field, alias: string, table: Field) => {
		const row = (await bddForm.control(table)).locator(".grid-body .grid-row").filter({
			hasText: bddForm.rememberedName(alias),
		});
		await bddForm.enter(field, value, row);
	}
);

Then("the entry selector has no records", async ({ page, bddForm }) => {
	const dialog = page.getByRole("dialog");
	await expect(dialog).toBeVisible();
	await bddForm.settle();
	await expect(dialog.locator(".list-item--head")).toBeVisible();
	await expect(dialog.locator(".list-item-container")).toHaveCount(0);
});

When("I close the entry selector", async ({ page }) => {
	const dialog = page.getByRole("dialog");
	await dialog.getByRole("button", { name: "Close", exact: true }).click();
	await expect(dialog).toBeHidden();
});

When("I enter {string} in field {formField}", async ({ bddForm }, value: string, field: Field) => {
	await bddForm.enter(field, value);
});

When(
	"I select remembered document {string} in link field {formField}",
	async ({ bddForm }, alias: string, field: Field) => {
		await bddForm.select(field, bddForm.rememberedName(alias));
	}
);

When(
	"I select remembered document {string} in field {formField} of row {int} in {formField}",
	async ({ bddForm }, alias: string, field: Field, index: number, table: Field) => {
		await bddForm.select(field, bddForm.rememberedName(alias), await bddForm.row(table, index));
	}
);

When(
	"I select {string} in select field {formField} of row {int} in {formField}",
	async ({ bddForm }, value: string, field: Field, index: number, table: Field) => {
		const row = await bddForm.row(table, index);
		await row.locator(`[data-fieldname="${await bddForm.resolveName(field, row)}"]`).first().click();
		await (await bddForm.input(field, row)).selectOption({ label: value });
		await bddForm.settle();
	}
);

When("I expand the {string} section", async ({ page }, label: string) => {
	const heading = page.locator(".section-head:visible").filter({ hasText: label });
	await heading.click();
});

Then(
	"the entry selector contains these remembered documents:",
	async ({ page, bddForm }, table: DataTable) => {
		for (const { Alias } of table.hashes()) {
			await expect(page.getByRole("dialog").locator(`.list-item-container[data-item-name="${bddForm.rememberedName(Alias)}"]`)).toBeVisible();
		}
	}
);

When(
	"I select these remembered documents in the entry selector:",
	async ({ page, bddForm }, table: DataTable) => {
		for (const { Alias } of table.hashes()) {
			await page.getByRole("dialog").locator(`input[type="checkbox"][data-item-name="${bddForm.rememberedName(Alias)}"]`).check();
		}
	}
);

Then("field {formField} is read-only", async ({ bddForm }, field: Field) => {
	const control = await bddForm.control(field);
	await expect(control).toBeVisible();
	await expect(control.locator("input:visible, textarea:visible, select:visible")).toHaveCount(0);
	await expect(control.locator(".control-value")).toBeVisible();
});

Then("field {formField} is empty", async ({ bddForm }, field: Field) => {
	await expect.poll(async () => (await bddForm.document())[await bddForm.fieldname(field)] ?? "").toBe("");
	await expect(await bddForm.input(field)).toHaveValue("");
});

When("I reload the page", async ({ page, bddForm }) => {
	await page.reload();
	await bddForm.settle();
});

Then("section {formField} is hidden", async ({ bddForm }, field: Field) => {
	await expect(bddForm.page.locator(`.form-layout:visible .form-section[data-fieldname="${await bddForm.fieldname(field)}"]`)).toBeHidden();
});

Then("section {formField} is visible", async ({ bddForm }, field: Field) => {
	await expect(bddForm.page.locator(`.form-layout:visible .form-section[data-fieldname="${await bddForm.fieldname(field)}"]`)).toBeVisible();
});

Then("action {string} is absent", async ({ page }, label: string) => {
	await expect(page.locator(".page-actions .menu-item-label").filter({ hasText: label })).toHaveCount(0);
});

When(
	"I set the {formField} checkbox in the dialog to {string}",
	async ({ page, bddForm }, field: Field, state: string) => {
		expect(["selected", "cleared"]).toContain(state);
		const control = await bddForm.control(field, page.getByRole("dialog"));
		await control.locator("input[type=checkbox][data-fieldname]").setChecked(state === "selected");
		await bddForm.settle();
	}
);

When("I open row {int} in {formField}", async ({ bddForm }, index: number, table: Field) => {
	await (await bddForm.row(table, index)).locator(".btn-open-row").click();
});

When(
	"I select {string} in select field {formField} in the open row",
	async ({ page, bddForm }, value: string, field: Field) => {
		await (await bddForm.input(field, page.locator(".grid-row-open"))).selectOption({ label: value });
		await bddForm.settle();
	}
);

When("I close the open row", async ({ page }) => {
	await page.locator(".grid-row-open .grid-collapse-row").click();
});


Then(
	"field {formField} in the open row displays {string}",
	async ({ page, bddForm }, field: Field, value: string) => {
		const control = await bddForm.control(field, page.locator(".grid-row-open"));
		await expect(control.locator(".control-value")).toBeVisible();
		await expect(control.locator(".control-value")).toHaveText(value);
	}
);

Then(
	"the {formField} checkbox is {word}",
	async ({ bddForm }, field: Field, state: string) => {
		expect(["selected", "cleared"]).toContain(state);
		const control = await bddForm.control(field);
		await expect(control).toBeVisible();
		await expect(control.locator("input[type=checkbox][data-fieldname]"))
			.toBeChecked({ checked: state === "selected" });
	}
);

Then("document field {string} is empty", async ({ bddForm }, fieldname: string) => {
	await expect.poll(async () => (await bddForm.document())[fieldname] ?? "").toBe("");
});

Then(
	"document field {string} has numeric value {float}",
	async ({ bddForm }, fieldname: string, value: number) => {
		await expect.poll(async () => Number((await bddForm.document())[fieldname])).toBe(value);
	}
);

Then("field {formField} is hidden", async ({ bddForm }, field: Field) => {
	await expect(await bddForm.control(field)).toBeHidden();
});
