import { expect } from "@playwright/test";
import type { DataTable } from "playwright-bdd";
import { Then } from "../fixtures";
import { ledgerTotals, readVoucherLedger } from "../helpers/general-ledger-api";

Then(
	"the API confirms the {string} ledger:",
	async ({ request, bddForm }, doctype: string, table: DataTable) => {
		const doc = await bddForm.document();
		expect(doc.doctype).toBe(doctype);
		expect(doc.docstatus).toBe(1);
		expect(table.raw()[0]).toEqual([
			"Account",
			"Debit",
			"Credit",
			"Party Type",
			"Party",
		]);
		const expected = table.hashes().map((row) => ({
			account: row.Account,
			debit: Number(row.Debit),
			credit: Number(row.Credit),
			party_type: row["Party Type"],
			party: row.Party,
		}));
		expect(expected.length).toBeGreaterThan(0);
		const rows = await readVoucherLedger(request, doctype, doc.name);
		const actualTotals = ledgerTotals(rows);
		const expectedTotals = ledgerTotals(expected);
		expect(actualTotals.map(([key]) => key)).toEqual(
			expectedTotals.map(([key]) => key)
		);
		for (let index = 0; index < expectedTotals.length; index++) {
			expect(actualTotals[index][1].debit).toBeCloseTo(
				expectedTotals[index][1].debit,
				2
			);
			expect(actualTotals[index][1].credit).toBeCloseTo(
				expectedTotals[index][1].credit,
				2
			);
		}
		expect(rows.reduce((sum, row) => sum + Number(row.debit), 0)).toBeCloseTo(
			rows.reduce((sum, row) => sum + Number(row.credit), 0),
			2
		);
	}
);

Then(
	"the API confirms no ledger entries for the {string}",
	async ({ request, bddForm }, doctype: string) => {
		const doc = await bddForm.document();
		expect(doc.doctype).toBe(doctype);
		expect(doc.docstatus).toBe(1);
		expect(await readVoucherLedger(request, doctype, doc.name)).toEqual([]);
	}
);
