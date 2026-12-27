from buzz.api.events.schemas import EventExternalLink, MyEvent
from buzz.api.schemas import APIResponse


class TeamMember(APIResponse):
	user: str
	full_name: str | None
	email: str | None
	user_image: str | None
	team_role: str


class TeamOption(APIResponse):
	name: str
	team_name: str
	logo: str | None
	# Every team page header links to the public page while the team is published.
	slug: str | None
	is_published: bool
	accept_community_submissions: bool
	is_personal: bool
	short_description: str | None
	upcoming_event_count: int
	team_role: str
	# The settings list shows who is on each team, not only how many.
	members: list[TeamMember]
	feature_flags: dict[str, bool]


class InviteOutcome(APIResponse):
	email: str
	status: str
	# Only someone who already has a User has a name to show; a stranger is still an address.
	full_name: str | None = None


class TeamInviteDetails(APIResponse):
	"""What the invite page shows before the person answers."""

	team_name: str
	team_logo: str | None
	team_role: str
	inviter: str
	email: str
	needs_login: bool


class TeamInvite(APIResponse):
	email: str
	team_role: str


class TeamTaxDetails(APIResponse):
	legal_name: str | None
	tax_id: str | None
	billing_address: str | None


class TeamOverview(APIResponse):
	name: str
	team_name: str
	slug: str | None
	logo: str | None
	is_published: bool
	accept_community_submissions: bool
	# Absolute page URL while published; None otherwise.
	public_url: str | None
	short_description: str | None
	about: str | None
	# An uploaded share image, then the one Buzz drew; the page shows the first it has.
	meta_image: str | None
	og_image: str | None
	# What a shared link shows as its title and description
	share_title: str
	share_description: str
	links: list[EventExternalLink]
	my_role: str
	members: list[TeamMember]
	# Kept apart from members: these people cannot do anything on the team yet.
	invites: list[TeamInvite]
	# Every member reads them; only Owner/Admin can change them.
	tax_details: TeamTaxDetails


class TeamEvent(MyEvent):
	"""A calendar row: the team's own event, or one its community approved."""

	is_community_request: bool = False
	is_external: bool = False
	# Only an external event has one; a Buzz event lives at its route.
	event_url: str | None = None


class TeamEvents(APIResponse):
	upcoming: list[TeamEvent]
	past: list[TeamEvent]
