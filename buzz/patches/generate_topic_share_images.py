import frappe

from buzz.share_images.topic_image import enqueue_generate


def execute():
	for topic in frappe.get_all("Event Topic", filters={"is_published": 1}, pluck="name"):
		enqueue_generate(topic)
