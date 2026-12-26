import { call } from "frappe-ui"
import { shallowRef } from "vue"

export interface ConnectedAgent {
	name: string
	installs: number
}

export interface AgentAccess {
	enabled: boolean
	server_url: string
	agents: ConnectedAgent[]
}

// Shared by the sidebar button and the dialog. It keeps the last good answer, as useCall drops
// its data on a failed reload and one failed poll would take the open dialog away.
export const agentAccess = shallowRef<AgentAccess | null>(null)

/** Resolves to false when the server could not be asked. */
export async function refreshAgentAccess(): Promise<boolean> {
	try {
		agentAccess.value = await call<AgentAccess>("buzz.api.agents.get_agent_access")
		return true
	} catch {
		return false
	}
}

export async function disconnectAgent(name: string) {
	await call("buzz.api.agents.disconnect_agent", { name })
	if (agentAccess.value) {
		const agents = agentAccess.value.agents.filter((agent) => agent.name !== name)
		agentAccess.value = { ...agentAccess.value, agents }
	}
}
