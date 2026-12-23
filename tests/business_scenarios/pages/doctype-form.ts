import { expect, type Locator, type Page } from "@playwright/test";

export type Field = { label: string; fieldname?: string };
type Document = Record<string, unknown> & {
	name: string;
	doctype: string;
	docstatus: number;
};
type DeskWindow = Window & {
	cur_frm: {
		doc: Document;
		meta: { fields: { label: string; fieldname: string; fieldtype: string }[] };
	};
	frappe: {
		request: { ajax_count: number };
		datetime: { get_today(): string; str_to_user(date: string): string };
	};
};

export class DoctypeForm {
	readonly remembered = new Map<string, string>();
	constructor(readonly page: Page) {}

	async settle() {
		await this.page.waitForFunction(
			() => (window as unknown as DeskWindow).frappe.request.ajax_count === 0
		);
	}

	async document(): Promise<Document> {
		return this.page.evaluate(
			() => (window as unknown as DeskWindow).cur_frm.doc
		);
	}

	async fieldname(field: Field): Promise<string> {
		if (field.fieldname) return field.fieldname;
		return this.page.evaluate((label) => {
			const field = (window as unknown as DeskWindow).cur_frm.meta.fields.find(
				(field) =>
					field.label === label &&
					!["Section Break", "Column Break", "Tab Break"].includes(
						field.fieldtype
					)
			);
			if (!field) throw new Error(`No field labelled ${label}`);
			return field.fieldname;
		}, field.label);
	}

	async resolveName(field: Field, scope?: Locator): Promise<string> {
		if (scope && !field.fieldname && (await scope.getAttribute("role")) === "dialog") {
			return scope.evaluate((dialog, label) => {
				const control = [...dialog.querySelectorAll(".frappe-control")].find(
					(element) =>
						element.querySelector(".control-label")?.textContent?.replace(/\s*\*\s*$/, "").trim() === label
				);
				const name = control?.getAttribute("data-fieldname");
				if (!name) throw new Error(`No dialog field labelled ${label}`);
				return name;
			}, field.label);
		}
		const name = scope
			? field.fieldname ??
			  (await scope.evaluate((row, label) => {
					const grid = row.closest(".frappe-control")!;
					const desk = window as unknown as {
						cur_frm: {
							fields_dict: Record<
								string,
								{
									grid: {
										docfields: {
											label: string;
											fieldname: string;
											fieldtype: string;
										}[];
									};
								}
							>;
						};
					};
					const fields =
						desk.cur_frm.fields_dict[grid.getAttribute("data-fieldname")!].grid
							.docfields;
					const found = fields.find(
						(field) => field.label === label &&
							!["Section Break", "Column Break", "Tab Break"].includes(field.fieldtype)
					);
					if (!found) throw new Error(`No child field labelled ${label}`);
					return found.fieldname;
			  }, field.label))
			: await this.fieldname(field);
		return name;
	}

	async control(field: Field, scope?: Locator): Promise<Locator> {
		const name = await this.resolveName(field, scope);
		const root = scope ?? this.page.locator(".form-layout:visible");
		return root.locator(`.frappe-control[data-fieldname="${name}"]`).first();
	}

	async input(field: Field, scope?: Locator): Promise<Locator> {
		return (await this.control(field, scope))
			.locator("input:not([type=hidden]), textarea, select")
			.first();
	}

	async select(field: Field, value: string, scope?: Locator) {
		if (scope) {
			await scope
				.locator(`[data-fieldname="${await this.resolveName(field, scope)}"]`)
				.first()
				.click();
		}
		const input = await this.input(field, scope);
		await input.fill(value);
		await this.page
			.getByRole("option")
			.filter({ has: this.page.getByText(value, { exact: true }).or(
				this.page.locator("span.small").filter({ hasText: new RegExp(`^${value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")},`) })
			) })
			.first()
			.click();
		await this.settle();
	}

	async enter(field: Field, value: string, scope?: Locator) {
		if (scope) {
			await scope
				.locator(`[data-fieldname="${await this.resolveName(field, scope)}"]`)
				.first()
				.click();
		}
		const input = await this.input(field, scope);
		await input.fill(value);
		if (scope && (await scope.getAttribute("class"))?.includes("grid-row")) {
			await this.page.locator(".page-title:visible").click();
		} else {
			await input.press("Tab");
		}
		await this.settle();
	}

	async row(table: Field, index: number): Promise<Locator> {
		return (await this.control(table)).locator(
			`.grid-body .grid-row[data-idx="${index}"]`
		);
	}

	async today(): Promise<string> {
		return this.page.evaluate(() =>
			(window as unknown as DeskWindow).frappe.datetime.get_today()
		);
	}

	async expectValue(field: Field, value: string | number, scope?: Locator) {
		if (scope) {
			const cell = scope
				.locator(`[data-fieldname="${await this.resolveName(field, scope)}"]`)
				.first();
			if (typeof value === "number") {
				await expect
					.poll(async () =>
						Number((await cell.innerText()).replace(/[^0-9.\-]/g, ""))
					)
					.toBe(value);
			} else {
				await expect(cell).toHaveText(value);
			}
			return;
		}
		const name = await this.fieldname(field);
		await expect.poll(async () => (await this.document())[name]).toBe(value);
		const control = await this.control(field);
		await expect(control).toBeVisible();
		let display = /^\d{4}-\d{2}-\d{2}$/.test(String(value))
			? await this.page.evaluate(
					(date) =>
						(window as unknown as DeskWindow).frappe.datetime.str_to_user(date),
					String(value)
			  )
			: String(value);
		if (typeof value === "string") {
			display = await control.evaluate((element, args) => {
				const desk = window as unknown as {
					frappe: { utils: { get_link_title(doctype: string, name: string): string | undefined } };
				};
				const target = element.querySelector("input[data-target]")?.getAttribute("data-target");
				return target ? desk.frappe.utils.get_link_title(target, args.value) || args.display : args.display;
			}, { value, display });
		}
		const input = control.locator(
			"input:visible, select:visible, textarea:visible"
		);
		if (await input.count()) {
			if ((await input.first().getAttribute("type")) === "checkbox") {
				if (await input.first().isDisabled()) {
					await expect(input.first()).toHaveClass(value ? "disabled-selected" : "disabled-deselected");
				} else {
					await expect(input.first()).toBeChecked({ checked: Boolean(value) });
				}
			} else if (typeof value === "number") {
				await expect.poll(async () =>
					Number((await input.first().inputValue()).replace(/,/g, ""))
				).toBe(value);
			} else {
				await expect(input.first()).toHaveValue(display);
			}
		} else if (typeof value === "number") {
			await expect
				.poll(async () =>
					Number(
						(
							await control.locator(".control-value").innerText()
						).replace(/[^0-9.\-]/g, "")
					)
				)
				.toBe(value);
		} else {
			await expect(control.locator(".control-value")).toHaveText(display);
		}
	}

	rememberedName(alias: string): string {
		const name = this.remembered.get(alias);
		if (!name) throw new Error(`No remembered document: ${alias}`);
		return name;
	}
}
