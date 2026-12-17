<script setup lang="ts">
import { refDebounced } from "@vueuse/core"
import {
	Avatar,
	Button,
	Dropdown,
	ErrorMessage,
	FormControl,
	Skeleton,
	dayjs,
	dayjsLocal,
} from "frappe-ui"
import { computed, ref, watch } from "vue"
import { useRoute } from "vue-router"

import EmptyState from "@/components/common/EmptyState.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
import TeamPageHeader from "@/components/dashboard/teams/TeamPageHeader.vue"
import {
	type FollowerRow,
	type FollowerSort,
	useCommunityFollowers,
} from "@/data/communityCommunications"
import { teams } from "@/data/teams"
import { serverErrorMessage } from "@/utils/serverError"
import { teamUrl } from "@/utils/teamUrl"

const PAGE_LENGTH = 50
const NEW_FOR_DAYS = 7

const route = useRoute()
const teamId = route.params.teamId as string

const search = ref("")
const debouncedSearch = refDebounced(search, 300)
const sort = ref<FollowerSort>("recent")
const page = ref(1)
// A new query starts from its first page.
watch([debouncedSearch, sort], () => (page.value = 1))

const followers = useCommunityFollowers(() => ({
	team: teamId,
	search: debouncedSearch.value.trim(),
	sort: sort.value,
	page: page.value,
	page_length: PAGE_LENGTH,
}))

const SORTS: { value: FollowerSort; label: string }[] = [
	{ value: "recent", label: "Recently joined" },
	{ value: "name", label: "Name" },
	{ value: "oldest", label: "Oldest" },
]
const sortLabel = computed(() => SORTS.find((option) => option.value === sort.value)?.label)
const sortOptions = computed(() =>
	SORTS.map((option) => ({
		label: option.label,
		selected: option.value === sort.value,
		onClick: () => (sort.value = option.value),
	})),
)

const isFiltered = computed(() => Boolean(debouncedSearch.value.trim()))
const range = computed(() => {
	const total = followers.data?.filtered_total ?? 0
	const start = (page.value - 1) * PAGE_LENGTH
	return { from: total ? start + 1 : 0, to: Math.min(start + PAGE_LENGTH, total), total }
})

const publicUrl = computed(() => {
	const team = teams.value.find((option) => option.name === teamId)
	return team?.is_published && team.slug ? teamUrl(team.slug) : null
})

const displayName = (row: FollowerRow) => row.full_name || row.email || row.user
const isNew = (row: FollowerRow) => dayjs().diff(row.creation, "day") < NEW_FOR_DAYS
// Short, uneven delays that stop after the first screenful.
const staggerDelay = (index: number) => ({
	animationDelay: `${Math.round(Math.min(index, 12) ** 0.85 * 28)}ms`,
})

const COLUMNS =
	"grid grid-cols-[minmax(0,1fr)_7.5rem] items-center gap-4 max-sm:grid-cols-[minmax(0,1fr)_auto]"
</script>

<template>
	<TeamPageHeader section="Followers" />

	<div class="m-auto flex w-full max-w-[800px] flex-col gap-5 p-4 max-md:pb-24">
		<SectionHeader title="Followers" :count="followers.data?.total" />

		<div v-if="followers.data?.total" class="flex flex-wrap items-center justify-between gap-2">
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
			<Dropdown :options="sortOptions" align="end">
				<Button
					variant="subtle"
					:label="sortLabel"
					icon-left="lucide-arrow-down-up"
					icon-right="lucide-chevron-down"
				/>
			</Dropdown>
		</div>

		<ErrorMessage v-if="followers.error" :message="serverErrorMessage(followers.error)" />

		<ul v-else-if="!followers.data" aria-label="Loading followers">
			<li v-for="row in 3" :key="row" class="flex items-center gap-3 py-2">
				<Skeleton class="size-8 shrink-0 rounded-full" />
				<Skeleton class="h-4 w-36 rounded-4" />
				<Skeleton class="ml-auto h-4 w-16 rounded-4" />
			</li>
		</ul>

		<EmptyState
			v-else-if="!followers.data.followers.length && isFiltered"
			title="No followers match your search"
			description="Try a different name or email."
			icon="lucide-search"
		/>

		<EmptyState
			v-else-if="!followers.data.followers.length"
			class="rounded-5 border border-outline-gray-2 px-4"
			title="No followers yet"
			description="People who follow your community page get your announcements and new-event emails."
			icon="lucide-heart"
			:action="
				publicUrl
					? {
							label: 'Open community page',
							iconRight: 'lucide-arrow-up-right',
							href: publicUrl,
						}
					: null
			"
		/>

		<div v-else :class="{ 'opacity-60': followers.loading }" class="transition-opacity">
			<div :class="COLUMNS" class="pb-2 text-sm text-ink-gray-5">
				<span>Name</span>
				<span>Followed</span>
			</div>
			<ul aria-label="Followers">
				<li
					v-for="(row, index) in followers.data.followers"
					:key="row.name"
					:class="COLUMNS"
					:style="staggerDelay(index)"
					class="follower-row group py-2"
				>
					<div class="flex min-w-0 items-center gap-3">
						<span class="relative flex shrink-0">
							<Avatar :image="row.user_image ?? undefined" :label="displayName(row)" size="lg" />
							<span
								v-if="isNew(row)"
								class="absolute -right-0.5 -top-0.5 size-2.5 rounded-full border-2 border-surface-white bg-surface-blue-6"
								title="Followed this week"
							/>
						</span>
						<span class="flex min-w-0 flex-col">
							<span class="flex min-w-0 items-baseline gap-2">
								<span class="truncate text-base text-ink-gray-8" dir="auto">{{
									displayName(row)
								}}</span>
								<!-- Revealed on hover to keep the list quiet; phones get it under the name. -->
								<span
									v-if="row.full_name"
									class="truncate text-sm text-ink-gray-5 opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100 max-sm:hidden"
									>{{ row.email }}</span
								>
							</span>
							<span v-if="row.full_name" class="truncate text-sm text-ink-gray-5 sm:hidden">{{
								row.email
							}}</span>
						</span>
					</div>
					<span
						class="whitespace-nowrap text-base tabular-nums text-ink-gray-6 max-sm:text-sm"
						:title="dayjsLocal(row.creation).format('D MMM YYYY, h:mm a')"
					>
						{{ dayjsLocal(row.creation).format("D MMM YYYY") }}
					</span>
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

<style scoped>
.follower-row {
	animation: follower-rise 260ms cubic-bezier(0.23, 1, 0.32, 1) both;
}

@keyframes follower-rise {
	from {
		opacity: 0;
		transform: translateY(6px);
	}
}

@media (prefers-reduced-motion: reduce) {
	.follower-row {
		animation-name: follower-fade;
	}

	@keyframes follower-fade {
		from {
			opacity: 0;
		}
	}
}
</style>
