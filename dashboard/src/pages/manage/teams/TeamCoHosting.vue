<script setup lang="ts">
import { Button, ErrorMessage, Skeleton, dialog, toast } from "frappe-ui"
import { computed } from "vue"
import { useRoute } from "vue-router"

import CoHostedEventRow from "@/components/dashboard/teams/CoHostedEventRow.vue"
import TeamPageHeader from "@/components/dashboard/teams/TeamPageHeader.vue"
import { useCoHosting, useRespondToCoHostRequest } from "@/data/coHosts"
import type { CoHostedEvent } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

const route = useRoute()
const team = route.params.teamId as string
const coHosting = useCoHosting(team)
const respond = useRespondToCoHostRequest()

const requests = computed(() => coHosting.data?.filter((row) => row.status === "Pending") ?? [])
const accepted = computed(() => coHosting.data?.filter((row) => row.status === "Accepted") ?? [])

async function answer(row: CoHostedEvent, accept: boolean) {
	await respond.submit({ event: row.event, team, accept })
	// useCall settles either way, so the failure has to be rethrown to reach a dialog.
	if (respond.error) throw respond.error
	await coHosting.reload()
	toast.success(accept ? __("You now co-host {0}.", [row.title]) : __("Declined {0}.", [row.title]))
}

function confirmLeave(row: CoHostedEvent) {
	dialog.confirm({
		title: __("Leave Event"),
		message: __("{0} will no longer list you as a co-host, and you lose any access it gave you.", [
			row.title,
		]),
		theme: "red",
		confirmLabel: __("Leave"),
		onConfirm: () => answer(row, false),
	})
}
</script>

<template>
	<TeamPageHeader section="Co-hosting" />

	<div class="m-auto flex w-full max-w-3xl flex-col gap-8 px-4 py-8 max-md:pb-24">
		<ErrorMessage
			v-if="coHosting.error || respond.error"
			:message="serverErrorMessage(coHosting.error || respond.error)"
		/>
		<Skeleton v-if="!coHosting.data && !coHosting.error" class="h-40 w-full rounded-5" />

		<template v-else-if="coHosting.data">
			<section v-if="requests.length" class="space-y-2">
				<h2 class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">Requests</h2>
				<ul class="divide-y divide-outline-gray-1">
					<CoHostedEventRow v-for="row in requests" :key="row.event" :event="row">
						<Button
							:label="__('Decline')"
							:disabled="respond.loading"
							@click="answer(row, false)"
						/>
						<Button
							variant="solid"
							:label="__('Accept')"
							:disabled="respond.loading"
							@click="answer(row, true)"
						/>
					</CoHostedEventRow>
				</ul>
			</section>

			<section class="space-y-2">
				<h2 class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">Co-hosting</h2>
				<ul v-if="accepted.length" class="divide-y divide-outline-gray-1">
					<CoHostedEventRow v-for="row in accepted" :key="row.event" :event="row">
						<Button :label="__('Leave')" :disabled="respond.loading" @click="confirmLeave(row)" />
					</CoHostedEventRow>
				</ul>
				<p v-else class="text-base text-ink-gray-5">
					{{ __("Events other communities invite you to co-host appear here.") }}
				</p>
			</section>
		</template>
	</div>
</template>
