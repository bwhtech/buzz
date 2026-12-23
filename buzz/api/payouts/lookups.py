"""Public directories that fill in parts of the payout form. Neither needs a key, and the form
works without them: an answer that is missing or late leaves the field to the organizer."""

import re

import requests
from frappe.utils.caching import redis_cache

from buzz.api.payouts.schemas import BankBranch, PinCodeArea

# Razorpay's open IFSC directory, and India Post's PIN codes.
IFSC_URL = "https://ifsc.razorpay.com/{ifsc}"
PIN_CODE_URL = "https://api.postalpincode.in/pincode/{pin_code}"
REQUEST_TIMEOUT_SECONDS = 5
CACHE_SECONDS = 24 * 60 * 60


def find_bank_branch(ifsc: str) -> BankBranch | None:
	# Matched in full before it goes into a URL.
	if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc):
		return None
	branch = fetch(IFSC_URL.format(ifsc=ifsc))
	if not isinstance(branch, dict) or not branch.get("BANK"):
		return None
	return BankBranch(bank=branch["BANK"], branch=branch.get("BRANCH") or "")


def find_pin_code_area(pin_code: str) -> PinCodeArea | None:
	if not re.fullmatch(r"[1-9][0-9]{5}", pin_code):
		return None
	answer = fetch(PIN_CODE_URL.format(pin_code=pin_code))
	try:
		office = answer[0]["PostOffice"][0]
		return PinCodeArea(city=office["District"], state=office["State"])
	except (KeyError, IndexError, TypeError, ValueError):
		return None


def fetch(url: str):
	try:
		return fetch_json(url)
	except (requests.RequestException, ValueError):
		return None


# An error leaves nothing in the cache, so the next try asks again.
@redis_cache(ttl=CACHE_SECONDS)
def fetch_json(url: str):
	response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
	response.raise_for_status()
	return response.json()
