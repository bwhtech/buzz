<script setup lang="ts">
import { Checkbox, ErrorMessage } from "frappe-ui"
import { computed } from "vue"

import { useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"

const flow = useInjectedPayoutOnboarding()
const consents = computed(() => {
	const { name = "", terms_url, privacy_url, site_privacy_url } = flow.gateway ?? {}
	return [
		{
			key: "termsAccepted" as const,
			label: __("My details are correct and I accept {0}’s terms", [name]),
			links: [
				{ label: __("{0} Terms", [name]), url: terms_url },
				{ label: __("{0} Privacy Policy", [name]), url: privacy_url },
			],
		},
		{
			key: "sharingAccepted" as const,
			label: __("Buzz can send these details to {0} to set up my payouts", [name]),
			note: __("Buzz doesn’t keep your PAN or full account number."),
			links: [{ label: __("Our Privacy Policy"), url: site_privacy_url }],
		},
	].map((consent) => ({ ...consent, links: consent.links.filter((link) => link.url) }))
})

function answer(key: "termsAccepted" | "sharingAccepted", accepted: boolean) {
	flow.state[key] = accepted
	flow.state.error = ""
}
</script>

<template>
	<div class="space-y-2">
		<div
			v-for="{ key, label, note, links } in consents"
			:key="key"
			:data-invalid="(flow.state.error && !flow.state[key]) || undefined"
		>
			<Checkbox
				:model-value="flow.state[key]"
				padded
				size="md"
				class="w-full !rounded-5 border !p-3.5 transition-colors duration-150 [&_[data-slot=label]]:font-medium [&_[data-slot=label]]:!text-ink-gray-9"
				:class="
					flow.state[key]
						? 'border-outline-gray-5 bg-surface-gray-2'
						: 'border-outline-gray-3 bg-surface-gray-1'
				"
				:label="label"
				@update:model-value="(accepted) => answer(key, Boolean(accepted))"
			>
				<template v-if="note || links.length" #description>
					<span v-if="note" class="block">{{ note }}</span>
					<span v-if="links.length" class="flex flex-wrap gap-x-3">
						<!-- .stop: opening a link must not tick the box. -->
						<a
							v-for="link in links"
							:key="link.label"
							class="text-ink-gray-8 underline underline-offset-2"
							:href="link.url!"
							target="_blank"
							rel="noopener"
							@click.stop
						>
							{{ link.label }}
						</a>
					</span>
				</template>
			</Checkbox>
		</div>
		<!-- With both ticked, the server refused the details: the dialog scrolls to why. -->
		<div
			:data-invalid="
				(flow.state.error && flow.state.termsAccepted && flow.state.sharingAccepted) || undefined
			"
		>
			<ErrorMessage :message="flow.state.error" />
		</div>
	</div>
</template>
