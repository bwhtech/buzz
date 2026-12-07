<script setup lang="ts">
import { useLocalStorage } from "@vueuse/core"
import {
	Avatar,
	Badge,
	Button,
	Checkbox,
	DateTimePicker,
	Dialog,
	ErrorMessage,
	FormControl,
	Select,
	Skeleton,
	Tooltip,
	dayjsLocal,
	toast,
} from "frappe-ui"
import { Editor, EditorContent, EditorFixedMenu } from "frappe-ui/editor"
import { computed, ref } from "vue"
import { useRoute } from "vue-router"

import EmptyState from "@/components/common/EmptyState.vue"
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
import { excerpt, hasText } from "@/utils/communicationText"
import { richTextExtensions, richTextToolbar } from "@/utils/richTextEditor"
import { serverErrorMessage } from "@/utils/serverError"

const route = useRoute()
const teamId = route.params.teamId as string

const page = useCommunityCommunications(teamId)
const canWrite = computed(() => !!page.data?.can_write)

type Draft = {
	subject: string
	message: string
	scheduled_at: string
	event: string
	exclude_registered: boolean
}
const emptyDraft = (): Draft => ({
	subject: "",
	message: "",
	scheduled_at: "",
	event: "",
	exclude_registered: false,
})
// Kept per user and team: a reload must not eat a half-written message.
const draft = useLocalStorage<Draft>(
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

// Scheduling is a mode rather than a field: most messages go out now.
const scheduling = ref(Boolean(draft.value.scheduled_at))
const minSchedule = dayjsLocal().format("YYYY-MM-DD HH:mm:ss")

const sender = useSendCommunityCommunication()
const canSend = computed(
	() =>
		canWrite.value &&
		Boolean(draft.value.subject.trim()) &&
		hasText(draft.value.message) &&
		reach.value > 0 &&
		!sender.loading &&
		(!scheduling.value || Boolean(draft.value.scheduled_at)),
)

async function send() {
	const expectedReach = reach.value
	try {
		const sent = await sender.submit({
			team: teamId,
			subject: draft.value.subject.trim(),
			message: draft.value.message,
			scheduled_at: scheduling.value ? draft.value.scheduled_at || null : null,
			event: draft.value.event || null,
			exclude_registered: Boolean(draft.value.event && draft.value.exclude_registered),
		})
		draft.value = emptyDraft()
		scheduling.value = false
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
			action: { label: "View", onClick: () => (viewing.value = sent) },
		},
	)
}

const canceller = useCancelCommunityCommunication()
async function cancel(row: CommunityCommunicationItem) {
	try {
		await canceller.submit({ name: row.name })
		toast.success("Cancelled. Nobody will get it.")
	} catch (error) {
		toast.error(serverErrorMessage(error) || "Could not cancel. It may already be sending.")
	}
	page.reload()
}

const viewing = ref<CommunityCommunicationItem | null>(null)
const viewingOpen = computed({
	get: () => Boolean(viewing.value),
	set: (open) => !open && (viewing.value = null),
})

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

const automationSummary = computed(() => {
	const settings = page.data?.automations
	if (!settings) return []
	const days = settings.auto_remind_before_days
	return [
		{ label: "New events", on: settings.auto_notify_new_event },
		{ label: "Approved submissions", on: settings.auto_notify_approved_events },
		{ label: days ? `Reminders, ${days}d before` : "Reminders", on: days > 0 },
		{
			label:
				settings.event_digest_frequency === "Off"
					? "Digest"
					: `${settings.event_digest_frequency} digest`,
			on: settings.event_digest_frequency !== "Off",
		},
	]
})
const automationsRoute = { name: "team-settings", params: { teamId, section: "automations" } }
</script>

