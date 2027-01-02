<script setup lang="ts">
import { useEventListener } from "@vueuse/core"
import { Button, Dialog, ScrollArea } from "frappe-ui"
import { computed, nextTick, provide, useTemplateRef } from "vue"

import PayoutDiscard from "@/components/dashboard/payouts/PayoutDiscard.vue"
import PayoutDone from "@/components/dashboard/payouts/PayoutDone.vue"
import PayoutStepFields from "@/components/dashboard/payouts/PayoutStepFields.vue"
import PayoutStepRail from "@/components/dashboard/payouts/PayoutStepRail.vue"
import {
	payoutEmailHintKey,
	type PayoutOnboarding,
	payoutOnboardingKey,
} from "@/composables/usePayoutOnboarding"
import { focusPayoutStep, scrollToPayoutError } from "@/utils/payoutFocus"

const props = defineProps<{ flow: PayoutOnboarding; emailHint?: string }>()
provide(payoutOnboardingKey, props.flow)
provide(payoutEmailHintKey, () => props.emailHint)

const description = computed(() => {
	const { again, refused, index } = props.flow.state
	if (!again || index > 0) return props.flow.step.description
	if (refused)
		return __(
			"Your last try failed. Enter all your details again. Keep the same organizer type and email, as changes to them may not save.",
		)
	return __("Enter all your details again. Keep the same organizer type and email.")
})

const fix = computed(() => props.flow.state.fixes.find((item) => item.step === props.flow.step.id))

const form = useTemplateRef<HTMLFormElement>("form")

async function submit() {
	const before = props.flow.state.index
	await props.flow.next()
	await nextTick()
	// Still here with an error: go to the field that needs it.
	if (props.flow.state.index !== before || !form.value?.querySelector("[data-invalid]")) return
	focusPayoutStep(form.value)
	scrollToPayoutError(form.value)
}

// Radios swallow Enter, so it is handled here and picks the focused one before moving on.
// Ctrl or Cmd + Enter moves on from anywhere, even an open menu.
async function onKeydown(event: KeyboardEvent) {
	if (event.key !== "Enter" || event.repeat || event.isComposing || props.flow.state.leaving) return
	const target = event.target as HTMLElement
	const isRadio = target.getAttribute("role") === "radio"
	if (!isRadio && !event.metaKey && !event.ctrlKey) return
	event.preventDefault()
	if (isRadio && target.getAttribute("aria-checked") !== "true") target.click()
	await nextTick()
	submit()
}

useEventListener(window, "beforeunload", (unload: BeforeUnloadEvent) => {
	const { state, isDirty, isDone } = props.flow
	if (state.open && isDirty && !isDone) unload.preventDefault()
})
</script>

