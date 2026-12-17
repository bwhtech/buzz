<script setup lang="ts">
import { useEventListener, usePreferredReducedMotion } from "@vueuse/core"
import { Button, Dialog } from "frappe-ui"
import { DialogTitle } from "reka-ui"
import { computed, ref, watch } from "vue"

import WhatsNewClip from "@/components/dashboard/whats-new/WhatsNewClip.vue"
import {
	markWhatsNewSeen,
	whatsNewEntries as entries,
	whatsNewStart,
} from "@/composables/useWhatsNew"
import { WHATS_NEW_RELEASE } from "@/whatsnew"

const open = defineModel<boolean>("open", { default: false })

const index = ref(0)
const current = computed(() => entries.value[index.value])
const isLast = computed(() => index.value === entries.value.length - 1)

const releaseDate = new Date(WHATS_NEW_RELEASE).toLocaleDateString(undefined, {
	day: "numeric",
	month: "short",
	timeZone: "UTC",
})

// Clips advance on their own until the user steps through slides by hand.
const manual = ref(false)
const reducedMotion = usePreferredReducedMotion()

// The active pill fills over the clip's length with a CSS animation that pauses with the clip.
const duration = ref(0)
const playing = ref(false)
const clipEnded = ref(false)
const run = ref(0)

// Slides arrive from the side they were stepped toward.
const direction = ref(1)

function goTo(next: number, byHand = true) {
	if (next < 0 || next >= entries.value.length) return
	// The active slide keeps its clip, so resetting its fill would leave it stuck.
	if (byHand && next === index.value) return
	manual.value ||= byHand
	direction.value = next >= index.value ? 1 : -1
	index.value = next
	duration.value = 0
	playing.value = false
	clipEnded.value = false
}

function onPlaying(value: boolean) {
	// A replay restarts the fill from empty.
	if (value && clipEnded.value) run.value++
	if (value) clipEnded.value = false
	playing.value = value
}

function onEnded() {
	clipEnded.value = true
	if (open.value && !manual.value && !isLast.value && reducedMotion.value !== "reduce")
		goTo(index.value + 1, false)
}

// Every close path counts as seen: Esc, backdrop, the close button and Got it.
watch(
	open,
	(value, previous) => {
		if (value) {
			manual.value = false
			goTo(whatsNewStart.value, false)
		} else if (previous) markWhatsNewSeen()
	},
	{ immediate: true },
)

// The next poster is in cache before its slide shows.
watch(
	index,
	(value) => {
		const poster = entries.value[value + 1]?.poster
		if (poster) new Image().src = poster
	},
	{ immediate: true },
)

useEventListener(document, "keydown", (event: KeyboardEvent) => {
	// Alt and Cmd arrows are the browser's back and forward.
	if (!open.value || event.altKey || event.metaKey || event.ctrlKey || event.shiftKey) return
	if (event.key === "ArrowRight") goTo(index.value + 1)
	else if (event.key === "ArrowLeft") goTo(index.value - 1)
})

function pillFill(position: number) {
	if (position < index.value) return { transform: "scaleX(1)" }
	if (position > index.value) return { transform: "scaleX(0)" }
	// Empty until the clip's length is known.
	if (!duration.value) return { transform: "scaleX(0)" }
	return {
		animation: `whats-new-fill ${duration.value}s linear forwards`,
		animationPlayState: playing.value ? "running" : "paused",
	}
}
</script>

<template>
	<Dialog v-model="open" bare size="2xl">
		<template #default="{ close }">
			<div v-if="current" class="relative overflow-hidden rounded-[inherit]">
				<DialogTitle class="sr-only">{{ __("What's new") }}</DialogTitle>
				<Transition name="slide" mode="out-in">
					<div :key="current.id" :style="{ '--slide-from': `${direction * 8}px` }">
						<WhatsNewClip
							:entry="current"
							@duration="duration = $event"
							@playing="onPlaying"
							@ended="onEnded"
						/>
						<div class="flex flex-col gap-2 px-6 pb-2 pt-5">
							<span class="text-sm font-medium text-ink-gray-5">
								{{ __("What's new") }} · {{ releaseDate }}
							</span>
							<h3 class="text-2xl font-semibold text-ink-gray-9">
								{{ current.title }}
							</h3>
							<p class="text-p-base text-ink-gray-7">{{ current.line }}</p>
						</div>
					</div>
				</Transition>
				<button
					class="absolute right-3 top-3 z-10 grid size-7 place-items-center rounded-full bg-surface-gray-9/60 text-ink-white backdrop-blur transition-transform duration-100 ease-out active:scale-95 focus-visible:outline-none focus-visible:focus-ring"
					:aria-label="__('Close')"
					@click="close"
				>
					<span class="lucide-x size-4" aria-hidden="true" />
				</button>
				<div class="flex items-center justify-between px-6 pb-5 pt-4">
					<div v-if="entries.length > 1" class="flex items-center gap-1">
						<button
							v-for="(entry, position) in entries"
							:key="entry.id"
							class="flex h-6 items-center rounded-full focus-visible:outline-none focus-visible:focus-ring"
							:aria-label="entry.title"
							:aria-current="position === index ? 'step' : undefined"
							@click="goTo(position)"
						>
							<span
								class="relative h-2 overflow-hidden rounded-full bg-surface-gray-3 transition-[width] duration-200 ease-[cubic-bezier(0.23,1,0.32,1)]"
								:class="position === index ? 'w-8' : 'w-2'"
							>
								<span
									:key="`${index}-${run}`"
									class="absolute inset-0 origin-left bg-surface-gray-7"
									:style="pillFill(position)"
								/>
							</span>
						</button>
					</div>
					<div class="ml-auto flex gap-2">
						<Button v-if="index > 0" :label="__('Back')" @click="goTo(index - 1)" />
						<!-- One button, so focus stays on it when Next turns into Got it. -->
						<Button
							variant="solid"
							:label="isLast ? __('Got it') : __('Next')"
							autofocus
							@click="isLast ? close() : goTo(index + 1)"
						/>
					</div>
				</div>
			</div>
		</template>
	</Dialog>
</template>

<style>
@keyframes whats-new-fill {
	from {
		transform: scaleX(0);
	}
	to {
		transform: scaleX(1);
	}
}
</style>

<style scoped>
/* Media and text step together: out fast, in from the side of travel. */
.slide-leave-active {
	transition: opacity 120ms ease-out;
}
.slide-enter-active {
	transition:
		opacity 220ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 220ms cubic-bezier(0.23, 1, 0.32, 1);
}
.slide-leave-to {
	opacity: 0;
}
.slide-enter-from {
	opacity: 0;
	transform: translateX(var(--slide-from));
}
@media (prefers-reduced-motion: reduce) {
	.slide-enter-from {
		transform: none;
	}
}
</style>
