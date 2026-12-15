<script setup lang="ts">
import { Button, ErrorMessage, Skeleton, TabButtons, toast, useCall } from "frappe-ui"
import { computed, ref } from "vue"

import Collapse from "@/components/registration/Collapse.vue"
import { serverErrorMessage } from "@/utils/serverError"

type Delivery = "email" | "inbox" | "off"

interface Kind {
	key: string
	label: string
	group: string
}

interface Settings {
	kinds: Kind[]
	rules: Record<string, Delivery>
	inherited: Record<string, Delivery>
}

// No scope means the user's rules everywhere; a team or event narrows them. `folded` hides
// the kinds behind a toggle, for pages where most people only set everything at once.
const props = defineProps<{
	scopeDoctype?: "Buzz Team" | "Buzz Event"
	scopeName?: string
	folded?: boolean
}>()

type Scope = { scope_doctype: string; scope_name: string }

const scope = computed<Scope>(() => ({
	scope_doctype: props.scopeDoctype ?? "",
	scope_name: props.scopeName ?? "",
}))

const settings = useCall<Settings, Scope>({
	url: "/api/v2/method/buzz.api.notifications.get_notification_rules",
	params: () => scope.value,
})

// Icon only; the label names it on hover and for screen readers.
const OPTIONS = [
	{ value: "email", label: __("Email, and in your inbox"), icon: "lucide-mail" },
	{ value: "inbox", label: __("Inbox only"), icon: "lucide-inbox" },
	{ value: "off", label: __("Off"), icon: "lucide-bell-off" },
]

const effective = (key: string) => settings.data?.rules[key] ?? settings.data?.inherited[key]

// "All notifications" shows a choice only while every kind agrees on it.
const everything = computed(() => {
	const values = new Set(settings.data?.kinds.map((kind) => effective(kind.key)))
	return values.size === 1 ? [...values][0] : undefined
})

const groups = computed(() => {
	const byGroup = new Map<string, Kind[]>()
	for (const kind of settings.data?.kinds ?? []) {
		byGroup.set(kind.group, [...(byGroup.get(kind.group) ?? []), kind])
	}
	return [...byGroup]
})

const hasRules = computed(() => Object.keys(settings.data?.rules ?? {}).length > 0)
const open = ref(!props.folded)
const saveError = ref("")

function onSaved() {
	saveError.value = ""
	settings.reload()
	toast.success(__("Notifications updated"))
}

function onError(error: unknown) {
	saveError.value = serverErrorMessage(error) || __("Could not update notifications")
}

const setRule = useCall<null, Scope & { kind: string; delivery: Delivery }>({
	url: "/api/v2/method/buzz.api.notifications.set_rule",
	method: "POST",
	immediate: false,
	onSuccess: onSaved,
	onError,
})

const resetRules = useCall<null, Scope>({
	url: "/api/v2/method/buzz.api.notifications.reset_rules",
	method: "POST",
	immediate: false,
	onSuccess: onSaved,
	onError,
})

function save(kind: string, value: unknown) {
	setRule.submit({ ...scope.value, kind, delivery: value as Delivery })
}
</script>

<template>
	<Skeleton v-if="!settings.data && !settings.error" class="h-64 w-full rounded-5" />
	<ErrorMessage v-else-if="settings.error" :message="serverErrorMessage(settings.error)" />
	<div v-else-if="settings.data" class="flex flex-col">
		<ErrorMessage :message="saveError" class="mb-3" />

		<div class="flex items-center justify-between gap-4 pb-2">
			<div class="flex flex-col gap-0.5">
				<span class="text-base-medium text-ink-gray-8">{{ __("All notifications") }}</span>
				<span class="text-p-sm text-ink-gray-6">
					{{ __("Email also lands in your inbox.") }}
				</span>
			</div>
			<div class="flex items-center gap-2">
				<Button
					v-if="hasRules"
					variant="ghost"
					icon-left="lucide-rotate-ccw"
					:label="__('Reset')"
					:loading="resetRules.loading"
					@click="resetRules.submit(scope)"
				/>
				<TabButtons
					:aria-label="__('All notifications')"
					:options="OPTIONS"
					:model-value="everything"
					@update:model-value="(value) => save('', value)"
				/>
			</div>
		</div>

		<button
			v-if="folded"
			type="button"
			class="flex items-center gap-1.5 py-2 text-left text-sm text-ink-gray-6 hover:text-ink-gray-8"
			:aria-expanded="open"
			@click="open = !open"
		>
			<span
				class="lucide-chevron-right size-4 transition-transform duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
				:class="open && 'rotate-90'"
				aria-hidden="true"
			/>
			{{ __("Choose per kind") }}
		</button>

		<Collapse :open="open">
			<section v-for="[group, kinds] in groups" :key="group" class="pt-4">
				<span class="block pb-1 text-sm-medium text-ink-gray-5">{{ group }}</span>
				<div
					v-for="kind in kinds"
					:key="kind.key"
					class="flex items-center justify-between gap-4 py-1"
				>
					<span class="text-base text-ink-gray-8">{{ kind.label }}</span>
					<TabButtons
						:aria-label="kind.label"
						:options="OPTIONS"
						:model-value="effective(kind.key)"
						@update:model-value="(value) => save(kind.key, value)"
					/>
				</div>
			</section>
		</Collapse>
	</div>
</template>
