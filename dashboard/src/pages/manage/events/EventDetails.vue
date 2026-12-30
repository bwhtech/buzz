<script setup lang="ts">
import { useEventListener, useTextareaAutosize } from "@vueuse/core"
import { Alert, Button, ErrorMessage, Textarea, dayjs, toast } from "frappe-ui"
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { useRoute } from "vue-router"

import BannerCountdown from "@/components/dashboard/events/BannerCountdown.vue"
import EventArchivedAlert from "@/components/dashboard/events/EventArchivedAlert.vue"
import EventBanner from "@/components/dashboard/events/EventBanner.vue"
import EventDetailsActions from "@/components/dashboard/events/EventDetailsActions.vue"
import EventDetailsSkeleton from "@/components/dashboard/events/EventDetailsSkeleton.vue"
import EventHosts from "@/components/dashboard/events/EventHosts.vue"
import EventLinks from "@/components/dashboard/events/EventLinks.vue"
import EventMedium from "@/components/dashboard/events/EventMedium.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import EventRoute from "@/components/dashboard/events/EventRoute.vue"
import EventSchedule from "@/components/dashboard/events/EventSchedule.vue"
import EventTopics from "@/components/dashboard/events/EventTopics.vue"
import EventAboutEditor from "@/components/dashboard/events/pages/EventAboutEditor.vue"
import EventPages from "@/components/dashboard/events/pages/EventPages.vue"
import { useFormDraft } from "@/composables/useFormDraft"
import { eventDetail, setBanner, updateEvent } from "@/data/events"
import { session } from "@/data/session"
import PageWithSidebar from "@/layouts/PageWithSidebar.vue"
import type { EventDetail, EventExternalLink } from "@/types"
import { isEndBeforeStart } from "@/utils/eventDates"
import { matches } from "@/utils/formDraft"
import { serverErrorMessage } from "@/utils/serverError"

const route = useRoute()
const eventId = route.params.eventId as string

const event = eventDetail(eventId)
// Details View opens this page with every field locked; the server refuses the writes anyway.
const canWrite = computed(() => !!event.data?.can_write)

// The server emails ticket holders about a new date, time or venue until the event is over.
const changesEmailGuests = computed(() => {
	const lastDay = event.data?.end_date || event.data?.start_date
	const isOver = Boolean(lastDay) && dayjs(lastDay).isBefore(dayjs(), "day")
	return canWrite.value && Boolean(event.data?.is_published) && !isOver
})

// Saved on its own by the sidebar switch, outside the form and its Save.
const showCountdown = ref(false)
watch(
	() => event.data?.show_countdown,
	(show) => (showCountdown.value = !!show),
	{ immediate: true },
)

const showGuestCount = ref(false)
watch(
	() => event.data?.show_guest_count,
	(show) => (showGuestCount.value = !!show),
	{ immediate: true },
)

type EventForm = ReturnType<typeof blank>

// The form the page edits, and the copy it is compared against to know it is dirty.
const form = reactive(blank())
const saved = ref<EventForm>(blank())

// A title wraps rather than scrolling out of sight, so the box grows with it.
const titleField = ref<HTMLTextAreaElement>()
useTextareaAutosize({ element: titleField, watch: () => form.title })

// Unsaved edits outlive the page: the section tabs unmount it, and losing a half-written
// description to a look at the guest list is not a fair trade.
const draft = useFormDraft(
	// Keyed by user too: a shared browser must not hand one account's edits to the next.
	`buzz:event-details-draft:${session.user}:${eventId}`,
	form,
	saved,
)

function blank() {
	return {
		title: "",
		route: "",
		short_description: "",
		about: "",
		banner_image: "",
		start_date: "",
		start_time: "",
		end_date: "",
		end_time: "",
		time_zone: "",
		venue: "",
		meeting_link: "",
		external_links: [] as EventExternalLink[],
		topics: [] as string[],
	}
}

// Nulls all the way through the payload; the form works in empty strings so an untouched
// field compares equal to itself.
function fill(detail: EventDetail) {
	Object.assign(form, {
		title: detail.title ?? "",
		route: detail.route ?? "",
		short_description: detail.short_description ?? "",
		about: detail.about ?? "",
		banner_image: detail.banner_image ?? "",
		start_date: detail.start_date ?? "",
		start_time: detail.start_time ?? "",
		end_date: detail.end_date ?? "",
		end_time: detail.end_time ?? "",
		time_zone: detail.time_zone ?? "",
		venue: detail.venue?.name ?? "",
		meeting_link: detail.meeting_link ?? "",
		external_links: detail.external_links.map((link) => ({ ...link })),
		topics: [...detail.topics],
	})
	// The editor rewrites its own HTML once it mounts, so the baseline is taken after
	// that settles — otherwise the page loads already dirty.
	nextTick().then(() => {
		saved.value = { ...form }
		announceDraft(draft.restore())
	})
}

