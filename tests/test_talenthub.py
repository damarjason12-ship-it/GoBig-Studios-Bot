import unittest

from talenthub import (
    APPLICATION_TYPES,
    ApplicationReviewView,
    ApplicationSelectView,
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

    def test_panels_are_scoped_to_the_requested_server(self) -> None:
        self.assertEqual(TALENTHUB_GUILD_ID, 1556737624956211280)


if __name__ == "__main__":
    unittest.main()
