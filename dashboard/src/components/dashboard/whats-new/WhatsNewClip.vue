<script setup lang="ts">
import { useDocumentVisibility, usePreferredReducedMotion } from "@vueuse/core"
import { ref, useTemplateRef, watch } from "vue"

import type { WhatsNewEntry } from "@/whatsnew"

const props = defineProps<{ entry: WhatsNewEntry }>()
const emit = defineEmits<{
	ended: []
	playing: [playing: boolean]
	duration: [seconds: number]
}>()

const video = useTemplateRef<HTMLVideoElement>("video")
const failed = ref(!props.entry.video)
const reducedMotion = usePreferredReducedMotion()
const autoplay = reducedMotion.value !== "reduce"
// paused drives the button; playing (frames moving, not buffering) drives the progress fill.
const paused = ref(!autoplay)
const playing = ref(false)
const ended = ref(false)

// A rejected play() (iOS Low Power Mode, autoplay policy) leaves the poster and play button.
function play() {
	video.value?.play().catch(() => (paused.value = true))
}

function toggle() {
	if (!video.value) return
	if (video.value.paused) play()
	else video.value.pause()
}

watch(playing, (value) => emit("playing", value))

// A hidden tab pauses the clip, so slides never move on behind the user's back.
const visibility = useDocumentVisibility()
let pausedByTab = false
watch(visibility, (state) => {
	if (!video.value) return
	if (state === "hidden" && !video.value.paused) {
		pausedByTab = true
		video.value.pause()
	} else if (state === "visible" && pausedByTab) {
		pausedByTab = false
		play()
	}
})

function onEnded() {
	ended.value = true
	emit("ended")
}

function onPlay() {
	paused.value = false
	ended.value = false
}

function onPause() {
	paused.value = true
	playing.value = false
}

function onDuration() {
	const seconds = video.value?.duration ?? 0
	if (Number.isFinite(seconds)) emit("duration", seconds)
}
</script>

<template>
	<div class="relative aspect-video w-full overflow-hidden bg-surface-gray-2">
		<div
			v-if="failed"
			class="flex h-full items-center justify-center"
			data-testid="whats-new-fallback"
		>
			<span :class="entry.icon" class="size-12 text-ink-gray-5" aria-hidden="true" />
		</div>
		<template v-else>
			<video
				ref="video"
				:src="entry.video"
				:poster="entry.poster"
				:aria-label="entry.title"
				class="h-full w-full cursor-pointer object-cover"
				:autoplay
				muted
				playsinline
				preload="metadata"
				@click="toggle"
				@play="onPlay"
				@playing="playing = true"
				@waiting="playing = false"
				@pause="onPause"
				@ended="onEnded"
				@loadedmetadata="onDuration"
				@error="failed = true"
			/>
			<!-- Stays in the tab order while playing, so the keyboard can pause; shows on focus. -->
			<button
				class="absolute inset-0 m-auto flex size-12 items-center justify-center rounded-full bg-surface-gray-9/70 text-ink-white transition-[transform,opacity] duration-150 ease-out active:scale-95 focus-visible:outline-none focus-visible:focus-ring"
				:class="{ 'opacity-0 focus-visible:opacity-100': !paused }"
				:aria-label="paused ? (ended ? __('Replay') : __('Play')) : __('Pause')"
				@click="toggle"
			>
				<span
					:class="paused ? (ended ? 'lucide-rotate-ccw' : 'lucide-play') : 'lucide-pause'"
					class="size-5"
					aria-hidden="true"
				/>
			</button>
		</template>
	</div>
</template>
