<script setup lang="ts">
import { bannerPattern } from "@public/js/event_banner"
import { Button, ErrorMessage, toast } from "frappe-ui"
import { computed } from "vue"

import BannerUploader from "@/components/dashboard/events/BannerUploader.vue"

import type { EventSummary, SaveEvent } from "./overviewData"

// The banner at the 2:1 it is cropped to. Without one, the rings the event cards draw and
// a button to add it. The slot lies over its foot.
const props = defineProps<{ summary: EventSummary; save: SaveEvent; canWrite: boolean }>()

const pattern = computed(() => ({ backgroundImage: bannerPattern(props.summary.title) }))

async function saveBanner(url: string) {
	const failure = await props.save({ banner_image: url })
	if (failure) toast.error(failure)
}
</script>

<template>
	<div class="banner relative aspect-[2/1] overflow-hidden rounded-4" :style="pattern">
		<img
			v-if="summary.banner"
			:src="summary.banner"
			alt=""
			class="absolute inset-0 size-full object-cover"
		/>
		<BannerUploader
			v-else-if="canWrite"
			v-slot="{ openFileSelector, error }"
			@uploaded="saveBanner"
		>
			<div class="absolute inset-0 flex flex-col items-center justify-center gap-2">
				<Button
					variant="outline"
					icon-left="lucide-image-plus"
					label="Add a banner"
					@click="openFileSelector"
				/>
				<ErrorMessage v-if="error" :message="String(error)" />
			</div>
		</BannerUploader>
		<!-- A hairline keeps pale banners from melting into the card. -->
		<span class="banner-edge pointer-events-none absolute inset-0 rounded-4" aria-hidden="true" />
		<div class="absolute inset-x-2 bottom-2"><slot /></div>
	</div>
</template>

<style scoped>
.banner-edge {
	box-shadow: inset 0 0 0 1px rgb(0 0 0 / 0.06);
}
[data-theme="dark"] .banner-edge {
	box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.08);
}
</style>
