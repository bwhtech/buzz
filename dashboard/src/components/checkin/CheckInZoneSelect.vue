<script setup lang="ts">
import { Select } from "frappe-ui"
import { computed } from "vue"

import { ANY_ZONE } from "@/composables/useCheckInZone"
import type { GuestZone } from "@/types"

const props = defineProps<{ zones: GuestZone[]; anyZone?: boolean }>()

const model = defineModel<string>({ required: true })

const options = computed(() => [
	...props.zones.map((zone) => ({ label: zone.title, value: zone.name })),
	...(props.anyZone ? [{ label: __("Any zone"), value: ANY_ZONE }] : []),
])

const title = computed(() => options.value.find((zone) => zone.value === model.value)?.label ?? "")
</script>

<template>
	<!-- Inline in a sentence: it reads as the zone's name and fills only when touched. -->
	<Select
		v-if="zones.length > 1"
		v-model="model"
		:options="options"
		variant="ghost"
		size="sm"
		side="bottom"
		class="!h-auto min-w-0 max-w-full !px-1.5 !py-0.5 font-medium text-ink-gray-9"
		:aria-label="__('Check-in zone')"
	>
		<template #trigger>
			<span class="truncate" :title="title">{{ title }}</span>
			<span class="lucide-chevron-down size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
		</template>
	</Select>
	<span v-else-if="title" class="truncate font-medium text-ink-gray-9" :title="title">{{
		title
	}}</span>
</template>
