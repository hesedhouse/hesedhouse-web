# 지원사업 네비게이터 2단계: 지금 접수 중인 실제 공고를 모아 public/support/2027/live.json 으로 쓴다.
#   출처 1) 기업마당 지원사업정보 API(중앙부처·지자체·진흥원 공고, 마감 전 전부)  — 키: 환경변수 BIZINFO_KEY
#   출처 2) K-Startup 공고 API(공공데이터포털 15125364, 창업진흥원) — 키: 환경변수 DATA_GO_KR_KEY (활용신청 뒤에만 됨; 없으면 건너뜀)
#   통합공고 522건(data.json)과 제목으로 맞춰 match 에 통합공고 id 를 넣는다.
# 사용: python scripts/fetch_live_notices.py [out.json] [data.json]   (키가 없으면 이 PC의 헤세드OS DB 에서 읽는다)
import os, sys, json, re, datetime, urllib.request, urllib.parse, html

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'public', 'support', '2027', 'live.json')
DATA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', 'public', 'support', '2027', 'data.json')
REGIONS = ['서울', '부산', '대구', '인천', '전남광주', '대전', '울산', '세종', '경기', '강원', '충북', '충남', '전북', '경북', '경남', '제주']
REGION_NORM = {'전남광주': '전남 광주', '광주': '전남 광주', '전남': '전남 광주'}
TODAY = datetime.date.today()


def keys():
    bk, nk = os.environ.get('BIZINFO_KEY', '').strip(), os.environ.get('DATA_GO_KR_KEY', '').strip()
    if not (bk and nk):
        try:   # 이 PC(헤세드OS)에서 돌 때만: OS 가 쓰는 키를 그대로 쓴다. 저장소에는 절대 넣지 않는다.
            import sqlite3
            db = os.environ.get('HESEDOS_DB', r'C:\AI\Hesed\20_projects\hesed-os\webapp\data\hesedos.db')
            if os.path.exists(db):
                c = sqlite3.connect(db)
                cfg = json.loads(c.execute("select config_json from integration where company_id=1 and kind='bids'").fetchone()[0])
                bk = bk or cfg.get('bizinfo_key', ''); nk = nk or cfg.get('nara_key', '')
        except Exception as e:
            print('OS 키 읽기 실패:', e)
    if nk and '%' in nk: nk = urllib.parse.unquote(nk)
    return bk, nk


