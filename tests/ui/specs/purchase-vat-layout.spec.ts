import { expect, test } from "../fixtures/test";

test("Purchase VAT Entry groups entry fields like Sales and keeps purchase fields on Details", async ({ page, form }) => {
	await page.goto("/desk");
	await page.waitForFunction(() => Boolean((window as any).frappe?.new_doc));
	await page.evaluate(() => (window as any).frappe.new_doc("Purchase VAT Entry"));
	await expect(page.locator(".form-tabs")).toBeVisible();
	await expect(page.locator(".form-tabs [role=tab]")).toHaveText(["Details", "More Info", "Filing"]);
	await page.evaluate(() => {
		const frm = (window as any).cur_frm;
		Object.assign(frm.doc, { tax_base: 100, tax_amount: 7, company_currency: "THB", undue_vat_account: "Preview undue VAT", conversion_cost_center: "Preview cost center" });
		frm.refresh_fields();
	});
	for (const name of ["voucher_type", "voucher_no", "tax_invoice_number", "posting_date", "tax_invoice_attachment", "company", "company_tax_address", "party", "supplier_tax_address", "tax_id", "vat_details", "tax_base", "tax_amount", "account", "company_currency", "undue_vat_account", "conversion_cost_center"]) {
		await expect(form.field(name)).toBeVisible();
	}
	const fieldBox = async (name: string) => {
		const box = await form.field(name).boundingBox();
		expect(box).not.toBeNull();
		return box!;
	};
	for (const [left, right] of [["voucher_type", "voucher_no"], ["tax_invoice_number", "posting_date"], ["company", "company_tax_address"], ["party", "tax_id"], ["account", "undue_vat_account"]]) {
		const first = await fieldBox(left);
		const second = await fieldBox(right);
		expect(first.x).toBeLessThan(second.x);
		expect(Math.abs(first.y - second.y)).toBeLessThan(5);
	}
	const source = await fieldBox("voucher_type");
	const invoice = await fieldBox("tax_invoice_number");
	const company = await fieldBox("company");
	const supplier = await fieldBox("party");
	const details = await fieldBox("vat_details");
	const total = await fieldBox("tax_amount");
	const account = await fieldBox("account");
	expect([source.y, invoice.y, company.y, supplier.y, details.y, total.y, account.y]).toEqual(
		[source.y, invoice.y, company.y, supplier.y, details.y, total.y, account.y].sort((a, b) => a - b),
	);
	await form.openTab("More Info");
	await expect(form.field("posting_date")).toBeHidden();
	await expect(page.locator('.form-section[data-fieldname="additional_references_section"]')).toContainText("Additional References");
	await expect(page.locator('.form-section[data-fieldname="remarks_section"]')).toContainText("Remarks");
	await form.openTab("Filing");
	await expect(form.field("filings")).toBeVisible();
});
