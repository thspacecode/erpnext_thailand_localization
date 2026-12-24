import { expect } from "@playwright/test";
import { Then, When } from "../fixtures";
import type { Field } from "../pages/doctype-form";

Then(
	"the API finds one submitted {string} referencing remembered payment {string} and remembers it as {string}",
	async ({ request, bddForm }, doctype: string, paymentAlias: string, entryAlias: string) => {
		const response = await request.get(`/api/resource/${encodeURIComponent(doctype)}`, {
			params: {
				filters: JSON.stringify([
					[doctype, "docstatus", "=", 1],
					["Withholding Tax Entry Item", "reference_doc_doctype", "=", "Payment Entry"],
					["Withholding Tax Entry Item", "reference_doc", "=", bddForm.rememberedName(paymentAlias)],
				]),
				limit_page_length: 2,
			},
		});
		expect(response.ok()).toBeTruthy();
		const entries = (await response.json()).data;
		expect(entries).toHaveLength(1);
		bddForm.remembered.set(entryAlias, entries[0].name);
	}
);

When(
	"I upload a test certificate to field {formField} in the dialog",
	async ({ page, bddForm }, field: Field) => {
		const detail = page.getByRole("dialog");
		await (await bddForm.control(field, detail)).getByRole("button", { name: "Attach", exact: true }).click();
		const uploader = page.getByRole("dialog").filter({ has: page.locator(".file-uploader") });
		await uploader.locator('input[type="file"]').setInputFiles({
			name: `bdd-wht-${crypto.randomUUID()}.txt`,
			mimeType: "text/plain",
			buffer: Buffer.from("Synthetic WHT certificate for automated testing. Not a tax document."),
		});
		await uploader.getByRole("button", { name: /^Upload/ }).click();
		await expect(uploader).toBeHidden();
		await expect(detail.locator(".attached-file-link")).toContainText("bdd-wht-");
	}
);

Then(
	"the API finds no {string} referencing remembered payment {string}",
	async ({ request, bddForm }, doctype: string, paymentAlias: string) => {
		const response = await request.get(`/api/resource/${encodeURIComponent(doctype)}`, {
			params: {
				filters: JSON.stringify([
					["Withholding Tax Entry Item", "reference_doc_doctype", "=", "Payment Entry"],
					["Withholding Tax Entry Item", "reference_doc", "=", bddForm.rememberedName(paymentAlias)],
				]),
				limit_page_length: 1,
			},
		});
		expect(response.ok()).toBeTruthy();
		expect((await response.json()).data).toEqual([]);
	}
);
