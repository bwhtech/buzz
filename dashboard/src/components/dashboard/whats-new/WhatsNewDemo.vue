<script setup lang="ts">
import { usePreferredReducedMotion } from "@vueuse/core"
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import type { WhatsNewEntry } from "@/whatsnew"

// One piece of the feature playing itself: a single row or field, not a whole screen.
// Look only: the card around it is the button and decides when to move on. An update
// without a demo here shows its poster, zoomed in at `posterFocus`.
const props = defineProps<{ entry: WhatsNewEntry }>()

const QUERY = "Design"
// When each demo reaches step 1, 2, 3 and so on, in ms. The card shows an update for 3600ms.
const SCRIPT: Record<string, number[]> = {
	notifications: [150, 1400],
	"event-notifications": [300, 950, 1200, 2000, 2600],
	// One step per typed letter.
	"command-palette": QUERY.split("").map((_, index) => 700 + 90 * index),
	"check-in-app": [700],
	"offline-check-in": [300, 950, 1150, 2400],
}
const script = SCRIPT[props.entry.id]
const reducedMotion = usePreferredReducedMotion()
// Reduced motion starts at the end state, so nothing moves to get there.
const still = reducedMotion.value === "reduce"
const step = ref(still && script ? script.length : 0)
const timers: number[] = []

onMounted(() => {
	if (still) return
	script?.forEach((ms, index) => timers.push(window.setTimeout(() => (step.value = index + 1), ms)))
})
onBeforeUnmount(() => timers.forEach(clearTimeout))

const posterFailed = ref(false)

const query = computed(() => QUERY.slice(0, step.value))
const muted = computed(() => step.value >= 4)
const checkedIn = computed(() => step.value >= 3)
const synced = computed(() => step.value >= 4)
const syncStatus = computed(() => {
	if (synced.value) return __("Back online · Synced")
	return checkedIn.value ? __("Offline · 1 to send") : __("Offline")
})

const PHONE_APPS = [
	["lucide-calendar", "bg-[#f97316]"],
	["lucide-camera", "bg-[#52525b]"],
	["lucide-mail", "bg-[#3b82f6]"],
	["lucide-map", "bg-[#22c55e]"],
	["lucide-image", "bg-[#ec4899]"],
	["lucide-file-text", "bg-[#eab308]"],
	["lucide-settings", "bg-[#71717a]"],
]

// Where the pointer rests at each step, from the panel's top right corner so it holds at
// any sidebar width.
const POINTER: Record<string, [right: number, top: number][]> = {
	"event-notifications": [
		[70, 66],
		[14, 22],
		[14, 22],
		[44, 66],
		[44, 66],
		[44, 66],
	],
	"offline-check-in": [
		[90, 70],
		[28, 58],
		[28, 58],
		[28, 58],
		[28, 58],
	],
}
const pointer = computed(() => POINTER[props.entry.id]?.[step.value])
const pressed = computed(() => step.value === 2 || step.value === 4)
const pointerGone = computed(() => props.entry.id === "offline-check-in" && checkedIn.value)
</script>

