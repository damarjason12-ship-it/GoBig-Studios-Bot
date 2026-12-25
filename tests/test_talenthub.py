import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from talenthub import (
    APPLICATION_TYPES,
    ApplicationReviewView,
    ApplicationSelectView,
    ETERNAL_GUILD_ID,
    ETERNAL_PING_ROLES,
    ETERNAL_TEAM_ROLE,
    EternalRoleSelectView,
    OAuthJoinFlow,
    OPEN_POSITIONS,
    TALENTHUB_GUILD_ID,
    TalentHubManager,
)


class TalentHubConfigurationTests(unittest.TestCase):
    def test_application_menu_has_four_two_page_forms(self) -> None:
        self.assertEqual(
            {application.key for application in APPLICATION_TYPES},
            {"developer", "scout", "lead_scout", "producer"},
        )
        for application in APPLICATION_TYPES:
            self.assertEqual(len(application.questions), 8)
            self.assertEqual(len({question[0] for question in application.questions}), 8)

    def test_persistent_application_views_have_stable_custom_ids(self) -> None:
        manager = TalentHubManager(bot=object())
        self.assertTrue(ApplicationSelectView(manager).is_persistent())
        self.assertTrue(ApplicationReviewView(manager).is_persistent())
        self.assertTrue(EternalRoleSelectView().is_persistent())

    def test_server_features_are_scoped_to_the_configured_guilds(self) -> None:
        self.assertEqual(TALENTHUB_GUILD_ID, 1556737624956211280)
        self.assertEqual(ETERNAL_GUILD_ID, 1586097007116943423)

    def test_open_positions_cover_the_application_roles(self) -> None:
        position_text = " ".join(
            f"{title} {description}" for title, description in OPEN_POSITIONS
        ).lower()
        for position in ("scout", "lead scout", "developer", "producer"):
            self.assertIn(position, position_text)

    def test_oauth_url_requests_consent_and_tracks_single_use_state(self) -> None:
        env = {
            "DISCORD_CLIENT_ID": "123456",
            "DISCORD_CLIENT_SECRET": "client-secret",
            "DISCORD_REDIRECT_URI": "https://bot.example/oauth/callback",
        }
        with patch.dict("os.environ", env):
            manager = TalentHubManager(bot=object())
            first_url = manager.create_oauth_url(42, 100)
            second_url = manager.create_oauth_url(43, 101)

        parsed = urlparse(first_url)
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.hostname, "discord.com")
        self.assertEqual(query["client_id"], ["123456"])
        self.assertEqual(query["redirect_uri"], [env["DISCORD_REDIRECT_URI"]])
        self.assertEqual(query["scope"], ["identify guilds.join"])
        self.assertNotEqual(query["state"], parse_qs(urlparse(second_url).query)["state"])
        self.assertEqual(len(manager.oauth.pending_states), 2)

    def test_eternal_team_and_opt_in_roles_are_explicit(self) -> None:
        self.assertEqual(ETERNAL_TEAM_ROLE, "GoBig Team")
        self.assertIn("Scripter", ETERNAL_PING_ROLES)
        self.assertIn("Full Stack AI Developer", ETERNAL_PING_ROLES)
        self.assertIn("GFX", ETERNAL_PING_ROLES)
        self.assertIn("VFX", ETERNAL_PING_ROLES)
        self.assertIn("Live Ops Producer", ETERNAL_PING_ROLES)


if __name__ == "__main__":
    unittest.main()
