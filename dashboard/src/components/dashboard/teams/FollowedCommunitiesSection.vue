<script setup lang="ts">
import { Avatar, Badge, Button, Skeleton, toast } from "frappe-ui"
import { ref } from "vue"

import CommunityPreferencesDialog from "@/components/dashboard/teams/CommunityPreferencesDialog.vue"
import NotificationPreferencesDialog from "@/components/dashboard/teams/NotificationPreferencesDialog.vue"
import {
	type FollowAction,
	type FollowedCommunity,
	runFollowAction,
	useFollowedCommunities,
} from "@/data/followers"
import { upcomingEventsLabel } from "@/data/teams"

// The communities the user follows, with their email settings.
const followed = useFollowedCommunities()
// The row and action in flight, so the spinner lands on the button that was pressed.
const busy = ref<{ team: string; action: FollowAction } | null>(null)
const editing = ref<FollowedCommunity | null>(null)
const showEditing = ref(false)
const showGlobal = ref(false)

async function act(community: FollowedCommunity, action: FollowAction, message: string) {
	busy.value = { team: community.team, action }
	const status = await runFollowAction(action, { team: community.team })
	busy.value = null
	if (!status) return
	toast.success(message)
	followed.reload()
}

function openPreferences(community: FollowedCommunity) {
	editing.value = community
	showEditing.value = true
}
</script>

<template>
	<section class="space-y-4" aria-labelledby="following-heading">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<h2 id="following-heading" class="text-xl font-semibold text-ink-gray-9">
				{{ __("Following") }}
			</h2>
			<Button
				variant="subtle"
				icon-left="lucide-mail"
				:label="__('Email preferences')"
				@click="showGlobal = true"
			/>
		</div>

		<div v-if="!followed.data && !followed.error" class="space-y-2" aria-busy="true">
			<Skeleton v-for="row in 2" :key="row" class="h-16 rounded-5" />
		</div>

		<p
			v-else-if="!followed.data?.length"
			class="rounded-5 border border-dashed border-outline-gray-2 p-6 text-center text-p-base text-ink-gray-5"
		>
			{{ __("You don't follow any communities yet.") }}
			<a href="/communities" class="text-ink-gray-8 underline underline-offset-2">
				{{ __("Discover communities") }}
			</a>
		</p>

		<ul v-else class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-2">
			<li
				v-for="community in followed.data"
				:key="community.team"
				class="flex flex-wrap items-center gap-3 p-4"
			>
				<Avatar
					shape="square"
					size="xl"
					:image="community.logo ?? undefined"
					:label="community.team_name"
				/>
				<div class="min-w-0 flex-1">
					<div class="flex items-center gap-2">
						<a
							:href="community.route ? `/${community.route}` : undefined"
							class="truncate text-base font-semibold text-ink-gray-9 hover:underline"
							:title="community.team_name"
						>
							{{ community.team_name }}
						</a>
						<Badge v-if="community.is_muted" theme="gray" :label="__('Muted')" />
					</div>
					<p class="truncate text-sm text-ink-gray-5">
						{{ upcomingEventsLabel(community.upcoming_event_count) }}
						<template v-if="community.short_description">
							· {{ community.short_description }}
						</template>
					</p>
				</div>
				<div class="flex shrink-0 gap-1">
					<Button
						variant="ghost"
						:icon="community.is_muted ? 'lucide-bell' : 'lucide-bell-off'"
						:tooltip="community.is_muted ? __('Unmute emails') : __('Mute emails')"
						:aria-label="community.is_muted ? __('Unmute emails') : __('Mute emails')"
						:loading="busy?.team === community.team && busy.action !== 'unfollow'"
						:disabled="busy?.team === community.team"
						@click="
							community.is_muted
								? act(community, 'unmute', __('Emails from {0} unmuted', [community.team_name]))
								: act(community, 'mute', __('Emails from {0} muted', [community.team_name]))
						"
					/>
					<Button
						variant="ghost"
						icon="lucide-settings-2"
						:tooltip="__('Notification preferences')"
						:aria-label="__('Notification preferences')"
						@click="openPreferences(community)"
					/>
					<Button
						variant="ghost"
						:label="__('Unfollow')"
						:loading="busy?.team === community.team && busy.action === 'unfollow'"
						:disabled="busy?.team === community.team"
						@click="act(community, 'unfollow', __('Unfollowed {0}', [community.team_name]))"
					/>
				</div>
			</li>
		</ul>
	</section>

	<CommunityPreferencesDialog
		v-if="editing"
		v-model="showEditing"
		:team="editing.team"
		:team-name="editing.team_name"
		:is-muted="editing.is_muted"
		:preferences="editing.preferences"
		@saved="followed.reload()"
	/>
	<NotificationPreferencesDialog v-model="showGlobal" @saved="followed.reload()" />
</template>
