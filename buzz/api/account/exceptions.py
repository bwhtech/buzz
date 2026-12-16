from frappe import _lt

from buzz.api.exceptions import BuzzAPIError


class UnknownLanguage(BuzzAPIError):
	title = _lt("Language Not Available")
	message = _lt("{language_code} is not one of the languages enabled for this site.")


class UnknownTimezone(BuzzAPIError):
	title = _lt("Timezone Not Available")
	message = _lt("{time_zone} is not a recognised timezone.")


class InvalidWhatsNewRelease(BuzzAPIError):
	title = _lt("Invalid Release")
	message = _lt("{release} is not a release date in YYYY-MM-DD form.")
