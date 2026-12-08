import json
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.agent_service import AgentService
from api.document_store import DocumentStore, INDEX_PATH, build_index


class DocumentRAGTests(unittest.TestCase):
    def setUp(self):
        self.store = DocumentStore()
        self.service = AgentService(document_store=self.store)

    def test_index_contains_source_bound_sections(self):
        index = self.store.load()
        self.assertEqual(len(index['documents']), 5)
        self.assertGreater(len(index['chunks']), 5)
        self.assertEqual(len({c['id'] for c in index['chunks']}), len(index['chunks']))
        for chunk in index['chunks']:
            content = json.loads((INDEX_PATH.parents[1] / chunk['content_file']).read_text(encoding='utf-8'))
            self.assertIn(chunk['text'], content['text'])
            self.assertEqual(content['source_sha256'], chunk['source_sha256'])

    def test_formal_knowledge_and_generation_evidence_are_english_only(self):
        index = self.store.load()
        self.assertEqual(index['language'], 'en')
        self.assertEqual(index['retrieval_method'], 'english_lexical')
        self.assertNotRegex(json.dumps(index, ensure_ascii=False), r'[\u3400-\u9fff]')
        self.assertNotRegex(json.dumps(self.service.knowledge_base.load(), ensure_ascii=False), r'[\u3400-\u9fff]')
        self.assertEqual(sum(d['content_origin'] == 'official_english' for d in index['documents']), 2)
        self.assertEqual(sum(d['content_origin'] == 'english_translation' for d in index['documents']), 3)
        self.assertTrue(all(chunk['language'] == 'en' for chunk in index['chunks']))
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}):
            with patch.object(self.service, '_generate', return_value='Supported English answer.') as generate:
                self.service.process_user_input('What scholarships are available?')
        self.assertNotRegex(json.dumps(generate.call_args.args[1], ensure_ascii=False), r'[\u3400-\u9fff]')
        # Raw originals still retain their Chinese text for checking the translation.
        raw = INDEX_PATH.parents[1] / index['documents'][0]['source_file']
        self.assertRegex(json.loads(raw.read_text(encoding='utf-8'))['text'], r'[\u3400-\u9fff]')

    def test_english_question_retrieves_eligibility_with_scope(self):
        hits = self.store.search("Can first-year students apply for the President's Honor Scholarship?")
        self.assertEqual(hits[0]['entry']['document_id'], 'sao_scholarship_7789')
        self.assertEqual(hits[0]['entry']['section'], 'II. Eligibility')
        self.assertIn('second, third, or fourth year', hits[0]['entry']['answer'])
        self.assertIn('Ineligibility', hits[0]['entry']['policy_context'])
        self.assertEqual(hits[0]['entry']['applicable_year'], '2025-2026')

    def test_award_name_alone_retrieves_a_balanced_overview(self):
        hits = self.store.search('first class scholarship')
        self.assertEqual([hit['entry']['section'] for hit in hits],
                         ['II. Eligibility', 'V. Award Amounts', 'IV. Application'])
        self.assertTrue(all(hit['entry']['document_id'] == 'sao_scholarship_7779' for hit in hits))

    def test_bare_president_keyword_returns_award_evidence(self):
        expected = self.store.search("President's Honor Award")
        self.assertTrue(expected)
        for question in ('president', ' President? ', "president's", 'PRESIDENT'):
            with self.subTest(question=question):
                hits = self.store.search(question)
                self.assertEqual([hit['entry']['id'] for hit in hits],
                                 [hit['entry']['id'] for hit in expected])
                with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}), \
                        patch.object(self.service, '_generate') as generate:
                    result = self.service.process_user_input(question)
                self.assertTrue(result['matched'])
                self.assertEqual(result['answer_mode'], 'document')
                self.assertNotIn('Do you mean', result['response'])
                self.assertIn('80,000', result['response'])
                self.assertTrue(all(source['document_id'] == 'sao_scholarship_7789'
                                    for source in result['sources']))
                generate.assert_not_called()

    def test_president_shorthand_generation_uses_the_award_question(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
                patch.object(self.service, '_generate', return_value='Award information.') as generate:
            result = self.service.process_user_input('president')
        self.assertEqual(result['answer_mode'], 'generated')
        self.assertEqual(generate.call_args.args[0], "President's Honor Award")
        self.assertTrue(generate.call_args.args[1])

    def test_president_person_questions_do_not_return_award_policies(self):
        for question in ("Who is BNBU's president?", 'Who is the president?',
                         'Who is the vice president?', 'presidential'):
            with self.subTest(question=question), patch.object(self.service, '_generate') as generate:
                self.assertEqual(self.store.search(question), [])
                result = self.service.process_user_input(question)
                self.assertFalse(result['matched'])
                self.assertEqual(result['sources'], [])
                generate.assert_not_called()

    def test_incomplete_scholarship_word_matches_the_same_policy(self):
        expected = self.store.search('first class scholarship')
        for question in ['first class scholarshi', 'first class scholarsh', 'First Class Scholorship']:
            with self.subTest(question=question):
                actual = self.store.search(question)
                self.assertEqual([hit['entry']['id'] for hit in actual], [hit['entry']['id'] for hit in expected])
                with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
                    result = self.service.process_user_input(question)
                self.assertTrue(result['matched'])
                self.assertIn('### [First Class Award and Second Class Award Regulations](https://sao.bnbu.edu.cn/info/1123/7779.htm)', result['response'])
                self.assertIn('RMB 6,000', result['response'])

    def test_unmatched_scholarship_questions_get_a_topic_link_without_invented_matches(self):
        from api.prompts import FALLBACK, SCHOLARSHIP_FALLBACK
        for question in ['What sports scholarships are available?', 'What is the First Class Scholarship amount in 2027?']:
            with self.subTest(question=question), patch.object(self.service, '_generate') as generate:
                result = self.service.process_user_input(question)
                self.assertFalse(result['matched'])
                self.assertEqual(result['response'], SCHOLARSHIP_FALLBACK)
                self.assertEqual(result['sources'], [])
                generate.assert_not_called()
        with patch.object(self.service, '_generate') as generate:
            result = self.service.process_user_input('What is the weather in London?')
            self.assertEqual(result['response'], FALLBACK)
            generate.assert_not_called()

    def test_repeated_chunks_keep_one_source_per_section(self):
        repeated = self.store.search('first class scholarship')[0]
        another = {**repeated, 'entry': {**repeated['entry'], 'id': repeated['entry']['id'] + '_copy'}}
        with patch.object(self.store, 'search', return_value=[repeated, another]), patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = self.service.process_user_input('first class scholarship')
        self.assertEqual(result['retrieval']['document_chunk_count'], 2)
        self.assertEqual(len(result['sources']), 1)

    def test_award_amount_application_and_unique_excerpts(self):
        hits = self.store.search("How much is the President's Honor Award?")
        self.assertIn('80,000', hits[0]['entry']['answer'])
        self.assertTrue(all(h['entry']['document_id'] == 'sao_scholarship_7789' for h in hits))
        keys = [(h['entry']['document_id'], h['entry']['section_key'], h['entry']['part']) for h in hits]
        self.assertEqual(len(keys), len(set(keys)))
        hits = self.store.search('Do I need to apply for the First Class Award?')
        self.assertIn('No application is required', hits[0]['entry']['answer'])

    def test_missing_topic_wrong_year_and_international_scope(self):
        for query in ('Where is the library?', 'What sports scholarships are available?',
                      "How much is the President's Honor Award in 2027?",
                      'What is the 2026-2027 President Honor Scholarship amount?'):
            self.assertEqual(self.store.search(query), [], query)
        self.assertEqual(self.store.search('What National Scholarship can international students apply for?'), [])

    def test_compound_evidence_is_available_without_generation(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}):
            with patch.object(self.service, '_generate', return_value='A supported English explanation.') as generate:
                result = self.service.process_user_input('What tuition fees and scholarships are available?')
        self.assertEqual(result['answer_mode'], 'composite')
        self.assertGreater(result['retrieval']['faq_count'], 0)
        self.assertGreater(result['retrieval']['document_chunk_count'], 0)
        generate.assert_not_called()
        self.assertEqual({e['evidence_type'] for e in result['sources']}, {'faq', 'document'})
        self.assertTrue(all('search_terms' not in e for e in result['sources']))
        self.assertTrue(all(e['source_url'] for e in result['sources']))

    def test_document_only_failure_does_not_return_chinese_as_english_answer(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}):
            with patch.object(self.service, '_generate', side_effect=TimeoutError):
                result = self.service.process_user_input('What scholarships are available?')
        self.assertTrue(result['matched'])
        self.assertEqual(result['answer_mode'], 'document')
        self.assertIn('published policies', result['response'])
        self.assertNotRegex(result['response'], r'[\u3400-\u9fff]')
        for hit in self.store.search('What scholarships are available?'):
            self.assertIn(hit['entry']['answer'], result['response'])
        self.assertTrue(all(source['evidence_type'] == 'document' for source in result['sources']))

    def test_policy_excerpts_work_with_generation_disabled_or_provider_failure(self):
        import io
        from urllib.error import HTTPError
        from api.document_store import sections
        for enabled, failure in [('false', None), ('true', TimeoutError()),
                                 ('true', ValueError('Model response was truncated.')),
                                 ('true', HTTPError('https://example.edu', 429, 'Busy', {}, io.BytesIO(b'{"error":{"code":"1305"}}')))]:
            with self.subTest(enabled=enabled, failure=type(failure).__name__):
                with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': enabled}):
                    with patch.object(self.service, '_generate', side_effect=failure) as generate:
                        result = self.service.process_user_input('first class scholarship')
                if enabled == 'false':
                    generate.assert_not_called()
                else:
                    generate.assert_called_once()
                answer = result['response']
                self.assertEqual(result['answer_mode'], 'document')
                self.assertIn('2025-2026', answer)
                self.assertIn('RMB 6,000', answer)
                self.assertIn('No application is required', answer)
                self.assertIn('second, third or fourth year', answer)
                self.assertIn('top 8%', answer)
                self.assertIn('3.00 or above', answer)
                self.assertIn('honor', answer)
                self.assertNotIn('complete answer is currently unavailable', answer)
                self.assertNotIn('1305', answer)
                self.assertNotRegex(answer, r'[\u3400-\u9fff]')
                hits = self.store.search('first class scholarship')
                for hit in hits:
                    self.assertIn(hit['entry']['answer'], answer)
                # The shared conditions and exact selected passages appear only once.
                for _, body, _ in sections(hits[0]['entry']['policy_context']):
                    if 'not an automatic entrance award' not in body:
                        self.assertEqual(answer.count(body), 1)
                self.assertEqual(len(result['sources']), 3)

    def test_mixed_failure_keeps_faq_answers_and_actual_policy_excerpts(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}):
            with patch.object(self.service, '_generate', side_effect=TimeoutError):
                result = self.service.process_user_input('What tuition fees and scholarships are available?')
        self.assertEqual(result['answer_mode'], 'composite')
        self.assertGreater(result['retrieval']['faq_count'], 0)
        self.assertGreater(result['retrieval']['document_chunk_count'], 0)
        self.assertIn('110,000', result['response'])
        scholarship_question = next(p['question'] for p in result['parts'] if p['topic'] == 'scholarships')
        for hit in self.store.search(scholarship_question):
            self.assertIn(hit['entry']['answer'], result['response'])

    def test_stale_index_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'index.json'
            data = self.store.load()
            data['documents'][0]['source_sha256'] = 'stale'
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Rebuild'):
                DocumentStore(path).load()

    def test_changed_english_content_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'index.json'
            data = self.store.load()
            data['documents'][0]['content_sha256'] = 'stale'
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'English content changed'):
                DocumentStore(path).load()

    def test_builder_requires_english_content_bound_to_current_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / 'knowledge_base/raw/source.json'
            content = root / 'knowledge_base/documents/source.en.json'
            raw.parent.mkdir(parents=True)
            content.parent.mkdir(parents=True)
            raw.write_text(json.dumps({'source_url': 'https://example.edu/policy', 'text': '\u4e2d\u6587'}), encoding='utf-8')
            original_hash = hashlib.sha256(raw.read_bytes()).hexdigest()
            document = {
                'id': 'test', 'source_file': 'knowledge_base/raw/source.json',
                'content_file': 'knowledge_base/documents/source.en.json', 'title_en': 'Test scholarship',
                'language': 'en', 'student_stage': 'mixed',
            }
            translated = {
                'id': 'test', 'source_file': document['source_file'], 'source_url': 'https://example.edu/policy',
                'language': 'en', 'content_origin': 'english_translation',
                'source_sha256': original_hash, 'text': '## I. Amount\nRMB 100 per year.',
            }
            config = root / 'config.json'
            config.write_text(json.dumps({'documents': [document]}), encoding='utf-8')
            content.write_text(json.dumps(translated), encoding='utf-8')
            with patch('api.document_store.ROOT', root):
                built = build_index(config, root / 'index.json')
                self.assertEqual(built['chunks'][0]['text'], 'RMB 100 per year.')
                translated['text'] = '\u4e2d\u6587'
                content.write_text(json.dumps(translated), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'Only English'):
                    build_index(config, root / 'index.json')
                translated['text'] = 'English content.'
                translated['source_sha256'] = 'old-source'
                content.write_text(json.dumps(translated), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'does not match its raw source'):
                    build_index(config, root / 'index.json')

    def test_api_reports_policy_sources_and_counts(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with patch('api.main.service', self.service), patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            with TestClient(app) as client:
                overview = client.get('/api/knowledge-base').json()
                self.assertEqual(overview['document_count'], 5)
                self.assertGreater(overview['document_chunk_count'], 0)
                response = client.post('/api/chat', json={'message': "How much is the President's Honor Award?"})
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data['answer_mode'], 'document')
                self.assertTrue(data['sources'][0]['section'])
                self.assertEqual(data['sources'][0]['document_id'], 'sao_scholarship_7789')


if __name__ == '__main__':
    unittest.main()
