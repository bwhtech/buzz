/**
 * What the server said, without the exception type frappe-ui puts in front of it
 * ("ValidationError: Coupon expired"). Anything not shaped "type: message" is returned
 * as it is.
 */
export function serverErrorMessage(error: unknown): string {
	const {
		message = "",
		type,
		messages,
	} = (error ?? {}) as {
		message?: string
		type?: string
		messages?: string[]
	}
	const first = messages?.find((entry) => typeof entry === "string" && entry.trim())
	if (first) return first
	const prefix = `${type}: `
	return type && message.startsWith(prefix) ? message.slice(prefix.length) : message
}
