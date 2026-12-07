from buzz.patches.email_buzz_activity import seed_email_type
from buzz.subscriptions import UPDATE_TYPE


def execute():
	seed_email_type(UPDATE_TYPE)
