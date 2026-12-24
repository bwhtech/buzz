<script setup lang="ts">
import { Alert, Skeleton, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import SectionHeader from "@/components/common/SectionHeader.vue"
import PayoutDetailsDialog from "@/components/dashboard/payouts/PayoutDetailsDialog.vue"
import PayoutDialog from "@/components/dashboard/payouts/PayoutDialog.vue"
import PayoutSetupCard from "@/components/dashboard/payouts/PayoutSetupCard.vue"
import PayoutStatusCard from "@/components/dashboard/payouts/PayoutStatusCard.vue"
import { usePayoutOnboarding } from "@/composables/usePayoutOnboarding"
import { usePayoutAccount, usePayoutGateways, useRefreshPayoutAccount } from "@/data/payouts"
import type { PayoutAccount } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

// Rendered for the team's Owners only: the API refuses everyone else.
const props = defineProps<{ team: string; gateway: string }>()

const gateways = usePayoutGateways(props.team)
const saved = usePayoutAccount(props.team, props.gateway)
const account = ref<PayoutAccount | null>(null)
watch(
	() => saved.data,
	(data) => (account.value = data ?? null),
	{ immediate: true },
)
const error = computed(() => saved.error ?? gateways.error)
const loading = computed(() => (saved.loading && !saved.data) || !gateways.data)
function reload() {
	saved.reload()
	gateways.reload()
}

const flow = usePayoutOnboarding(
	props.team,
	props.gateway,
	() => gateways.data?.find((gateway) => gateway.name === props.gateway),
	(submitted) => (account.value = submitted),
)

const reviewing = ref(false)

const refresh = useRefreshPayoutAccount()
async function check() {
	const before = account.value?.status
	const latest = await refresh
		.submit({ team: props.team, gateway: props.gateway })
		.catch(() => null)
	if (refresh.error) return toast.error(serverErrorMessage(refresh.error))
	if (latest) account.value = latest
	if (latest?.status === before) toast.info(__("No change yet"))
}
</script>

<template>
	<section class="space-y-3">
		<SectionHeader :title="__('Payouts')" />

		<Alert
			v-if="error"
			theme="red"
			:title="__('Couldn’t load your payouts')"
			:description="serverErrorMessage(error) || __('Check your connection and try again.')"
			:primary-action="{ label: __('Try Again'), onClick: reload }"
		/>
		<div
			v-else-if="loading"
			class="flex items-center gap-3 rounded-5 border border-outline-gray-2 p-4"
			aria-busy="true"
		>
			<span class="sr-only">{{ __("Loading payouts…") }}</span>
			<Skeleton class="size-10 shrink-0 rounded-4" />
			<div class="flex-1 space-y-2">
				<Skeleton class="h-4 w-48 max-w-full rounded-3" />
				<Skeleton class="h-3.5 w-72 max-w-full rounded-3" />
			</div>
			<Skeleton class="h-7 w-28 shrink-0 rounded-4" />
		</div>
		<PayoutStatusCard
			v-else-if="account"
			:account="account"
			:checking="refresh.loading"
			@fix="(step) => flow.open(step, account)"
			@review="reviewing = true"
			@check="check"
		/>
		<PayoutSetupCard v-else @setup="flow.open()" />

		<PayoutDetailsDialog
			v-model="reviewing"
			:team="team"
			:gateway="gateway"
			@change="flow.open(undefined, account)"
		/>
		<PayoutDialog :flow="flow" />
	</section>
</template>
