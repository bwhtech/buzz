<script setup lang="ts">
import { Button, ErrorMessage, Skeleton, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import EmptyState from "@/components/common/EmptyState.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
import PayoutDetailsDialog from "@/components/dashboard/payouts/PayoutDetailsDialog.vue"
import PayoutDialog from "@/components/dashboard/payouts/PayoutDialog.vue"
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

const flow = usePayoutOnboarding(
	props.team,
	props.gateway,
	() => gateways.data?.find((gateway) => gateway.name === props.gateway),
	(submitted) => (account.value = submitted),
)

const incomplete = computed(() => account.value?.status === "Incomplete")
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

		<ErrorMessage v-if="error" :message="serverErrorMessage(error)" />
		<Skeleton v-else-if="loading" class="h-32 w-full rounded-5" />
		<PayoutStatusCard
			v-else-if="account && !incomplete"
			:account="account"
			:checking="refresh.loading"
			@fix="(step) => flow.open(step, account)"
			@review="reviewing = true"
			@check="check"
		/>
		<EmptyState
			v-else
			class="rounded-5 border border-dashed border-outline-gray-2 px-4"
			icon="lucide-landmark"
			:title="incomplete ? __('Finish setting up payouts') : __('Get paid for your events')"
			:description="
				incomplete
					? __('Your details weren’t accepted. Send them again to get paid.')
					: __('Add your bank account to receive your ticket sales.')
			"
		>
			<Button
				variant="solid"
				:label="__('Add Bank Account')"
				@click="flow.open(undefined, account)"
			/>
		</EmptyState>

		<PayoutDetailsDialog
			v-model="reviewing"
			:team="team"
			:gateway="gateway"
			@change="flow.open(undefined, account)"
		/>
		<PayoutDialog :flow="flow" />
	</section>
</template>
