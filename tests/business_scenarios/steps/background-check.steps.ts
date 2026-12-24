import { expect } from "@playwright/test";
import type { DataTable } from "playwright-bdd";
import { Given, Then } from "../fixtures";

function checkValues(record: Record<string, unknown>, table: DataTable) {
	for (const { Field, Value } of table.hashes()) {
		expect(String(record[Field]), Field).toBe(Value);
	}
}

Given(
	"{string} {string} has field values:",
	async ({ request }, doctype: string, name: string, table: DataTable) => {
		const response = await request.get(
			`/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`
		);
		expect(response.ok()).toBeTruthy();
		checkValues((await response.json()).data, table);
	}
);
Given(
	"{string} {string} has one row in {string} where {string} is {string} with field values:",
	async (
		{ request },
		doctype: string,
		name: string,
		childTable: string,
		field: string,
		value: string,
		table: DataTable
	) => {
		const response = await request.get(
			`/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`
		);
		expect(response.ok()).toBeTruthy();
		const doc = (await response.json()).data;
		const rows = doc[childTable].filter(
			(row: Record<string, unknown>) => String(row[field]) === value
		);
		expect(rows).toHaveLength(1);
		checkValues(rows[0], table);
	}
);

Then(
	"the API confirms no {string} linked through {string} to this document",
	async ({ request, bddForm }, doctype: string, field: string) => {
		const doc = await bddForm.document();
		const response = await request.get(
			`/api/resource/${encodeURIComponent(doctype)}`,
			{
				params: {
					filters: JSON.stringify({ [field]: doc.name }),
					limit_page_length: 1,
				},
			}
		);
		expect(response.ok()).toBeTruthy();
		expect((await response.json()).data).toEqual([]);
	}
);

Given("the site has only Company {string}", async ({ request }, company: string) => {
	const response = await request.get("/api/resource/Company");
	expect(response.ok()).toBeTruthy();
	expect((await response.json()).data).toEqual([{ name: company }]);
});

Given(
	"Company {string} has only primary address {string}",
	async ({ request }, company: string, address: string) => {
		const response = await request.get("/api/resource/Address", {
			params: { filters: JSON.stringify({
				is_primary_address: 1, disabled: 0,
				"links.link_doctype": "Company", "links.link_name": company,
			}) },
		});
		expect(response.ok()).toBeTruthy();
		expect((await response.json()).data).toEqual([{ name: address }]);
	}
);

Then(
	"the API confirms one submitted {string} linked through {string} to this document and remembers it as {string}",
	async ({ request, bddForm }, doctype: string, field: string, alias: string) => {
		const doc = await bddForm.document();
		const response = await request.get(`/api/resource/${encodeURIComponent(doctype)}`, {
			params: {
				filters: JSON.stringify({ [field]: doc.name, docstatus: 1 }),
			},
		});
		expect(response.ok()).toBeTruthy();
		const records = (await response.json()).data;
		expect(records).toHaveLength(1);
		bddForm.remembered.set(alias, records[0].name);
	}
);

Then(
	"the API confirms this document has field values:",
	async ({ request, bddForm }, table: DataTable) => {
		const doc = await bddForm.document();
		const response = await request.get(
			`/api/resource/${encodeURIComponent(doc.doctype)}/${encodeURIComponent(doc.name)}`
		);
		expect(response.ok()).toBeTruthy();
		checkValues((await response.json()).data, table);
	}
);