<template>
	<!-- 6px panel inside a 10px card with a 4px gap, so the corners run parallel. -->
	<span
		class="relative flex h-[84px] flex-col justify-center gap-1.5 overflow-hidden rounded-3 bg-surface-gray-2 px-3"
		aria-hidden="true"
	>
		<span
			v-if="entry.id === 'notifications'"
			class="flex items-center gap-2 rounded-2 bg-surface-elevation-1 px-2 py-1.5 shadow-sm ring-1 ring-outline-gray-1 transition-[opacity,transform] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)]"
			:class="step >= 1 ? 'translate-y-0 opacity-100' : '-translate-y-1.5 opacity-0'"
		>
			<span
				class="grid size-6 shrink-0 place-items-center rounded-full bg-surface-blue-1 text-[9px] font-semibold text-ink-blue-7"
			>
				PS
			</span>
			<span class="flex min-w-0 flex-1 flex-col">
				<span
					class="truncate text-xs font-medium transition-colors duration-200"
					:class="step >= 2 ? 'text-ink-gray-6' : 'text-ink-gray-9'"
				>
					{{ __("New talk proposal") }}
				</span>
				<span class="truncate text-[11px] text-ink-gray-5">Priya Shah · 2m</span>
			</span>
			<span
				class="size-[6px] shrink-0 rounded-full bg-surface-blue-6 transition-opacity duration-200 ease-out"
				:class="step >= 2 ? 'opacity-0' : 'opacity-100'"
			/>
		</span>

		<template v-else-if="entry.id === 'event-notifications'">
			<span
				class="absolute inset-x-3 top-2 flex h-7 items-center gap-1.5 rounded-2 bg-surface-elevation-1 pl-2 pr-1 shadow-sm ring-1 ring-outline-gray-1"
			>
				<span class="flex-1 truncate text-xs font-medium text-ink-gray-9">Design Meetup</span>
				<span
					class="grid size-5 place-items-center rounded-1 text-ink-gray-7 transition-colors duration-150"
					:class="{ 'bg-surface-gray-3': step >= 1 }"
				>
					<span :class="muted ? 'lucide-bell-off' : 'lucide-bell'" class="size-3.5" />
				</span>
			</span>
			<span
				class="absolute right-3 top-[39px] flex min-w-[116px] max-w-[calc(100%-24px)] origin-top-right flex-col rounded-2 bg-surface-elevation-2 p-0.5 text-[11px] text-ink-gray-8 shadow-md ring-1 ring-outline-gray-1 transition-[opacity,transform] duration-150 ease-out"
				:class="step >= 2 && step < 5 ? 'scale-100 opacity-100' : 'scale-95 opacity-0'"
			>
				<span class="flex h-[18px] items-center gap-1.5 px-1.5">
					<span class="lucide-mail size-3 shrink-0 text-ink-gray-6" />
					<span class="truncate">{{ __("Email") }}</span>
				</span>
				<span
					class="flex h-[18px] items-center gap-1.5 rounded-1 px-1.5 transition-colors delay-300 duration-150"
					:class="{ 'bg-surface-gray-3': step >= 3 }"
				>
					<span class="lucide-bell-off size-3 shrink-0 text-ink-gray-6" />
					<span class="truncate">{{ __("Mute this event") }}</span>
				</span>
			</span>
		</template>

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
				:class="query === QUERY ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0'"
			>
				<span class="lucide-calendar size-3.5 text-ink-gray-6" />
				<span class="truncate text-ink-gray-8">Design Meetup Bengaluru</span>
			</span>
		</template>

		<!-- A phone's home screen: it keeps its own colours in dark mode. -->
		<span
			v-else-if="entry.id === 'check-in-app'"
			class="absolute left-1/2 top-2.5 h-40 w-[132px] -translate-x-1/2 rounded-t-[18px] bg-[#111] p-[3px] pb-0 shadow-md"
		>
			<span
				class="grid h-full grid-cols-4 content-start gap-x-2 gap-y-1.5 rounded-t-[15px] bg-gradient-to-b from-[#3b32a8] to-[#6d6af5] px-3 pt-3"
			>
				<span
					v-for="[icon, tint] in PHONE_APPS"
					:key="icon"
					class="grid aspect-square place-items-center rounded-[5px] text-white"
					:class="tint"
				>
					<span :class="icon" class="size-2.5" />
				</span>
				<!-- Bound, so Vite leaves the app's public path alone. -->
				<img
					:src="'/assets/buzz/images/buzz-logo-rounded.png'"
					alt=""
					class="aspect-square w-full rounded-[5px] ring-1 ring-white/70 transition-[opacity,transform] duration-300 ease-[cubic-bezier(0.34,1.4,0.64,1)]"
					:class="step >= 1 ? 'scale-100 opacity-100' : 'scale-50 opacity-0'"
				/>
			</span>
		</span>

		<template v-else-if="entry.id === 'offline-check-in'">
			<span
				class="absolute inset-x-3 top-2 flex h-5 items-center gap-1.5 text-[11px] text-ink-gray-6"
			>
				<span
					class="size-1.5 shrink-0 rounded-full transition-colors duration-200"
					:class="synced ? 'bg-surface-green-6' : 'bg-surface-amber-6'"
				/>
				<span class="truncate">{{ syncStatus }}</span>
			</span>
			<span
				class="absolute inset-x-3 top-8 flex h-10 items-center gap-2 rounded-2 px-2 ring-1 transition-colors duration-200"
				:class="
					checkedIn
						? 'bg-surface-green-1 ring-transparent'
						: 'bg-surface-elevation-1 shadow-sm ring-outline-gray-1'
				"
			>
				<span class="flex min-w-0 flex-1 flex-col">
					<span class="truncate text-xs font-medium text-ink-gray-9">Zoe Martin</span>
					<span
						class="truncate text-[11px]"
						:class="checkedIn ? 'text-ink-green-7' : 'text-ink-gray-5'"
					>
						{{ checkedIn ? __("Checked in") : __("General") }}
					</span>
				</span>
				<span v-if="checkedIn" class="lucide-check mr-1 size-4 text-ink-green-7" />
				<span
					v-else
					class="shrink-0 rounded-1 bg-[#278f5e] px-1.5 py-1 text-[10px] font-medium text-white transition-transform duration-100"
					:class="{ 'scale-95': step === 2 }"
				>
					{{ __("Check in") }}
				</span>
			</span>
		</template>

		<!-- Zoomed, as a whole screen is unreadable at this size. -->
		<template v-else-if="entry.poster && !posterFailed">
			<img
				:src="entry.poster"
				alt=""
				class="absolute inset-x-0 top-0 w-full scale-[2.5]"
				:style="{ transformOrigin: entry.posterFocus ?? 'top' }"
				@error="posterFailed = true"
			/>
			<span class="absolute inset-0 rounded-3 ring-1 ring-inset ring-outline-gray-1" />
		</template>
		<span v-else :class="entry.icon" class="mx-auto size-8 text-ink-gray-5" />

		<svg
			v-if="pointer"
			width="13"
			height="16"
			viewBox="0 0 18 22"
			class="absolute transition-[right,top,transform,opacity] duration-[550ms] ease-[cubic-bezier(0.65,0,0.35,1)]"
			:class="[pressed ? 'scale-[0.86]' : 'scale-100', pointerGone ? 'opacity-0' : 'opacity-100']"
			:style="{ right: `${pointer[0]}px`, top: `${pointer[1]}px` }"
		>
			<path
				d="M2 1.5v16.2l4.3-4.1 2.9 6.6 2.7-1.2-2.9-6.5h5.9L2 1.5Z"
				fill="#111"
				stroke="#fff"
				stroke-width="1.4"
				stroke-linejoin="round"
			/>
		</svg>
	</span>
</template>
