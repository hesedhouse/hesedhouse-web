# 사용: python scripts/build_support_data.py public/support/2027/data.json  (원본 xlsx 경로는 SRC — 매년 통합공고 xlsx 로 바꿔 쓴다)
# 2027 창업지원사업 통합공고 xlsx → 페이지용 data.json (필터 태그 포함)
import openpyxl, json, re, sys, collections
SRC = r'Z:\hesedcorp\01_경영관리\인증_지원사업\2027_창업지원사업_통합공고\2027년_창업지원사업_통합공고_사업리스트.xlsx'
OUT = sys.argv[1] if len(sys.argv) > 1 else r'C:\Users\hesed\AppData\Local\Temp\claude\s\612228105339\scratchpad\support_data.json'

def s(v):
    if v is None: return ''
    return re.sub(r'[ \t]+', ' ', str(v).replace('\r', '')).strip()

def one(v):   # 줄바꿈을 공백으로
    return re.sub(r'\s*\n\s*', ' ', s(v)).strip()

def split_name(v):   # "모집공고명 / (사업명)" → (공고명, 사업명)
    t = s(v)
    m = re.search(r'\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*$', t, re.S)
    if m:
        prog = one(m.group(1)); notice = one(t[:m.start()])
    else:
        prog = ''; notice = one(t)
    notice = notice.strip(' -')
    if not notice or notice == '-': notice = prog
    return notice, prog

def budget(v):
    t = one(v)
    nums = re.findall(r'[\d,]+(?:\.\d+)?', t)
    notice = total = None
    m = re.match(r'\s*([\d,]+(?:\.\d+)?)', t)
    if m: notice = float(m.group(1).replace(',', ''))
    m2 = re.search(r'\(\s*([\d,]+(?:\.\d+)?)', t)
    if m2: total = float(m2.group(1).replace(',', ''))
    return notice, total, t

def months(v):
    t = one(v)
    low = t
    if re.search(r'상시|수시|연중|공실|발생\s*시|공석', low): return 'always', [], t
    if not t or t in ('-', '미정') or '없음' in t or '상이' in t or '미정' in t: return 'tbd', [], t
    ms = []
    # 범위: 1~2월, 1∼3월
    for a, b in re.findall(r'(\d{1,2})\s*[~∼～\-]\s*(\d{1,2})\s*월', t):
        a, b = int(a), int(b)
        if 1 <= a <= 12 and 1 <= b <= 12 and a <= b: ms += list(range(a, b + 1))
    t2 = re.sub(r'\d{1,2}\s*[~∼～\-]\s*\d{1,2}\s*월', ' ', t)
    for m in re.findall(r'(\d{1,2})\s*월', t2):
        m = int(m)
        if 1 <= m <= 12: ms.append(m)
    ms = sorted(set(ms))
    if not ms: return 'tbd', [], t
    if re.search(r"[’'`‘]?26\s*[.년]", t) and not re.search(r"[’'`‘]?27", t) and all(m >= 11 for m in ms):
        return 'now', ms, t          # ’26.11~12월 공고(이미 떴거나 곧). ’26.2월처럼 쓰인 건 ’27 오타로 보고 월별로
    return 'month', ms, t

def years_limit(target):
    t = target
    cands = []
    for m in re.finditer(r'(\d{1,2})\s*년\s*(이내|미만|이하)', t): cands.append(int(m.group(1)))
    for m in re.finditer(r'업력\s*(\d{1,2})\s*년', t): cands.append(int(m.group(1)))
    # "3년 초과 7년 이내" → 7, min 3
    mn = None
    m = re.search(r'(\d{1,2})\s*년\s*(초과|이상)', t)
    if m: mn = int(m.group(1))
    mx = max(cands) if cands else None
    return mn, mx

