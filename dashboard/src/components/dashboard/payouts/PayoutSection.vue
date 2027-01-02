<script setup lang="ts">
import { Alert, Skeleton, toast } from "frappe-ui"
import { computed, ref, watch, watchEffect } from "vue"

import SectionHeader from "@/components/common/SectionHeader.vue"
import PayoutDetailsDialog from "@/components/dashboard/payouts/PayoutDetailsDialog.vue"
import PayoutDialog from "@/components/dashboard/payouts/PayoutDialog.vue"
import PayoutSetupCard from "@/components/dashboard/payouts/PayoutSetupCard.vue"
import PayoutStatusCard from "@/components/dashboard/payouts/PayoutStatusCard.vue"
import CancelRemovalDialog from "@/components/dashboard/payouts/removal/CancelRemovalDialog.vue"
import NewAccountChecking from "@/components/dashboard/payouts/removal/NewAccountChecking.vue"
import RemovalEventList from "@/components/dashboard/payouts/removal/RemovalEventList.vue"
import RemovalScheduled from "@/components/dashboard/payouts/removal/RemovalScheduled.vue"
import RemovedAccount from "@/components/dashboard/payouts/removal/RemovedAccount.vue"
import RemoveDialog from "@/components/dashboard/payouts/removal/RemoveDialog.vue"
import RemoveNowDialog from "@/components/dashboard/payouts/removal/RemoveNowDialog.vue"
import { usePayoutOnboarding } from "@/composables/usePayoutOnboarding"
import {
	useCancelRemoval,
	usePayoutAccount,
	usePayoutGateways,
	usePayoutRemoval,
	useRefreshPayoutAccount,
} from "@/data/payouts"
import type { PayoutAccount, PayoutRemoval } from "@/types"
import { bankLabel, eventsLabel, liveEvents } from "@/utils/payoutRemoval"
import { serverErrorMessage } from "@/utils/serverError"

// Rendered for the team's Owners only: the API refuses everyone else.
const props = defineProps<{ team: string; gateway: string }>()
const emit = defineEmits<{ changed: [] }>()
const target = { team: props.team, gateway: props.gateway }

const gateways = usePayoutGateways(props.team)
const saved = usePayoutAccount(props.team, props.gateway)
const removal = usePayoutRemoval(props.team, props.gateway)
const account = ref<PayoutAccount | null>(null)
watch(
	() => saved.data,
	(data) => (account.value = data ?? null),
	{ immediate: true },
)
const error = computed(() => saved.error ?? gateways.error ?? removal.error)
// A reload after an action keeps the cards on screen.
const loaded = ref(false)
watchEffect(() => {
	if (gateways.data && saved.isFinished && removal.isFinished) loaded.value = true
})
function reload() {
	saved.reload()
	gateways.reload()
	removal.reload()
}
async function refreshAll() {
	await Promise.all([saved.reload(), removal.reload()])
	emit("changed")
}

const scheduled = computed(() => (removal.data?.status === "Scheduled" ? removal.data : null))
const removed = computed(() => (removal.data?.status === "Removed" ? removal.data : null))
const stoppedEvents = computed(() => (removed.value ? liveEvents(removed.value) : []))
// A new account that waits on the owner gets its own card under the removal.
const nextToFix = computed(() => {
	const next = scheduled.value?.next_account
	const waits = ["Needs Clarification", "Incomplete", "Suspended"]
	return next && waits.includes(next.status) ? next : null
})

const flow = usePayoutOnboarding(
	props.team,
	props.gateway,
	() => gateways.data?.find((gateway) => gateway.name === props.gateway),
	(submitted) => {
		if (!removal.data) account.value = submitted
		refreshAll()
	},
)
const emailHint = computed(() =>
	removal.data
		? __("Use a different email from your old account. {0} accepts each email once.", [
				props.gateway,
			])
		: undefined,
)

// One key for each card shown, so a change of state is seen to happen.
const card = computed(() => {
	if (scheduled.value) return "removing"
	if (removed.value) return removed.value.next_account ? "replacing" : "removed"
	return account.value?.status ?? "new"
})
// The button that led here is often gone with the old card.
function keepFocus(element: Element) {
	if (document.activeElement === document.body)
		(element as HTMLElement).focus({ preventScroll: true })
}

const reviewing = ref(false)
const removing = ref(false)
const removingNow = ref(false)
const confirmingCancel = ref(false)

const cancel = useCancelRemoval()
const cancelError = computed(() => serverErrorMessage(cancel.error))

