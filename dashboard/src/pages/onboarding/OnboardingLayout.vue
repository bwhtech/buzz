<script setup lang="ts">
import { computed } from "vue"

import BuzzLogo from "@/components/common/BuzzLogo.vue"
import LoginRequired from "@/components/LoginRequired.vue"
import { session } from "@/data/session"
import { userResource } from "@/data/user"

// The full-bleed shell onboarding and community creation share: brand and account on top,
// the form below, and a live preview beside it from lg up.
const user = computed(() => userResource.data)
</script>

<template>
	<LoginRequired v-if="!session.isLoggedIn" />
	<div v-else class="grid min-h-dvh bg-surface-white lg:grid-cols-2">
		<div class="flex min-w-0 flex-col">
			<header class="flex items-center justify-between px-4 py-5 sm:px-6">
				<!-- Waits for the user so a custom brand logo doesn't replace the Buzz one mid-load. -->
				<span v-if="!user" class="h-7" />
				<BuzzLogo
					v-else-if="!user.brand || user.brand.is_default"
					class="h-7 w-9 text-ink-gray-9"
				/>
				<img v-else class="h-6 w-auto" :src="user.brand.logo" alt="" />
				<span class="text-sm text-ink-gray-5">
					<span class="hidden sm:inline">{{ user?.email }} · </span>
					<button
						type="button"
						class="-my-2 rounded px-1 py-2 hover:text-ink-gray-8 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-8"
						@click="session.logout.submit()"
					>
						{{ __("Log out") }}
					</button>
				</span>
			</header>

			<main class="mx-auto w-full max-w-md px-4 sm:px-6 pb-32 pt-[6vh] sm:pt-[10vh]">
				<slot />
			</main>
		</div>
		<aside
			class="sticky top-0 hidden h-dvh overflow-hidden border-l border-outline-gray-1 bg-surface-gray-1 lg:block"
			:aria-label="__('Live preview')"
		>
			<slot name="preview" />
		</aside>
	</div>
</template>

<style>
/* Onboarding and community creation slide between steps with this transition. */
.step-slide-enter-active {
	transition:
		opacity 220ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 220ms cubic-bezier(0.23, 1, 0.32, 1);
}
.step-slide-leave-active {
	transition:
		opacity 120ms ease-out,
		transform 120ms ease-out;
}
.step-slide-enter-from {
	opacity: 0;
	transform: translateX(calc(var(--direction, 1) * 16px));
}
.step-slide-leave-to {
	opacity: 0;
	transform: translateX(calc(var(--direction, 1) * -8px));
}
@media (prefers-reduced-motion: reduce) {
	.step-slide-enter-from,
	.step-slide-leave-to {
		transform: none;
	}
}
</style>