def get(url, params, timeout=40):
    q = urllib.parse.urlencode(params, safe='[]:')
    req = urllib.request.Request(url + '?' + q, headers={'User-Agent': 'HESED-support-navigator'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def dt(s):
    m = re.search(r'(\d{4})\D?(\d{2})\D?(\d{2})', str(s or ''))
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else ''


def norm(s):
    s = re.sub(r'\[[^\]]*\]|\([^)]*\)|「|」|『|』|"|“|”', ' ', str(s or ''))
    s = re.sub(r'20\d\d\s*년도?|제?\d+\s*차|제?\d+\s*회|상반기|하반기|모집\s*공고문?|참여기업|참가기업|창업기업|입주기업|지원기업|신청|안내|공고|모집|참여자|참가자|\(안\)', ' ', s)
    return re.sub(r'[^0-9A-Za-z가-힣]+', ' ', s).strip().lower()


GENERIC = {'지원사업', '지원', '사업', '기업', '창업', '창업기업', '모집', '공고', '참여', '프로그램', '운영', '육성', '활성화', '추진', '계획', '시행',
           '중소기업', '소상공인', '스타트업', '벤처', '벤처기업', '지역', '전국', '통합', '신규', '선정', '수요조사', '접수', '연장', '재공고', '추가', '변경', '수정', '마케팅', '자금', '융자', '계획', '참가', '참여기업', '입주', '입주기업', '참가기업', '안내', '설명회', '수요', '조사', '경기', '경기도', '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주'}


def toks(s):
    return {t for t in norm(s).split() if len(t) >= 2 and t not in GENERIC and not re.fullmatch(r'\d+', t)}


# ── 기업마당 ──
def fetch_bizinfo(key):
    out = []
    body = get('https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do', {'crtfcKey': key, 'dataType': 'json', 'searchCnt': 2000})
    data = json.loads(body)
    if isinstance(data, dict) and data.get('reqErr'): raise RuntimeError('기업마당 오류: ' + str(data['reqErr']))
    arr = data.get('jsonArray') if isinstance(data, dict) else data
    for it in arr or []:
        pid = str(it.get('pblancId') or '').strip()
        if not pid: continue
        span = str(it.get('reqstBeginEndDe') or '')
        dates = re.findall(r'\d{4}\D?\d{2}\D?\d{2}', span)
        begin, end = (dt(dates[0]) if dates else ''), (dt(dates[-1]) if len(dates) >= 2 else '')
        if end and end < TODAY.isoformat(): continue
        if not end and not span.strip(): span = ''
        tags = [t.strip() for t in str(it.get('hashtags') or it.get('hashTags') or '').split(',') if t.strip()]
        regs = [REGION_NORM.get(t, t) for t in tags if t in REGIONS or t in REGION_NORM]
        regs = sorted(set(regs))
        if len(regs) >= 14: regs = ['전국']
        title = html.unescape(str(it.get('pblancNm') or '').strip())
        url = str(it.get('pblancUrl') or '').strip()
        if url.startswith('/'): url = 'https://www.bizinfo.go.kr' + url
        if not url: url = 'https://www.bizinfo.go.kr/sii/siia/selectSIIA200Detail.do?pblancId=' + pid
        summary = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(it.get('bsnsSumryCn') or '')))).strip()
        out.append(dict(id='biz:' + pid, src='기업마당', title=title, agency=str(it.get('jrsdInsttNm') or '').strip(), runner=str(it.get('excInsttNm') or '').strip(),
                        regions=regs or ['전국'], field=str(it.get('pldirSportRealmLclasCodeNm') or '').strip(), field2=str(it.get('pldirSportRealmMlsfcCodeNm') or '').strip(),
                        target=str(it.get('trgetNm') or '').strip(), begin=begin, end=end, span=span.strip(), url=url, apply=str(it.get('rceptEngnHmpgUrl') or '').strip(),
                        posted=dt(it.get('creatPnttm')), summary=summary[:110], tags=[t for t in tags if t not in REGIONS and len(t) <= 12][:4]))
    return out


# ── K-Startup ──
def fetch_kstartup(key):
    out = []; page = 1
    while page <= 10:
        body = get('https://apis.data.go.kr/B552735/kisedKstartupService02/getAnnouncementInformation02',
                   {'serviceKey': key, 'page': page, 'perPage': 100, 'returnType': 'json', 'cond[rcrt_prgs_yn::EQ]': 'Y'})
        if '<OpenAPI_ServiceResponse>' in body or body.strip().startswith('<'):
            raise RuntimeError('K-Startup 응답이 XML 오류: ' + re.sub(r'\s+', ' ', body)[:200])
        d = json.loads(body)
        if 'OpenAPI_ServiceResponse' in d:
            raise RuntimeError('K-Startup 오류: ' + json.dumps(d['OpenAPI_ServiceResponse'].get('cmmMsgHeader'), ensure_ascii=False))
        rows = d.get('data') or []
        for it in rows:
            g = lambda *ks: next((str(it[k]).strip() for k in ks if it.get(k) not in (None, '')), '')
            end = dt(g('pbanc_rcpt_end_dt')); begin = dt(g('pbanc_rcpt_bgng_dt'))
            if end and end < TODAY.isoformat(): continue
            pid = g('pbanc_sn', 'pbanc_no', 'id') or re.sub(r'\W', '', g('biz_pbanc_nm'))[:40]
            url = ('https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn=' + g('pbanc_sn')) if g('pbanc_sn').isdigit() else (g('detl_pg_url', 'pbanc_url') or 'https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do')
            guide = g('biz_gdnc_url'); guide = ('https://' + guide if guide and not guide.startswith('http') else guide)
            reg = g('supt_regin') or '전국'
            regs = ['전국'] if '전국' in reg else sorted({REGION_NORM.get(r, r) for r in REGIONS if r in reg} or {reg[:10]})
            out.append(dict(id='ks:' + pid, src='K-Startup', title=g('biz_pbanc_nm', 'intg_pbanc_biz_nm'), agency=g('pbanc_ntrp_nm', 'sprv_inst'), runner=g('biz_prch_dprt_nm'),
                            regions=regs, field=g('supt_biz_clsfc'), field2='', target=g('aply_trgt'), begin=begin, end=end, span=(begin + ' ~ ' + end).strip(' ~'),
                            url=url, apply=g('aply_mthd_onli_rcpt_istc') or guide, posted=dt(g('pbanc_rcpt_bgng_dt')), summary=(g('support_ctnt') or g('aply_trgt_ctnt')).replace('\r', ' ').replace('\n', ' ')[:160],
                            tags=[t for t in [g('biz_enyy'), g('biz_trgt_age'), g('intg_pbanc_biz_nm')] if t][:6], raw_keys=sorted(it.keys()) if page == 1 and not out else None))
        if len(rows) < 100: break
        page += 1
    return out