function askToCancel() {
	if (scheduled.value?.next_account) confirmingCancel.value = true
	else cancelRemoval()
}
function keptMessage() {
	const current = scheduled.value!
	const bank = bankLabel(current.account)
	const count = liveEvents(current).length
	return count
		? __("You kept {0}. Registration is open again for {1}.", [bank, eventsLabel(count)])
		: __("You kept {0}.", [bank])
}
async function cancelRemoval() {
	if (cancel.loading) return
	const message = keptMessage()
	await cancel.submit(target).catch(() => null)
	if (cancel.error) return
	confirmingCancel.value = false
	toast.success(message)
	await refreshAll()
}

// The removal can also end because another owner cancelled it, which keeps the same account.
function announceReplaced(before: PayoutRemoval) {
	const current = saved.data
	if (removal.data || current?.status !== "Active" || current.name === before.account.name)
		return false
	toast.success(
		liveEvents(before).length
			? __("Your new account is active. Registration is open again.")
			: __("Your new account is active."),
	)
	return true
}

const refresh = useRefreshPayoutAccount()
const statuses = () => [account.value?.status, removal.data?.next_account?.status].join()
async function check() {
	if (refresh.loading) return
	const before = statuses()
	const removalBefore = removal.data
	await refresh.submit(target).catch(() => null)
	if (refresh.error) return toast.error(serverErrorMessage(refresh.error))
	await refreshAll()
	if (removalBefore && announceReplaced(removalBefore)) return
	if (statuses() === before) toast.info(__("No change yet"))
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
			v-else-if="!loaded"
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
		<Transition
			v-else
			mode="out-in"
			enter-active-class="transition duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
			enter-from-class="opacity-0 translate-y-1.5 motion-reduce:translate-y-0"
			leave-active-class="transition-opacity duration-100 ease-out motion-reduce:transition-none"
			leave-to-class="opacity-0"
			@after-enter="keepFocus"
		>
			<div :key="card" class="space-y-3 outline-none" tabindex="-1">
				<template v-if="scheduled">
					<RemovalScheduled
						:removal="scheduled"
						:gateway="gateway"
						:cancelling="cancel.loading"
						:error="confirmingCancel ? '' : cancelError"
						@cancel="askToCancel"
						@remove-now="removingNow = true"
						@add="flow.open()"
					/>
					<PayoutStatusCard
						v-if="nextToFix"
						:account="nextToFix"
						:checking="refresh.loading"
						@fix="(step) => flow.open(step, nextToFix)"
						@check="check"
					/>
				</template>
				<RemovedAccount
					v-else-if="removed && !removed.next_account"
					:removal="removed"
					:gateway="gateway"
					@setup="flow.open()"
				/>
				<template v-else-if="removed?.next_account">
					<NewAccountChecking
						v-if="removed.next_account.status === 'Pending'"
						:account="removed.next_account"
						:checking="refresh.loading"
						:closed-events="stoppedEvents.length > 0"
						@check="check"
					/>
					<PayoutStatusCard
						v-else
						:account="removed.next_account"
						:checking="refresh.loading"
						@fix="(step) => flow.open(step, removed!.next_account)"
						@review="reviewing = true"
						@check="check"
					/>
					<div v-if="stoppedEvents.length" class="space-y-3 pt-3">
						<p class="text-base font-medium text-ink-gray-8">
							{{
								__("Registration reopens for these events once {0} approves your account", [
									gateway,
								])
							}}
						</p>
						<RemovalEventList :events="stoppedEvents" />
					</div>
				</template>
				<PayoutStatusCard
					v-else-if="account"
					:account="account"
					:checking="refresh.loading"
					removable
					@fix="(step) => flow.open(step, account)"
					@review="reviewing = true"
					@check="check"
					@remove="removing = true"
				/>
				<PayoutSetupCard v-else @setup="flow.open()" />
			</div>
		</Transition>

		<PayoutDetailsDialog
			v-model="reviewing"
			:team="team"
			:gateway="gateway"
			@change="flow.open(undefined, removed?.next_account ?? account)"
		/>
		<PayoutDialog :flow="flow" :email-hint="emailHint" />
		<RemoveDialog
			v-if="account"
			v-model="removing"
			:team="team"
			:gateway="gateway"
			:account="account"
			@scheduled="refreshAll"
		/>
		<template v-if="scheduled">
			<RemoveNowDialog
				v-model="removingNow"
				:team="team"
				:gateway="gateway"
				:removal="scheduled"
				@changed="refreshAll"
			/>
			<CancelRemovalDialog
				v-model="confirmingCancel"
				:removal="scheduled"
				:cancelling="cancel.loading"
				:error="cancelError"
				@confirm="cancelRemoval"
			/>
		</template>
	</section>
</template>