<template>
	<TeamPageHeader section="Announcements" />

	<PageWithSidebar>
		<section class="space-y-3">
			<h1 class="text-xl font-semibold text-ink-gray-9">Send an Announcement</h1>
			<Skeleton v-if="!page.data && !page.error" class="h-64 w-full rounded-5" />
			<ErrorMessage v-else-if="page.error" :message="serverErrorMessage(page.error)" />
			<p
				v-else-if="!canWrite"
				class="rounded-5 border border-outline-gray-2 p-4 text-base text-ink-gray-6"
			>
				Only team members who can edit events can send announcements. You can still read what was
				sent below.
			</p>
			<form
				v-else
				class="space-y-4 rounded-5 border border-outline-gray-2 bg-surface-white p-4"
				@submit.prevent="send"
			>
				<FormControl v-model="draft.subject" type="text" label="Subject" required />

				<div class="space-y-1.5">
					<span class="block text-xs text-ink-gray-5">Message</span>
					<Editor
						v-model="draft.message"
						:extensions="richTextExtensions"
						placeholder="Write your message…"
					>
						<EditorFixedMenu
							:items="richTextToolbar"
							class="overflow-x-auto rounded-t-5 border border-b-0 border-outline-gray-2 px-2 py-1"
						/>
						<EditorContent
							class="prose prose-sm min-h-[10rem] max-w-none rounded-b-5 border border-outline-gray-2 px-3 py-2"
						/>
					</Editor>
				</div>

				<div class="grid gap-3 sm:grid-cols-2">
					<Select v-model="draft.event" label="About an event (optional)" :options="eventOptions" />
					<DateTimePicker
						v-if="scheduling"
						v-model="draft.scheduled_at"
						label="Send at"
						:min="minSchedule"
					/>
				</div>
				<Checkbox
					v-if="draft.event"
					v-model="draft.exclude_registered"
					label="Skip followers already registered for this event"
				/>

				<div class="flex flex-wrap items-center gap-2 border-t border-outline-gray-1 pt-3">
					<p
						aria-live="polite"
						class="me-auto text-sm text-ink-gray-5 transition-opacity"
						:class="count.loading && 'opacity-50'"
					>
						Will send to
						<span class="font-medium tabular-nums text-ink-gray-8">{{
							followerCountLabel(reach)
						}}</span>
					</p>
					<Button
						:label="scheduling ? 'Send now instead' : 'Schedule'"
						:icon-left="scheduling ? 'lucide-send' : 'lucide-mail-clock'"
						@click="((scheduling = !scheduling), (draft.scheduled_at = ''))"
					/>
					<Button
						type="submit"
						variant="solid"
						:label="scheduling ? 'Schedule' : 'Send now'"
						:icon-left="scheduling ? 'lucide-mail-clock' : 'lucide-send'"
						:disabled="!canSend"
						:loading="sender.loading"
					/>
				</div>
			</form>
		</section>

		<section class="space-y-3">
			<h2 class="text-xl font-semibold text-ink-gray-9">Sent and scheduled</h2>
			<div v-if="!page.data && !page.error" class="space-y-3">
				<Skeleton v-for="row in 3" :key="row" class="h-14 w-full rounded-5" />
			</div>
			<ul v-else-if="page.data?.communications.length" class="divide-y divide-outline-gray-1">
				<li v-for="row in page.data.communications" :key="row.name" class="flex items-center gap-2">
					<button
						type="button"
						class="flex min-w-0 flex-1 items-center gap-3 px-2 py-3 text-left transition-colors duration-150 ease-out hover:bg-surface-gray-1 active:bg-surface-gray-2 motion-reduce:transition-none"
						:aria-label="`Open message ${row.subject || excerpt(row.message, 40)}`"
						@click="viewing = row"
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
						<span class="flex shrink-0 flex-wrap items-center justify-end gap-1.5">
							<Badge
								v-if="row.trigger_type !== 'Manual'"
								variant="outline"
								:label="row.trigger_type"
								class="max-sm:hidden"
							/>
							<Badge
								v-if="row.status === 'Sent'"
								variant="subtle"
								:label="followerCountLabel(row.recipient_count)"
							/>
							<Badge variant="subtle" :theme="STATUS_THEME[row.status]" :label="row.status" />
						</span>
					</button>
					<Button
						v-if="canWrite && row.status === 'Scheduled'"
						label="Cancel"
						:loading="canceller.loading && canceller.params?.name === row.name"
						@click="cancel(row)"
					/>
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
				<h3 class="text-p-sm font-medium text-ink-gray-5">Automated emails</h3>
				<ul class="space-y-1.5 px-2">
					<li
						v-for="item in automationSummary"
						:key="item.label"
						class="flex items-center gap-2 text-p-sm"
						:class="item.on ? 'text-ink-gray-8' : 'text-ink-gray-5'"
					>
						<span
							:class="item.on ? 'lucide-circle-check' : 'lucide-circle-minus'"
							class="size-4 shrink-0"
							aria-hidden="true"
						/>
						{{ item.label }}
						<span class="sr-only">{{ item.on ? "on" : "off" }}</span>
					</li>
				</ul>
				<Button
					class="w-full !justify-start"
					variant="ghost"
					label="Email settings"
					icon-left="lucide-settings"
					:route="automationsRoute"
				/>
				<!-- Where replies land, in full: the team's address, otherwise the sender's own. -->
				<p class="break-all px-2 text-p-sm leading-5 text-ink-gray-5">
					<template v-if="page.data.support_email">
						Replies go to <span class="text-ink-gray-7">{{ page.data.support_email }}</span>
					</template>
					<template v-else>
						No support email set, so replies go to you at
						<span class="text-ink-gray-7">{{ session.user }}</span>
					</template>
				</p>
			</template>
		</template>
	</PageWithSidebar>

	<Dialog v-model="viewingOpen" size="xl" :title="viewing?.subject || 'Announcement'">
		<div v-if="viewing" class="space-y-4">
			<div class="grid grid-cols-2 gap-x-5 gap-y-3 text-base">
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">Status</p>
					<p class="text-ink-gray-8">{{ viewing.status }} · {{ exact(viewing) }}</p>
				</div>
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">{{ viewing.status === "Sent" ? "Reached" : "Sent by" }}</p>
					<p class="text-ink-gray-8">
						{{
							viewing.status === "Sent"
								? followerCountLabel(viewing.recipient_count)
								: viewing.sent_by
						}}
					</p>
				</div>
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">Trigger</p>
					<p class="text-ink-gray-8">{{ viewing.trigger_type }}</p>
				</div>
				<div v-if="viewing.event" class="space-y-0.5">
					<p class="text-ink-gray-5">Event</p>
					<p class="text-ink-gray-8">
						{{ viewing.event
						}}<template v-if="viewing.exclude_registered"> · registered guests skipped</template>
					</p>
				</div>
			</div>
			<!-- The read-only editor rather than v-html: only what the composer can produce is rendered. -->
			<Editor :model-value="viewing.message" :extensions="richTextExtensions" :editable="false">
				<EditorContent class="prose prose-sm max-w-none text-base leading-[1.6] text-ink-gray-7" />
			</Editor>
		</div>
	</Dialog>
</template>
