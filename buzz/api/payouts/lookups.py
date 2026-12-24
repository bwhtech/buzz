"""A public directory that names the bank behind an IFSC. It needs no key, and the payout form
works without it."""

import re

import requests
from frappe.utils.caching import redis_cache

from buzz.api.payouts.schemas import BankBranch

# Razorpay's open IFSC directory.
IFSC_URL = "https://ifsc.razorpay.com/{ifsc}"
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
