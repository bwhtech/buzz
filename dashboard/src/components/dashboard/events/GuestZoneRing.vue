<script setup lang="ts">
import { HoverCard, ItemListRow } from "frappe-ui"
import { computed } from "vue"

import type { ZoneStatus } from "@/types"
import { zoneDotClass as dotClass, zoneStatusLabel as status } from "@/utils/zoneStatus"

const props = defineProps<{ zones: ZoneStatus[] }>()

const checkedIn = computed(() => props.zones.filter((zone) => zone.checked_in_at).length)
const allowed = computed(() => props.zones.filter((zone) => zone.allowed).length)
const progress = computed(() => (allowed.value ? checkedIn.value / allowed.value : 0))

const summary = computed(() =>
	props.zones.map((zone) => `${zone.title}: ${status(zone)}`).join(", "),
)

// The ring fills as the guest checks in to the zones on their ticket, and turns into a
// tick once all are done. A ring, not dots, so it never reads as the row's tag squares.
const CIRCUMFERENCE = 2 * Math.PI * 7
</script>

<template>
	<HoverCard :hover-delay="150" side="bottom" align="end">
		<template #trigger>
			<span class="grid size-6 shrink-0 place-items-center" role="img" :aria-label="summary">
				<span
					v-if="allowed && progress === 1"
					class="grid size-4 place-items-center rounded-full bg-surface-green-6 text-ink-white"
				>
					<span class="lucide-check size-3" aria-hidden="true" />
				</span>
				<svg v-else viewBox="0 0 18 18" class="size-4 -rotate-90" aria-hidden="true">
					<circle
						cx="9"
						cy="9"
						r="7"
						fill="none"
						stroke-width="2.5"
						class="stroke-outline-gray-2"
					/>
					<circle
						v-if="progress"
						cx="9"
						cy="9"
						r="7"
						fill="none"
						stroke-width="2.5"
						stroke-linecap="round"
						class="stroke-[var(--surface-green-6)] transition-[stroke-dashoffset] duration-300 ease-out motion-reduce:transition-none"
						:stroke-dasharray="CIRCUMFERENCE"
						:stroke-dashoffset="CIRCUMFERENCE * (1 - progress)"
					/>
				</svg>
			</span>
		</template>

		<div class="flex w-72 flex-col gap-0.5 p-2">
			<div class="flex justify-between gap-3 px-2 pb-1.5 text-xs text-ink-gray-5">
				<span>Zones</span>
				<span class="tabular-nums">{{ checkedIn }} of {{ allowed }} zones checked in</span>
			</div>
			<ItemListRow v-for="zone in zones" :key="zone.name" :disabled="!zone.allowed">
				<template #prefix>
					<span class="size-2 shrink-0 rounded-full" :class="dotClass(zone)" />
				</template>
				<span class="truncate" :title="zone.title">{{ zone.title }}</span>
				<template #suffix>
					<span
						class="text-sm tabular-nums"
						:class="zone.checked_in_at ? 'text-ink-gray-8' : 'text-ink-gray-5'"
					>
						{{ status(zone) }}
					</span>
				</template>
			</ItemListRow>
		</div>
	</HoverCard>
</template>
