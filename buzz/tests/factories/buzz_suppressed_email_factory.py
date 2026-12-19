from typing import Any

from faker import Faker
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory

from buzz.events.doctype.buzz_suppressed_email.buzz_suppressed_email import BuzzSuppressedEmail

_fake = Faker()


class BuzzSuppressedEmailFactory(BaseFactory[BuzzSuppressedEmail]):
	"""A suppressed email address (hard bounce, complaint, or manual block)."""

	doctype = "Buzz Suppressed Email"

	@property
	def default_attributes(self) -> dict[str, Any]:
		return {
			"email": _fake.unique.email(),
			"reason": "Hard Bounce",
			"source": "Manual",
		}
