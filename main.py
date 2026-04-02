#!/usr/bin/env python3
"""
KBO 크롤링 API 서버 - port 5061
Flutter 어드민에서 호출하면 즉시 크롤링 실행 후 결과 반환
"""
import json, datetime, gzip, urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
import firebase_admin
from firebase_admin import credentials, firestore

# Firebase 초기화 (환경변수 FIREBASE_CRED_JSON 또는 파일 경로)
import os, base64
if not firebase_admin._apps:
    cred_json = os.environ.get('FIREBASE_CRED_JSON')
    cred_path = os.environ.get('FIREBASE_CRED_PATH', '/opt/flutter/firebase-admin-sdk.json')
    if cred_json:
        import tempfile
        # base64 인코딩 여부 자동 감지
        try:
            decoded = base64.b64decode(cred_json).decode('utf-8')
            json.loads(decoded)  # 유효한 JSON인지 확인
            cred_json = decoded
        except Exception:
            pass  # base64가 아니면 그대로 사용
        tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
        tmp.write(cred_json)
        tmp.close()
        cred = credentials.Certificate(tmp.name)
    else:
        cred = credentials.Certificate(cred_path)
    firebase_admin.initialize_app(cred)
db = firestore.client()
KST = datetime.timezone(datetime.timedelta(hours=9))

NAVER_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Accept-Encoding': 'gzip, deflate',
    'Referer': 'https://sports.news.naver.com/kbaseball/record/index.nhn',
    'X-Sports-Backend': 'kotlin',
}

