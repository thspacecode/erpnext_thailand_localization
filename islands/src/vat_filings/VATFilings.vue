<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useCall } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from "frappe-ui/list";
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

function filing_link(name) {
	return window.frappe.utils.get_form_link("PP30 Filing", name);
}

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
		<div v-else class="overflow-x-auto">
			<List
				:columns="['minmax(12rem, 1fr)', '6rem', '6rem']"
				:row-height="40"
				:aria-label="__('PP30 Filings')"
			>
				<ListHeader>
					<ListHeaderCell>{{ __("PP30 Link") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Month") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Year") }}</ListHeaderCell>
				</ListHeader>
				<ListRow v-for="row in rows" :key="row.name">
					<ListCell>
						<a
							:href="filing_link(row.name)"
							class="truncate text-base text-ink-gray-8 hover:underline focus-visible:underline"
							@click="open_filing($event, row.name)"
							>{{ row.name }}</a
						>
					</ListCell>
					<ListCell
						><span class="text-base tabular-nums text-ink-gray-7">{{
							row.tax_month
						}}</span></ListCell
					>
					<ListCell
						><span class="text-base tabular-nums text-ink-gray-7">{{
							row.tax_year
						}}</span></ListCell
					>
				</ListRow>
			</List>
		</div>
	</div>
</template>
