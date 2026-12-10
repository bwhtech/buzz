<script lang="ts">
const BAR_HEIGHT = 58
const FADE_DEPTH = 32
const FADE_BLUR = 4
/** The bar's full height; the page starts below it, so the site navbar is never under the controls. */
export const DESIGN_BAR_HEIGHT = BAR_HEIGHT + FADE_DEPTH
</script>

<script setup lang="ts">
import { Tooltip } from "frappe-ui"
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
const ICON =
	"design-press grid size-8 shrink-0 place-items-center rounded-full text-[rgb(var(--glass-ink)/0.8)] transition-colors duration-150 hover:bg-[rgb(var(--glass-ink)/0.1)] hover:text-[rgb(var(--glass-ink))] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[rgb(var(--glass-ink)/0.6)] disabled:pointer-events-none disabled:opacity-35"
</script>

<template>
	<header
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
				<Tooltip :text="__('Back to details')">
					<router-link
						:to="{ name: 'event-details', params: { eventId } }"
						:aria-label="__('Back to details')"
						:class="ICON"
					>
						<span class="lucide-arrow-left size-4" />
					</router-link>
				</Tooltip>
				<span class="truncate text-p-sm font-medium">{{ studio.event?.title }}</span>
				<span
					class="ml-1 flex shrink-0 items-center gap-1.5 text-p-xs text-[rgb(var(--glass-ink)/0.55)]"
				>
					<span class="size-1.5 rounded-full transition-colors duration-200" :class="status.dot" />
					{{ status.label }}
				</span>
			</div>

			<div class="flex shrink-0 items-center gap-1">
				<Tooltip :text="__('Undo') + ' ⌘Z'">
					<button
						type="button"
						:class="ICON"
						:aria-label="__('Undo')"
						:disabled="!studio.canUndo"
						@click="studio.undo"
					>
						<span class="lucide-undo-2 size-4" />
					</button>
				</Tooltip>
				<Tooltip :text="__('Redo') + ' ⇧⌘Z'">
					<button
						type="button"
						:class="ICON"
						:aria-label="__('Redo')"
						:disabled="!studio.canRedo"
						@click="studio.redo"
					>
						<span class="lucide-redo-2 size-4" />
					</button>
				</Tooltip>
				<Tooltip text="⌘S">
					<button
						type="button"
						class="design-press ml-1.5 h-8 rounded-full bg-[rgb(var(--glass-ink))] px-3.5 text-p-sm font-medium text-[var(--glass-solid)] transition-opacity duration-150 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[rgb(var(--glass-ink)/0.6)] disabled:pointer-events-none disabled:opacity-40"
						:disabled="!studio.isDirty || studio.isSaving"
						@click="studio.save"
					>
						{{ studio.isSaving ? __("Saving…") : __("Save") }}
					</button>
				</Tooltip>
			</div>
		</div>
	</header>
</template>
