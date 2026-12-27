<script setup lang="ts">
import { bannerPattern } from "@public/js/event_banner"
import { Avatar } from "frappe-ui"

// The badge crew wear at an event, as an invitation. Without a role it is a blank, unusable one.
defineProps<{
	title: string
	line: string
	logo?: string | null
	teamRole?: string
	joined?: boolean
}>()
</script>

<template>
	<div class="badge">
		<span
			class="lanyard relative z-10 mx-auto -mb-4 block h-16 w-5 bg-surface-gray-3"
			aria-hidden="true"
		/>
		<article
			class="overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-elevation-1 shadow-sm"
		>
			<div
				class="flex h-28 justify-center pt-3"
				:style="{ backgroundImage: bannerPattern(teamRole ? title : 'Buzz') }"
			>
				<span
					class="h-2.5 w-14 rounded-full border border-outline-gray-3 bg-surface-base"
					aria-hidden="true"
				/>
			</div>

			<div class="-mt-8 flex flex-col gap-3 px-5 pb-5">
				<Avatar
					v-if="teamRole"
					size="3xl"
					shape="square"
					:image="logo || undefined"
					:label="title"
					style="box-shadow: 0 0 0 4px var(--surface-elevation-1)"
				/>
				<span
					v-else
					class="grid size-12 place-items-center rounded-5 border border-dashed border-outline-gray-3 bg-surface-elevation-1 text-ink-gray-5"
					aria-hidden="true"
				>
					<span class="lucide-unlink size-5" />
				</span>
				<h1
					class="line-clamp-3 break-words font-display text-[40px] uppercase leading-none text-ink-gray-9"
					:title="title"
				>
					{{ title }}
				</h1>
				<p class="text-pretty break-words text-p-base text-ink-gray-6">{{ line }}</p>
			</div>

			<div
				v-if="teamRole"
				class="relative border-t border-dashed border-outline-gray-3 bg-surface-gray-1 font-display text-[28px] uppercase leading-none"
			>
				<div class="flex items-center justify-between px-5 py-3.5 text-ink-gray-9">
					<span><span class="sr-only">{{ __("Your role:") }} </span>{{ __(teamRole) }}</span>
					<span class="lucide-ticket size-5 text-ink-gray-5" aria-hidden="true" />
				</div>
				<div
					class="joined absolute inset-0 flex items-center justify-between bg-surface-gray-10 px-5 text-ink-base"
					:data-shown="joined || undefined"
					aria-hidden="true"
				>
					{{ __("You're in") }}
					<span class="lucide-check size-5" />
				</div>
			</div>
		</article>
	</div>
</template>

<style scoped>
/* The badge settles on its lanyard. Seen once per invitation, so it may take its time. */
.badge {
	transform-origin: top center;
	animation: badge-hang 520ms cubic-bezier(0.34, 1.4, 0.64, 1) both;
}
@keyframes badge-hang {
	from {
		opacity: 0;
		transform: translateY(-10px) rotate(-2.5deg);
	}
}
.lanyard {
	mask-image: linear-gradient(to bottom, transparent, black 70%);
}
/* Swiped like a badge at the door: the role strip is wiped to its accepted state. */
.joined {
	clip-path: inset(0 100% 0 0);
	transition: clip-path 280ms cubic-bezier(0.77, 0, 0.175, 1);
}
.joined[data-shown] {
	clip-path: inset(0);
}
@media (prefers-reduced-motion: reduce) {
	.badge {
		animation: badge-appear 200ms ease both;
	}
	.joined {
		transition: none;
	}
}
@keyframes badge-appear {
	from {
		opacity: 0;
	}
}
</style>
