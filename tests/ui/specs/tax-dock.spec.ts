import { expect, test } from "../fixtures/test";

test("tax dock keeps VAT, WHT and Setup in separate sidebars", async ({ page }) => {
	await page.goto("/desk");
	await page.getByRole("link", { name: "ERPNext Thai", exact: true }).click();

	const sidebar = page.locator(".body-sidebar");
	for (const dock of ["VAT", "WHT", "Setup", "VAT", "WHT", "Setup"]) {
		await page.getByRole("button", { name: dock, exact: true }).click();
		await expect(sidebar).toHaveAttribute("data-title", `Thai ${dock}`);
		if (dock === "Setup") {
			await expect(sidebar.getByRole("link", { name: "Company", exact: true })).toBeVisible();
		} else {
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
