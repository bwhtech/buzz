import { toast, useCall } from "frappe-ui"
import { computed, ref } from "vue"

import type { InviteOutcome, TeamInviteDetails, TeamOption, TeamOverview } from "@/types"

const STORAGE_KEY = "buzz:current-team"

// A pending invitation is addressed by team and email: core allows only one per pair.
interface InviteAction {
	team: string
	email: string
}

interface MemberBatch {
	team: string
	users: string[]
}

const selectedTeamName = ref(localStorage.getItem(STORAGE_KEY) || "")

const teamsResource = useCall<TeamOption[]>({
	url: "/api/v2/method/buzz.api.teams.get_my_teams",
	// Uncached: the key is not per-user, and a cached empty list restores as data, so
	// a user who has since joined a team would keep seeing the old list.
	// Not immediate: get_my_teams is not allow_guest, so a logged-out visitor on a public
	// booking route would fire a 403 on module load.
	immediate: false,
	onSuccess(myTeams: TeamOption[]) {
		// A revoked membership leaves the stored name pointing at nothing.
		if (!myTeams.some((team) => team.name === selectedTeamName.value)) {
			selectTeam(myTeams[0]?.name || "")
		}
	},
})

/** A personal team reads as "Personal" next to the user's other teams. */
export function teamLabel(team: Pick<TeamOption, "team_name" | "is_personal">): string {
	return team.is_personal ? __("Personal") : team.team_name
}

export function isPersonalTeam(name: string): boolean {
	return Boolean(teams.value.find((team) => team.name === name)?.is_personal)
}

export function upcomingEventsLabel(count: number): string {
	if (!count) return __("No upcoming events")
	return count === 1 ? __("1 upcoming event") : __("{0} upcoming events", [String(count)])
}

export const personalTeamsEnabled = Boolean(window.personal_teams_enabled)

export const teams = computed((): TeamOption[] => teamsResource.data || [])

// Not `loading`: the list is fetched on demand, so it sits idle before the first call.
export const teamsLoaded = computed(() => Boolean(teamsResource.data))

export const currentTeam = computed(
	(): TeamOption | null => teams.value.find((team) => team.name === selectedTeamName.value) || null,
)

// Flags are a team's `feature_` Check fields on Buzz Team Settings; the current team by default.
export function isFeatureEnabled(flag: string, teamName?: string): boolean {
	const team = teamName ? teams.value.find((option) => option.name === teamName) : currentTeam.value
	return team?.feature_flags[flag] ?? false
}

/** The manage shell reads the teams list everywhere; fetched once per session. */
export function loadTeams() {
	if (!teamsResource.data) teamsResource.fetch()
}

export function reloadTeams() {
	return teamsResource.reload()
}

// v2 path: useCall reads the payload from `data`, which /api/method names `message`.
export function useTeamOverview(team: string) {
	return useCall<TeamOverview, { team: string }>({
		url: "/api/v2/method/buzz.api.teams.get_team_overview",
		params: { team },
	})
}

export const inviteMembers = useCall<
	InviteOutcome[],
	{ team: string; invites: { email: string; team_role: string }[] }
>({
	url: "/api/v2/method/buzz.api.teams.invite_members",
	method: "POST",
	immediate: false,
})

export const updateTeam = useCall<unknown, Record<string, unknown>>({
	url: "/api/v2/method/buzz.api.teams.update_team",
	method: "POST",
	immediate: false,
})

export const checkTeamSlug = useCall<
	{ available: boolean; message: string },
	{ team: string; slug: string }
>({
	url: "/api/v2/method/buzz.api.teams.check_team_slug",
	immediate: false,
})

export const updateTaxDetails = useCall<unknown, Record<string, unknown>>({
	url: "/api/v2/method/buzz.api.teams.update_tax_details",
	method: "POST",
	immediate: false,
})

export const updatePublicPage = useCall<unknown, Record<string, unknown>>({
	url: "/api/v2/method/buzz.api.teams.update_public_page",
	method: "POST",
	immediate: false,
})

export function selectTeam(name: string) {
	selectedTeamName.value = name
	localStorage.setItem(STORAGE_KEY, name)
}

const createPersonalTeam = useCall<string>({
	url: "/api/v2/method/buzz.api.teams.create_personal_team",
	method: "POST",
	immediate: false,
})

/** Make the user's personal team current, creating it first if they have none. */
export async function selectPersonalTeam() {
	// A second call while the first is in flight would create a second team.
	if (createPersonalTeam.loading) return
	const name = await createPersonalTeam.submit().catch(() => null)
	if (!name) return toast.error(__("Could not create your personal team"))
	await reloadTeams()
	selectTeam(name)
}

// Imperative POSTs: `immediate: false` means nothing fires until `.submit(params)`.
export function useResendInvite() {
	return useCall<null, InviteAction>({
		url: "/api/v2/method/buzz.api.teams.resend_invite",
		method: "POST",
		immediate: false,
	})
}

export function useTeamInvite(key: string) {
	return useCall<TeamInviteDetails, { key: string }>({
		url: "/api/v2/method/buzz.api.teams.invite_links.get_team_invite",
		params: { key },
	})
}

export function useAcceptTeamInvite() {
	return useCall<{ redirect_to: string }, { key: string }>({
		url: "/api/v2/method/buzz.api.teams.invite_links.accept_team_invite",
		method: "POST",
		immediate: false,
	})
}

export function useRetractInvite() {
	return useCall<null, InviteAction>({
		url: "/api/v2/method/buzz.api.teams.retract_invite",
		method: "POST",
		immediate: false,
	})
}

// Batched: the roster acts on a selection, and a single row is a selection of one.
export function useRemoveMembers() {
	return useCall<null, MemberBatch>({
		url: "/api/v2/method/buzz.api.teams.remove_members",
		method: "POST",
		immediate: false,
	})
}

export function useChangeRoles() {
	return useCall<null, MemberBatch & { team_role: string }>({
		url: "/api/v2/method/buzz.api.teams.change_roles",
		method: "POST",
		immediate: false,
	})
}