def fetch_json(url):
    req = urllib.request.Request(url, headers=NAVER_HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
        enc = r.headers.get('Content-Encoding', '')
        data = gzip.decompress(raw) if 'gzip' in enc else raw
    return json.loads(data.decode('utf-8'))

def crawl_teams():
    year = datetime.datetime.now(KST).year
    url = f'https://api-gw.sports.naver.com/statistics/categories/kbo/seasons/{year}/teams?teamType=ALL&page=1&pageSize=20'
    d = fetch_json(url)
    teams = d.get('result', {}).get('seasonTeamStats', [])
    now = datetime.datetime.now(KST)
    today = now.strftime('%Y-%m-%d')
    rows = [{'rank': t.get('ranking'), 'teamCode': t.get('teamId'),
             'teamName': t.get('teamName') or t.get('teamShortName'),
             'teamImageUrl': t.get('teamImageUrl'),
             'games': t.get('gameCount'), 'wins': t.get('winGameCount'),
             'draws': t.get('drawnGameCount'), 'losses': t.get('loseGameCount'),
             'winRate': t.get('wra'), 'gb': t.get('gameBehind'),
             'streak': t.get('continuousGameResult'), 'recent10': t.get('lastFiveGames')} for t in teams]
    db.collection('kbo_standings').document(today).set({
        'date': today, 'year': now.year, 'month': now.month, 'day': now.day,
        'teams': rows, 'source': 'naver_api', 'crawledAt': firestore.SERVER_TIMESTAMP,
    })
    return {'teams': len(rows), 'date': today}

def crawl_hitters():
    year = datetime.datetime.now(KST).year
    url = f'https://api-gw.sports.naver.com/statistics/categories/kbo/seasons/{year}/players?playerType=HITTER&page=1&pageSize=50&sortType=HRA'
    d = fetch_json(url)
    players = d.get('result', {}).get('seasonPlayerStats', [])
    col = db.collection('kbo_hitters')
    for doc in col.stream(): doc.reference.delete()
    batch = db.batch()
    for i, p in enumerate(players):
        rk = p.get('ranking') or i+1
        batch.set(col.document(f'rank_{rk:03d}'), {
            'ranking': rk, 'playerId': p.get('playerId'),
            'playerName': p.get('playerName'), 'playerImageUrl': p.get('playerImageUrl'),
            'teamId': p.get('teamId'), 'teamName': p.get('teamName'),
            'teamShortName': p.get('teamShortName'), 'teamImageUrl': p.get('teamImageUrl'),
            'seasonId': p.get('seasonId'), 'avg': round(p.get('hitterHra') or 0, 4),
            'games': p.get('hitterGameCount'), 'hits': p.get('hitterHit'),
            'homeRuns': p.get('hitterHr'), 'rbi': p.get('hitterRbi'),
            'runs': p.get('hitterRun'), 'doubles': p.get('hitterH2'),
            'triples': p.get('hitterH3'), 'atBats': p.get('hitterAb'),
            'walks': p.get('hitterBb'), 'strikeouts': p.get('hitterKk'),
            'obp': round(p.get('hitterObp') or 0, 4),
            'slg': round(p.get('hitterSlg') or 0, 4),
            'ops': round(p.get('hitterOps') or 0, 4),
            'wpa': p.get('hitterWpa'), 'war': p.get('hitterWar'),
            'isQualified': p.get('isQualified', False),
            'isKoreanPlayer': p.get('isKoreanPlayer', True),
            'crawledAt': firestore.SERVER_TIMESTAMP,
        })
        if (i+1) % 400 == 0: batch.commit(); batch = db.batch()
    batch.commit()
    return {'hitters': len(players)}

def crawl_pitchers():
    year = datetime.datetime.now(KST).year
    url = f'https://api-gw.sports.naver.com/statistics/categories/kbo/seasons/{year}/players?playerType=PITCHER&page=1&pageSize=50&sortType=ERA'
    d = fetch_json(url)
    players = d.get('result', {}).get('seasonPlayerStats', [])
    col = db.collection('kbo_pitchers')
    for doc in col.stream(): doc.reference.delete()
    batch = db.batch()
    for i, p in enumerate(players):
        rk = p.get('ranking') or i+1
        batch.set(col.document(f'rank_{rk:03d}'), {
            'ranking': rk, 'playerId': p.get('playerId'),
            'playerName': p.get('playerName'), 'playerImageUrl': p.get('playerImageUrl'),
            'teamId': p.get('teamId'), 'teamName': p.get('teamName'),
            'teamShortName': p.get('teamShortName'), 'teamImageUrl': p.get('teamImageUrl'),
            'seasonId': p.get('seasonId'), 'era': round(p.get('pitcherEra') or 0, 2),
            'wins': p.get('pitcherWin'), 'losses': p.get('pitcherLose'),
            'saves': p.get('pitcherSave'), 'holds': p.get('pitcherHold'),
            'games': p.get('pitcherGameCount'), 'innings': p.get('pitcherInning'),
            'strikeouts': p.get('pitcherKk'), 'hits': p.get('pitcherHit'),
            'walks': p.get('pitcherBb'), 'homeRuns': p.get('pitcherHr'),
            'whip': round(p.get('pitcherWhip') or 0, 2),
            'isQualified': p.get('isQualified', False),
            'crawledAt': firestore.SERVER_TIMESTAMP,
        })
        if (i+1) % 400 == 0: batch.commit(); batch = db.batch()
    batch.commit()
    return {'pitchers': len(players)}

class CrawlHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        now = datetime.datetime.now(KST).strftime('%H:%M:%S')
        print(f'[{now}] {fmt % args}')

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_GET(self):
        if self.path in ('/health', '/ping', '/'):
            self._json({'status': 'ok', 'time': datetime.datetime.now(KST).isoformat()})
        elif self.path.startswith('/crawl/'):
            crawl_type = self.path.split('/')[-1]
            self._run_crawl(crawl_type)
        else:
            self._json({'error': 'not found'}, 404)

    def _run_crawl(self, crawl_type):
        try:
            if crawl_type == 'team':
                result = crawl_teams()
            elif crawl_type == 'hitter':
                result = crawl_hitters()
            elif crawl_type == 'pitcher':
                result = crawl_pitchers()
            elif crawl_type == 'all':
                result = {}
                result.update(crawl_teams())
                result.update(crawl_hitters())
                result.update(crawl_pitchers())
            else:
                self._json({'error': f'unknown type: {crawl_type}'}, 400)
                return
            self._json({'status': 'ok', 'result': result})
        except Exception as e:
            self._json({'status': 'error', 'error': str(e)}, 500)

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self._cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 5061))
    print(f'KBO 크롤링 API 서버 시작: http://0.0.0.0:{port}')
    print(f'  GET /health         - 상태 확인')
    print(f'  GET /crawl/team     - 팀 순위 크롤링')
    print(f'  GET /crawl/hitter   - 타자 순위 크롤링')
    print(f'  GET /crawl/pitcher  - 투수 순위 크롤링')
    print(f'  GET /crawl/all      - 전체 크롤링')
    HTTPServer(('0.0.0.0', port), CrawlHandler).serve_forever()
