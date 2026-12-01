import { useCall } from "frappe-ui"

import type { CoHostCandidate, CoHostedEvent, CoHostInvite, EventHostRef } from "@/types"
import type { SectionLevels } from "@/utils/eventSections"

export function useCoHostCandidates(event: string) {
	return useCall<CoHostCandidate[], { event: string; txt: string }>({
		url: "/api/v2/method/buzz.api.events.search_co_host_candidates",
		params: { event, txt: "" },
		immediate: false,
	})
}

export function useAddTeamCoHost() {
	return useCall<EventHostRef, { event: string; team: string; sections: SectionLevels }>({
		url: "/api/v2/method/buzz.api.events.add_team_co_host",
		method: "POST",
		immediate: false,
	})
}

export function useInviteCoHost() {
	return useCall<EventHostRef, { event: string; email: string; sections: SectionLevels }>({
		url: "/api/v2/method/buzz.api.events.co_host_invites.invite_co_host",
		method: "POST",
		immediate: false,
	})
}

export function useCoHostInvite(key: string) {
	return useCall<CoHostInvite, { key: string }>({
		url: "/api/v2/method/buzz.api.events.co_host_invites.get_co_host_invite",
		params: { key },
	})
}

/** Accepting returns where to go next; declining returns nothing. */
export function useAnswerCoHostInvite(answer: "accept" | "decline") {
	return useCall<{ redirect_to: string } | null, { key: string }>({
		url: `/api/v2/method/buzz.api.events.co_host_invites.${answer}_co_host_invite`,
		method: "POST",
		immediate: false,
	})
}

/** Requests and accepted events of a team. */
export function useCoHosting(team: string) {
	return useCall<CoHostedEvent[], { team: string }>({
		url: "/api/v2/method/buzz.api.events.get_co_hosting",
		params: { team },
	})
}

/** Accept or decline a request; declining an accepted event leaves it. */
export function useRespondToCoHostRequest() {
	return useCall<null, { event: string; team: string; accept: boolean }>({
		url: "/api/v2/method/buzz.api.events.respond_to_co_host_request",
		method: "POST",
		immediate: false,
	})
}

/** Section -> "", View or Edit for every member of a linked co-host. */
export function useUpdateCoHostAccess() {
	return useCall<null, { event: string; team: string; sections: SectionLevels }>({
		url: "/api/v2/method/buzz.api.events.update_co_host_access",
		method: "POST",
		immediate: false,
	})
}
