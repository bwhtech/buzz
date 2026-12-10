<script lang="ts">
const BAR_HEIGHT = 58
const FADE_DEPTH = 32
const FADE_BLUR = 4
/** The bar's full height; the page starts below it, so the site navbar is never under the controls. */
export const DESIGN_BAR_HEIGHT = BAR_HEIGHT + FADE_DEPTH
</script>

<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import type { EventDesignStudio } from "./useEventDesign"

/** Back, title and save state, then undo, redo and save, over a blur that fades out down the page. */
const props = defineProps<{ studio: EventDesignStudio; eventId: string }>()

/**
 * Progressive blur: one band per pixel of blur, the radius falling linearly to 0 at the bottom and
 * each band fading in over the last. A band's box stops where it ends; boxes spanning the whole
 * header leave a hard line at its bottom edge in Chrome.
 */
const BANDS = Math.max(3, FADE_BLUR)
const fadeLayers = Array.from({ length: BANDS }, (_, index) => {
	const band = 100 / (BANDS + 1)
	const end = (index + 2) * band
	const start = ((index * band) / end) * 100
	const hold = (((index + 1) * band) / end) * 100
	const fadeIn = index === 0 ? "" : `transparent ${start}%, black ${(start + hold) / 2}%, `
	return {
		height: `${end}%`,
		// No saturate here: it would compound once per band.
		backdropFilter: `blur(${(FADE_BLUR * (1 - index / (BANDS - 1))).toFixed(1)}px)`,
		maskImage: `linear-gradient(to bottom, ${fadeIn}black ${hold}%, transparent)`,
	}
})

const status = computed(() =>
	props.studio.isDirty
		? { label: __("Edited"), dot: "bg-surface-amber-5" }
		: { label: __("Saved"), dot: "bg-surface-green-3" },
)
</script>

<template>
	<header
		:data-theme="studio.draft?.color_scheme"
		class="absolute inset-x-0 top-0 text-[rgb(var(--glass-ink))]"
		:style="{ height: `${DESIGN_BAR_HEIGHT}px` }"
	>
		<div
			v-for="layer in fadeLayers"
			:key="layer.height"
			class="pointer-events-none absolute inset-x-0 top-0"
			:style="layer"
			aria-hidden="true"
		/>
		<div
			class="pointer-events-none absolute inset-0 bg-[linear-gradient(to_bottom,var(--glass-bg),transparent)]"
			aria-hidden="true"
		/>
		<div
			class="relative flex items-center justify-between gap-3 px-3"
			:style="{ height: `${BAR_HEIGHT}px` }"
		>
			<div class="flex min-w-0 items-center gap-1.5">
				<Button
					variant="ghost"
					icon="lucide-arrow-left"
					:label="__('Back to details')"
					:tooltip="__('Back to details')"
					:route="{ name: 'event-details', params: { eventId } }"
				/>
				<span class="truncate text-p-sm font-medium">{{ studio.event?.title }}</span>
				<span
					class="ml-1 flex shrink-0 items-center gap-1.5 text-p-xs text-[rgb(var(--glass-ink)/0.55)]"
				>
					<span class="size-1.5 rounded-full transition-colors duration-200" :class="status.dot" />
					{{ status.label }}
				</span>
			</div>

			<div class="flex shrink-0 items-center gap-1">
				<Button
					variant="ghost"
					icon="lucide-undo-2"
					:label="__('Undo')"
					:tooltip="__('Undo') + ' ⌘Z'"
					:disabled="!studio.canUndo"
					@click="studio.undo"
				/>
				<Button
					variant="ghost"
					icon="lucide-redo-2"
					:label="__('Redo')"
					:tooltip="__('Redo') + ' ⇧⌘Z'"
					:disabled="!studio.canRedo"
					@click="studio.redo"
				/>
				<Button
					class="ml-1.5"
					variant="solid"
					:label="__('Save')"
					tooltip="⌘S"
					:loading="studio.isSaving"
					:disabled="!studio.isDirty"
					@click="studio.save"
				/>
			</div>
		</div>
	</header>
</template>
