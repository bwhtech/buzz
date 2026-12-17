<script setup lang="ts">
import { usePreferredReducedMotion } from "@vueuse/core"
import { onBeforeUnmount, onMounted, ref } from "vue"

import type { WhatsNewEntry } from "@/whatsnew"

// One piece of the feature playing itself: a single row or field, not a whole screen.
// Look only: the card around it is the button and decides when to move on. An update
// without a demo here shows its icon.
const props = defineProps<{ entry: WhatsNewEntry }>()

const QUERY = "Design"
const arrived = ref(false)
const done = ref(false)
const query = ref("")
const timers: number[] = []
const at = (ms: number, run: () => void) => timers.push(window.setTimeout(run, ms))

const reducedMotion = usePreferredReducedMotion()
onMounted(() => {
	if (reducedMotion.value === "reduce") {
		arrived.value = done.value = true
		query.value = QUERY
		return
	}
	at(150, () => (arrived.value = true))
	if (props.entry.id === "command-palette")
		QUERY.split("").forEach((char, index) => at(700 + 90 * index, () => (query.value += char)))
	else at(1400, () => (done.value = true))
})
onBeforeUnmount(() => timers.forEach(clearTimeout))
</script>

<template>
	<!-- 6px panel inside a 10px card with a 4px gap, so the corners run parallel. -->
	<span
		class="flex h-[84px] flex-col justify-center gap-1.5 rounded-3 bg-surface-gray-2 px-3"
		aria-hidden="true"
	>
		<span
			v-if="entry.id === 'notifications'"
			class="flex items-center gap-2 rounded-2 bg-surface-elevation-1 px-2 py-1.5 shadow-sm ring-1 ring-outline-gray-1 transition-[opacity,transform] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)]"
			:class="arrived ? 'translate-y-0 opacity-100' : '-translate-y-1.5 opacity-0'"
		>
			<span
				class="grid size-6 shrink-0 place-items-center rounded-full bg-surface-blue-1 text-[9px] font-semibold text-ink-blue-7"
			>
				PS
			</span>
			<span class="flex min-w-0 flex-1 flex-col">
				<span
					class="truncate text-xs font-medium transition-colors duration-200"
					:class="done ? 'text-ink-gray-6' : 'text-ink-gray-9'"
				>
					{{ __("New talk proposal") }}
				</span>
				<span class="truncate text-[11px] text-ink-gray-5">Priya Shah · 2m</span>
			</span>
			<span
				class="size-[6px] shrink-0 rounded-full bg-surface-blue-6 transition-opacity duration-200 ease-out"
				:class="done ? 'opacity-0' : 'opacity-100'"
			/>
		</span>
		<template v-else-if="entry.id === 'command-palette'">
			<span
				class="flex h-7 items-center gap-1.5 rounded-2 bg-surface-elevation-1 px-2 shadow-sm ring-1 ring-outline-gray-1"
			>
				<span class="lucide-search size-3.5 text-ink-gray-5" />
				<span
					class="flex-1 truncate text-xs"
					:class="query ? 'text-ink-gray-9' : 'text-ink-gray-4'"
				>
					{{ query || __("Search everything") }}
				</span>
				<kbd class="rounded-1 bg-surface-gray-3 px-1 text-[10px] text-ink-gray-6">⌘K</kbd>
			</span>
			<span
				class="flex h-7 items-center gap-1.5 rounded-2 bg-surface-elevation-1 px-2 text-xs ring-1 ring-outline-gray-1 transition-[opacity,transform] duration-200 ease-out"
				:class="
					query.length === QUERY.length ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0'
				"
			>
				<span class="lucide-calendar size-3.5 text-ink-gray-6" />
				<span class="truncate text-ink-gray-8">Design Meetup Bengaluru</span>
			</span>
		</template>
		<span v-else :class="entry.icon" class="mx-auto size-8 text-ink-gray-5" />
	</span>
</template>
