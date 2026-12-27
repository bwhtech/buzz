<script setup lang="ts">
import { Button, ErrorMessage, LoadingIndicator } from "frappe-ui"
import { computed } from "vue"
import { useRoute } from "vue-router"

import { session } from "@/data/session"
import { useAcceptTeamInvite, useTeamInvite } from "@/data/teams"
import { serverErrorMessage } from "@/utils/serverError"

const key = String(useRoute().query.key ?? "")
const invite = useTeamInvite(key)
const accept = useAcceptTeamInvite()
const errorMessage = computed(() => serverErrorMessage(invite.error ?? accept.error))

// Accepting waits for this press: mail scanners open links too, and must not use the invitation up.
async function onAccept() {
	const result = await accept.submit({ key })
	// A full load: the session may have just been created, and the redirect may leave /b.
	if (result) window.location.assign(result.redirect_to)
}

function logIn(returnTo: string) {
	window.location.assign(`/b/login?redirect-to=${encodeURIComponent(returnTo)}`)
}

const thisPage = () => window.location.pathname + window.location.search
</script>

<template>
	<div class="flex h-full flex-col items-center justify-center gap-4 p-8 text-center">
		<LoadingIndicator v-if="invite.loading" class="size-6 text-ink-gray-5" />

		<template v-else-if="invite.error">
			<span class="lucide-mail-warning size-12 text-ink-gray-5" aria-hidden="true" />
			<h2 class="text-xl font-semibold text-ink-gray-8">{{ __("Invitation not valid") }}</h2>
			<ErrorMessage class="max-w-md text-balance" :message="errorMessage" />
			<Button
				v-if="session.isLoggedIn"
				variant="solid"
				:label="__('Go to Dashboard')"
				route="/manage"
			/>
			<Button v-else variant="solid" :label="__('Log In')" @click="logIn('/b/manage')" />
		</template>

		<template v-else-if="invite.data">
			<span class="lucide-users-round size-12 text-ink-gray-5" aria-hidden="true" />
			<div class="max-w-md space-y-1.5">
				<h2 class="text-balance text-xl font-semibold text-ink-gray-8">
					{{ __("Join {0}?", [invite.data.team_name]) }}
				</h2>
				<p class="text-balance text-p-base text-ink-gray-6">
					{{ __("{0} invited {1} to join this team.", [invite.data.inviter, invite.data.email]) }}
				</p>
			</div>
			<ErrorMessage :message="errorMessage" />
			<Button
				v-if="!invite.data.needs_login"
				variant="solid"
				size="md"
				:label="__('Join Team')"
				:loading="accept.loading"
				@click="onAccept"
			/>
			<!-- The login page sends a logged-in person straight back, so they log out first. -->
			<Button
				v-else-if="session.isLoggedIn"
				variant="solid"
				size="md"
				:label="__('Log Out to Switch Account')"
				:loading="session.logout.loading"
				@click="session.logout.submit()"
			/>
			<Button
				v-else
				variant="solid"
				size="md"
				:label="__('Log In as {0}', [invite.data.email])"
				@click="logIn(thisPage())"
			/>
		</template>
	</div>
</template>
