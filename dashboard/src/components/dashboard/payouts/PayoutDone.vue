<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed, onBeforeUnmount, onMounted, useTemplateRef } from "vue"

import PayoutRoute from "@/components/dashboard/payouts/PayoutRoute.vue"
import { useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"
import type { PayoutAccount } from "@/types"
import { payoutFixes } from "@/utils/payoutRequirements"

const props = defineProps<{ account: PayoutAccount }>()
const flow = useInjectedPayoutOnboarding()
const root = useTemplateRef("root")

const fix = computed(() => payoutFixes(props.account)[0])
const copy = computed(() => {
	if (fix.value) return fix.value
	if (props.account.status === "Active")
		return {
			title: __("You’re ready to get paid"),
			detail: __("Your ticket sales will go to your bank account."),
		}
	if (props.account.status === "Suspended")
		return {
			title: __("Your account wasn’t approved"),
			detail: __("{0} won’t pay out to it. Contact support.", [props.account.gateway]),
		}
	return {
		title: __("Your details are in"),
		detail: __("{0} is checking them. Follow the status on this page.", [props.account.gateway]),
	}
})

// One burst, once the line reaches the bank. Only an approved account has something to celebrate.
const ROUTE_COMPLETE_MS = 1600
let burst: ReturnType<typeof setTimeout> | undefined
async function celebrate() {
	const { default: confetti } = await import("canvas-confetti")
	confetti({
		particleCount: 90,
		spread: 75,
		startVelocity: 34,
		origin: { y: 0.4 },
		disableForReducedMotion: true,
	})
}

onMounted(() => {
	root.value?.querySelector<HTMLElement>("[data-primary]")?.focus()
	if (props.account.status === "Active") burst = setTimeout(celebrate, ROUTE_COMPLETE_MS)
})
onBeforeUnmount(() => clearTimeout(burst))
</script>

<template>
	<div ref="root" class="flex min-h-0 flex-1 flex-col">
		<div
			class="backdrop grid min-h-0 flex-1 place-items-center overflow-hidden border-b border-outline-gray-1 bg-surface-gray-1 py-6"
		>
			<PayoutRoute
				:status="account.status"
				:gateway="account.gateway"
				:bank="flow.state.branch?.bank ?? __('Your bank')"
				:last-four="flow.state.form.account.slice(-4)"
			/>
		</div>

		<div class="flex flex-col items-center px-6 py-7 text-center">
			<div role="status">
				<h3 class="line text-balance text-xl font-semibold text-ink-gray-9">{{ copy.title }}</h3>
				<p class="line second mt-2 max-w-sm text-balance text-p-base text-ink-gray-6">
					{{ copy.detail }}
				</p>
			</div>
			<div class="mt-6 flex gap-2">
				<template v-if="fix?.step">
					<Button type="button" size="md" :label="__('Later')" @click="flow.close" />
					<Button
						data-primary
						type="button"
						variant="solid"
						size="md"
						:label="__('Fix Details')"
						@click="flow.fix(fix.step)"
					/>
				</template>
				<Button
					v-else
					data-primary
					type="button"
					variant="solid"
					size="md"
					:label="__('Done')"
					@click="flow.close"
				/>
			</div>
		</div>
	</div>
</template>

<style scoped>
.backdrop {
	background-image: radial-gradient(var(--outline-gray-2) 1px, transparent 1px);
	background-size: 16px 16px;
	background-position: center;
}
.line {
	animation: line-in 280ms cubic-bezier(0.23, 1, 0.32, 1) 120ms both;
}
.line.second {
	animation-delay: 170ms;
}
@keyframes line-in {
	from {
		opacity: 0;
		transform: translateY(6px);
	}
}
@media (prefers-reduced-motion: reduce) {
	.line {
		animation: none;
	}
}
</style>
