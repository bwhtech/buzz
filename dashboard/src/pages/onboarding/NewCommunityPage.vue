<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed, ref, watch } from "vue"
import { useRouter } from "vue-router"

import { userResource } from "@/data/user"

import CommunityStep from "./CommunityStep.vue"
import DoneStep from "./DoneStep.vue"
import OnboardingLayout from "./OnboardingLayout.vue"
import PreviewPane from "./PreviewPane.vue"
import { createCommunity, flow, startNewCommunity } from "./useOnboarding"

// Another community, made with onboarding's community step and preview.
startNewCommunity()

const router = useRouter()

// A guest who signs in here to an account still in onboarding makes the community there.
watch(
	() => userResource.data?.needs_onboarding,
	(needsOnboarding) => {
		if (needsOnboarding) router.replace({ name: "onboarding", query: { choice: "community" } })
	},
)
const form = ref<{ canContinue: () => boolean }>()
const saving = ref(false)
const address = computed(() => `${window.location.host}/community/${flow.community.slug || "…"}`)

async function submit() {
	if (saving.value || !form.value?.canContinue()) return
	saving.value = true
	await createCommunity()
	saving.value = false
}

// Back returns to wherever "Create a community" was clicked, even a page outside the
// dashboard. Opened in a fresh tab there is nothing behind it, so Back opens the dashboard.
function goBack() {
	if (window.history.length > 1) window.history.back()
	else router.push("/manage")
}
</script>

<template>
	<OnboardingLayout>
		<Transition name="step-slide" mode="out-in">
			<DoneStep v-if="flow.completed" />
			<form v-else class="flex flex-col gap-6" @submit.prevent="submit">
				<header class="flex flex-col gap-1">
					<h1 class="text-xl-semibold text-ink-gray-9">{{ __("Set up your community") }}</h1>
					<p class="text-base text-ink-gray-5">
						{{ __("A home page for your events and members.") }}
					</p>
				</header>
				<CommunityStep ref="form" />
				<div class="flex items-center gap-2 border-t border-outline-gray-1 pt-4">
					<Button
						variant="ghost"
						icon-left="lucide-arrow-left"
						:label="__('Back')"
						:disabled="saving"
						@click="goBack"
					/>
					<Button
						class="ml-auto"
						type="submit"
						variant="solid"
						:label="__('Create community')"
						:loading="saving"
						:disabled="!form?.canContinue()"
					/>
				</div>
			</form>
		</Transition>
		<template #preview>
			<PreviewPane :scene="flow.completed ? 'done' : 'community'" :address="address" />
		</template>
	</OnboardingLayout>
</template>
