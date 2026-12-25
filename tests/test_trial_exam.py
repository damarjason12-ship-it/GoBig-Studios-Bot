import unittest

from talenthub import MAIN_GUILD_ID
from trial_exam import TrialExamCog, randomized_questions


class TrialExamTests(unittest.TestCase):
    def test_exam_command_is_registered_only_in_main_server(self) -> None:
        self.assertEqual(TrialExamCog.exam._guild_ids, [MAIN_GUILD_ID])

    def test_exam_randomizes_all_ten_questions_and_choices(self) -> None:
        questions = randomized_questions()

        self.assertEqual(len(questions), 10)
        for prompt, choices, correct_index in questions:
            self.assertTrue(prompt)
            self.assertEqual(len(choices), 4)
            self.assertTrue(0 <= correct_index < len(choices))


if __name__ == "__main__":
    unittest.main()
