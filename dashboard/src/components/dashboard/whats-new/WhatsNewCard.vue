<script setup lang="ts">
import { useDocumentVisibility, usePreferredReducedMotion } from "@vueuse/core"
import { sidebarCollapsedKey } from "frappe-ui"
import { computed, inject, ref } from "vue"

import WhatsNewDemo from "@/components/dashboard/whats-new/WhatsNewDemo.vue"
import {
	hasUnseenWhatsNew,
	markWhatsNewSeen,
	openWhatsNew,
	whatsNewEntries,
	whatsNewOpen,
} from "@/composables/useWhatsNew"

// A collapsed sidebar has no room for it; the account menu dot still shows.
const isCollapsed = inject(
	sidebarCollapsedKey,
	computed(() => false),
)
const visible = computed(() => !isCollapsed.value && hasUnseenWhatsNew.value && !whatsNewOpen.value)

// The card shows one update at a time; the whole card opens the dialog at that update.
const index = ref(0)
const entry = computed(() => whatsNewEntries.value[index.value])
const next = () => (index.value = (index.value + 1) % whatsNewEntries.value.length)

// The active dot's fill is the timer: when it finishes, the next update shows. It holds
// while the pointer or focus rests on the card, the tab is hidden, or motion is reduced,
// so text never changes mid-read.
const hovered = ref(false)
const focused = ref(false)
const visibility = useDocumentVisibility()
const reducedMotion = usePreferredReducedMotion()
const paused = computed(
	() =>
		hovered.value ||
		focused.value ||
		visibility.value === "hidden" ||
		reducedMotion.value === "reduce",
)
</script>

<template>
	<Transition name="card" appear>
		<div
			v-if="visible && entry"
			class="relative mb-1"
			@pointerenter="hovered = true"
			@pointerleave="hovered = false"
			@focusin="focused = true"
			@focusout="focused = false"
		>
			<button
				:aria-label="__('What\'s new: {0}', [entry.title])"
				class="whats-new-card flex w-full flex-col gap-1 rounded-5 bg-surface-elevation-1 p-1 text-left shadow-sm ring-1 ring-outline-gray-1 focus-visible:outline-none focus-visible:focus-ring"
				data-testid="whats-new-card"
				@click="openWhatsNew('sidebar', index)"
			>
				<span class="flex h-7 items-center gap-2 pl-2 pr-8">
					<span class="text-sm font-semibold text-ink-gray-9">{{ __("What's new") }}</span>
					<span v-if="whatsNewEntries.length > 1" class="flex gap-1" aria-hidden="true">
						<span
							v-for="(item, position) in whatsNewEntries"
							:key="item.id"
							class="relative h-1 overflow-hidden rounded-full bg-surface-gray-4 transition-[width] duration-200 ease-[cubic-bezier(0.23,1,0.32,1)]"
							:class="position === index ? 'w-3' : 'w-1'"
						>
							<span
								v-if="position === index"
								:key="index"
								class="dot-fill absolute inset-0 origin-left bg-surface-gray-7"
								:style="{ animationPlayState: paused ? 'paused' : 'running' }"
								@animationend="next"
							/>
						</span>
					</span>
				</span>
				<Transition name="swap" mode="out-in">
					<span :key="entry.id" class="flex flex-col gap-1">
						<WhatsNewDemo :entry="entry" />
						<span class="flex flex-col px-2 pb-1.5 pt-1">
							<span class="truncate text-sm font-medium text-ink-gray-9">{{ entry.title }}</span>
							<span class="truncate text-xs text-ink-gray-6" :title="entry.line">{{
								entry.line
							}}</span>
						</span>
					</span>
				</Transition>
			</button>
			<button
				class="dismiss absolute right-1.5 top-1.5 z-10 flex size-6 items-center justify-center rounded-1 text-ink-gray-5 focus-visible:outline-none focus-visible:focus-ring"
				:aria-label="__('Dismiss')"
				@click="markWhatsNewSeen"
			>
				<span class="lucide-x size-3.5" aria-hidden="true" />
			</button>
		</div>
	</Transition>
</template>

<style scoped>
.whats-new-card {
	transition:
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		background-color 150ms ease;
}
.whats-new-card:active {
	transform: scale(0.99);
}
.dismiss {
	transition:
		transform 120ms cubic-bezier(0.23, 1, 0.32, 1),
		background-color 150ms ease,
		color 150ms ease;
}
.dismiss:active {
	transform: scale(0.94);
}
@media (hover: hover) and (pointer: fine) {
	.whats-new-card:hover {
		background-color: var(--surface-gray-1);
	}
	.dismiss:hover {
		background-color: var(--surface-gray-3);
		color: var(--ink-gray-8);
	}
}

/* Arrives a beat after the sidebar, so it doesn't land with the page; leaves faster. */
.card-enter-active {
	transition:
		opacity 300ms cubic-bezier(0.23, 1, 0.32, 1) 300ms,
		transform 300ms cubic-bezier(0.23, 1, 0.32, 1) 300ms;
}
.card-leave-active {
	transition:
		opacity 150ms ease-out,
		transform 150ms ease-out;
}
.card-enter-from {
	opacity: 0;
	transform: translateY(4px) scale(0.98);
}
.card-leave-to {
	opacity: 0;
	transform: scale(0.98);
}

/* One update hands over to the next; the blur blends the two into one change. */
.swap-leave-active {
	transition:
		opacity 150ms ease-out,
		filter 150ms ease-out;
}
.swap-enter-active {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1),
		filter 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.swap-leave-to {
	opacity: 0;
	filter: blur(2px);
}
.swap-enter-from {
	opacity: 0;
	filter: blur(2px);
	transform: translateY(2px);
}

.dot-fill {
	animation: dot-fill 3.6s linear forwards;
}
@keyframes dot-fill {
	from {
		transform: scaleX(0);
	}
	to {
		transform: scaleX(1);
	}
}

/* Fades stay; movement, scale and blur go. The dots keep timing the swaps. */
@media (prefers-reduced-motion: reduce) {
	.card-enter-from,
	.card-leave-to,
	.swap-enter-from {
		transform: none;
	}
	.swap-leave-to,
	.swap-enter-from {
		filter: none;
	}
}
</style>
