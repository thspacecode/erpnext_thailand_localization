import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const source = fs.readFileSync(
	path.resolve(
		__dirname,
		"../../../erpnext_thailand_localization/thai_vat/doctype/purchase_vat_entry/purchase_vat_entry.js",
	),
	"utf8",
);

for (const allocation of [false, true]) {
	test(`accounting preview keeps its two-ledger height while loading (allocation=${allocation})`, async ({ page }) => {
		let release: () => void = () => {};
		const pending = new Promise<void>((resolve) => {
			release = resolve;
		});
		await page.route("**/api/method/erpnext_thailand_localization.thai_vat.service.*.preview_*", async (route) => {
			await pending;
			await route.fulfill({
				json: {
					message: {
						currency: "THB",
						accounts: [
							{ account: "Cost of Goods Sold - DM", debit: 70, credit: 0 },
							{ account: "Input VAT - DM", debit: 0, credit: 70 },
						],
					},
				},
			});
		});
		await page.goto("/desk");
		await page.waitForFunction(() => Boolean((window as any).frappe?.ui?.Dialog));
		await page.addScriptTag({
			content: source.slice(source.indexOf("function show_vat_adjustment_dialog(")),
		});
		await page.evaluate((allocation) => {
			(window as any).show_vat_adjustment_dialog({ doc: { name: "preview-ui-test" } }, allocation);
		}, allocation);
		const dialog = page.locator(".modal:visible");
		const preview = dialog.locator('[data-fieldname="accounting_preview"]');
		await expect(preview.locator('[aria-busy="true"]')).toBeVisible();
		await expect(preview.locator("thead tr")).toHaveCount(1);
		await expect(preview.locator("tbody tr")).toHaveCount(2);
		await expect(preview.locator("tfoot tr")).toHaveCount(1);
		await expect(preview.locator(".es-skeleton")).toHaveCount(8);
		const confirm = dialog.getByRole("button", { name: "Confirm", exact: true });
		await expect(confirm).toBeDisabled();
		// Wait for the modal transition before measuring its table.
		await page.waitForFunction(() => !document.querySelector(".modal.show")?.getAnimations().length);
		const loadingHeight = await preview.locator("table").evaluate((table) => table.getBoundingClientRect().height);
		release();
		await expect(preview.locator('[aria-busy="false"]')).toBeVisible();
		await expect(preview.locator(".es-skeleton")).toHaveCount(0);
		await expect(preview.locator("tbody")).toContainText("Cost of Goods Sold - DM");
		await expect(confirm).toBeEnabled();
		const loadedHeight = await preview.locator("table").evaluate((table) => table.getBoundingClientRect().height);
		expect(loadingHeight).toBe(loadedHeight);
	});
}
