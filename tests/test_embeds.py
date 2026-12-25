import unittest

from embeds import build_discovery_embed


class DiscoveryEmbedTests(unittest.TestCase):
    def test_discovery_embed_includes_stats_links_and_ccu_graph(self) -> None:
        embed = build_discovery_embed(
            {
                "universe_id": 1234,
                "root_place_id": 5678,
                "name": "Example",
                "created_at": "2025-01-01T00:00:00Z",
                "updated_at": "2025-02-01T00:00:00Z",
                "score": 82,
                "sp_reward": 15,
                "playing": 600,
                "visits": 200000,
                "upvotes": 0,
                "downvotes": 0,
                "favorites": 12,
                "peak_ccu": 650,
                "first_ccu": 300,
                "prob_1k": 60,
                "discord_url": "https://discord.gg/example",
                "thumbnail_url": "https://example.test/thumbnail.png",
            },
            {
                "avg_7d": 450,
                "sampled_days": 4,
                "trend_pct": 20,
                "history": [{"ts": 1735689600, "ccu": 300}, {"ts": 1735776000, "ccu": 600}],
            },
            channel_type="rising-games",
        )

        self.assertIn("Universe ID", embed.description)
        self.assertEqual(embed.thumbnail.url, "https://example.test/thumbnail.png")
        self.assertIn("quickchart.io/chart", embed.image.url)
        self.assertIn("N/A", next(field.value for field in embed.fields if field.name == "👍 Ratings"))
        self.assertIn("600", next(field.value for field in embed.fields if field.name == "📊 Current Stats"))
        self.assertIn("rising-games", embed.footer.text)

    def test_ccu_threshold_is_reported_independently_of_visit_target(self) -> None:
        embed = build_discovery_embed(
            {
                "universe_id": 1234,
                "name": "High CCU",
                "playing": 6492,
                "visits": 5_085_674,
            },
            {},
        )

        signals = next(field.value for field in embed.fields if field.name == "Game Signals")
        self.assertIn("500+ CCU threshold: **Yes**", signals)
        self.assertIn("Under 250K visits: **No**", signals)
        self.assertIn("Combined target fit: **No**", signals)


if __name__ == "__main__":
    unittest.main()
