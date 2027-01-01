<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed, ref, useId } from "vue"
import { useRouter } from "vue-router"

import Collapse from "@/components/registration/Collapse.vue"
import type { RemovalEvent } from "@/types"

import DateTile from "./DateTile.vue"
import EventTicketList from "./EventTicketList.vue"

// In a dialog the tickets page opens in a new tab, so the dialog stays to come back to.
const props = defineProps<{ event: RemovalEvent; newTab?: boolean }>()
const router = useRouter()
const panelId = useId()
const isOpen = ref(false)
const wasOpened = ref(false)

const label = computed(() => __("Open {0} tickets", [props.event.title]))
const link = computed(() => {
	const route = { name: "event-tickets", params: { eventId: props.event.name } }
	return props.newTab ? { href: router.resolve(route).href } : { route }
})

function toggle() {
	isOpen.value = !isOpen.value
	wasOpened.value = true
}
</script>

<template>
	<div>
		<div class="relative flex items-center gap-2 pr-3">
			<!-- Its press area covers the whole row, so the arrow at the end opens it too. -->
			<button
				type="button"
				class="flex min-w-0 flex-1 items-center gap-3 p-3 text-left outline-none after:absolute after:inset-0 after:rounded-5 focus-visible:after:ring-2 focus-visible:after:ring-outline-gray-3"
				:aria-expanded="isOpen"
				:aria-controls="panelId"
				@click="toggle"
			>
				<DateTile v-if="event.start_date" :date="event.start_date" />
				<span class="min-w-0 flex-1">
					<span class="block truncate text-base font-medium text-ink-gray-8">{{
						event.title
					}}</span>
					<span class="mt-1 block truncate text-sm tabular-nums text-ink-gray-5">
						{{ __("{0} sold", [String(event.tickets_sold)]) }}
					</span>
				</span>
			</button>
			<Button
				class="relative z-10"
				variant="ghost"
				icon="lucide-arrow-up-right"
				:tooltip="label"
				:aria-label="label"
				v-bind="link"
			/>
			<span
				class="lucide-chevron-down pointer-events-none size-4 shrink-0 text-ink-gray-5 transition-transform duration-200 ease-out motion-reduce:transition-none"
				:class="isOpen && 'rotate-180'"
				aria-hidden="true"
			/>
		</div>
		<Collapse :id="panelId" :open="isOpen">
			<div class="px-3 pb-3 pt-1">
				<EventTicketList v-if="wasOpened" :event-id="event.name" />
			</div>
		</Collapse>
	</div>
</template>
