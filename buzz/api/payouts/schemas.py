from buzz.api.schemas import APIResponse


class PayoutAccount(APIResponse):
	name: str
	gateway: str
	status: str
	# What the gateway still needs from the team, as it words them.
	requirements: list[dict]
