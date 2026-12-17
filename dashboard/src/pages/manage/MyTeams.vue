<script setup lang="ts">
import { Icon, Skeleton } from "frappe-ui"
import { computed } from "vue"

import CreateEventHeader from "@/components/dashboard/CreateEventHeader.vue"
import FollowedCommunitiesSection from "@/components/dashboard/teams/FollowedCommunitiesSection.vue"
import PersonalTeamCard from "@/components/dashboard/teams/PersonalTeamCard.vue"
import TeamCard from "@/components/dashboard/teams/TeamCard.vue"
import { personalTeamsEnabled, teams, teamsLoaded } from "@/data/teams"

const personalTeam = computed(() => teams.value.find((team) => team.is_personal) ?? null)
const otherTeams = computed(() => teams.value.filter((team) => !team.is_personal))
</script>

<template>
	<CreateEventHeader title="Communities" />

	<div class="m-auto w-full max-w-[800px] space-y-8 p-4 max-md:pb-24">
		<header class="hidden items-center gap-3 md:flex">
			<div class="rounded-4 bg-surface-gray-3 p-2">
				<Icon icon="lucide-users-round" class="size-6" />
			</div>
			<h1 class="text-4xl font-semibold">Communities</h1>
		</header>

		<div
			v-if="!teamsLoaded"
			class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3"
			aria-busy="true"
		>
			<span class="sr-only">Loading communities…</span>
			<Skeleton v-for="card in 3" :key="card" class="h-48 rounded-5" />
		</div>

		<div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
			<PersonalTeamCard
				v-if="personalTeamsEnabled || personalTeam"
				:team="personalTeam"
				class="fade-up-in [animation-duration:200ms] [animation-timing-function:cubic-bezier(0.23,1,0.32,1)]"
			/>
			<TeamCard
				v-for="(team, index) in otherTeams"
				:key="team.name"
				:team="team"
				class="fade-up-in [animation-duration:200ms] [animation-timing-function:cubic-bezier(0.23,1,0.32,1)]"
				:class="{ 'col-start-1': index === 0 }"
				:style="{ animationDelay: `${(index + 1) * 40}ms` }"
			/>
		</div>

		<FollowedCommunitiesSection />
	</div>
</template>
