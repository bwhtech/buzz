from dataclasses import dataclass
from urllib.parse import urlsplit

LOGO_DIR = "/assets/buzz/images/mcp_apps"
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class KnownApp:
	"""An AI app recognised by where it sends people back to, not by the name it gives itself."""

	name: str
	logo: str
	# Matched exactly, except one ending in "/", which matches anything under it.
	callbacks: tuple[str, ...]
	# A one-colour logo is drawn in the page's text colour, so it shows in both themes.
	single_color: bool = False

	def owns(self, redirect_uri: str) -> bool:
		return any(
			redirect_uri == callback or (callback.endswith("/") and redirect_uri.startswith(callback))
			for callback in self.callbacks
		)


KNOWN_APPS = (
	KnownApp(
		name="Claude",
		logo=f"{LOGO_DIR}/claude.svg",
		callbacks=("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback"),
	),
	KnownApp(
		name="ChatGPT",
		logo=f"{LOGO_DIR}/chatgpt.svg",
		callbacks=(
			"https://chatgpt.com/connector_platform_oauth_redirect",
			"https://chatgpt.com/connector/oauth/",
		),
		single_color=True,
	),
	KnownApp(
		name="Cursor",
		logo=f"{LOGO_DIR}/cursor.svg",
		callbacks=("https://www.cursor.com/agents/mcp/oauth/callback",),
	),
)


def describe_app(app_name: str, redirect_uri: str) -> dict:
	"""How the connect screen names the app: a known app's logo, or an unknown one's website."""
	host = urlsplit(redirect_uri).hostname or redirect_uri
	is_local = host in LOOPBACK_HOSTS
	proven = next((app for app in KNOWN_APPS if app.owns(redirect_uri)), None)
	# An app on the person's own computer has no address to check, so its name only picks a logo.
	known = proven or (app_named(app_name) if is_local else None)
	return {
		"name": proven.name if proven else app_name,
		"logo": known.logo if known else None,
		"single_color": bool(known and known.single_color),
		"is_proven": bool(proven),
		"site": None if proven or is_local else host,
	}


def app_named(app_name: str) -> KnownApp | None:
	return next((app for app in KNOWN_APPS if app_name.startswith(app.name)), None)
