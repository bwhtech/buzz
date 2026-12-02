from frappe.mcp.tools import ToolArguments
from pydantic import Field

from buzz.api.proposals.services import accept_proposal, reject_proposal
from buzz.mcp.tools import write_tool


class ProposalArguments(ToolArguments):
	proposal: str = Field(min_length=1, description="A proposal name from list_event_proposals")


ACCEPT_PROPOSAL = write_tool(
	name="accept_proposal",
	description="Accept a talk proposal and add the talk to the event's programme.",
	arguments=ProposalArguments,
	handler=accept_proposal,
)

REJECT_PROPOSAL = write_tool(
	name="reject_proposal",
	description=(
		"Reject a talk proposal. An accepted proposal cannot be rejected. Confirm with the user first."
	),
	arguments=ProposalArguments,
	handler=reject_proposal,
	destructive=True,
	idempotent=True,
)

PROPOSAL_WRITE_TOOLS = (ACCEPT_PROPOSAL, REJECT_PROPOSAL)
