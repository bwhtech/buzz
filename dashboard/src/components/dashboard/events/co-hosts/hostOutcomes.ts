import type { CoHostCandidate } from "@/types"

/** What the last step of Add Host says, worded for who received the request. */
export interface HostOutcome {
	title: string
	detail: string
	pending: boolean
	name: string
	image: string | null
	kind: "team" | "person" | "email"
}

export function candidateOutcome(candidate: CoHostCandidate): HostOutcome {
	const base = { name: candidate.label, image: candidate.logo, kind: candidate.kind }
	if (candidate.managed)
		return {
			...base,
			pending: false,
			title: __("{0} is now a host", [candidate.label]),
			detail:
				candidate.kind === "person"
					? __("It is your profile, so it was added directly.")
					: __("You manage this team, so it was added directly."),
		}
	return {
		...base,
		pending: true,
		title: __("Request sent to {0}", [candidate.label]),
		detail:
			candidate.kind === "person"
				? __("Invitation sent over email. Once they accept, they will be added as a host.")
				: __("The admins of {0} can accept it. They show up as a host after one of them accepts.", [
						candidate.label,
					]),
	}
}

export const inviteOutcome = (email: string): HostOutcome => ({
	name: email,
	image: null,
	kind: "email",
	pending: true,
	title: __("Invite sent"),
	detail: __("We emailed {0}. Once they accept, they will be added as a host.", [email]),
})
