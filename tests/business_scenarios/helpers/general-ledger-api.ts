import { expect, type APIRequestContext } from "@playwright/test";

type LedgerRow = {
	voucher_type: string;
	voucher_no: string;
	account: string;
	party_type: string | null;
	party: string | null;
	debit: number;
	credit: number;
};

export async function readVoucherLedger(
	request: APIRequestContext,
	doctype: string,
	name: string
): Promise<LedgerRow[]> {
	const rows: LedgerRow[] = [];
	for (let start = 0; ; start += 100) {
		const response = await request.get("/api/resource/GL Entry", {
			params: {
				fields: JSON.stringify([
					"voucher_type",
					"voucher_no",
					"account",
					"party_type",
					"party",
					"debit",
					"credit",
				]),
				filters: JSON.stringify({ voucher_type: doctype, voucher_no: name }),
				order_by: "name asc",
				limit_start: start,
				limit_page_length: 100,
			},
		});
		expect(
			response.ok(),
			`Read GL Entry for ${doctype} ${name}: HTTP ${response.status()}`
		).toBeTruthy();
		const data: LedgerRow[] = (await response.json()).data;
		expect(Array.isArray(data)).toBeTruthy();
		for (const row of data) {
			expect(row.voucher_type).toBe(doctype);
			expect(row.voucher_no).toBe(name);
		}
		rows.push(...data);
		if (data.length < 100) return rows;
	}
}

export function ledgerTotals(
	rows: {
		account: string;
		party_type: string | null;
		party: string | null;
		debit: number;
		credit: number;
	}[]
) {
	const totals = new Map<string, { debit: number; credit: number }>();
	for (const row of rows) {
		const key = JSON.stringify([
			row.account,
			row.party_type || "",
			row.party || "",
		]);
		const total = totals.get(key) ?? { debit: 0, credit: 0 };
		for (const amount of [row.debit, row.credit]) {
			expect(
				Number.isFinite(Number(amount)) && Number(amount) >= 0
			).toBeTruthy();
		}
		total.debit += Number(row.debit);
		total.credit += Number(row.credit);
		totals.set(key, total);
	}
	return [...totals].sort(([left], [right]) => left.localeCompare(right));
}