# ── 통합공고와 맞추기 ──
def match_all(live, items):
    idx = []
    for d in items:
        for name in {d['title'], d.get('program') or ''}:
            if name: idx.append((d['id'], toks(name), norm(name), d.get('level'), d.get('sido') or ''))
    NOT_FOR_FIRMS = re.compile(r'주관기관|운영기관|운영사|전담기관|수행기관|추천\s*공고|제안\s*모집|수요조사|협력기관|심사위원|평가위원|멘토\s*모집|강사\s*모집|기관\s*모집')   # 기업이 아니라 기관·사람을 뽑는 공고는 통합공고 사업과 맞추지 않음
    for L in live:
        lt, ln = toks(L['title']), norm(L['title'])
        hits = []
        if NOT_FOR_FIRMS.search(L['title']): L['match'] = []; continue
        for pid, pt, pn, level, sido in idx:
            if not pt: continue
            if level == 'local' and not (sido in L['regions'] or ('전국' in L['regions'] and sido == '전국')): continue   # 지방 사업은 같은 시·도 공고만
            if level == 'central' and '전국' not in L['regions']: continue
            if pn and len(pn) >= 6 and (pn in ln or (ln and len(ln) >= 6 and ln in pn)): hits.append((pid, 1.0)); continue
            inter = lt & pt; score = len(inter) / max(1, min(len(lt), len(pt)))
            if len(inter) >= 2 and score >= 0.67 and any(len(x) >= 3 for x in inter): hits.append((pid, round(score, 2)))
        best = {}
        for pid, sc in hits: best[pid] = max(best.get(pid, 0), sc)
        L['match'] = [pid for pid, sc in sorted(best.items(), key=lambda x: -x[1])[:3]]
    return live


def main():
    bk, nk = keys()
    items = json.load(open(DATA, encoding='utf-8'))['items']
    live = []; errors = []
    if bk:
        try: live += fetch_bizinfo(bk); print('기업마당', len(live))
        except Exception as e: errors.append('bizinfo: ' + str(e)[:200]); print(errors[-1])
    else: errors.append('bizinfo: 키 없음')
    if nk:
        try:
            ks = fetch_kstartup(nk); print('K-Startup', len(ks))
            if ks and ks[0].get('raw_keys'): print('K-Startup 응답 필드:', ks[0]['raw_keys'])
            for k in ks: k.pop('raw_keys', None)
            seen = {norm(x['title']) for x in live}
            live += [k for k in ks if norm(k['title']) not in seen]
        except Exception as e: errors.append('kstartup: ' + str(e)[:200]); print(errors[-1])
    else: errors.append('kstartup: 키 없음')
    if not live:
        print('가져온 공고가 없어 live.json 을 덮어쓰지 않습니다:', errors); sys.exit(1)   # 키 없음·API 장애 때 빈 파일로 덮어쓰기 방지
    live = match_all(live, items)
    live.sort(key=lambda x: (x['end'] or '9999', x['title']))
    out = dict(fetched_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), count=len(live), matched=sum(1 for x in live if x['match']), errors=errors, items=live)
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', OUT, 'count', len(live), 'matched', out['matched'], 'errors', errors)


if __name__ == '__main__':
    main()