// A dirty form outranks the fetched document: the refetch after a save would otherwise
// drop anything typed while it was in flight.
watch(
	() => event.data,
	(detail) => detail && !isDirty.value && fill(detail),
)

// The draft is the user's own text and always comes back; a stale one says so, because
// it now sits on top of a change made somewhere else.
function announceDraft(outcome: ReturnType<typeof draft.restore>) {
	if (outcome === "restored") toast.info("Restored your unsaved changes")
	if (outcome === "stale")
		toast.warning("The event changed elsewhere — check your restored changes before saving")
}

const isDirty = computed(() => !matches({ ...form }, saved.value))

// The server refuses both of these, so the page should not spend a round trip finding out.
const routeTaken = ref(false)
const canSave = computed(
	() =>
		isDirty.value &&
		!routeTaken.value &&
		!isEndBeforeStart(form.start_date, form.end_date, form.start_time, form.end_time),
)

// Moving between the event's own sections keeps the edits, so it passes without a word.
// Leaving the site is the deliberate exit: it is worth a warning, and taking it drops the
// draft, so the warning is the last chance to keep the text.
function warnOnUnload(unload: BeforeUnloadEvent) {
	if (!isDirty.value) return
	unload.preventDefault()
}

onMounted(() => window.addEventListener("beforeunload", warnOnUnload))
onBeforeUnmount(() => window.removeEventListener("beforeunload", warnOnUnload))

// The page's own save takes the shortcut the browser would otherwise spend on saving the
// document — swallowed even with nothing to commit, so it never surprises mid-edit.
useEventListener(document, "keydown", (stroke: KeyboardEvent) => {
	if (stroke.key !== "s" || !(stroke.metaKey || stroke.ctrlKey) || stroke.altKey) return
	stroke.preventDefault()
	if (!stroke.repeat) save()
})

// A conversion saved the location already, so the page takes it from the server into both
// the form and its baseline. Other unsaved edits stay, and Save does not send the old
// location back.
async function adoptLocation() {
	await event.reload()
	const location = {
		venue: event.data?.venue?.name ?? "",
		meeting_link: event.data?.meeting_link ?? "",
	}
	Object.assign(form, location)
	saved.value = { ...saved.value, ...location }
}

// Saved as soon as the crop is uploaded (or the banner removed), so it goes into both the
// form and its baseline, like a converted location.
async function saveBanner(bannerImage: string) {
	await setBanner.submit({ name: eventId, banner_image: bannerImage || null }).catch(() => null)
	if (setBanner.error) return
	form.banner_image = bannerImage
	saved.value = { ...saved.value, banner_image: bannerImage }
	await event.reload()
	toast.success(bannerImage ? "Banner updated" : "Banner removed")
}

function discard() {
	if (event.data) fill(event.data)
}

const errorMessage = computed(
	() => serverErrorMessage(updateEvent.error) || serverErrorMessage(setBanner.error),
)

async function save() {
	if (!canSave.value || updateEvent.loading) return

	// A blank date or venue has to reach the server as null, not "".
	const fields = Object.fromEntries(
		Object.entries(form).map(([field, value]) => [field, value === "" ? null : value]),
	)
	const submitted = { ...form }

	await updateEvent
		.submit({ name: eventId, ...fields, topics: form.topics.map((topic) => ({ topic })) })
		.catch(() => null)
	if (updateEvent.error) return

	// What the server now holds, not what the form holds — an edit made while the save
	// was in flight is still unsaved, and the baseline has to say so.
	saved.value = submitted
	// The header's modified badge and the route's open/copy links all read the fetched
	// document, so they stay wrong until it is refetched.
	await event.reload()
	toast.success("Event saved")
}
</script>

