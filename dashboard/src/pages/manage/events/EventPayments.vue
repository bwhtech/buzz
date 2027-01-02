<script setup lang="ts">
import { useEventListener } from "@vueuse/core"
import { Button, ErrorMessage, Skeleton } from "frappe-ui"
import { computed } from "vue"
import { useRoute } from "vue-router"

import EventArchivedAlert from "@/components/dashboard/events/EventArchivedAlert.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import PayoutMemberSection from "@/components/dashboard/payouts/PayoutMemberSection.vue"
import PayoutSection from "@/components/dashboard/payouts/PayoutSection.vue"
import PaymentProviders from "@/components/dashboard/ticket-types/PaymentProviders.vue"
import TaxSettings from "@/components/dashboard/ticket-types/TaxSettings.vue"
import { useTaxSettingsForm } from "@/composables/useTaxSettingsForm"
import { useEventTicketTypes } from "@/data/ticketTypes"
import PageWithSidebar from "@/layouts/PageWithSidebar.vue"
import type { FrappeError } from "@/types"

const eventId = useRoute().params.eventId as string

const page = useEventTicketTypes(eventId)

const taxForm = useTaxSettingsForm(
	eventId,
	computed(() => page.data ?? undefined),
	() => page.reload(),
)

// The page's own save takes the shortcut, as on the Details page.
useEventListener(document, "keydown", (stroke: KeyboardEvent) => {
	if (stroke.key !== "s" || !(stroke.metaKey || stroke.ctrlKey) || stroke.altKey) return
	stroke.preventDefault()
	if (!stroke.repeat) taxForm.save()
})

const message = (error: unknown) => (error as FrappeError | null)?.message
</script>

<template>
	<EventPageHeader :title="page.data?.title" section="Payments" :dirty="taxForm.isDirty.value">
		<Transition
			enter-active-class="transition duration-150 ease-out motion-reduce:transition-none"
			enter-from-class="opacity-0 translate-y-1"
			leave-active-class="transition duration-100 ease-out motion-reduce:transition-none"
			leave-to-class="opacity-0"
		>
			<Button
				v-if="taxForm.isDirty.value"
				variant="solid"
				label="Save"
				:loading="taxForm.update.loading"
				@click="taxForm.save"
			/>
		</Transition>

		<template #leading>
			<Button v-if="taxForm.isDirty.value" label="Discard" @click="taxForm.discard" />
		</template>
	</EventPageHeader>

	<PageWithSidebar>
		<EventArchivedAlert :event="eventId" />

		<div v-if="page.loading && !page.data" class="space-y-3">
			<Skeleton class="h-6 w-24" />
			<Skeleton v-for="row in 2" :key="row" class="h-16 w-full rounded-4" />
		</div>

		<ErrorMessage v-else-if="page.error" :message="message(page.error)" />

		<div v-else-if="page.data" class="space-y-8">
			<template v-if="page.data.payouts">
				<PayoutSection
					v-if="page.data.payouts.can_manage"
					:team="page.data.payouts.team"
					:gateway="page.data.payouts.gateway"
					@changed="page.reload()"
				/>
				<PayoutMemberSection
					v-else
					:gateway="page.data.payouts.gateway"
					:status="page.data.payouts.status"
					:removal="page.data.payouts.removal"
				/>
			</template>

			<template v-else>
				<PaymentProviders :providers="page.data.payment_providers" />

				<TaxSettings
					:event="eventId"
					:form="taxForm"
					:can-write="page.data.can_write"
					:team-legal-name="page.data.team_legal_name"
					:team-tax-id="page.data.team_tax_id"
					:has-team-tax-details="page.data.has_team_tax_details"
					:can-edit-team="page.data.can_edit_team"
					@tax-details-added="page.reload()"
				/>
			</template>
		</div>
	</PageWithSidebar>
</template>
