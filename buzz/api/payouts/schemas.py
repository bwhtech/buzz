from buzz.api.schemas import APIResponse


class PayoutGateway(APIResponse):
	name: str
	# What the team accepts when it submits its details.
	terms_url: str | None
	privacy_url: str | None
	# This site's own policy, for the consent to pass the details on.
	site_privacy_url: str | None


class PayoutAccount(APIResponse):
	name: str
	gateway: str
	# Incomplete and Approved are Buzz's own: see `buzz.payouts.payout_status`.
	status: str
	bank_name: str | None
	bank_account_last4: str | None
	# What the gateway still needs from the team, as it words them.
	requirements: list[dict]


class PayoutDetails(APIResponse):
	"""Read from the gateway for the Owner to check. A field it does not return is None."""

	legal_name: str | None
	contact_name: str | None
	email: str | None
	phone: str | None
	beneficiary_name: str | None
	ifsc_code: str | None
	bank_account_last4: str | None


class BankBranch(APIResponse):
	bank: str
	branch: str
