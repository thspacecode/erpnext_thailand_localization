import { expect, test } from "../fixtures/test";

test("tax dock keeps VAT, WHT and Setup in separate sidebars", async ({ page }) => {
	await page.goto("/desk");
	await page.getByRole("link", { name: "ERPNext Thai", exact: true }).click();

	const sidebar = page.locator(".body-sidebar");
	for (const dock of ["VAT", "WHT", "Setup", "VAT", "WHT", "Setup"]) {
		await page.getByRole("button", { name: dock, exact: true }).click();
		await expect(sidebar).toHaveAttribute("data-title", `Thai ${dock}`);
		if (dock === "Setup") {
			await expect(sidebar.getByRole("link", { name: "Home", exact: true })).toHaveAttribute(
				"href", "/desk/thai-setup/setup-home",
			);
			await expect(page.getByText("Set up Thailand localization", { exact: true })).toBeVisible();
			const shortcuts = page.locator(".shortcut-widget-box");
			await expect(shortcuts).toHaveCount(10);
			await expect(shortcuts.filter({ hasText: "Thai Localization Settings" })).toBeVisible();
			await expect(shortcuts.filter({ hasText: "Tax Rule" })).toBeVisible();
			await shortcuts.filter({ hasText: "Company" }).click();
			await expect(page).toHaveURL(/\/company\/view\/list$/);
			await page.getByRole("button", { name: "Setup", exact: true }).click();
			await expect(sidebar.getByRole("link", { name: "Company", exact: true })).toBeVisible();
		} else {
			for (const section of ["Filing", "Entry", "Settings"]) {
				const row = sidebar.locator(`.section-item[data-id="${section}"]`);
				await expect(row.locator(".standard-sidebar-item").first()).toHaveClass(/indent/);
				await expect(row.locator(".sidebar-item-icon").first()).toBeVisible();
				const children = row.locator(".sidebar-child-item").first();
				if (!(await children.isVisible())) {
					await row.locator(".sidebar-item-label").first().click();
				}
				await expect(children).toBeVisible();
				await row.locator(".sidebar-item-label").first().click();
				await expect(children).toBeHidden();
				await row.locator(".sidebar-item-label").first().click();
			}
			await expect(sidebar.getByRole("link", { name: `Sales ${dock} Entry`, exact: true })).toBeVisible();
			await expect(sidebar.getByRole("link", { name: `Purchase ${dock} Entry`, exact: true })).toBeVisible();
			const links = dock === "VAT"
				? ["PP30 Filing", "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template", "Item Tax Template", "Tax Rule"]
				: ["PND3 Filing", "PND53 Filing", "Thai Withholding Tax Income Type", "Thai Withholding Tax Category"];
			for (const name of links) {
				await expect(sidebar.getByRole("link", { name, exact: true })).toBeVisible();
			}
			await expect(sidebar.getByRole("link", { name: "Home", exact: true })).toHaveAttribute(
				"href", `/desk/thai-${dock.toLowerCase()}/${dock.toLowerCase()}-home`,
			);
		}
		await page.reload();
		await expect(sidebar).toHaveAttribute("data-title", `Thai ${dock}`);
	}
});
