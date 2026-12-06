from typing import Any

from faker import Faker
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory

from buzz.events.doctype.community_communication.community_communication import CommunityCommunication

_fake = Faker()


class CommunityCommunicationFactory(BaseFactory[CommunityCommunication]):
	"""A manual announcement scheduled a day out, so inserting it sends nothing."""

	doctype = "Community Communication"

	@property
	def default_attributes(self) -> dict[str, Any]:
		from frappe.utils import add_days, now_datetime

		from buzz.tests.factories import BuzzTeamFactory

		return {
			"team": self.overrides.get("team") or BuzzTeamFactory.create_owned_by(None, "community").name,
			"subject": _fake.sentence(),
			"message": f"<p>{_fake.paragraph()}</p>",
			"scheduled_at": add_days(now_datetime(), 1),
		}
