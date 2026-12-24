<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Badge, useCall } from "frappe-ui";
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
const loading = ref(true);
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
		loading.value = !props.is_new && Boolean(props.name);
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
		<div
			v-else-if="loading"
			role="status"
			:aria-label="__('Loading filings...')"
			class="h-28 w-full bg-surface-gray-2 motion-safe:animate-pulse"
			style="border-radius: var(--radius-lg)"
		>
			<span class="sr-only">{{ __("Loading filings...") }}</span>
		</div>
		<p v-else-if="error" role="alert" class="text-ink-red-7">
			{{ __("Could not load linked filings. Reopen the Filing tab to try again.") }}
		</p>
		<p v-else-if="!rows.length" class="px-6 py-8 text-center text-ink-gray-6">
			{{ __("No linked PP30 filings.") }}
		</p>
		<div v-else class="overflow-x-auto">
			<List
				:columns="['3rem', 'minmax(20rem, 1fr)', '8rem', '6rem', '6rem']"
				:row-height="40"
				:aria-label="__('PP30 Filings')"
			>
				<ListHeader>
					<ListHeaderCell>{{ __("#") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("PP30") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Action") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Month") }}</ListHeaderCell>
					<ListHeaderCell>{{ __("Year") }}</ListHeaderCell>
				</ListHeader>
				<ListRow v-for="row in rows" :key="row.name">
					<ListCell>
						<span class="text-base tabular-nums text-ink-gray-7">{{
							row.filing_type === "Additional Filing"
								? row.additional_filing_number
								: 0
						}}</span>
					</ListCell>
					<ListCell>
						<div class="flex min-w-0 items-center gap-2">
							<a
								:href="filing_link(row.name)"
								class="truncate text-base text-ink-gray-8 hover:underline focus-visible:underline"
								@click="open_filing($event, row.name)"
								>{{ row.filing_title || row.name }}</a
							>
							<Badge
								:theme="row.filing_type === 'Additional Filing' ? 'amber' : 'blue'"
								class="shrink-0"
							>
								{{
									row.filing_type === "Additional Filing"
										? __("Additional")
										: __("Regular")
								}}
							</Badge>
						</div>
					</ListCell>
					<ListCell>
						<span class="text-base text-ink-gray-7">{{
							row.actions.map((action) => __(action)).join(", ")
						}}</span>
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
