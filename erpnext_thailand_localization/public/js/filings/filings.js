import { createApp, h, ref, watch } from "vue";

const Filings = {
	props: ["doctype", "name", "is_new", "doc"],
	setup(props) {
		const rows = ref([]);
		const loading = ref(false);
		const error = ref(false);
		watch(
			() => [props.doctype, props.name, props.is_new, props.doc],
			async ([doctype, name, is_new], previous, onCleanup) => {
				let active = true;
				onCleanup(() => (active = false));
				rows.value = [];
				error.value = false;
				loading.value = false;
				if (is_new || !name) return;
				loading.value = true;
				try {
					const { message } = await frappe.call({
						method: "erpnext_thailand_localization.thai_vat.filing.get_filings",
						args: { doctype, name },
					});
					if (active) rows.value = message || [];
				} catch {
					if (active) error.value = true;
				} finally {
					if (active) loading.value = false;
				}
			},
			{ immediate: true }
		);
		return () => {
			if (props.is_new)
				return h(
					"p",
					{ class: "text-muted" },
					__("Save the VAT Entry to view linked filings.")
				);
			if (loading.value) return h("p", { role: "status" }, __("Loading filings..."));
			if (error.value)
				return h(
					"p",
					{ role: "alert" },
					__("Could not load linked filings. Reload the form to try again.")
				);
			if (!rows.value.length)
				return h("p", { class: "text-muted" }, __("No linked PP30 filings."));
			return h(
				"table",
				{ class: "table table-bordered", "aria-label": __("PP30 Filings") },
				[
					h("thead", [
						h(
							"tr",
							[__("PP30 Link"), __("Month"), __("Year")].map((label) =>
								h("th", { scope: "col" }, label)
							)
						),
					]),
					h(
						"tbody",
						rows.value.map((row) =>
							h("tr", { key: row.name }, [
								h("td", [
									h(
										"a",
										{
											href: `/app/pp30-filing/${encodeURIComponent(
												row.name
											)}`,
										},
										row.name
									),
								]),
								h("td", row.tax_month),
								h("td", String(row.tax_year)),
							])
						)
					),
				]
			);
		};
	},
};

export function mount(el, context) {
	const props = ref(context.props);
	const app = createApp({ render: () => h(Filings, props.value) });
	app.mount(el);
	return {
		update: (next) => (props.value = next),
		unmount: () => app.unmount(),
	};
}
