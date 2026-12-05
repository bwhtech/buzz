<script setup lang="ts">
import { refDebounced } from "@vueuse/core"
import {
	Avatar,
	Badge,
	Button,
	ErrorMessage,
	FormControl,
	Skeleton,
	TabButtons,
	dayjsLocal,
} from "frappe-ui"
import { computed, ref, watch } from "vue"
import { useRoute } from "vue-router"

import EmptyState from "@/components/common/EmptyState.vue"
import TeamPageHeader from "@/components/dashboard/teams/TeamPageHeader.vue"
import { type FollowerQuery, useCommunityFollowers } from "@/data/communityCommunications"
import { teams } from "@/data/teams"
import { serverErrorMessage } from "@/utils/serverError"
import { teamUrl } from "@/utils/teamUrl"

const PAGE_LENGTH = 50

const route = useRoute()
const teamId = route.params.teamId as string

const search = ref("")
const debouncedSearch = refDebounced(search, 300)
const status = ref<FollowerQuery["filter_status"]>("")
const page = ref(1)
// A new query starts from its first page.
watch([debouncedSearch, status], () => (page.value = 1))

const followers = useCommunityFollowers(() => ({
	team: teamId,
	search: debouncedSearch.value.trim(),
	filter_status: status.value,
	page: page.value,
	page_length: PAGE_LENGTH,
}))

const statusOptions = [
	{ label: "All", value: "" },
	{ label: "Active", value: "active" },
	{ label: "Muted", value: "muted" },
]

const data = computed(() => followers.data)
const isFiltered = computed(() => Boolean(debouncedSearch.value.trim() || status.value))
const range = computed(() => {
	const total = data.value?.filtered_total ?? 0
	const start = (page.value - 1) * PAGE_LENGTH
	return { from: total ? start + 1 : 0, to: Math.min(start + PAGE_LENGTH, total), total }
})

const publicUrl = computed(() => {
	const team = teams.value.find((option) => option.name === teamId)
	return team?.is_published && team.slug ? teamUrl(team.slug) : null
})

// A plain navigation: the page is served outside the SPA.
const openPublicPage = () => publicUrl.value && window.open(publicUrl.value, "_blank", "noopener")

const stats = computed(() => [
	{ label: "Total followers", value: data.value?.total },
	{ label: "Emailable", value: data.value?.emailable, hint: "Will receive announcements" },
	{ label: "Muted", value: data.value?.muted },
])

const COLUMNS = "grid grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,1fr)_5rem] items-center gap-4"
</script>

<template>
	<TeamPageHeader section="Followers" />

	<div class="m-auto flex w-full max-w-[800px] flex-col gap-6 p-4 max-md:pb-24">
		<dl class="grid grid-cols-3 gap-3">
			<div
				v-for="stat in stats"
				:key="stat.label"
				class="space-y-1 rounded-8 border border-outline-gray-2 p-4"
			>
				<dt class="text-sm text-ink-gray-5">{{ stat.label }}</dt>
				<dd class="text-2xl font-semibold tabular-nums text-ink-gray-9">
					<Skeleton v-if="stat.value === undefined" class="h-7 w-10 rounded-4" />
					<template v-else>{{ stat.value }}</template>
				</dd>
				<dd v-if="stat.hint" class="text-xs text-ink-gray-5 max-sm:hidden">{{ stat.hint }}</dd>
			</div>
		</dl>

		<div class="flex flex-wrap items-center justify-between gap-2">
			<FormControl
				v-model="search"
				type="text"
				class="w-full max-w-xs"
				placeholder="Search by name or email"
				aria-label="Search followers"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
				</template>
			</FormControl>
			<TabButtons v-model="status" :options="statusOptions" />
		</div>

		<ErrorMessage v-if="followers.error" :message="serverErrorMessage(followers.error)" />

		<ul v-else-if="!data" aria-label="Loading followers">
			<li v-for="row in 3" :key="row" class="flex items-center gap-3 py-2">
				<Skeleton class="size-8 shrink-0 rounded-full" />
				<Skeleton class="h-4 w-36 rounded-4" />
				<Skeleton class="ml-auto h-4 w-16 rounded-4" />
			</li>
		</ul>

		<EmptyState
			v-else-if="!data.followers.length && isFiltered"
			title="No followers match your search"
			description="Try a different name or email, or another filter."
			icon="lucide-search"
		/>

		<EmptyState
			v-else-if="!data.followers.length"
			title="No followers yet"
			description="People who follow your community page get your announcements and new-event emails."
			icon="lucide-heart"
			:action="
				publicUrl
					? {
							label: 'Open community page',
							iconRight: 'lucide-arrow-up-right',
							onClick: openPublicPage,
						}
					: null
			"
		/>

		<div v-else :class="{ 'opacity-60': followers.loading }" class="transition-opacity">
			<div :class="COLUMNS" class="pb-2 text-sm text-ink-gray-5 max-sm:hidden">
				<span>Name</span>
				<span>Email</span>
				<span>Followed</span>
				<span>Emails</span>
			</div>
			<ul aria-label="Followers">
				<li
					v-for="row in data.followers"
					:key="row.name"
					:class="COLUMNS"
					class="-mx-2 rounded-4 px-2 py-2 transition-colors duration-150 hover:bg-surface-gray-1 max-sm:!grid-cols-[minmax(0,1fr)_5rem]"
				>
					<div class="flex min-w-0 items-center gap-3">
						<Avatar
							:image="row.user_image ?? undefined"
							:label="row.full_name || row.email || row.user"
							size="lg"
						/>
						<span class="flex min-w-0 flex-col">
							<span class="truncate text-base text-ink-gray-8">{{
								row.full_name || row.user
							}}</span>
							<span class="truncate text-sm text-ink-gray-5 sm:hidden">{{ row.email }}</span>
						</span>
					</div>
					<span class="truncate text-base text-ink-gray-6 max-sm:hidden">{{ row.email }}</span>
					<span class="text-base text-ink-gray-6 max-sm:hidden">
						{{ dayjsLocal(row.creation).format("D MMM YYYY") }}
					</span>
					<Badge
						variant="subtle"
						:theme="row.is_muted ? 'gray' : 'green'"
						:label="row.is_muted ? 'Muted' : 'Active'"
					/>
				</li>
			</ul>

			<div
				v-if="range.total > PAGE_LENGTH"
				class="flex items-center justify-between gap-2 pt-4 text-sm text-ink-gray-5"
			>
				<span class="tabular-nums">{{ range.from }}–{{ range.to }} of {{ range.total }}</span>
				<div class="flex gap-2">
					<Button
						icon="lucide-chevron-left"
						label="Previous page"
						:disabled="page === 1"
						@click="page--"
					/>
					<Button
						icon="lucide-chevron-right"
						label="Next page"
						:disabled="range.to >= range.total"
						@click="page++"
					/>
				</div>
			</div>
		</div>
	</div>
</template>