def age(target, title=''):
    t = target + ' ' + title
    mn = mx = None
    m = re.search(r'만?\s*(\d{2})\s*세\s*(이하|미만)', t)
    if m: mx = int(m.group(1)) - (1 if m.group(2) == '미만' else 0)
    m = re.search(r'(\d{2})\s*[~∼～]\s*(\d{2})\s*세', t)
    if m: mn, mx = int(m.group(1)), int(m.group(2))
    m = re.search(r'만?\s*(\d{2})\s*세\s*이상', t)
    if m and not mx: mn = int(m.group(1))
    if mx is None and mn is None and re.search(r'청년|청소년|학생|대학생', t) and not re.search(r'중장년|중년', t): mx = 39
    if mn is None and re.search(r'중장년|시니어|고경력|경력창업', t): mn = 40
    return mn, mx

SECTORS = [
 ('제조', r'제조|시제품|양산|메이커|제품화|하드웨어'),
 ('IT·AI', r'ICT|AI|인공지능|SW|소프트웨어|디지털|IT\b|데이터|로봇|핀테크|GovTech|클라우드|메타버스'),
 ('콘텐츠·문화·관광', r'콘텐츠|문화|관광|예술|디자인|스포츠|캐릭터|영상|게임|패션|공예|전통'),
 ('농식품·산림·해양', r'농식품|농업|농산|식품|산림|임업|해양|수산|어촌|축산|푸드'),
 ('바이오·헬스', r'바이오|보건|헬스|메디컬|의료|제약|뷰티'),
 ('기후·환경·에너지', r'기후|환경|에너지|탄소|그린|새활용|자원순환'),
 ('방산·우주·항공', r'방산|국방|우주|항공|드론|모빌리티'),
 ('사회적경제', r'사회적\s*기업|사회적\s*경제|사회연대|마을기업|협동조합|소셜'),
 ('글로벌', r'글로벌|해외|수출|해외진출|전시회|K-Global'),
]
TYPE_KO = {'사업화': '사업화', '시설 공간 보육': '공간·보육', '멘토링 컨설팅 교육': '교육·컨설팅', '행사 네트워크': '행사·네트워크',
           '글로벌': '글로벌', '융자 보증': '융자·보증', '기술 개발 (R&D)': 'R&D', '인력': '인력'}

def audience(target, notice):
    t = target + ' ' + notice
    if re.search(r'주관기관\s*모집|운영기관\s*모집|운영사\s*모집|^\(주관기관\)', notice + ' ' + target): return 'org'
    if re.search(r'주관기관|운영기관|운영사\)|\(주관\)|지역혁신기관|전문서비스 기관|^대학$|대학\b(?!.*(창업기업|창업자|기업))', t) and not re.search(r'창업기업|창업자|스타트업|기업\b', target):
        return 'org'
    if re.search(r'대학\(원\)생|대학생|학생|청소년|박사후|연구원|교원|초·중·고', target) and not re.search(r'창업기업|창업자\b', target.replace('예비창업자', '')):
        return 'student'
    if re.search(r'^(대학|주관기관|운영기관)', target): return 'org'
    return 'biz'

