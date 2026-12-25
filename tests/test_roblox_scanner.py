import unittest

from roblox_scanner import RobloxScanner, extract_discord_url


class RobloxScannerTests(unittest.IsolatedAsyncioTestCase):
    def test_extract_discord_invites_from_supported_formats(self) -> None:
        self.assertEqual(
            extract_discord_url("Join discord.gg/my-server!"),
            "https://discord.gg/my-server",
        )
        self.assertEqual(
            extract_discord_url("https://discord.com/invite/my-server"),
            "https://discord.gg/my-server",
        )
        self.assertEqual(
            extract_discord_url("https://discordapp.com/invite/my-server"),
            "https://discord.gg/my-server",
        )
        self.assertEqual(
            extract_discord_url("https://discord.gg/invite/my_server"),
            "https://discord.gg/my_server",
        )
        self.assertIsNone(extract_discord_url("No community link here"))

    async def test_discord_link_is_found_in_roblox_social_links(self) -> None:
        class StubScanner(RobloxScanner):
            async def _fetch_json(self, session, url, params=None):
                if url == "https://games.roblox.com/v1/games":
                    return {
                        "data": [
                            {
                                "id": 123,
                                "rootPlaceId": 456,
                                "name": "Example",
                                "description": "No invite in description",
                                "creator": {"name": "Creator", "type": "Group", "id": 789},
                            }
                        ]
                    }
                if url.endswith("/social-links"):
                    return {
                        "data": [
                            {
                                "type": "Discord",
                                "url": "https://discord.com/invite/community",
                            }
                        ]
                    }
                return {"data": []}

        games = await StubScanner().fetch_universe_details(object(), [123])

        self.assertEqual(games[0]["discord_url"], "https://discord.gg/community")


if __name__ == "__main__":
    unittest.main()