<template>
	<!-- Not dismissible: a stray click or Escape must not lose a half-filled form. -->
	<Dialog v-model="flow.state.open" bare size="4xl" position="center" :dismissible="false">
		<form
			ref="form"
			class="split relative grid rounded-7 bg-surface-gray-1 shadow-xl"
			:data-done="flow.isDone"
			novalidate
			@submit.prevent="submit"
			@keydown="onKeydown"
		>
			<PayoutStepRail class="rail" :inert="flow.isDone || flow.state.leaving" />

			<section
				class="pane relative flex min-h-0 min-w-0 flex-col overflow-hidden bg-surface-elevation-1"
				:inert="flow.state.leaving"
			>
				<Button
					class="absolute right-4 top-4 z-10"
					type="button"
					variant="ghost"
					icon="lucide-x"
					:aria-label="__('Close')"
					:disabled="flow.sending"
					@click="flow.requestClose"
				/>

				<div
					class="viewport flex min-h-0 flex-1 flex-col"
					:style="{ '--direction': flow.state.direction }"
				>
					<Transition name="step" mode="out-in">
						<PayoutDone v-if="flow.state.result" :account="flow.state.result" />
						<div v-else :key="flow.step.id" class="flex min-h-0 flex-1 flex-col pt-6">
							<header class="px-6">
								<p class="mb-2 text-sm text-ink-gray-5 sm:hidden">
									{{ __("Step {0} of {1}", [flow.state.index + 1, flow.steps.length]) }}
								</p>
								<h3 class="text-balance pr-10 text-xl font-semibold text-ink-gray-9">
									{{ flow.step.title }}
								</h3>
								<p class="mt-1.5 text-p-base text-ink-gray-5">{{ description }}</p>
								<p v-if="fix" class="mt-2 flex items-start gap-2 text-p-sm text-ink-amber-7">
									<span class="lucide-triangle-alert mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
									{{ fix.detail }}
								</p>
							</header>
							<ScrollArea class="mt-3 min-h-0 flex-1" viewport-class="px-6 pb-6 pt-3">
								<PayoutStepFields :step="flow.step" @ready="focusPayoutStep(form)" />
							</ScrollArea>
						</div>
					</Transition>
				</div>

				<footer
					v-if="!flow.isDone"
					class="flex items-center gap-2 border-t border-outline-gray-1 px-6 py-4"
				>
					<Button
						v-if="flow.state.index > 0"
						type="button"
						:label="__('Back')"
						icon-left="lucide-arrow-left"
						:disabled="flow.sending"
						@click="flow.goTo(flow.state.index - 1)"
					/>
					<Button
						class="ml-auto"
						type="button"
						variant="ghost"
						:label="__('Cancel')"
						:disabled="flow.sending"
						@click="flow.requestClose"
					/>
					<Button
						type="submit"
						variant="solid"
						:label="flow.isLast ? __('Submit') : __('Continue')"
						:loading="flow.sending"
					/>
				</footer>
			</section>

			<PayoutDiscard
				:open="flow.state.leaving"
				@keep="flow.state.leaving = false"
				@discard="flow.close"
			/>
		</form>
	</Dialog>
</template>

<style scoped>
/* A fixed height, so the dialog never jumps between steps. Long steps scroll inside it. */
.split {
	height: min(40rem, calc(100dvh - 6rem));
	grid-template: minmax(0, 1fr) / 15rem minmax(0, 1fr);
	padding: 0.5rem;
	transition:
		grid-template-columns 360ms cubic-bezier(0.77, 0, 0.175, 1),
		padding 360ms cubic-bezier(0.77, 0, 0.175, 1);
}
/* On the last screen the rail folds away and the pane fills the dialog. */
.split[data-done="true"] {
	grid-template-columns: 0rem minmax(0, 1fr);
	padding: 0;
}
.rail {
	transition: opacity 200ms ease-out 120ms;
}
.split[data-done="true"] .rail {
	opacity: 0;
	transition: opacity 120ms ease-out;
}
.pane {
	border-radius: var(--radius-6, 12px);
	box-shadow: 0 1px 2px rgb(0 0 0 / 0.05);
}
.split[data-done="true"] .pane {
	border-radius: inherit;
	box-shadow: none;
}

/* Clips the sliding step but leaves room for focus rings. */
.viewport {
	overflow: clip;
	overflow-clip-margin: 4px;
}
.step-enter-active {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
/* Exits are quicker than entrances, so the next step is never kept waiting. */
.step-leave-active {
	transition:
		opacity 120ms ease-out,
		transform 120ms ease-out;
}
.step-enter-from {
	opacity: 0;
	transform: translateX(calc(16px * var(--direction)));
}
.step-leave-to {
	opacity: 0;
	transform: translateX(calc(-16px * var(--direction)));
}

@media (max-width: 639px) {
	.split,
	.split[data-done="true"] {
		grid-template-columns: minmax(0, 1fr);
		padding: 0;
	}
	.rail {
		display: none;
	}
}
@media (prefers-reduced-motion: reduce) {
	.split {
		transition: none;
	}
	.step-enter-from,
	.step-leave-to {
		transform: none;
	}
}
</style>
