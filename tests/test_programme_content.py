import json
import re
import unittest

from api.knowledge_base import DEFAULT_PATH, KnowledgeBase


class ProgrammeContentTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        self.entries = self.kb.load()
        self.faculties = {e['id']: e for e in self.entries if e['subcategory'] == 'faculty_programmes'}

    def test_admissions_catalogue_has_32_unique_source_bound_programmes(self):
        source = json.loads((DEFAULT_PATH.parents[1] / 'knowledge_base/raw/programmes/programmes_admissions.json').read_text(encoding='utf-8'))
        normalize = lambda text: re.sub(r'[^a-z0-9]', '', text.lower())
        original = normalize(source['records'][0]['text'])
        names = [name for entry in self.faculties.values() for name in entry['listed_programmes']]
        self.assertEqual(len(names), 32)
        self.assertEqual(len(set(names)), 32)
        self.assertEqual(sorted(len(e['listed_programmes']) for e in self.faculties.values()), [6, 8, 9, 9])
        for name in names:
            with self.subTest(programme=name):
                self.assertIn(normalize(name), original)
        self.assertIn('Game Design', self.faculties['programmes_scc']['listed_programmes'])
        self.assertNotIn('Game Design', self.faculties['programmes_fst']['listed_programmes'])

    def test_each_named_programme_retrieves_its_faculty(self):
        for identifier, entry in self.faculties.items():
            for name in entry['listed_programmes']:
                with self.subTest(programme=name):
                    hits = self.kb.search('Does BNBU offer ' + name + '?', self.entries)
                    self.assertEqual(hits[0]['entry']['id'], identifier)
        self.assertEqual(self.kb.search('Which faculty offers Game Design?', self.entries)[0]['entry']['id'], 'programmes_scc')

    def test_homepage_only_listings_preserve_their_different_source_scope(self):
        for name, identifier in [('Applied Translation Studies', 'programmes_fhss'),
                                  ('Tourism, Hospitality and Event Management', 'programmes_scc')]:
            with self.subTest(programme=name):
                entry = self.kb.search('Does BNBU offer ' + name + '?', self.entries)[0]['entry']
                self.assertEqual(entry['id'], identifier)
                self.assertIn(name, entry['answer'])
                self.assertIn('admission-year availability', entry['answer'])
                self.assertNotIn(name, entry['listed_programmes'])
                self.assertTrue(entry['supporting_sources'])

    def test_handbook_is_referenced_without_invented_course_details(self):
        entry = self.kb.search('Where can I find BNBU undergraduate programme details?', self.entries)[0]['entry']
        self.assertIn('programme_handbook.htm', entry['answer'])
        self.assertIn('admission year', entry['answer'])
        self.assertIn('have not been extracted', entry['answer'])
        for query in ['What courses are required for Data Science?', 'What are the 2027 Finance entry requirements?']:
            with self.subTest(question=query):
                self.assertEqual(self.kb.search(query, self.entries), [])

    def test_broad_programme_queries_retrieve_catalogue_instead_of_changing_major(self):
        for query in ['undergraduate programme', 'undergraduate programmes', 'major', 'programmes']:
            with self.subTest(question=query):
                hits = self.kb.search(query, self.entries)
                self.assertEqual([hit['entry']['id'] for hit in hits], ['undergraduate_programmes_overview'])

    def test_programme_overview_uses_general_introduction_and_clickable_faculty_headings(self):
        entry = self.kb.search('What undergraduate programmes does BNBU offer?', self.entries)[0]['entry']
        answer = entry['answer']
        self.assertTrue(answer.startswith('BNBU offers 32 programmes under'))
        self.assertIn('All programmes are taught in English.', answer)
        self.assertNotIn('international', answer.lower())
        self.assertEqual(len(re.findall(r'^- .+ Programme$', answer, re.M)), 32)
        for site in ['https://fbm.bnbu.edu.cn/en/', 'https://scc.bnbu.edu.cn/en/',
                     'https://fhss.bnbu.edu.cn/en/', 'https://fst.bnbu.edu.cn/en/']:
            self.assertIn('](' + site + ')', answer)
        self.assertIn('programme_handbook.htm)', answer)
        self.assertEqual(entry['source_url'], 'https://admission.bnbu.edu.cn/ido/programmes_courses.htm')
        for faculty in self.faculties.values():
            self.assertNotIn('international', faculty['answer'].split('\n\n')[0].lower())

    def test_public_answers_do_not_expose_internal_record_labels(self):
        for entry in self.entries:
            with self.subTest(record=entry['id']):
                # Official URLs may legitimately contain FAQ.htm; user-facing
                # prose should not expose internal record/answer-mode labels.
                prose = re.sub(r'https?://[^\s)]+', '', entry['answer'])
                self.assertNotRegex(prose, r'(?i)\bFAQ\b|saved data|retrieved evidence')


if __name__ == '__main__':
    unittest.main()