<template>
	<EventPageHeader
		:title="event.data?.title"
		section="Details"
		:modified="event.data?.modified"
		:dirty="isDirty"
	>
		<!-- These appear mid-edit, so they arrive rather than pop. Exit is quicker than
			 entry: the save has already happened by then. -->
		<Transition
			enter-active-class="transition duration-150 ease-out motion-reduce:transition-none"
			enter-from-class="opacity-0 translate-y-1"
			leave-active-class="transition duration-100 ease-out motion-reduce:transition-none"
			leave-to-class="opacity-0"
		>
			<Button
				v-if="isDirty"
				variant="solid"
				label="Save"
				:disabled="!canSave"
				:loading="updateEvent.loading"
				@click="save"
			/>
		</Transition>

		<template #leading>
			<Button v-if="isDirty" label="Discard" @click="discard" />
		</template>
	</EventPageHeader>

	<EventDetailsSkeleton v-if="!event.data" />

	<Transition
		enter-active-class="transition-opacity duration-200 ease-out motion-reduce:transition-none"
		enter-from-class="opacity-0"
	>
		<PageWithSidebar v-if="event.data">
			<EventArchivedAlert :event="eventId" />

			<Alert
				v-if="!canWrite"
				theme="gray"
				:title="__('You can view this event, but not edit it')"
				:description="
					__('To make changes, ask the team that runs this event to give you edit access.')
				"
			/>

			<ErrorMessage v-if="errorMessage" :message="errorMessage" />

			<!-- Wrapped: the banner's hidden file input would otherwise take space-y margin. -->
			<fieldset :disabled="!canWrite" class="min-w-0">
				<!-- The saved schedule, not the form: the pill shows what the event page shows. -->
				<EventBanner
					:model-value="form.banner_image"
					:seed="form.title"
					:disabled="!canWrite"
					@update:model-value="saveBanner"
				>
					<template v-if="showCountdown && event.data.countdown" #default>
						<BannerCountdown
							:starts-at="event.data.countdown.starts_at"
							:ends-at="event.data.countdown.ends_at"
						/>
					</template>
				</EventBanner>
			</fieldset>

			<fieldset :disabled="!canWrite" class="grid min-w-0 grid-cols-1 gap-8 md:grid-cols-5">
				<div class="space-y-8 md:col-span-3">
					<div class="space-y-2">
						<!-- Plain field on purpose: this is the page's headline, not a labelled one.
						 A textarea rather than an input so a long name wraps; Enter is swallowed
						 since a title has no second line of its own. -->
						<textarea
							ref="titleField"
							v-model="form.title"
							rows="1"
							aria-label="Event title"
							placeholder="Name your event"
							class="w-full resize-none overflow-hidden border-0 bg-transparent p-0 text-4xl font-semibold text-ink-gray-9 placeholder:text-ink-gray-4 focus:outline-none"
							@keydown.enter.prevent
						/>
						<!-- Ghost variant: no border, so it reads as a subtitle under the name. -->
						<Textarea
							v-model="form.short_description"
							variant="ghost"
							:rows="2"
							aria-label="Short description"
							placeholder="Add a small description"
							class="!border-0 resize-none !px-0 text-ink-gray-6 bg-transparent"
						/>
					</div>

					<section>
						<div class="mb-2.5 flex items-baseline justify-between gap-3">
							<h2 class="text-base font-semibold text-ink-gray-9">{{ __("About") }}</h2>
							<span class="text-sm text-ink-gray-5">{{ __("Always shown first") }}</span>
						</div>
						<EventAboutEditor v-model="form.about" :readonly="!canWrite" />
					</section>

					<!-- The event's own extra tabs. Keyed by event: useEventPages resolves its
					     filters once, and Details is reused when the route moves between events. -->
					<EventPages :key="eventId" :event="eventId" :readonly="!canWrite" />
				</div>

				<div class="space-y-4 max-md:-mx-4 md:col-span-2">
					<!-- Every section in this column carries the same padding, so their labels
					     share one left edge. -->
					<EventRoute
						class="p-4 md:rounded-6"
						v-model="form.route"
						v-model:taken="routeTaken"
						:event="eventId"
						:saved="event.data.route"
					/>

					<EventSchedule
						v-model:start-date="form.start_date"
						v-model:start-time="form.start_time"
						v-model:end-date="form.end_date"
						v-model:end-time="form.end_time"
						v-model:time-zone="form.time_zone"
					/>

					<p v-if="changesEmailGuests" class="px-4 text-p-sm text-ink-gray-5">
						{{ __("Changing the date, time or venue emails everyone with a ticket.") }}
					</p>

					<EventTopics v-model="form.topics" class="p-4 md:rounded-6" />

					<section class="space-y-3 p-4 md:rounded-6">
						<h2 class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">Where</h2>
						<EventMedium
							v-model:venue="form.venue"
							v-model:meeting-link="form.meeting_link"
							:event="eventId"
							:team="event.data.team || ''"
							:medium="event.data.medium || 'In Person'"
							@converted="adoptLocation"
						/>
					</section>

					<EventHosts
						class="p-4 md:rounded-6"
						:event="eventId"
						:primary-host="event.data.primary_host"
						:co-hosts="event.data.co_hosts"
						@changed="event.reload()"
					/>

					<EventLinks v-model="form.external_links" class="p-4 md:rounded-6" />
				</div>
			</fieldset>

			<template #sidebar>
				<fieldset :disabled="!canWrite" class="min-w-0">
					<EventDetailsActions
						v-model:show-countdown="showCountdown"
						v-model:show-guest-count="showGuestCount"
						:event="eventId"
						:external="event.data?.external_registration_page"
						:guest-count="event.data?.guest_count"
						:over="!!event.data?.start_date && !event.data.countdown"
						@changed="event.reload()"
					/>
				</fieldset>
			</template>
		</PageWithSidebar>
	</Transition>
</template>
