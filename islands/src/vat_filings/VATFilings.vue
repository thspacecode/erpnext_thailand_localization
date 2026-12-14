<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useCall } from "frappe-ui";
import { useHost } from "@framework/ui/island";

const props = defineProps({
	doctype: { type: String, required: true },
	name: { type: String, default: null },
	doc: { type: Object, default: () => ({}) },
	is_new: { type: Boolean, default: false },
	read_only: { type: Boolean, default: false },
});

const __ = window.__;
const host = useHost();
const element = ref(null);
const visible = ref(false);
const rows = ref([]);
const loading = ref(false);
const error = ref(false);
const call = useCall({
	url: "/api/v2/method/erpnext_thailand_localization.thai_vat.filing.get_filings",
	method: "GET",
	immediate: false,
	params: () => ({ doctype: props.doctype, name: props.name }),
});

watch(
	[visible, () => props.doctype, () => props.name, () => props.doc.modified, () => props.is_new],
	async (values, previous, onCleanup) => {
		let active = true;
		onCleanup(() => (active = false));
		rows.value = [];
		error.value = false;
		loading.value = false;
		if (!visible.value || props.is_new || !props.name) return;
		loading.value = true;
		try {
			const data = await call.reload();
			if (active) {
				error.value = Boolean(call.error);
				rows.value = data || [];
			}
		} catch {
			if (active) error.value = true;
		} finally {
			if (active) loading.value = false;
		}
	}
);

let observer;
onMounted(() => {
	observer = new IntersectionObserver(([entry]) => {
		visible.value = entry.isIntersecting;
	});
	observer.observe(element.value);
});
onBeforeUnmount(() => observer?.disconnect());

function open_filing(event, name) {
	if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || !host.navigate) return;
	event.preventDefault();
	host.navigate(`Form/PP30 Filing/${encodeURIComponent(name)}`);
}
</script>

<template>
	<div ref="element" class="min-h-10 py-2 text-base text-ink-gray-9" :aria-busy="loading">
		<p v-if="is_new" class="text-ink-gray-6">
			{{ __("Save the VAT Entry to view linked filings.") }}
		</p>
		<p v-else-if="loading" role="status">{{ __("Loading filings...") }}</p>
		<p v-else-if="error" role="alert" class="text-ink-red-7">
			{{ __("Could not load linked filings. Reopen the Filing tab to try again.") }}
		</p>
		<p v-else-if="!rows.length" class="text-ink-gray-6">{{ __("No linked PP30 filings.") }}</p>
		<table v-else class="w-full border-collapse text-left" :aria-label="__('PP30 Filings')">
			<thead>
				<tr class="bg-surface-gray-2">
					<th
						v-for="label in [__('PP30 Link'), __('Month'), __('Year')]"
						:key="label"
						scope="col"
						class="border border-outline-gray-2 px-3 py-2 font-medium"
					>
						{{ label }}
					</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="row in rows" :key="row.name">
					<td class="border border-outline-gray-2 px-3 py-2">
						<a
							:href="`/app/pp30-filing/${encodeURIComponent(row.name)}`"
							class="underline hover:text-ink-gray-6"
							@click="open_filing($event, row.name)"
							>{{ row.name }}</a
						>
					</td>
					<td class="border border-outline-gray-2 px-3 py-2">{{ row.tax_month }}</td>
					<td class="border border-outline-gray-2 px-3 py-2">{{ row.tax_year }}</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>
