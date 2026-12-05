"""Regression cases reported from the chatbox evaluation."""
import os
import unittest
from unittest.mock import patch

from api.agent_service import AgentService


FAQ_CASES = [
    ('How much is on-campus accommodation per year for a two-person, three-person and four-person room?',
     'mainland_accommodation_fees', ('6,400', '4,000', '3,500', 'per academic year', 'international-student')),
    ('How many undergraduate programmes does BNBU offer and which four faculties or schools offer them?',
     'undergraduate_programmes_overview', ('32', 'Faculty of Business and Management',
     'School of Culture and Creativity', 'Faculty of Humanities and Social Sciences', 'Faculty of Science and Technology')),
    ('Can a student change their major after enrolment at BNBU?',
     'changing_major', ('second semester', 'Approval', 'may not transfer')),
    ('How many student halls does BNBU have and how are they divided between Phase I and Phase II?',
     'student_hall_overview', ('12 student halls', '8 at Phase I', '4 at Phase II')),
    ('What room types and bed size are available in Phase I hostels?',
     'phase_one_room_facilities', ('two, three or four', '0.97 m by 1.92 m')),
    ('What major buildings and facilities are on the Phase I campus?',
     'campus_facilities_overview', ('9 teaching buildings', '15 dormitory buildings', 'construction overview')),
]
POLICY_CASES = [
    ("What is the President's Honor Award amount and how many recipients are there?",
     'sao_scholarship_7789', ('80,000', 'Number of awards: 10', '2025-2026')),
    ('What are the award amounts and eligibility criteria for the First Class Award and Second Class Award?',
     'sao_scholarship_7779', ('6,000', '3,000', 'top 8%', 'top 20%', '3.00', '2025-2026')),
]


class ReportedQueryTests(unittest.TestCase):
    def setUp(self):
        self.service = AgentService()

    def test_supported_faq_questions(self):
        for question, identifier, facts in FAQ_CASES:
            with self.subTest(question=question), patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
                result = self.service.process_user_input(question)
                self.assertEqual(result['answer_mode'], 'faq')
                self.assertEqual(result['sources'][0]['id'], identifier)
                for fact in facts:
                    self.assertIn(fact, result['response'])

    def test_policy_questions_include_amounts_and_conditions_without_generation(self):
        for question, identifier, facts in POLICY_CASES:
            for enabled in ('false', 'true'):
                with self.subTest(question=question, enabled=enabled), patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': enabled}):
                    with patch.object(self.service, '_generate', side_effect=TimeoutError):
                        result = self.service.process_user_input(question)
                self.assertEqual(result['answer_mode'], 'document')
                self.assertTrue(all(source['document_id'] == identifier for source in result['sources']))
                for fact in facts:
                    self.assertIn(fact, result['response'])

    def test_missing_knowledge_still_falls_back(self):
        for question in ('What does the 2027 International Freshman Scholarship cover?',
                         'How much is the international student insurance fee?'):
            with self.subTest(question=question), patch.object(self.service, '_generate') as generate:
                result = self.service.process_user_input(question)
                self.assertFalse(result['matched'])
                self.assertEqual(result['answer_mode'], 'fallback')
                self.assertEqual(result['sources'], [])
                generate.assert_not_called()


if __name__ == '__main__':
    unittest.main()
