<script setup lang="ts">
import { useLocalStorage } from "@vueuse/core"
import {
	Avatar,
	Badge,
	Button,
	ErrorMessage,
	Skeleton,
	Tooltip,
	dayjsLocal,
	toast,
} from "frappe-ui"
import { computed, ref } from "vue"
import { useRoute } from "vue-router"

import EmptyState from "@/components/common/EmptyState.vue"
import CommunicationComposer from "@/components/dashboard/communications/CommunicationComposer.vue"
import TeamAnnouncementDrawer, {
	type TeamDraft,
} from "@/components/dashboard/teams/TeamAnnouncementDrawer.vue"
import TeamPageHeader from "@/components/dashboard/teams/TeamPageHeader.vue"
import {
	type CommunityCommunicationItem,
	type CommunityCommunicationStatus,
	useCancelCommunityCommunication,
	useCommunityCommunications,
	useCommunityRecipientCount,
	useSendCommunityCommunication,
} from "@/data/communityCommunications"
import { useTeamEvents } from "@/data/events"
import { followerCountLabel } from "@/data/followers"
import { session } from "@/data/session"
import PageWithSidebar from "@/layouts/PageWithSidebar.vue"
import { excerpt } from "@/utils/communicationText"
import { serverErrorMessage } from "@/utils/serverError"

const route = useRoute()
const teamId = route.params.teamId as string

const page = useCommunityCommunications(teamId)
const canWrite = computed(() => !!page.data?.can_write)

const emptyDraft = (): TeamDraft => ({
	subject: "",
	message: "",
	scheduled_at: "",
	event: "",
	exclude_registered: false,
})
// One draft for the inline box and the drawer, so Advanced continues what was typed.
// Kept per user and team: a reload must not eat a half-written message.
const draft = useLocalStorage<TeamDraft>(
	`buzz:community-communication-draft:${session.user}:${teamId}`,
	emptyDraft(),
	{ mergeDefaults: true },
)

// Only the team's own Buzz events: an external calendar row has no guests to exclude.
const events = useTeamEvents(() => teamId)
const eventOptions = computed(() => [
	{ label: "No event", value: "" },
	...(events.data?.upcoming ?? [])
		.filter((event) => !event.is_external)
		.map((event) => ({ label: event.title, value: event.name })),
])

const count = useCommunityRecipientCount(() => ({
	team: teamId,
	event: draft.value.event,
	exclude_registered: Boolean(draft.value.event && draft.value.exclude_registered),
}))
const reach = computed(() => count.data?.count ?? page.data?.emailable_followers ?? 0)

const drawerOpen = ref(false)
const viewing = ref<CommunityCommunicationItem | null>(null)

function openAdvanced() {
	viewing.value = null
	drawerOpen.value = true
}
function openSent(row: CommunityCommunicationItem) {
	viewing.value = row
	drawerOpen.value = true
}

const sender = useSendCommunityCommunication()

async function send() {
	const expectedReach = reach.value
	try {
		const sent = await sender.submit({
			team: teamId,
			subject: draft.value.subject.trim(),
			message: draft.value.message,
			scheduled_at: draft.value.scheduled_at || null,
			event: draft.value.event || null,
			exclude_registered: Boolean(draft.value.event && draft.value.exclude_registered),
		})
		draft.value = emptyDraft()
		drawerOpen.value = false
		page.reload()
		if (sent) announce(sent, expectedReach)
	} catch (error) {
		toast.error(serverErrorMessage(error) || "Could not send the announcement. Try again.")
	}
}

// Nothing has left yet: the queue sends on the scheduler's next pass, so the toast says "queued".
function announce(sent: CommunityCommunicationItem, expectedReach: number) {
	const who = followerCountLabel(sent.recipient_count || expectedReach)
	const scheduled = sent.scheduled_at ? dayjsLocal(sent.scheduled_at) : null
	toast.success(
		scheduled ? `Scheduled for ${scheduled.format("D MMM, h:mm A")}` : `Queued for ${who}`,
		{
			description: scheduled
				? `${who} will get it then.`
				: "Emails go out over the next few minutes.",
			action: { label: "View", onClick: () => openSent(sent) },
		},
	)
}

const canceller = useCancelCommunityCommunication()
async function cancel(row: CommunityCommunicationItem) {
	try {
		await canceller.submit({ name: row.name })
		toast.success("Cancelled. Nobody will get it.")
		drawerOpen.value = false
	} catch (error) {
		toast.error(serverErrorMessage(error) || "Could not cancel. It may already be sending.")
	}
	page.reload()
}

const STATUS_THEME: Record<
	CommunityCommunicationStatus,
	"gray" | "blue" | "green" | "red" | "amber"
> = {
	Scheduled: "amber",
	Sending: "blue",
	Sent: "green",
	Cancelled: "gray",
	Failed: "red",
}

const at = (row: CommunityCommunicationItem) => row.sent_at || row.scheduled_at || row.creation
const when = (row: CommunityCommunicationItem) =>
	row.status === "Scheduled" && row.scheduled_at
		? `Goes out ${dayjsLocal(row.scheduled_at).fromNow()}`
		: dayjsLocal(at(row)).fromNow()
