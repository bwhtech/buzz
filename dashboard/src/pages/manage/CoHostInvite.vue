<script setup lang="ts">
import { Button, ErrorMessage, LoadingIndicator } from "frappe-ui"
import { computed, ref } from "vue"
import { useRoute } from "vue-router"

import { useAnswerCoHostInvite, useCoHostInvite } from "@/data/coHosts"
import { sessionUser } from "@/data/session"
import { serverErrorMessage } from "@/utils/serverError"

const key = String(useRoute().query.key ?? "")
const invite = useCoHostInvite(key)
const accept = useAnswerCoHostInvite("accept")
const decline = useAnswerCoHostInvite("decline")
const declined = ref(false)

// An existing account answers only while logged in as the invited address.
const needsLogin = computed(() => invite.data?.has_account && sessionUser() !== invite.data.email)
const errorMessage = computed(() =>
	serverErrorMessage(invite.error ?? accept.error ?? decline.error),
)

async function onAccept() {
	const result = await accept.submit({ key })
	// A full load: the session may have just been created, and the redirect may leave /b.
	if (result) window.location.assign(result.redirect_to)
}

async function onDecline() {
	await decline.submit({ key })
	declined.value = !decline.error
}

function logIn() {
	const here = window.location.pathname + window.location.search
	window.location.assign(`/b/login?redirect-to=${encodeURIComponent(here)}`)
}
</script>

<template>
	<div class="flex h-full flex-col items-center justify-center gap-4 p-8 text-center">
		<LoadingIndicator v-if="invite.loading" class="size-6 text-ink-gray-5" />

		<template v-else-if="invite.error">
			<span class="lucide-mail-warning size-12 text-ink-gray-5" aria-hidden="true" />
			<h2 class="text-xl font-semibold text-ink-gray-8">{{ __("Invitation not valid") }}</h2>
			<ErrorMessage :message="errorMessage" />
		</template>

		<template v-else-if="declined">
			<span class="lucide-circle-check size-12 text-ink-gray-5" aria-hidden="true" />
			<h2 class="text-xl font-semibold text-ink-gray-8">{{ __("Invitation declined") }}</h2>
			<p class="text-base text-ink-gray-6">{{ __("You can close this page.") }}</p>
		</template>

		<template v-else-if="invite.data">
			<span class="lucide-users-round size-12 text-ink-gray-5" aria-hidden="true" />
			<div class="max-w-md space-y-1.5">
				<h2 class="text-balance text-xl font-semibold text-ink-gray-8">
					{{ __("Host {0}?", [invite.data.event_title]) }}
				</h2>
				<p class="text-balance text-p-base text-ink-gray-6">
					{{
						invite.data.host_name
							? __(
									"{0} of {1} invited you to host this event. You will be shown on the event page as a host.",
									[invite.data.inviter, invite.data.host_name],
								)
							: __(
									"{0} invited you to host this event. You will be shown on the event page as a host.",
									[invite.data.inviter],
								)
					}}
				</p>
			</div>
			<ErrorMessage :message="errorMessage" />
			<Button
				v-if="needsLogin"
				variant="solid"
				:label="__('Log In as {0}', [invite.data.email])"
				@click="logIn"
			/>
			<div v-else class="grid w-full max-w-xs grid-cols-2 gap-2">
				<Button size="md" :label="__('Decline')" :loading="decline.loading" @click="onDecline" />
				<Button
					size="md"
					variant="solid"
					:label="__('Accept')"
					:loading="accept.loading"
					@click="onAccept"
				/>
			</div>
		</template>
	</div>
</template>
