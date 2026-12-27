from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import refresh_registry
from record_archive import KST

from refresh_registry import CINEMA, extract, positive_headline


def video(title, description='', channel='critic'):
    return {'title': title, 'shortDescription': description, 'channelId': channel}


class RecommendationExtractionTests(unittest.TestCase):
    def test_reads_publisher_title_credit(self):
        details = video('감히 명작이라 부를 진짜 수작 [결말포함]',
                        '제목 : 제로 포커스 / Zero Focus, 2009년\n감독 : 이누도 잇신')
        self.assertEqual(extract(details), ['제로 포커스'])

    def test_reads_credit_despite_decorative_quotes_in_headline(self):
        details = video('🔥"무조건" 봐야하는 신작🔥 신의 구슬 몰아보기',
                        '오늘 전해드린 작품은 JTBC 드라마 [신의 구슬] 5~6화 내용입니다.')
        self.assertEqual(extract(details), ['신의 구슬'])

    def test_accepts_clear_review_title(self):
        details = video('파고들수록 더 재밌는 [와일드 호스 나인] 심층 리뷰')
        self.assertEqual(extract(details), ['와일드 호스 나인'])

    def test_disagreement_stays_unconfirmed(self):
        self.assertEqual(extract(video('강력 추천 《파묘》', '제목 : 검은 사제들')), [])

    def test_discussion_and_teasers_are_not_recommendations(self):
        for headline in ('[와일드 호스 나인] 심층 리뷰', '신작 예고편 《파묘》 강력 추천',
                         '《파묘》 뜨기 전 꼭 봐야 하는 영화',
                         '개봉 전 꼭 봐야 하는 《블랙 위도우》 영상'):
            with self.subTest(headline=headline):
                self.assertFalse(positive_headline(headline))

    def test_publisher_review_verdict(self):
        title = '[스포있는리뷰] 타이타닉 - 이 영화를 볼 때마다 눈물을 흘린다'
        self.assertEqual(extract(video(title, '0:00 오프닝\n2:47 총평: 명작은 명작이다')), ['타이타닉'])
        self.assertEqual(extract(video(title, '0:00 오프닝\n2:47 총평: 명작은 아니다')), [])
        self.assertEqual(extract(video(title, '0:00 오프닝\n2:47 다른 영화도 명작이다')), [])

    def test_cinema_hell_requires_show_context(self):
        headline = '무조건 봐야 할 신작! 《다음 소희》!'
        self.assertEqual(extract(video(headline, channel=CINEMA)), [])
        self.assertEqual(extract(video(headline, '시네마 지옥', CINEMA)), ['다음 소희'])


    def test_publishes_reviewed_seed_before_fetching(self):
        with TemporaryDirectory() as directory:
            app = Path(directory)
            seed = app / 'recommendations.txt'
            target = app / 'live.txt'
            channel_id = 'test-channel'
            (app / 'channels.json').write_text('{"테스트 채널": "test-channel"}', encoding='utf-8')
            day = datetime.now(KST).date()
            new_url = 'https://www.youtube.com/watch?v=aaaaaaaaaaa'
            old_url = 'https://www.youtube.com/watch?v=bbbbbbbbbbb'
            new = (day.isoformat(), channel_id, '테스트 채널', '새 작품', '시청처 미확인', new_url, '추천 근거', '', '-')
            old = (day.isoformat(), channel_id, '테스트 채널', '기존 작품', '시청처 미확인', old_url, '추천 근거', '', '-')
            channels = {'테스트 채널': channel_id}
            refresh_registry.save(seed, channels, [new], {}, day)
            refresh_registry.save(target, channels, [old], {}, day)

            def check_before_feed(_):
                records, _, _ = refresh_registry.load(target)
                self.assertIn((new_url, '새 작품'), records)
                self.assertIn((old_url, '기존 작품'), records)
                return []

            with patch.multiple(refresh_registry, APP=app, SEED=seed, TARGET=target, feed=check_before_feed):
                refresh_registry.refresh()


    def test_review_order_gives_each_channel_a_turn(self):
        pending = {
            'a1': ('a', 'first'), 'a2': ('a', 'second'), 'a3': ('a', 'third'),
            'b1': ('b', 'first'), 'c1': ('c', 'first'),
        }
        self.assertEqual(
            list(refresh_registry.review_order(pending, {'a1': 'day'}, 'day', ['a', 'b', 'c'])),
            ['a2', 'b1', 'c1', 'a3'],
        )

    def test_rate_limit_resumes_at_next_channel_and_keeps_coverage(self):
        with TemporaryDirectory() as directory:
            app = Path(directory)
            channels = {'첫 채널': 'a', '둘째 채널': 'b', '셋째 채널': 'c'}
            (app / 'channels.json').write_text(json.dumps(channels), encoding='utf-8')
            seed = app / 'recommendations.txt'
            target = app / 'live.txt'
            refresh_registry.save(seed, channels, [], {}, datetime.now(KST).date())
            attempts = []

            def feed(channel_id):
                attempts.append(channel_id)
                if channel_id == 'a':
                    raise HTTPError('https://www.youtube.com/', 429, 'rate limited', None, None)
                return []

            with patch.multiple(refresh_registry, APP=app, SEED=seed,
                                PUBLIC_INDEX=app / 'index.txt', TARGET=target, feed=feed):
                refresh_registry.refresh()
                refresh_registry.refresh()
            self.assertEqual(attempts, ['a', 'b', 'c', 'a'])
            saved = json.loads(target.with_suffix('.state').read_text())
            self.assertEqual(set(saved['last_feed']), {'b', 'c'})
            self.assertEqual(saved['next_feed'], 1)
            self.assertIn('# 피드확인\tb\t', target.read_text())


if __name__ == '__main__':
    unittest.main()
