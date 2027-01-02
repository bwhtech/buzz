<script setup lang="ts">
import { useElementVisibility } from "@vueuse/core"
import { defineAsyncComponent, ref } from "vue"
import { useRoute } from "vue-router"

import EventArchivedAlert from "@/components/dashboard/events/EventArchivedAlert.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import { useEventOverview } from "@/components/dashboard/overview/overviewData"
import OverviewHero from "@/components/dashboard/overview/OverviewHero.vue"
import OverviewLocation from "@/components/dashboard/overview/OverviewLocation.vue"
import OverviewSkeleton from "@/components/dashboard/overview/OverviewSkeleton.vue"
import QuickActions from "@/components/dashboard/overview/QuickActions.vue"

// The charts library is the page's heaviest code; the card and actions don't wait for it.
const OverviewStats = defineAsyncComponent(
	() => import("@/components/dashboard/overview/OverviewStats.vue"),
)

const eventId = useRoute().params.eventId as string
const {
	doc,
	summary,
	steps,
	metrics,
	heroLoaded,
	stepsLoaded,
	canWrite,
	hasTicketHolders,
	moveEmailsGuests,
	save,
} = useEventOverview(eventId)

// Opened from the card and from a quick action.
const isPickingLocation = ref(false)

// The heading counts as gone once it scrolls out of the page body.
const heading = ref<HTMLElement>()
const headingVisible = useElementVisibility(heading, { initialValue: true })
</script>

<template>
	<div class="min-h-full bg-surface-elevation-1">
		<EventPageHeader :title="summary.title" section="Overview" :hide-crumbs="headingVisible" />

		<div class="mx-auto max-w-[800px] px-4 pb-40 pt-4">
			<div class="overview-column flex flex-col gap-10">
				<EventArchivedAlert :event="eventId" />
				<h1
					ref="heading"
					class="-mb-3 text-4xl font-semibold tracking-[-0.02em] text-ink-gray-9 max-sm:hidden"
				>
					Overview
				</h1>

				<OverviewHero
					v-if="heroLoaded"
					class="overview-section"
					:summary="summary"
					:event-id="eventId"
					:save="save"
					:can-write="canWrite"
					:has-ticket-holders="hasTicketHolders"
					@pick-location="isPickingLocation = true"
				/>
				<OverviewSkeleton v-else part="hero" />

				<OverviewStats v-if="metrics.length" class="overview-section" :metrics="metrics" />

				<OverviewSkeleton v-if="!stepsLoaded" part="actions" />
				<QuickActions
					v-else-if="steps.length"
					class="overview-section"
					:steps="steps"
					:event-id="eventId"
					:event-route="summary.route"
					@pick-location="isPickingLocation = true"
				/>
			</div>
		</div>

		<OverviewLocation
			v-if="canWrite && doc"
			v-model="isPickingLocation"
			:team="doc.team || ''"
			:venue="doc.venue || ''"
			:save="save"
			:emails-guests="moveEmailsGuests"
		/>
	</div>
</template>

<style scoped>
/* Layouts answer to the column's width, not the window's: the sidebar takes its share first. */
.overview-column {
	container: overview / inline-size;
}
/* Sections fade in as their data arrives, then stay put. */
.overview-section {
	animation: section-fade 240ms ease-out both;
}
@keyframes section-fade {
	from {
		opacity: 0;
	}
}
</style>
