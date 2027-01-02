<script setup lang="ts">
import { bannerPattern } from "@public/js/event_banner"
import { refDebounced } from "@vueuse/core"
import { Button, ErrorMessage } from "frappe-ui"
import { computed, ref, watch } from "vue"

import BannerUploader from "@/components/dashboard/events/BannerUploader.vue"

// The event title. The generated pattern is seeded by it, so a draft banner settles into
// the one the event keeps.
const props = defineProps<{ seed: string; disabled?: boolean }>()

const image = defineModel<string>({ default: "" })

// Seeded off a debounced copy: a gradient cannot be transitioned, so re-seeding per
// keystroke would redraw the banner once per character while the organiser types. An
// untitled draft seeds on "Untitled" rather than the empty string, which would draw
// every new event the same.
const settledSeed = refDebounced(
	computed(() => props.seed.trim()),
	250,
)

const pattern = computed(() => ({
	backgroundImage: bannerPattern(settledSeed.value || "Untitled"),
}))

// True from the first keystroke until the debounce fires — and the pattern swaps on the
// same tick it turns false. So the blur is already up when the swap lands, and only
// falls away afterwards, which is what hides the change.
const isSettling = computed(() => props.seed.trim() !== settledSeed.value)

// Reset per image, so a second upload fades in rather than snapping.
const loaded = ref(false)
watch(image, () => {
	loaded.value = false
})
</script>

<template>
	<BannerUploader @uploaded="(url) => (image = url)">
		<template #default="{ openFileSelector, uploading, error: uploadError }">
			<!-- The slot sits outside the clipped banner so an overlay can straddle its edge. -->
			<div class="relative">
				<!-- The whole banner is the hit area; the button inside stays the -->
				<!-- keyboard-reachable control, so its press must not fire twice. -->
				<div
					class="relative aspect-[2/1] overflow-hidden rounded-7 border border-outline-gray-2 max-md:-mx-4 max-md:rounded-none max-md:border-x-0"
					:class="disabled ? 'cursor-default' : 'cursor-pointer'"
					@click="!disabled && openFileSelector()"
				>
					<!-- The pattern gets a layer of its own so the blur below never
					 reaches the image or the button. Overscaled because blur samples
					 past the edges, which would otherwise go milky against the border.
					 A gradient cannot be interpolated, so blurring over the swap is
					 what hides it. -->
					<div
						class="absolute inset-0 scale-105 transition-[filter] duration-200 ease-out"
						:class="isSettling && !image ? 'blur-[10px] motion-reduce:blur-none' : 'blur-0'"
						:style="pattern"
						aria-hidden="true"
					/>

					<!-- Fades onto the pattern rather than replacing it outright. -->
					<!-- Absolute, like the pattern behind it: a static sibling would paint
					 under the positioned layer instead of over it. -->
					<img
						v-if="image"
						class="absolute inset-0 h-full w-full object-cover object-center transition-opacity duration-200 ease-out"
						:class="loaded ? 'opacity-100' : 'opacity-0'"
						:src="image"
						alt=""
						@load="loaded = true"
					/>

					<div class="absolute inset-0 flex items-center justify-center gap-2">
						<Button
							variant="subtle"
							icon-left="lucide-image-up"
							:label="image ? 'Change banner' : 'Add a banner'"
							:disabled="disabled"
							@click.stop="openFileSelector"
						/>
						<!-- Clearing the field is the whole removal: the event carries the file
						 by URL, and the seeded pattern is already painted underneath. Gone
						 mid-upload, because the upload that lands would put a banner back. -->
						<Button
							v-if="image && !uploading"
							variant="subtle"
							icon="lucide-trash-2"
							label="Remove banner"
							:disabled="disabled"
							@click.stop="image = ''"
						/>
					</div>
				</div>

				<slot />
			</div>

			<p class="text-p-sm text-ink-gray-5" :class="$slots.default ? 'mt-6' : 'mt-2'">
				{{ __("Use a 2:1 wide image — 2400×1200 or 1200×600 pixels work well.") }}
			</p>

			<!-- The slot types its error as {}, so the message needs narrowing. -->
			<ErrorMessage v-if="uploadError" class="mt-2" :message="String(uploadError)" />
		</template>
	</BannerUploader>
</template>
