<script setup lang="ts">
import { Button, ErrorMessage, LoadingIndicator } from "frappe-ui"
import { computed, ref } from "vue"
import { useRoute } from "vue-router"

import CrewBadge from "@/components/dashboard/teams/CrewBadge.vue"
import { session } from "@/data/session"
import { useAcceptTeamInvite, useTeamInvite } from "@/data/teams"
import { userResource } from "@/data/user"
import type { FrappeError } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

// Long enough to see the badge change to "You're in" before the next page replaces it.
const JOINED_PAUSE = 500

const key = String(useRoute().query.key ?? "")
const invite = useTeamInvite(key)
const accept = useAcceptTeamInvite()
const joined = ref(false)

// The link can also stop working while the page is open.
const linkIsDead = computed(() =>
	[invite.error, accept.error].some(
		(error) => (error as FrappeError | null)?.type === "InvalidTeamInvite",
	),
)

const wrongAccount = computed(() => invite.data?.needs_login && session.isLoggedIn)

const action = computed(() => {
	const details = invite.data
	if (wrongAccount.value)
		return {
			label: __("Log Out to Switch Account"),
			// The login page sends a logged-in person straight back, so they log out first.
			run: () => session.logout.submit(),
			note: __("This is for {0}. You're logged in as {1}.", [
				details?.email,
				userResource.data?.email,
			]),
		}
	if (details?.needs_login)
		return {
			label: __("Log In to Join"),
			run: () => logIn(window.location.pathname + window.location.search),
			note: __("You already have an account as {0}.", [details.email]),
		}
	return { label: __("Join Team"), run: join, note: __("Joining as {0}", [details?.email]) }
})

// Accepting waits for this press: mail scanners open links too, and must not use the invitation up.
async function join() {
	const result = await accept.submit({ key }).catch(() => null)
	if (!result) return
	joined.value = true
	// A full load: the session may have just been created, and the redirect may leave /b.
	setTimeout(() => window.location.assign(result.redirect_to), JOINED_PAUSE)
}

// A used key names nobody, so the page offers each case instead of guessing.
const deadLinkOptions = computed(() =>
	session.isLoggedIn
		? [{ title: __("I already joined"), hint: __("Open Buzz as {0}", [userResource.data?.email]) }]
		: [
				{ title: __("I already joined"), hint: __("Log in to open the team") },
				{
					title: __("I never set a password"),
					hint: __("Get a link by email instead"),
				},
			],
)

function openBuzz() {
	if (session.isLoggedIn) window.location.assign("/b/manage")
	else logIn("/b/manage")
}

function logIn(returnTo: string) {
	window.location.assign(`/b/login?redirect-to=${encodeURIComponent(returnTo)}`)
}
</script>

<template>
	<div class="mx-auto flex w-full max-w-72 flex-col gap-6">
		<LoadingIndicator v-if="invite.loading" class="mx-auto mt-24 size-6 text-ink-gray-5" />

		<template v-else-if="linkIsDead">
			<CrewBadge
				role="alert"
				:title="__('This link no longer works')"
				:line="__('It was used already, or it expired.')"
			/>
			<ul
				class="divide-y divide-outline-gray-1 overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-elevation-1"
			>
				<li v-for="option in deadLinkOptions" :key="option.title">
					<button
						type="button"
						class="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors duration-150 hover:bg-surface-gray-1 active:bg-surface-gray-2 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-outline-gray-8"
						@click="openBuzz"
					>
						<span class="flex flex-1 flex-col gap-0.5">
							<span class="text-base-medium text-ink-gray-9">{{ option.title }}</span>
							<span class="text-p-sm text-ink-gray-5">{{ option.hint }}</span>
						</span>
						<span class="lucide-chevron-right size-4 text-ink-gray-4" aria-hidden="true" />
					</button>
				</li>
				<li class="flex flex-col gap-0.5 px-4 py-3">
					<span class="text-base-medium text-ink-gray-9">{{ __("I haven't joined yet") }}</span>
					<span class="text-p-sm text-ink-gray-5">
						{{ __("Ask for a new invitation") }}
					</span>
				</li>
			</ul>
		</template>

		<div v-else-if="invite.error" class="mt-24 flex flex-col items-center gap-4 text-center">
			<ErrorMessage :message="serverErrorMessage(invite.error)" />
			<Button :label="__('Try Again')" @click="invite.reload()" />
		</div>

		<template v-else-if="invite.data">
			<CrewBadge
				:title="invite.data.team_name"
				:line="__('{0} wants you on the crew.', [invite.data.inviter])"
				:logo="invite.data.team_logo"
				:team-role="invite.data.team_role"
				:joined="joined"
			/>
			<div class="flex flex-col gap-3 text-center">
				<ErrorMessage :message="serverErrorMessage(accept.error)" />
				<Button
					class="press"
					variant="solid"
					size="lg"
					:label="action.label"
					:loading="accept.loading || session.logout.loading || joined"
					@click="action.run"
				/>
				<p role="status" class="text-pretty break-words text-p-sm text-ink-gray-5">
					{{ joined ? __("You're in. Taking you to Buzz.") : action.note }}
				</p>
			</div>
		</template>
	</div>
</template>

<style scoped>
.press {
	transition:
		background-color 120ms ease,
		transform 160ms var(--ease-out);
}
.press:active {
	transform: scale(0.97);
}
@media (prefers-reduced-motion: reduce) {
	.press:active {
		transform: none;
	}
}
</style>
