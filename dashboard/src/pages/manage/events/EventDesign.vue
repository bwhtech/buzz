<script setup lang="ts">
import type { Colours } from "@public/js/backgrounds/runtime"
import { usePreferredReducedMotion } from "@vueuse/core"
import { Spinner, toast } from "frappe-ui"
import { computed, onMounted, reactive, ref } from "vue"
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router"

import DesignBar, { DESIGN_BAR_HEIGHT } from "@/components/dashboard/events/design/DesignBar.vue"
import DesignPreview from "@/components/dashboard/events/design/DesignPreview.vue"
import DesignSheet from "@/components/dashboard/events/design/DesignSheet.vue"
import { loadPairingFaces } from "@/components/dashboard/events/design/looks"
import { useEventDesign } from "@/components/dashboard/events/design/useEventDesign"
import { useSaveShortcut } from "@/composables/useSaveShortcut"
import { buildTokens } from "@/data/design"
import { serverErrorMessage } from "@/utils/serverError"

import "@/components/dashboard/events/design/design.css"

const route = useRoute()
const router = useRouter()
const eventId = String(route.params.eventId)
const studio = reactive(useEventDesign(eventId))
const isLoading = ref(true)
const reducedMotion = usePreferredReducedMotion()

const stageColours = computed<Colours | null>(() => {
	if (!studio.colours || !studio.draft) return null
	const mode = studio.draft.color_scheme
	const { accent, surface, "page-bg": bg, "ink-strong": ink } = studio.colours
	return { bg: bg[mode], surface: surface[mode], accent: accent[mode], ink: ink[mode] }
})

const tokens = computed(() =>
	studio.saved && studio.colours && studio.draft
		? buildTokens(studio.saved.tokens, studio.colours, studio.draft.typography)
		: [],
)

onMounted(async () => {
	loadPairingFaces()
	try {
		await studio.load()
	} catch (error) {
		toast.error(serverErrorMessage(error) || __("Could not load the design"))
	} finally {
		isLoading.value = false
	}
	// The site turned the designer off after this page loaded.
	if (!studio.isEnabled) router.replace({ name: "event-details", params: { eventId } })
})

useSaveShortcut(studio.save, () => studio.isDirty)
onBeforeRouteLeave(
	() => !studio.isDirty || window.confirm(__("You have unsaved changes. Leave without saving?")),
)
</script>

<template>
	<div v-if="isLoading" class="absolute inset-0 grid place-items-center bg-surface-base">
		<Spinner class="size-5" />
	</div>
	<div
		v-else-if="studio.event && studio.draft && studio.colours && stageColours"
		class="absolute inset-0"
		:data-glass="studio.draft.color_scheme"
	>
		<DesignPreview
			class="h-full"
			:event="studio.event"
			:draft="studio.draft"
			:tokens="tokens"
			:colours="studio.colours"
			:stage-colours="stageColours"
			:typography="studio.typography"
			:reduced-motion="reducedMotion === 'reduce'"
			:inset-top="DESIGN_BAR_HEIGHT"
		/>
		<DesignBar :studio="studio" :event-id="eventId" />
		<DesignSheet :studio="studio" />
	</div>
</template>
