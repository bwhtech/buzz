// Shared between the setup files and agents.spec.ts, which Playwright keeps from importing each other.

// A user of its own: the spec signs agents in and out of the account it runs as.
export const AGENT_OWNER_EMAIL = "agent-owner-e2e@buzz.test"
export const AGENT_OWNER_PASSWORD = "AgentOwner@123"
export const AGENT_OWNER_STATE_PATH = "e2e/.auth/agent-owner.json"
