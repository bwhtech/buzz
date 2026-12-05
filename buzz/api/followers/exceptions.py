from frappe import _lt

from buzz.api.exceptions import BuzzAPIError, NotPermitted, ResourceNotFound


class FollowLoginRequired(NotPermitted):
	title = _lt("Sign In Required")
	message = _lt("Sign in to follow communities.")


class NotFollowable(BuzzAPIError):
	title = _lt("Cannot Follow")
	message = _lt("Only published communities can be followed.")


class NotFollowing(ResourceNotFound):
	title = _lt("Not Following")
	message = _lt("You do not follow this community.")


class InvalidPreference(BuzzAPIError):
	title = _lt("Invalid Preference")
	message = _lt("{value} is not a valid choice. Choose Enabled, Disabled or leave it blank.")


class InvalidFollowerStatus(BuzzAPIError):
	title = _lt("Invalid Filter")
	message = _lt("{value} is not a follower status. Choose all, active or muted.")


class CannotViewFollowers(NotPermitted):
	message = _lt("You cannot see this community's followers.")
