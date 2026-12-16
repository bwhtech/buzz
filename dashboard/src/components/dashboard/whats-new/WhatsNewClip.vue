<script setup lang="ts">
import { useDocumentVisibility, usePreferredReducedMotion } from "@vueuse/core"
import { onMounted, ref, useTemplateRef, watch } from "vue"

import type { WhatsNewEntry } from "@/whatsnew"

const props = defineProps<{ entry: WhatsNewEntry }>()
const emit = defineEmits<{ ended: []; playing: [playing: boolean]; duration: [seconds: number] }>()

const video = useTemplateRef<HTMLVideoElement>("video")
const failed = ref(!props.entry.video)
const playing = ref(false)
const ended = ref(false)
const reducedMotion = usePreferredReducedMotion()

// A rejected play() (iOS Low Power Mode, autoplay policy) leaves the poster and play button.
function play() {
	ended.value = false
	video.value?.play().catch(() => (playing.value = false))
}

function toggle() {
	if (!video.value) return
	if (video.value.paused) play()
	else video.value.pause()
}

onMounted(() => {
	if (reducedMotion.value !== "reduce") play()
})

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
				muted
				playsinline
				preload="metadata"
				@click="toggle"
				@play="playing = true"
				@pause="playing = false"
				@ended="onEnded"
				@loadedmetadata="emit('duration', video?.duration ?? 0)"
				@error="failed = true"
			/>
			<button
				v-if="!playing"
				class="absolute inset-0 m-auto flex size-12 items-center justify-center rounded-full bg-surface-gray-9/70 text-ink-white transition-transform duration-150 ease-out active:scale-95 focus-visible:outline-none focus-visible:focus-ring"
				:aria-label="ended ? __('Replay') : __('Play')"
				@click="play"
			>
				<span
					:class="ended ? 'lucide-rotate-ccw' : 'lucide-play'"
					class="size-5"
					aria-hidden="true"
				/>
			</button>
		</template>
	</div>
</template>
