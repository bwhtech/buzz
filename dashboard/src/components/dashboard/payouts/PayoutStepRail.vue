<script setup lang="ts">
import { computed } from "vue"

import { useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"

const flow = useInjectedPayoutOnboarding()
const isCurrent = (index: number) => index === flow.state.index
// A sliver on the first step, so the bar never looks broken.
const progress = computed(() => flow.state.index / flow.steps.length || 0.04)
</script>

<template>
	<aside class="min-w-0 overflow-hidden">
		<div class="flex h-full w-60 flex-col p-5">
			<h2 class="text-xl font-semibold text-ink-gray-9">{{ __("Get paid") }}</h2>
			<p class="mt-1 text-p-sm text-ink-gray-5">
				{{ __("Add your bank account to receive your ticket sales.") }}
			</p>
			<ol class="mt-6 space-y-1">
				<li v-for="(step, index) in flow.steps" :key="step.id">
					<button
						type="button"
						class="relative flex w-full items-center gap-3 rounded-5 px-3 py-2 text-left text-base transition-colors duration-150 focus-visible:outline-none focus-visible:focus-ring"
						:class="
							isCurrent(index)
								? 'bg-surface-elevation-1 text-ink-gray-9 shadow-sm'
								: index <= flow.state.reached
									? 'text-ink-gray-7 hover:bg-surface-gray-2'
									: 'text-ink-gray-4'
						"
						:aria-current="isCurrent(index) ? 'step' : undefined"
						:disabled="index > flow.state.reached || flow.sending"
						@click="flow.goTo(index)"
					>
						<span
							v-if="isCurrent(index)"
							class="absolute -left-2 inset-y-2 w-0.5 rounded-full bg-surface-gray-7"
						/>
						<span :class="step.icon" class="size-4" aria-hidden="true" />
						{{ step.label }}
						<span
							v-if="flow.isFinished(index) && !isCurrent(index)"
							class="lucide-circle-check ml-auto size-4 text-ink-green-6"
							:aria-label="__('Done')"
						/>
					</button>
				</li>
			</ol>
			<div class="mt-auto space-y-2 pt-6">
				<p class="text-xs font-medium uppercase tracking-wide text-ink-gray-5">
					{{ __("Step {0} of {1}", [flow.state.index + 1, flow.steps.length]) }}
				</p>
				<div class="h-1.5 overflow-hidden rounded-full bg-surface-gray-3">
					<span
						class="progress block h-full bg-surface-gray-7"
						:style="{ transform: `scaleX(${progress})` }"
					/>
				</div>
			</div>
		</div>
	</aside>
</template>

<style scoped>
.progress {
	transform-origin: left;
	transition: transform 300ms cubic-bezier(0.23, 1, 0.32, 1);
}
@media (prefers-reduced-motion: reduce) {
	.progress {
		transition: none;
	}
}
</style>
