import { expect } from "@playwright/test";
import { Given, When, Then } from "../fixtures";

Given("I am logged in to Desk", async ({ page, desk }) => {
	await page.goto("/desk");
	await desk.awaitReady();
	await expect(page.getByRole("navigation").getByRole("button", { name: /^Search/ })).toBeVisible();
});

When("I open the {string} list", async ({ desk }, doctype: string) => {
	await desk.goToList(doctype);
});

Then("the {string} list is shown", async ({ desk, page }, doctype: string) => {
	await expect.poll(() => desk.currentRoute()).toEqual(["List", doctype, "List"]);
	await expect(page.locator(".page-head")).toBeVisible();
	await expect(page.locator(".page-title")).toContainText(doctype);
});
