from typing import Any

from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory

from buzz.events.doctype.community_follower.community_follower import CommunityFollower


class CommunityFollowerFactory(BaseFactory[CommunityFollower]):
	"""A follower of a new published community unless told otherwise. Pass `user`."""

	doctype = "Community Follower"

	@property
	def default_attributes(self) -> dict[str, Any]:
		from buzz.tests.factories import BuzzTeamFactory

		team = self.overrides.get("team") or BuzzTeamFactory.create_owned_by(None, "community").name
		return {"team": team}
