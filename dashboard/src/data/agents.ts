import { call } from "frappe-ui"
import { computed, shallowRef } from "vue"

export interface ConnectedAgent {
	name: string
	installs: number
	logo: string | null
}

export interface AgentAccess {
	enabled: boolean
	server_url: string
	agents: ConnectedAgent[]
}

// Shared by the sidebar button and the dialog. It keeps the last good answer, as useCall drops
// its data on a failed reload and one failed poll would take the open dialog away.
export const agentAccess = shallowRef<AgentAccess | null>(null)
export const connectedAgents = computed(() => agentAccess.value?.agents ?? [])

// Answers can land out of order. One asked for before the last one shown, or before a
// disconnect, is out of date.
let latestRequest = 0
let shownRequest = 0

/** Resolves to false when there is no newer answer to show. */
export async function refreshAgentAccess(): Promise<boolean> {
	const request = ++latestRequest
	try {
		const access = await call<AgentAccess>("buzz.api.agents.get_agent_access")
		if (request < shownRequest) return false
		shownRequest = request
		agentAccess.value = access
		return true
	} catch {
		return false
	}
}

export async function disconnectAgent(name: string) {
	await call("buzz.api.agents.disconnect_agent", { name })
	shownRequest = ++latestRequest
	if (agentAccess.value) {
		const agents = agentAccess.value.agents.filter((agent) => agent.name !== name)
		agentAccess.value = { ...agentAccess.value, agents }
	}
}