const exact = (row: CommunityCommunicationItem) => dayjsLocal(at(row)).format("D MMM YYYY, h:mm A")

const automationsRoute = { name: "team-settings", params: { teamId, section: "automations" } }

// Same press as QuickActionsRail, so the two rails answer a click the same way.
const PRESSABLE =
	"duration-150 ease-out active:scale-[0.98] !transition-[transform,background-color,color]"
</script>

<template>
	<TeamPageHeader section="Announcements" />

	<PageWithSidebar>
		<section class="space-y-3">
			<h1 class="text-xl font-semibold text-ink-gray-9">Send an Announcement</h1>
			<Skeleton v-if="!page.data && !page.error" class="h-40 w-full rounded-8" />
			<p
				v-else-if="page.data && !canWrite"
				class="rounded-5 border border-outline-gray-2 p-4 text-base text-ink-gray-6"
			>
				Only team members who can edit events can send announcements. You can still read what was
				sent below.
			</p>
			<CommunicationComposer
				v-else-if="page.data"
				v-model="draft.message"
				:can-write="canWrite"
				:sending="sender.loading"
				:ready="reach > 0"
				@advanced="openAdvanced"
				@send="send"
			>
				<template #lead>
					Send an announcement to your
					<span class="font-medium tabular-nums text-ink-gray-8">{{
						followerCountLabel(reach)
					}}</span>
					<!-- Event options picked in the drawer still apply here, so the box says so. -->
					<button
						v-if="draft.event"
						type="button"
						class="text-ink-gray-5 underline-offset-2 hover:underline"
						@click="openAdvanced"
					>
						about an event
					</button>
				</template>
			</CommunicationComposer>
			<ErrorMessage :message="page.error ? serverErrorMessage(page.error) : ''" />
		</section>

		<section class="space-y-3">
			<h2 class="text-xl font-semibold text-ink-gray-9">Sent</h2>
			<div v-if="!page.data && !page.error" class="space-y-3">
				<Skeleton v-for="row in 3" :key="row" class="h-14 w-full rounded-8" />
			</div>
			<ul v-else-if="page.data?.communications.length" class="divide-y divide-outline-gray-1">
				<li v-for="row in page.data.communications" :key="row.name">
					<button
						type="button"
						class="flex w-full items-center gap-3 px-2 py-3 text-left transition-colors duration-150 ease-out hover:bg-surface-gray-1 active:bg-surface-gray-2 motion-reduce:transition-none"
						:aria-label="`Open message ${row.subject || excerpt(row.message, 40)}`"
						@click="openSent(row)"
					>
						<Avatar :label="row.sent_by" size="md" />
						<span class="flex min-w-0 flex-1 flex-col gap-0.5">
							<span class="truncate text-base font-medium text-ink-gray-8">
								{{ row.subject || excerpt(row.message) }}
							</span>
							<span class="flex items-center gap-1.5 text-sm text-ink-gray-5">
								<span class="truncate">{{ row.sent_by }}</span>
								<span aria-hidden="true">·</span>
								<Tooltip :text="exact(row)">
									<span class="shrink-0">{{ when(row) }}</span>
								</Tooltip>
							</span>
						</span>
						<span class="flex shrink-0 items-center gap-1.5">
							<Badge
								v-if="row.status === 'Sent'"
								variant="subtle"
								:label="followerCountLabel(row.recipient_count)"
							/>
							<Badge
								v-else
								variant="subtle"
								:theme="STATUS_THEME[row.status]"
								:label="row.status"
							/>
						</span>
					</button>
				</li>
			</ul>
			<EmptyState
				v-else-if="page.data"
				title="No announcements yet"
				description="Announcements you send and automated event emails show up here."
				icon="lucide-megaphone"
			/>
		</section>

		<template #sidebar>
			<template v-if="page.data">
				<h3 class="text-p-sm font-medium text-ink-gray-5">Quick actions</h3>
				<section class="space-y-1">
					<Button
						:class="`w-full !justify-start ${PRESSABLE}`"
						variant="ghost"
						label="Email settings"
						:route="automationsRoute"
					>
						<template #prefix>
							<span class="lucide-mail size-4" aria-hidden="true" />
						</template>
					</Button>
					<!-- Where replies land, in full: the team's address, otherwise the sender's own. -->
					<p class="break-all px-2 text-p-sm leading-5 text-ink-gray-5">
						<template v-if="page.data.support_email">
							Replies go to <span class="text-ink-gray-7">{{ page.data.support_email }}</span>
						</template>
						<template v-else>
							No support email set, so replies go to you at
							<span class="text-ink-gray-7">{{ session.email }}</span>
						</template>
					</p>
				</section>
			</template>
		</template>
	</PageWithSidebar>

	<TeamAnnouncementDrawer
		v-model:open="drawerOpen"
		v-model:draft="draft"
		:viewing="viewing"
		:event-options="eventOptions"
		:reach="reach"
		:counting="count.loading"
		:can-write="canWrite"
		:sending="sender.loading"
		:cancelling="canceller.loading"
		@send="send"
		@cancel="cancel"
	/>
</template>
