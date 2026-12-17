import { test as base, createBdd } from "playwright-bdd";
import { DeskPage } from "../ui/pages/desk.page";
import { DoctypeForm } from "./pages/doctype-form";
import { FormPage } from "../ui/pages/form.page";

type Fixtures = {
	desk: DeskPage;
	bddForm: DoctypeForm;
	form: FormPage;
};

export const test = base.extend<Fixtures>({
	bddForm: async ({ page }, use) => {
		await use(new DoctypeForm(page));
	},
	desk: async ({ page }, use) => {
		await use(new DeskPage(page));
	},
	form: async ({ page }, use) => {
		await use(new FormPage(page));
	},
});

export const { Given, When, Then } = createBdd(test);
