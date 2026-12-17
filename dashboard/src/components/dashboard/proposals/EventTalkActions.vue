<script setup lang="ts">
import { toast } from "frappe-ui"
import { computed, ref } from "vue"

import QuickActionsRail, {
	type QuickAction,
} from "@/components/dashboard/events/QuickActionsRail.vue"
import SubmissionStateDialog from "@/components/dashboard/events/SubmissionStateDialog.vue"
import type { EventProposals, ProposalListItem } from "@/types"
import { downloadCsv } from "@/utils/csv"
import { fetchAllPages } from "@/utils/fetchAllPages"

const props = defineProps<{
	event: string
	closed: boolean
	canWrite: boolean
	title?: string | null
	proposalLink?: string | null
	proposalForm?: string | null
	// What the list is currently showing, so the export is the same list.
	query: { search: string; filters: string; order: string }
}>()
const emit = defineEmits<{ changed: [] }>()

const dialogOpen = ref(false)
const exporting = ref(false)

const fetchAll = () =>
	fetchAllPages<ProposalListItem, EventProposals>(
		"buzz.api.proposals.get_event_proposals",
		{ event: props.event, ...props.query },
		(page) => page.proposals,
	)

const speakerNames = (proposal: ProposalListItem) =>
	proposal.speakers.map((speaker) => [speaker.first_name, speaker.last_name].join(" ").trim())

async function exportProposals() {
	exporting.value = true
	try {
		const proposals = await fetchAll()
		downloadCsv(`${props.title || "proposals"} - talks.csv`, [
			["Title", "Speakers", "Emails", "Status", "Submitted at"],
			...proposals.map((proposal) => [
				proposal.title,
				speakerNames(proposal).join(", "),
				proposal.speakers.map((speaker) => speaker.email).join(", "),
				proposal.status,
				proposal.creation,
			]),
		])
	} catch {
		toast.error("Could not export the proposals. Try again.")
	} finally {
		exporting.value = false
	}
}

const actions = computed<QuickAction[]>(() =>
	[
		props.proposalLink
			? { icon: "lucide-arrow-up-right", label: "Proposal page", link: props.proposalLink }
			: null,
		{
			icon: "lucide-download",
			label: "Download CSV",
			loading: exporting.value,
			onClick: exportProposals,
		},
	].filter((action) => action !== null),
)
</script>

<template>
	<QuickActionsRail
		subject="Proposals"
		open-icon="lucide-mic"
		closed-icon="lucide-mic-off"
		:closed="closed"
		:can-write="canWrite"
		:actions="actions"
		:form="canWrite ? proposalForm : null"
		@toggle="dialogOpen = true"
	/>

	<SubmissionStateDialog
		v-model="dialogOpen"
		kind="proposals"
		:event="event"
		:closed="closed"
		@changed="emit('changed')"
	/>
</template>
