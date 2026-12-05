<script setup lang="ts">
import { Dropdown, toast } from "frappe-ui"
import { computed, onMounted, reactive, ref } from "vue"

import CommunityPreferencesDialog from "@/components/dashboard/teams/CommunityPreferencesDialog.vue"
import {
	type FollowAction,
	type FollowPreferences,
	type FollowStatus,
	followerCountLabel,
	useFollowActions,
} from "@/data/followers"

// The Follow button on a public community page. It mounts on its first click, or with the page
// when a visitor comes back signed in from Follow (`autoFollow`, the page's ?follow=1).
const props = defineProps<{
	team: string
	teamName: string
	isFollowing: boolean
	isMuted: boolean
	followerCount: number
	preferences: FollowPreferences | null
	autoFollow?: boolean
}>()
// The island opens with its click: a follower's click opens the menu, anyone else's follows.
const isMenuOpen = defineModel<boolean>("open", { default: false })

const state = reactive({
	isFollowing: props.isFollowing,
	isMuted: props.isMuted,
	followerCount: props.followerCount,
	preferences: props.preferences,
})
const busy = ref(false)
const showPreferences = ref(false)
const { run } = useFollowActions()

function apply(status: FollowStatus) {
	state.isFollowing = status.is_following
	state.isMuted = status.is_muted
	state.followerCount = status.follower_count
	state.preferences = status.preferences
	// The page's stats line renders the count; it follows along.
	for (const element of document.querySelectorAll("[data-follower-count]"))
		element.textContent = followerCountLabel(status.follower_count)
}

async function act(action: FollowAction, message: string) {
	if (busy.value) return
	busy.value = true
	const status = await run(action, { team: props.team })
	busy.value = false
	if (!status) return
	apply(status)
	toast.success(message)
}

const follow = () => act("follow", __("Following {0}", [props.teamName]))

const options = computed(() => [
	state.isMuted
		? {
				label: __("Unmute emails"),
				icon: "lucide-bell",
				onClick: () => act("unmute", __("Emails from {0} unmuted", [props.teamName])),
			}
		: {
				label: __("Mute emails"),
				icon: "lucide-bell-off",
				onClick: () => act("mute", __("Emails from {0} muted", [props.teamName])),
			},
	{
		label: __("Notification preferences…"),
		icon: "lucide-settings-2",
		onClick: () => (showPreferences.value = true),
	},
	{
		label: __("Unfollow"),
		icon: "lucide-user-minus",
		onClick: () => act("unfollow", __("Unfollowed {0}", [props.teamName])),
	},
])

// Only a follower's own click opens the menu.
if (props.autoFollow || !props.isFollowing) isMenuOpen.value = false

onMounted(() => {
	if (props.autoFollow) {
		const url = new URL(window.location.href)
		url.searchParams.delete("follow")
		window.history.replaceState(window.history.state, "", url)
		if (state.isFollowing) toast.info(__("Already following {0}", [props.teamName]))
		else follow()
	} else if (!state.isFollowing) follow()
})
</script>

<template>
	<!-- The page's espresso buttons, so the island swaps in for the server's button unnoticed. -->
	<button
		v-if="!state.isFollowing"
		type="button"
		class="es-button team-follow-action"
		data-variant="solid"
		data-size="md"
		:disabled="busy"
		@click="follow"
	>
		<span class="icon lucide-user-plus" aria-hidden="true" />{{ __("Follow") }}
	</button>
	<Dropdown v-else v-model:open="isMenuOpen" :options="options" align="end">
		<button
			type="button"
			class="es-button team-follow-action"
			data-variant="subtle"
			data-size="md"
			:disabled="busy"
		>
			<span
				class="icon"
				:class="state.isMuted ? 'lucide-bell-off' : 'lucide-check'"
				aria-hidden="true"
			/>{{ state.isMuted ? __("Muted") : __("Following") }}
		</button>
	</Dropdown>
	<CommunityPreferencesDialog
		v-model="showPreferences"
		:team="team"
		:team-name="teamName"
		:is-muted="state.isMuted"
		:preferences="state.preferences"
		@saved="apply"
	/>
</template>