wb = openpyxl.load_workbook(SRC, data_only=True)
items = []; goal = ''
for ws in wb.worksheets:
    level = 'central' if '중앙' in ws.title else 'local'
    for row in ws.iter_rows(values_only=True):
        cells = list(row)
        first = s(cells[0])
        if first.startswith('◇'):
            goal = re.sub(r'\s*\(\d+건\)\s*$', '', first[1:]).strip(); continue
        if level == 'central':
            no, typ, name, summary, support, target, bud, when, owner, operator, note = (cells + [None] * 11)[:11]
            region = '전국'; sido = '전국'; sigungu = ''; gov = one(owner)
        else:
            no, region, typ, name, summary, support, target, bud, when, owner, operator, note = (cells + [None] * 12)[:12]
            sido = one(region); gov = one(owner)
            parts = [p.strip() for p in s(owner).split('\n') if p.strip()]
            sigungu = ''
            for p in parts[1:]:
                p2 = p.strip('()')
                if re.search(r'(시|군|구)$', p2) and not p2.endswith('특별자치시') and len(p2) <= 6: sigungu = p2; break
            if not sigungu and parts and re.search(r'(시|군|구)$', parts[0]) and not re.search(r'특별시|광역시|특별자치|도$', parts[0]):
                sigungu = parts[0]
        if not isinstance(no, (int, float)) and not (isinstance(no, str) and no.strip().isdigit()): continue
        notice, prog = split_name(name)
        target_s = one(target); summary_s = one(summary); support_s = one(support); note_s = one(note)
        b_notice, b_total, b_raw = budget(bud)
        wmode, ms, wraw = months(when)
        ymin, ymax = years_limit(target_s)
        amin, amax = age(target_s, notice)
        pre = bool(re.search(r'예비', target_s))
        text = ' '.join([notice, prog, target_s, summary_s, support_s, note_s])
        secs = [k for k, rx in SECTORS if re.search(rx, text, re.I)]
        typ_s = one(typ)
        aud = audience(target_s, notice)
        SIDO_MAP = {'서울':'서울','부산':'부산','대구':'대구','인천':'인천','광주':'전남 광주','전남':'전남 광주','대전':'대전','울산':'울산','세종':'세종','경기':'경기','강원':'강원','충청북도':'충북','충북':'충북','충청남도':'충남','충남':'충남','전라북도':'전북','전북':'전북','전라남도':'전남 광주','경상북도':'경북','경북':'경북','경상남도':'경남','경남':'경남','제주':'제주'}
        region_only = ''
        mro = re.search(r'(서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청북도|충북|충청남도|충남|전라북도|전북|전라남도|전남|경상북도|경북|경상남도|경남|제주)(특별시|광역시|특별자치시|특별자치도|도)?\s*(소재|내\s|에\s*주사업장|관내)', target_s)
        if mro and level == 'central': region_only = SIDO_MAP.get(mro.group(1), '')
        special = bool(re.search(r'제대군인|장애인|북한이탈|한국 국적자가 아닌|외국인|다문화|귀농|귀촌|농업인|어업인', target_s))
        items.append(dict(region_only=region_only, special=special,
            id=f"{'C' if level=='central' else 'L'}{len(items)+1:03d}", level=level, goal=goal, type=TYPE_KO.get(typ_s, typ_s or '기타'),
            title=notice, program=prog if prog != notice else '', summary=summary_s, support=support_s, target=target_s,
            budget=b_notice, budget_total=b_total, budget_raw=b_raw, when=wmode, months=ms, when_raw=wraw,
            sido=sido, sigungu=sigungu, gov=gov, operator=one(operator), note=note_s,
            pre=pre, years_min=ymin, years_max=ymax, age_min=amin, age_max=amax,
            women=bool(re.search(r'여성', notice + ' ' + target_s)), restart=bool(re.search(r'재창업|재도전', notice + ' ' + target_s)),
            invest=bool(re.search(r'투자를 받은|투자\s*유치[가를]?\s*(했|받)|억\s*원?\s*이상\s*투자|투자\s*후\s*추천|투자유치\s*[\d,]+\s*억|누적\s*투자|팁스\s*R&D|팁스R&D|TIPS|판정을 받은', target_s)),
            sectors=secs, audience=aud))

json.dump(dict(source='중소벤처기업부 공고 제2026-693호 2027년 중앙부처 및 지방정부 창업지원사업 통합공고 (2026-12-24)', built='2026-12-24', items=items),
          open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('items', len(items), 'central', sum(i['level']=='central' for i in items))
for k in ('when', 'type', 'audience', 'sido'):
    print(k, dict(collections.Counter(i[k] for i in items)))
print('age', collections.Counter((i['age_min'], i['age_max']) for i in items).most_common(8))
print('years', collections.Counter((i['years_min'], i['years_max']) for i in items).most_common(8))
print('sectors', collections.Counter(s_ for i in items for s_ in i['sectors']))
print('sigungu sample', [(i['sido'], i['sigungu']) for i in items if i['level']=='local'][:12])
print('tbd whens', [i['when_raw'] for i in items if i['when']=='tbd'][:20])
