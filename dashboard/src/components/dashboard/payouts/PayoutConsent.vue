<script setup lang="ts">
import { Checkbox, ErrorMessage } from "frappe-ui"
import { computed } from "vue"

import { useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"

const flow = useInjectedPayoutOnboarding()
const links = computed(() =>
	[
		{ label: __("Terms"), url: flow.gateway?.terms_url },
		{ label: __("Privacy Policy"), url: flow.gateway?.privacy_url },
	].filter((link) => link.url),
)
const accepted = computed({
	get: () => flow.state.termsAccepted,
	set: (value) => {
		flow.state.termsAccepted = value
		flow.state.error = ""
	},
})
</script>

<template>
	<div class="space-y-2" :data-invalid="flow.state.error ? true : undefined">
		<Checkbox
			v-model="accepted"
			padded
			size="md"
			class="w-full !rounded-5 border !p-3.5 transition-colors duration-150 [&_[data-slot=label]]:font-medium [&_[data-slot=label]]:!text-ink-gray-9"
			:class="
				accepted
					? 'border-outline-gray-5 bg-surface-gray-2'
					: 'border-outline-gray-3 bg-surface-gray-1'
			"
			:label="__('My details are correct and I accept {0}’s terms', [flow.gateway?.name ?? ''])"
		>
			<template v-if="links.length" #description>
				<span class="flex gap-3">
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
		<ErrorMessage :message="flow.state.error" />
	</div>
</template>
