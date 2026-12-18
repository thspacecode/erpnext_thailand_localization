import { expect } from "@playwright/test";
import { Then } from "../fixtures";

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
