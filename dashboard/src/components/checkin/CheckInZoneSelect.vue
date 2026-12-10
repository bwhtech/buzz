<script setup lang="ts">
import { Dropdown } from "frappe-ui"
import { computed } from "vue"

import { ANY_ZONE } from "@/composables/useCheckInZone"
import type { GuestZone } from "@/types"

const props = defineProps<{ zones: GuestZone[]; anyZone?: boolean }>()

const model = defineModel<string>({ required: true })

const choices = computed(() => [
	...props.zones.map((zone) => ({ title: zone.title, name: zone.name })),
	...(props.anyZone ? [{ title: __("Any zone"), name: ANY_ZONE }] : []),
])

const title = computed(() => choices.value.find((zone) => zone.name === model.value)?.title ?? "")

const options = computed(() =>
	choices.value.map((zone) => ({
		label: zone.title,
		icon: zone.name === model.value ? "lucide-check" : undefined,
		onClick: () => (model.value = zone.name),
	})),
)
</script>

<template>
	<!-- Inline in a sentence: it reads as the zone's name and fills only when touched. -->
	<Dropdown v-if="zones.length > 1" :options="options" class="min-w-0">
		<button
			type="button"
			class="-mx-0.5 inline-flex min-w-0 max-w-full items-center gap-1 rounded-3 px-1.5 py-0.5 font-medium text-ink-gray-9 transition-[background-color,transform] duration-150 ease-out focus-visible:bg-surface-gray-2 focus-visible:outline-none active:scale-[0.97] data-[state=open]:bg-surface-gray-2 motion-reduce:transition-none [@media(hover:hover)_and_(pointer:fine)]:hover:bg-surface-gray-2"
			:aria-label="`Check-in zone: ${title}`"
		>
			<span class="truncate" :title="title">{{ title }}</span>
			<span class="lucide-chevron-down size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
		</button>
	</Dropdown>
	<span v-else-if="title" class="truncate font-medium text-ink-gray-9" :title="title">{{
		title
	}}</span>
</template>
