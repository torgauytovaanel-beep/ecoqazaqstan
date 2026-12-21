import streamlit as st
import requests
import sqlite3
import re
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from difflib import SequenceMatcher

# ==========================================================
# ECOQAZAQSTAN — интерактивті экологиялық платформа
# Іске қосу: python -m pip install -r requirements.txt
#           python -m streamlit run app.py
# ==========================================================

st.set_page_config(page_title="ECOQAZAQSTAN | Экология және саналы әрекет", page_icon="🌿", layout="wide", initial_sidebar_state="collapsed")
DB_PATH = Path(__file__).with_name("ecoqazaqstan.db")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;500;600;700;800&family=Manrope:wght@500;600;700;800&display=swap');
:root{--forest:#174b38;--green:#2e7653;--mint:#e8f1e9;--sand:#f3eee3;--ink:#20372c;}
html,body,[class*="css"]{font-family:'Noto Sans',sans-serif!important}
.stApp{background:linear-gradient(140deg,#f5f7f1,#eaf1e9 55%,#f4efe5);color:var(--ink)}
.block-container{max-width:1280px;padding-top:1.1rem;padding-bottom:3rem}
.hero{background:linear-gradient(105deg,rgba(13,54,39,.95),rgba(33,101,73,.78)),url('https://images.unsplash.com/photo-1448375240586-882707db888b?auto=format&fit=crop&w=1800&q=85');background-size:cover;background-position:center;border-radius:26px;padding:40px 42px;color:white;min-height:235px;box-shadow:0 16px 38px #174b3820}
.hero h1{font-family:'Manrope','Noto Sans',sans-serif;font-weight:800;font-size:clamp(2rem,4vw,3.1rem);line-height:1.13;margin:0 0 13px}.hero p{font-size:1rem;max-width:760px;color:#e4f0e6}
.section-title{font-family:'Manrope','Noto Sans',sans-serif;font-weight:800;color:#174b38;font-size:1.65rem;margin:1.15rem 0 .25rem}.section-sub{color:#68796e;margin:0 0 1rem;font-size:.9rem}
.card{background:rgba(255,255,255,.9);border:1px solid #dfe9df;border-radius:19px;padding:18px 19px;box-shadow:0 7px 22px #1d4b3210;height:100%}.card h3{font-size:1.02rem;color:#1d5a40;margin:0 0 8px}.metric{font-family:'Manrope','Noto Sans',sans-serif;font-size:1.7rem;font-weight:800;color:#174b38}.muted{font-size:.81rem;color:#6c7d71}.pill{display:inline-block;border-radius:20px;background:#e6f1e5;color:#22583c;padding:5px 11px;font-size:.73rem;font-weight:700}
div.stButton>button,div.stDownloadButton>button{background:#1e6548;color:white;border:0;border-radius:12px;font-weight:700;padding:.55rem 1rem}div.stButton>button:hover,div.stDownloadButton>button:hover{background:#144b34;color:white;border:0}
div[data-testid="stMetric"]{background:white;border:1px solid #e0e9df;border-radius:15px;padding:13px}
div[data-testid="stTabs"] button{font-family:'Noto Sans',sans-serif;font-weight:600}
.stRadio [role="radiogroup"]{gap:7px;flex-wrap:wrap}.stRadio [role="radiogroup"] label{background:#e7eee6;border:1px solid #dce7dc;border-radius:12px;padding:8px 12px}
div[data-testid="stAlert"]{border-radius:14px}hr{border-color:#dce6dc}footer{visibility:hidden}
.calendar-cell{border:1px solid #d9e6d9;background:#fff;border-radius:14px;padding:10px 4px;text-align:center;min-height:74px}
.calendar-done{background:#dff1df;border:1px solid #8fc59a}.calendar-num{font-size:1.1rem;font-weight:800;color:#174b38}.calendar-label{font-size:.68rem;color:#66786b}
@media(max-width:700px){.hero{padding:26px 22px;min-height:210px}.card{padding:14px}.section-title{font-size:1.35rem}}
</style>
""", unsafe_allow_html=True)

# ---------------- Database / persistence ----------------
def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS users(
        username TEXT PRIMARY KEY, challenge_points INTEGER DEFAULT 0,
        quiz_points INTEGER DEFAULT 0, myth_points INTEGER DEFAULT 0,
        streak INTEGER DEFAULT 0, last_challenge TEXT DEFAULT ''
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS challenge_days(
        username TEXT, day_no INTEGER, completed_on TEXT,
        PRIMARY KEY(username, day_no), FOREIGN KEY(username) REFERENCES users(username)
    )''')
    conn.commit()
    return conn

conn = db()

def ensure_user(name):
    conn.execute("INSERT OR IGNORE INTO users(username) VALUES(?)", (name,))
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
    today = date.today()
    last = row["last_challenge"] or ""
    # Күн өткізіліп кетсе, челлендждің жинақталған streak ұпайы жойылады.
    if last:
        try:
            gap = (today - date.fromisoformat(last)).days
            if gap > 1:
                conn.execute("UPDATE users SET challenge_points=0, streak=0 WHERE username=?", (name,))
                conn.commit()
        except ValueError:
            pass


def get_user(name):
    return conn.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()


def add_game_points(name, field, points):
    if field not in ("quiz_points", "myth_points"):
        return
    conn.execute(f"UPDATE users SET {field}={field}+? WHERE username=?", (int(points), name))
    conn.commit()


def complete_challenge(name, day_no):
    today = date.today()
    row = get_user(name)
    last = row["last_challenge"] or ""
    if last == today.isoformat():
        return False, "Бүгінгі тапсырма белгіленіп қойған. Ертең жаңа тапсырма ашылады."
    streak = 1
    if last:
        try:
            if date.fromisoformat(last) == today - timedelta(days=1):
                streak = int(row["streak"] or 0) + 1
        except ValueError:
            streak = 1
    # Белгі бір күнге бір рет қойылады. Күнделікті ұпай — 10.
    conn.execute("INSERT OR REPLACE INTO challenge_days(username,day_no,completed_on) VALUES(?,?,?)", (name, day_no, today.isoformat()))
    conn.execute("UPDATE users SET challenge_points=?, streak=?, last_challenge=? WHERE username=?", (streak*10, streak, today.isoformat(), name))
    conn.commit()
    return True, f"Керемет! +10 ұпай. Қатарынан орындаған күнің: {streak}."


def completed_days(name):
    rows = conn.execute("SELECT day_no FROM challenge_days WHERE username=?", (name,)).fetchall()
    return {int(r[0]) for r in rows}


def leaderboard():
    return conn.execute("SELECT username,challenge_points,quiz_points,myth_points,(challenge_points+quiz_points+myth_points) AS total FROM users ORDER BY total DESC, username ASC LIMIT 20").fetchall()

# ---------------- Shared UI helpers ----------------
def heading(title, subtitle=""):
    st.markdown(f'<div class="section-title">{title}</div><div class="section-sub">{subtitle}</div>', unsafe_allow_html=True)

def card(title, body, foot=""):
    st.markdown(f'<div class="card"><h3>{title}</h3><div>{body}</div><div class="muted" style="margin-top:10px">{foot}</div></div>', unsafe_allow_html=True)

def action_box(text="Бүгін қайта пайдаланатын сөмке алып жүріп, бір реттік пакеттен бас тарт."):
    card("🌱 Қазір не істей аламын?", text)

# ---------------- User profile ----------------
with st.expander("👤 Қатысушы профилі және рейтинг", expanded=False):
    st.caption("Рейтинг осы компьютердегі SQLite дерекқорында сақталады. Басқа құрылғылардағы қатысушыларды көру үшін ортақ сервер/дерекқор қажет.")
    saved_name = st.session_state.get("eco_user", "")
    profile_name = st.text_input("Рейтингте көрінетін атың", value=saved_name, max_chars=24, placeholder="Мысалы: EcoStudent")
    if st.button("Профильді қолдану", key="save_profile"):
        clean = re.sub(r"[^\w\- ]", "", profile_name, flags=re.UNICODE).strip()
        if len(clean) < 2:
            st.error("Атың кемінде 2 таңбадан тұрсын.")
        else:
            st.session_state.eco_user = clean
            ensure_user(clean)
            st.success(f"Профиль дайын: {clean}")

if "eco_user" not in st.session_state:
    st.session_state.eco_user = "EcoGuest"
ensure_user(st.session_state.eco_user)
USER = st.session_state.eco_user

# ---------------- Navigation ----------------
pages = ["Басты бет", "Қазақстан экологиясы", "Қоқысты сұрыптау", "Челлендж және ойын", "Қызыл кітап", "Жасыл өмір"]
if "page_choice" not in st.session_state:
    st.session_state.page_choice = pages[0]
st.markdown(f'''<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:8px"><div style="font-family:Manrope,Noto Sans,sans-serif;font-weight:800;font-size:1.25rem;color:#174b38">🌿 ECOQAZAQSTAN</div><div style="font-size:.78rem;color:#718176">ҚАТЫСУШЫ: {USER}</div></div>''', unsafe_allow_html=True)
page = st.radio("Сайт бөлімдері", pages, horizontal=True, label_visibility="collapsed", key="page_choice")
st.markdown("---")

# ---------------- Reference data ----------------
city_coords = {
    "Алматы": (43.2383, 76.9455), "Астана": (51.1694, 71.4491),
    "Шымкент": (42.3417, 69.5901), "Қарағанды": (49.8060, 73.0850),
    "Өскемен": (49.9483, 82.6275), "Атырау": (47.0945, 51.9238),
    "Ақтөбе": (50.2839, 57.1670), "Қызылорда": (44.8488, 65.4823),
    "Павлодар": (52.2873, 76.9674), "Тараз": (42.9000, 71.3667)
}

@st.cache_data(ttl=900, show_spinner=False)
def fetch_aqi(city):
    lat, lon = city_coords[city]
    url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    params = {"latitude": lat, "longitude": lon,
              "current": "us_aqi,pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
              "timezone": "Asia/Almaty"}
    response = requests.get(url, params=params, timeout=18)
    response.raise_for_status()
    data = response.json()
    current = data.get("current", {})
    if current.get("us_aqi") is None:
        raise ValueError("API AQI мәнін қайтармады")
    return current, data.get("current_units", {})


def aqi_description(value):
    if value <= 50: return "Жақсы", "Ауа сапасы қанағаттанарлық. Әдеттегі сыртқы белсенділікке болады."
    if value <= 100: return "Орташа", "Көпшілік үшін қолайлы. Ауаға сезімтал адамдар ұзақ әрі қарқынды белсенділікті азайтқаны дұрыс."
    if value <= 150: return "Сезімтал топтарға қолайсыз", "Балалар мен тыныс алу жүйесі сезімтал адамдар сырттағы қарқынды белсенділікті шектегені жөн."
    if value <= 200: return "Денсаулыққа зиянды", "Сырттағы ұзақ және қарқынды белсенділікті азайтып, жергілікті ресми ескертулерді бақыла."
    if value <= 300: return "Өте зиянды", "Мүмкіндігінше сырттағы белсенділікті шекте және ресми ұсынымдарды орында."
    return "Қауіпті", "Сыртқа шығуды барынша шектеп, ресми органдардың нұсқауын орында."

waste_rules = [
    {"terms":["пластик","пэт","pet","пластмасса","пластикалық","полиэтилен","пакет","бөтелке"],"name":"Пластик", "where":"Пластик қабылдайтын бөлек контейнерге немесе пластик қабылдау пунктіне.","how":"Ыдысты босатып, мүмкін болса шайып-кептір. Пластиктің түрі мен жергілікті қабылдау талабын тексер. Лас, майлы пластик барлық жерде қабылданбайды."},
    {"terms":["қағаз","картон","газет","дәптер","қорап","журнал"],"name":"Қағаз және картон","where":"Қағаз-картон контейнеріне немесе макулатура қабылдау пунктіне.","how":"Құрғақ, таза қағазды жина. Майланған, су болған немесе тағам қалдығы жабысқан қағаз көбіне қайта өңделмейді."},
    {"terms":["батарейка","батарея","аккумулятор","пульт батареясы"],"name":"Батарейка және аккумулятор","where":"Арнайы батарейка жинау жәшігіне немесе қауіпті қалдық қабылдау орнына.","how":"Кәдімгі тұрмыстық қоқысқа салма. Қысқа тұйықталмауы үшін батарейкаларды құрғақ күйде бөлек сақтап, арнайы пунктке тапсыр."},
    {"terms":["шыны","әйнек","банка","құты","стекло"],"name":"Шыны","where":"Шыныға арналған контейнерге немесе шыны қабылдау пунктіне.","how":"Мүмкіндігінше босатып, шайып қой. Айна, керамика, терезе әйнегі мен ыдыс шынысы әр пунктте бірдей қабылданбайды."},
    {"terms":["металл","алюминий","темір","қалайы","консерві банка","қалбыр"],"name":"Металл","where":"Металл қабылдайтын контейнерге немесе металл сынықтарын қабылдау пунктіне.","how":"Қаптаманы босатып, өткір қырларын қауіпсіз етіп жина. Жергілікті қабылдау шартын нақтыла."},
    {"terms":["тамақ","органика","көкөніс қабығы","жеміс қабығы","ас қалдығы","тамақ қалдығы"],"name":"Органикалық қалдық","where":"Қалада бөлек жинау болса, органикалық қалдық контейнеріне; болмаса тұрмыстық қалдыққа.","how":"Компост жасауға жарамды өсімдік қалдықтарын бөлек жинауға болады. Ет, сүйек және майды компостқа салу ережесі бөлек."},
    {"terms":["киім","мата","аяқ киім","кроссовка","тоқыма"],"name":"Киім және тоқыма","where":"Киім жинау контейнеріне, қайырымдылық ұйымына немесе тоқыма қабылдау пунктіне.","how":"Жарамды киімді таза, құрғақ күйде бер. Жарамсыз тоқыма барлық жерде қайта өңдеуге қабылданбайды."},
    {"terms":["электроника","телефон","компьютер","ноутбук","сым","зарядтағыш","техника"],"name":"Электрондық қалдық","where":"Электрондық қалдық қабылдайтын арнайы пунктке.","how":"Электрониканы кәдімгі қоқысқа тастама. Құрылғыда жеке деректер болса, тапсырар алдында оларды қауіпсіз өшір."},
    {"terms":["шам","лампа","люминесцент"],"name":"Шамдар","where":"Арнайы шам қабылдау орнына.","how":"Құрамында сынап болуы мүмкін шамдарды сындырма және кәдімгі қоқысқа салма."},
    {"terms":["дәрі","дәрілер","таблетка","медицина"],"name":"Мерзімі өткен дәрілер","where":"Дәріхана немесе арнайы қауіпті қалдық қабылдау қызметі ұсынған тәртіппен.","how":"Кәрізге немесе ашық жерге төкпе. Қалаңдағы дәріханадан қабылдау тәртібін сұра."},
]

animals = [
    {"name":"Қар барысы (ірбіс)","latin":"Panthera uncia","habitat":"Қазақстанның оңтүстік және оңтүстік-шығысындағы биік таулы жүйелер: Тянь-Шань, Жетісу Алатауы және Алтайдың жекелеген бөліктері.","bio":"Биік таулы, жартасты мекендерді ұнататын ірі мысық тұқымдас жыртқыш. Негізгі қорегіне таутеке мен басқа тұяқты жануарлар жатады. Қалың жүні мен ұзын құйрығы суық таулы ортаға бейімделген.","threat":"Браконьерлік, қорек жануарларының азаюы, мекен ету ортасының бөлшектенуі және адам әрекетінің күшеюі.","protect":"Қорғалатын аумақтарды байланыстыру, браконьерлікке қарсы бақылау, фототұзақпен мониторинг және жергілікті қауымдастықпен жұмыс.","status":"2026 жылғы бесінші басылымдағы түр мәртебесін kazredbook.kz карточкасынан қараңыз.","wiki":"Snow leopard"},
    {"name":"Түркістан сілеусіні","latin":"Lynx lynx isabellinus","habitat":"Қазақстанның оңтүстігі мен оңтүстік-шығысындағы таулы, бұталы және орманды өңірлер.","bio":"Мысық тұқымдасына жататын жасырын тіршілік ететін жыртқыш. Құлағының ұшындағы шашағы, қысқа құйрығы және кең табандары тән белгілері. Ұсақ тұяқтылар мен қоянтәрізділерді аулайды.","threat":"Мекен ету ортасының тарылуы, жемтік қорының азаюы, заңсыз аулау және адаммен қақтығыс.","protect":"Таулы орман-тоғайларды сақтау, заңсыз аулауға жол бермеу және ғылыми мониторинг жүргізу.","status":"Қазақстанның Қызыл кітабына енгізілген сирек түр; нақты санды ресми карточкадан қараңыз.","wiki":"Eurasian lynx"},
    {"name":"Ақбөкен (сайғақ)","latin":"Saiga tatarica","habitat":"Қазақстанның кең далалық және шөлейт аймақтары; негізгі популяциялар маусымдық көшіп-қонады.","bio":"Ашық далаға бейімделген тұяқты сүтқоректі. Ерекше томпақ мұрны шаңды сүзуге және суық ауаны жылытуға көмектеседі. Үйірімен көшіп, ұзақ қашықтыққа қозғалады.","threat":"Заңсыз аулау, көші-қон жолдарының бұзылуы, аурулар және қатал табиғи құбылыстар.","protect":"Көші-қон дәліздерін сақтау, браконьерлікке қарсы шаралар, төлдеу орындарын қорғау және популяцияны тұрақты ғылыми есепке алу.","status":"Қызыл кітаптың жаңа басылымындағы мәртебесін және популяция деректерін ресми карточкадан қараңыз.","wiki":"Saiga antelope"},
    {"name":"Қызғылт бірқазан","latin":"Pelecanus onocrotalus","habitat":"Ірі көлдер, қамысты жағалаулар және сулы-батпақты аумақтар; Қазақстанда ұялау және қоныс аудару орындары бар.","bio":"Ірі су құсы. Ұзын тұмсығының астындағы созылмалы қапшығын балық аулауға пайдаланады. Көбіне топтасып тіршілік етеді және ұя салатын тыныш аралдар мен қамысты жерлерді қажет етеді.","threat":"Сулы-батпақты мекендердің бұзылуы, су режимінің өзгеруі, мазалау және қорек қорының азаюы.","protect":"Көлдер мен қамысты алқаптарды қорғау, ұялайтын орындарда тыныштық сақтау, су сапасын бақылау.","status":"Түрдің Қазақстандағы қорғау мәртебесін kazredbook.kz дерекқорынан нақтылаңыз.","wiki":"Great white pelican"},
]

challenge_tasks = [
"Бір рет қолданылатын пакеттен бас тарт.","Тіс жуғанда суды өшір.","Бөлмеден шыққанда жарықты сөндір.","Қайта пайдаланатын бөтелке алып жүр.","Қағазды екі жақ бетіне пайдалан.",
"Қоқысты кемінде екі түрге бөліп жина.","Қысқа қашықтыққа жаяу жүр.","Артық тамақ алмауға тырыс.","Батарейканы арнайы жәшікке тапсыр.","Досыңа бір экологиялық факт айт.",
"Суды қажетсіз ағызба.","Қайта қолданылатын сөмке пайдалан.","Серуенде қоқыс қалдырма.","Құрылғыны босқа қуатта қалдырма.","Жергілікті экобастама туралы ақпарат ізде.",
"Қағаз қаптаманы қайта қолдан.","Серуеннен кейін қоқысыңды өзіңмен алып кет.","Киімді жөндеп, қайта пайдалан.","Маусымдық жеміс-көкөністі таңда.","Қажетсіз қағаз басып шығарма.",
"Үйдегі су кранын тексер.","Қайта өңдеу белгілерін оқып үйрен.","Қоғамдық көлікті немесе жаяу жүруді таңда.","Өсімдікке күтім жаса.","Табиғат туралы мақала оқы.",
"Қоқыс жәшігін дұрыс пайдалан.","Экоәдетіңді отбасыңмен бөліс.","Қауіпсіз тазалау акциясы туралы ақпарат тап.","Келесі аптаға эко-мақсат қой.","Үш пайдалы экоәдетті жалғастыр."
]
quiz_questions = [
    ("Батарейканы қайда тапсырған дұрыс?",["Кәдімгі қоқысқа","Арнайы жинау жәшігіне","Көшеге"],1,"Батарейка арнайы қабылдау орнына тапсырылуы керек."),
    ("Қағазды қайта өңдеуге дайындаудың дұрыс жолы қандай?",["Майлап қою","Құрғақ әрі таза күйде жинау","Суға салып қою"],1,"Құрғақ және таза қағазды қайта өңдеу жеңілірек."),
    ("Суды үнемдеудің қарапайым амалы?",["Тісті жуғанда кранды жабу","Суды ағызып қою","Кранды толық ашу"],0,"Суды қажет кезде ғана пайдалану шығынды азайтады."),
    ("Электрондық қалдықты қайда апарған жөн?",["Аулаға тастау","Кәдімгі жәшікке","Арнайы қабылдау пунктіне"],2,"Электроника құрамында қайта пайдаланылатын материалдар және қоршаған ортаға зиян келтіруі мүмкін бөлшектер бар."),
    ("Қай әрекет қалдықты азайтуға көмектеседі?",["Бір рет қолданылатын ыдысты көбейту","Қайта пайдаланылатын сөмке ұстау","Артық зат сатып алу"],1,"Көп рет қолданылатын заттар бір реттік қалдықты азайтады."),
    ("Қорғалатын табиғи аумақта не істеу керек?",["Белгіленген соқпақпен жүру","Жануарларды тамақтандыру","Өсімдіктерді жұлу"],0,"Белгіленген бағыт табиғи ортаға түсетін қысымды азайтады.")
]
myths = [
    ("Қағаз пакет әрқашан пластик пакеттен экологиялық тұрғыдан жақсы.",False,"Миф. Қағаз өндіруге де су, энергия және шикізат қажет. Қайта-қайта қолданылатын сөмкені ұзақ пайдалану маңызды."),
    ("Батарейканы кәдімгі тұрмыстық қоқысқа тастауға болады.",False,"Миф. Батарейканы арнайы жинау орнына тапсыру қажет."),
    ("Қоқысты сұрыптау қайта өңдеу процесіне көмектеседі.",True,"Шындық. Дұрыс бөлінген және ластанбаған материалдарды қайта өңдеу жеңілдейді."),
    ("Суды үнемдеу тек су ақысын азайту үшін ғана маңызды.",False,"Миф. Су ресурстары экожүйелер, ауыл шаруашылығы және адамдардың тіршілігі үшін маңызды."),
    ("Электрондық құрылғыларды арнайы жинау пунктіне тапсыруға болады.",True,"Шындық. Арнайы қабылдау орындары электрондық қалдықты қауіпсіз өңдеуге көмектеседі."),
    ("Қайта пайдаланылатын бөтелке бір реттік бөтелкеге қарағанда қалдықты азайтуға көмектеседі.",True,"Шындық. Бөтелкені ұзақ уақыт пайдалану бір реттік қаптамаға сұранысты төмендетеді."),
    ("Табиғатта кішкентай қоқыс қалдырудың зияны жоқ.",False,"Миф. Ұсақ қалдық та жануарларға, топыраққа және суға әсер етуі мүмкін."),
    ("Қайта өңдеудің алдында жергілікті қабылдау ережесін тексеру керек.",True,"Шындық. Қабылданатын материалдар мен дайындау талаптары қалаға және пунктке қарай өзгереді.")
]

# ---------------- PAGE 1 ----------------
if page == "Басты бет":
    st.markdown("""<div class="hero"><div class="pill">ECOQAZAQSTAN · САНАЛЫ ӘРЕКЕТ</div><h1>Табиғатқа қамқорлық<br>өзіңнен басталады.</h1><p>Қазақстанның экологиялық мәселелерін таны, табиғатты қорғаудың қарапайым жолдарын үйрен және күнделікті әрекетіңмен өзгеріс жаса.</p></div>""", unsafe_allow_html=True)
    heading("Қазақстанның экологиялық күнделігі","Көрсеткіштер ресми дереккөздерге сілтеме береді. Нақты өлшемі жоқ көрсеткіштер жалған санмен көрсетілмейді.")
    c1,c2,c3=st.columns(3)
    with c1: card("<div class='metric'>AQI</div>","Қаладағы ауа сапасын нақты уақытқа жақын модельдік дерекпен тексер.","Open-Meteo Air Quality API")
    with c2: card("<div class='metric'>217 түр</div>","2026 жылғы бесінші басылымға енгізілген жануарлар түрлері мен түршелері.","ҚР Қызыл кітабы · Зоология институты")
    with c3: card("<div class='metric'>30 күн</div>","Күн сайын шағын экологиялық әрекет жасап, жеке ұпай жина.","Қатысушы профилінде сақталады")
    st.markdown("Дереккөздер: [Қазгидромет](https://kazhydromet.kz/interactive_cards) · [Қазақстанның Қызыл кітабы](https://kazredbook.kz/kk/) · [Open-Meteo Air Quality](https://open-meteo.com/en/docs/air-quality-api)")
    heading("Сенің экоізің","Күнделікті тұтынуыңды енгізіп, шартты экологиялық әдет индексін есепте.")
    a,b,c,d=st.columns(4)
    water=a.number_input("Су, литр/күн",0,1000,120,5)
    power=b.number_input("Электр, кВт·сағ/күн",0.0,100.0,3.0,.5)
    trash=c.number_input("Қоқыс, кг/күн",0.0,20.0,.7,.1)
    travel=d.number_input("Көлік, км/күн",0.0,500.0,5.0,1.0)
    score=max(0,min(100,int(100-(water/250*25+power/10*25+trash/2*30+travel/30*20))))
    st.progress(score/100,text=f"Шартты экоәдет индексі: {score}/100")
    st.caption("Бұл жеке әдеттерді салыстыруға арналған оқу индексі; ресми экологиялық немесе медициналық баға емес.")
    x,y=st.columns(2)
    with x: action_box()
    with y: card("📌 Сайтта не табасың?","Қазақстан картасы, нақты уақытқа жақын AQI, қоқысты тану нұсқаулығы, 30 күндік челлендж, ойындар және Қызыл кітап жануарлары.")
    heading("Бүгінгі шағын қадамдар")
    x,y,z=st.columns(3)
    with x: card("💧 Суды үнемде","Тіс жуғанда кранды жауып, суды қажет кезде ғана пайдалан.")
    with y: card("♻️ Қалдықты сұрыпта","Пластик, қағаз және батарейканы бөлек жина.")
    with z: card("🌳 Табиғатты қорға","Серуен кезінде қоқыс қалдырма және жасыл аумақты күт.")

# ---------------- PAGE 2 ----------------

elif page == "Қазақстан экологиясы":
    heading(
        "Қазақстанның экологиялық картасы",
        "Картадан экологиялық маңызды аймақтарды таңдап, олардың орналасуы мен негізгі мәселелерін көр."
    )

    import folium
    from streamlit.components.v1 import html as components_html

    eco_map = folium.Map(
        location=[48.0, 67.0],
        zoom_start=4,
        tiles="OpenStreetMap",
        control_scale=True
    )

    eco_places = [
        ("Арал теңізі", 45.0, 59.0, "Су көлемінің азаюы, тұзды шаң және экожүйенің өзгеруі."),
        ("Балқаш көлі", 46.5, 74.9, "Су балансы, Іле өзенінің ағыны және өнеркәсіптік қысым."),
        ("Каспий теңізі", 43.5, 51.2, "Теңіз деңгейінің ауытқуы, жағалау экожүйесі және мұнай-газ әсері."),
        ("Семей полигоны", 50.0, 78.0, "Ядролық сынақтардың тарихи экологиялық мұрасы."),
        ("Алматы", 43.24, 76.92, "Қалалық ауа сапасы, көлік және жылыту көздерінің әсері."),
        ("Астана", 51.17, 71.43, "Қысқы ауа сапасы, жылыту және көлік шығарындылары."),
        ("Орал өзені", 51.2, 51.4, "Трансшекаралық су ресурстары мен өзен экожүйесін қорғау."),
        ("Іле өзені", 44.8, 79.0, "Трансшекаралық су ағыны және Балқаш алабының тұрақтылығы."),
    ]

    for name, lat, lon, description in eco_places:
        folium.Marker(
            [lat, lon],
            tooltip=name,
            popup=folium.Popup(
                f"<b>{name}</b><br>{description}",
                max_width=300
            ),
            icon=folium.Icon(
                color="green",
                icon="leaf",
                prefix="fa"
            )
        ).add_to(eco_map)

    folium.LayerControl().add_to(eco_map)

    components_html(
        eco_map.get_root().render(),
        height=590,
        scrolling=False
    )
    st.caption("Карта OpenStreetMap негізінде жасалған. Белгілер экологиялық маңызды орындарды көрсетеді; олар ресми мониторинг бекеттерінің нақты өлшемдері емес.")
    st.link_button("Қазгидрометтің ресми мониторинг картасын бөлек ашу ↗", "https://maps.hydromet.kz/", use_container_width=True)
    heading("Қала бойынша ауа сапасы (AQI)","Open-Meteo Air Quality API дерегі. Көрсеткіш модельдік бағалау, Қазгидрометтің өлшеу бекетіндегі тікелей өлшеммен бірдей емес.")
    city=st.selectbox("Қаланы таңда",list(city_coords.keys()),key="aqi_city")
    if st.button("Ауа сапасын жаңарту",key="refresh_aqi"):
        fetch_aqi.clear()
    try:
        with st.spinner("Ауа сапасының дерегі жүктелуде..."):
            current,units=fetch_aqi(city)
        aqi=int(round(float(current["us_aqi"])))
        label,advice=aqi_description(aqi)
        k1,k2,k3=st.columns(3)
        with k1: st.metric(f"{city} · US AQI",aqi,label)
        with k2: st.metric("PM2.5",f"{current.get('pm2_5',0):.1f} мкг/м³")
        with k3: st.metric("PM10",f"{current.get('pm10',0):.1f} мкг/м³")
        if aqi<=50: st.success(f"{label}. {advice}")
        elif aqi<=100: st.info(f"{label}. {advice}")
        else: st.warning(f"{label}. {advice}")
        st.caption(f"API уақыты: {current.get('time','көрсетілмеді')} · Дерек: Open-Meteo / CAMS атмосфералық модельдері. Бет деректі 15 минутқа дейін кэште сақтайды.")
    except Exception as e:
        st.error("Қазір AQI дерегін алу мүмкін болмады. Интернет байланысын тексеріп, қайта көр немесе Қазгидрометтің ресми картасын пайдалан.")
        st.caption(f"Техникалық мәлімет: {e}")
    st.markdown("[Open-Meteo API дереккөзі және әдістемесі](https://open-meteo.com/en/docs/air-quality-api) · [Қазгидромет](https://kazhydromet.kz/interactive_cards)")
    action_box("Қалаңның AQI көрсеткішін тексеріп, ауа сапасы нашар күндері ресми ескертулерді ескер.")

# ---------------- PAGE 3 ----------------
elif page == "Қоқысты сұрыптау":
    heading("Қоқысты сұрыптау көмекшісі","Заттың толық атауын немесе материалдың өзін ғана жаз. Жүйе негізгі сөздер мен ұқсас атауларды таниды.")
    query=st.text_input("Қандай қалдықты сұрыптағың келеді?",placeholder="Мысалы: пластик, шыны, батарейка, ескі телефон...")
    if query.strip():
        q=query.lower().strip()
        found=None
        for rule in waste_rules:
            if any(term in q for term in rule["terms"]):
                found=rule; break
        if found is None:
            # Fuzzy match helps with minor spelling variants and word endings.
            best_score,best_rule=0,None
            for rule in waste_rules:
                for term in rule["terms"]:
                    candidate=SequenceMatcher(None,q,term).ratio()
                    if term in q or q in term: candidate=max(candidate,.82)
                    if candidate>best_score: best_score,best_rule=candidate,rule
            if best_score>=.58: found=best_rule
        if found:
            st.success(f"Танылған санат: {found['name']}")
            a,b=st.columns(2)
            with a: card("📍 Қайда тастау керек?",found["where"])
            with b: card("🧼 Қалай дайындау керек?",found["how"])
        else:
            st.warning("Бұл атауды сенімді түрде анықтай алмадым. Материалын нақтылап жаз: мысалы, «пластик қаптама», «шыны банка», «ескі телефон». Қате санатқа бағыттамау үшін болжап жауап бермеймін.")
    heading("Материалдар бойынша қысқаша нұсқаулық")
    cols=st.columns(2)
    for i,rule in enumerate(waste_rules):
        with cols[i%2]: card("♻️ "+rule["name"],rule["where"],rule["how"])
    heading("Қабылдау пунктін табу")
    st.write("Қабылдау пункттері мен олардың қабылдайтын материалдары қалаға қарай өзгеруі мүмкін. Бармас бұрын ұйымнан тікелей нақтылап ал.")
    st.link_button("Қазақстанның ресми мемлекеттік порталы", "https://www.gov.kz/")
    action_box("Үйіңдегі бір қалдық түрін бөліп жинап, жергілікті қабылдау талабын тексер.")

# ---------------- PAGE 4 ----------------
elif page == "Челлендж және ойын":
    heading("30 күндік экологиялық челлендж","Күнтізбеден тапсырманы ашып, орындаған соң белгіле. Бір күн өткізіп алсаң, үздіксіз серия ұпайы нөлден басталады.")
    user_row=get_user(USER)
    done=completed_days(USER)
    today=date.today()
    start_day=1
    # Calendar is a 30-step personal sequence; completion marks persist in SQLite.
    st.markdown(f"**Қатысушы:** {USER}　 ·　 **Қатарынан:** {user_row['streak']} күн　 ·　 **Челлендж ұпайы:** {user_row['challenge_points']}")
    cols=st.columns(7)
    for i in range(30):
        with cols[i%7]:
            marked=(i+1) in done
            cls="calendar-cell calendar-done" if marked else "calendar-cell"
            icon="✓" if marked else "○"
            st.markdown(f'<div class="{cls}"><div class="calendar-num">{i+1:02d}</div><div class="calendar-label">{icon} {"Орындалды" if marked else "Тапсырма"}</div></div>',unsafe_allow_html=True)
    chosen=st.selectbox("Күнтізбеден күнді таңда",list(range(1,31)),format_func=lambda n:f"{n}-күн",key="challenge_day_select")
    card(f"🌱 {chosen}-КҮН · 30 КҮН",challenge_tasks[chosen-1],"Тапсырманы орындаған соң төмендегі батырманы бас.")
    if chosen in done:
        st.success("Бұл күн бұрын белгіленген. Белгі сақтаулы.")
    if st.button("✓ Тапсырманы орындадым · +10 ұпай",key="complete_challenge"):
        ok,msg=complete_challenge(USER,chosen)
        if ok: st.success(msg); st.rerun()
        else: st.info(msg)
    row=get_user(USER)
    st.progress(min(row["streak"]/30,1.0),text=f"Қатарынан орындалған күн: {row['streak']} / 30")
    if row["streak"]>=7: st.success("🏅 Бейдж: Жасыл әдет")
    elif row["streak"]>=1: st.info("🍃 Бейдж: Алғашқы қадам")
    st.caption("Ұпай ережесі: күн сайын +10. Күн өткізіліп кетсе, келесі кіруде челлендж сериясының ұпайы мен streak нөлден басталады. Күнтізбедегі бұрынғы белгілер тарих ретінде сақталады.")

    st.markdown("---")
    heading("Эко-викторина","Сұрақтар кезекпен ашылады. Әр дұрыс жауапқа +5 ұпай. Нәтиже профиліңе сақталады.")
    if "quiz_index" not in st.session_state: st.session_state.quiz_index=0
    if "quiz_score" not in st.session_state: st.session_state.quiz_score=0
    if "quiz_feedback" not in st.session_state: st.session_state.quiz_feedback=""
    if "quiz_finished" not in st.session_state: st.session_state.quiz_finished=False
    qi=st.session_state.quiz_index
    if not st.session_state.quiz_finished:
        question,options,correct,explain=quiz_questions[qi]
        st.progress((qi)/len(quiz_questions),text=f"Сұрақ {qi+1}/{len(quiz_questions)}")
        card(f"❓ {qi+1}-сұрақ",question)
        answer=st.radio("Жауабыңды таңда",options,key=f"quiz_answer_{qi}",label_visibility="collapsed")
        if st.button("Жауапты тексеру",key=f"quiz_check_{qi}"):
            if options.index(answer)==correct:
                st.session_state.quiz_score+=5
                st.session_state.quiz_feedback="Дұрыс! +5 ұпай. "+explain
            else:
                st.session_state.quiz_feedback="Бұл жолы дұрыс болмады. "+explain
            st.session_state.quiz_checked=True
        if st.session_state.get("quiz_checked",False):
            st.info(st.session_state.quiz_feedback)
            if st.button("Келесі сұрақ →",key=f"quiz_next_{qi}"):
                st.session_state.quiz_index+=1
                st.session_state.quiz_checked=False
                if st.session_state.quiz_index>=len(quiz_questions):
                    st.session_state.quiz_finished=True
                    add_game_points(USER,"quiz_points",st.session_state.quiz_score)
                st.rerun()
    else:
        st.success(f"Викторина аяқталды! Сен {st.session_state.quiz_score}/{len(quiz_questions)*5} ұпай жинадың.")
        if st.button("Викторинаны қайта ойнау",key="quiz_restart"):
            st.session_state.quiz_index=0; st.session_state.quiz_score=0; st.session_state.quiz_checked=False; st.session_state.quiz_feedback=""; st.session_state.quiz_finished=False; st.rerun()

    st.markdown("---")
    heading("Миф пе, шындық па?","Алдымен өз болжамыңды таңда. Жауаптан кейін түсіндірме мен ұпай көрсетіледі.")
    if "myth_index" not in st.session_state: st.session_state.myth_index=0
    if "myth_score" not in st.session_state: st.session_state.myth_score=0
    if "myth_checked" not in st.session_state: st.session_state.myth_checked=False
    if "myth_finished" not in st.session_state: st.session_state.myth_finished=False
    mi=st.session_state.myth_index
    if not st.session_state.myth_finished:
        statement,truth,explain=myths[mi]
        st.progress(mi/len(myths),text=f"Карточка {mi+1}/{len(myths)}")
        card("🧩 Тұжырым",f"«{statement}»")
        guess=st.radio("Сенің таңдауың",["Миф","Шындық"],horizontal=True,key=f"myth_guess_{mi}")
        if st.button("Таңдауымды бекіту",key=f"myth_check_{mi}"):
            is_true=(guess=="Шындық")
            if is_true==truth:
                st.session_state.myth_score+=5
                st.session_state.myth_feedback="Дұрыс болжам! +5 ұпай. "+explain
            else:
                st.session_state.myth_feedback="Дұрыс жауабы: "+("Шындық. " if truth else "Миф. ")+explain
            st.session_state.myth_checked=True
        if st.session_state.myth_checked:
            st.info(st.session_state.myth_feedback)
            if st.button("Келесі карточка →",key=f"myth_next_{mi}"):
                st.session_state.myth_index+=1; st.session_state.myth_checked=False
                if st.session_state.myth_index>=len(myths):
                    st.session_state.myth_finished=True
                    add_game_points(USER,"myth_points",st.session_state.myth_score)
                st.rerun()
    else:
        st.success(f"Ойын аяқталды! Сен {st.session_state.myth_score}/{len(myths)*5} ұпай жинадың.")
        if st.button("Миф пен шындықты қайта ойнау",key="myth_restart"):
            st.session_state.myth_index=0; st.session_state.myth_score=0; st.session_state.myth_checked=False; st.session_state.myth_finished=False; st.rerun()

    st.markdown("---")
    heading("🏆 Қатысушылар рейтингі","Челлендж, викторина және миф/шындық ұпайларының қосындысы.")
    rows=leaderboard()
    if rows:
        for idx,r in enumerate(rows,1):
            st.markdown(f"**{idx}. {r['username']}**　—　**{r['total']} ұпай**　(челлендж {r['challenge_points']} · викторина {r['quiz_points']} · миф/шындық {r['myth_points']})")
    action_box("Күнделікті бір экологиялық әрекет жаса да, ұпайыңды көбейт.")

# ---------------- PAGE 5 ----------------
elif page == "Қызыл кітап":
    heading("Қазақстан Республикасының Қызыл кітабы","Жануарлардың биологиясы, таралуы, қауіп факторлары және қорғау жолдары.")
    st.markdown("2026 жылғы бесінші басылымға **217 түр мен түрше** енгізілген. Бұл басылымды ҚР ҒЖБМ ҒК Зоология институты дайындаған. Түрлердің нақты қорғау санаты мен соңғы деректерін ресми электрондық карточкадан тексеруге болады.")
    st.link_button("📕 Қазақстанның Қызыл кітабының ресми порталы", "https://kazredbook.kz/kk/")
    st.markdown("[Зоология институтының ресми түсіндірмесі](https://zool.kz/kz/kazakstannyng-kyzyl-kitaby/)")
    for animal in animals:
        with st.container(border=True):
            left,right=st.columns([1,2])
            with left:
                # Wikipedia REST page summary returns a species-specific thumbnail, not a generic stock image.
                try:
                    slug=requests.utils.quote(animal["wiki"].replace(" ","_"), safe="_")
                    wiki=requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}",headers={"User-Agent":"EcoQazaqstanStudentProject/1.0"},timeout=12).json()
                    photo=wiki.get("thumbnail",{}).get("source")
                    if photo:
                        st.image(photo,use_container_width=True,caption=animal["name"])
                        st.markdown("[Фото дереккөзі: Wikipedia] (https://en.wikipedia.org/wiki/" + animal["wiki"].replace(" ","_") + ")")
                    else: st.info("Бұл түрдің фотосын ресми Қызыл кітап порталынан қараңыз.")
                except Exception:
                    st.info("Бұл түрдің фотосын ресми Қызыл кітап порталынан қараңыз.")
            with right:
                st.subheader(animal["name"])
                st.caption(animal["latin"])
                st.markdown(f"**Таралу аймағы:** {animal['habitat']}")
                st.markdown(f"**Биологиялық ерекшелігі:** {animal['bio']}")
                st.markdown(f"**Қауіп факторлары:** {animal['threat']}")
                st.markdown(f"**Қорғау жолдары:** {animal['protect']}")
                st.caption(animal["status"])
    heading("Ұлттық парктер мен қорықтар")
    parks=[("Алтын-Емел ұлттық паркі","Жетісу облысы. Әншіқұм, Ақтау және Қатутау таулары, шөлейт және тау экожүйелері."),("Көлсай көлдері ұлттық паркі","Алматы облысы. Көлсай және Қайыңды көлдері, шыршалы орман мен тау ландшафттары."),("Шарын ұлттық паркі","Алматы облысы. Шарын шатқалы және өзен аңғарының табиғи кешендері."),("Қорғалжын қорығы","Ақмола облысы. Теңіз–Қорғалжын көлдер жүйесі, су құстары мен қоқиқаздардың маңызды мекені.")]
    cols=st.columns(2)
    for i,(name,desc) in enumerate(parks):
        with cols[i%2]: card("🏞️ "+name,desc)
    action_box("Жабайы жануарларды мазалама, қорғалатын аумақтың ережесін сақта және табиғи мекенін қорға.")

# ---------------- PAGE 6 ----------------
elif page == "Жасыл өмір":
    heading("Жасыл өмір және қоғамға пайдалы әрекет","Үйде, оқу орнында және қалада қолдануға болатын құралдар.")
    tab1,tab2,tab3,tab4=st.tabs(["Үйдегі үнем","Жасыл энергия","Экологиялық көмекші","Білім және құқық"])
    with tab1:
        st.subheader("Үйдегі ресурстарды үнемдеу")
        water=st.slider("Күніне пайдаланатын су (литр)",0,400,120)
        electricity=st.slider("Күніне электр (кВт·сағ)",0.0,20.0,3.0)
        st.info(f"Апталық су тұтынуы: {water*7:,} литр. Апталық электр тұтынуы: {electricity*7:.1f} кВт·сағ.")
        for label in ["Қажетсіз жарықты сөндіремін","Су ағатын кранды уақытында жөндетемін","Құрылғыларды босқа қуатта қалдырмаймын","Қыста жылуды босқа жоғалтпаймын"]:
            st.checkbox(label,key="home_"+label)
    with tab2:
        st.subheader("Күн панелінің шартты өтелу есебі")
        cost=st.number_input("Жүйенің болжамды құны (теңге)",min_value=100000,value=1500000,step=100000)
        saving=st.number_input("Айлық үнем (теңге)",min_value=0,value=25000,step=1000)
        if saving>0: st.metric("Шартты өтелу мерзімі",f"{cost/saving/12:.1f} жыл")
        else: st.warning("Айлық үнем нөлден жоғары болуы керек.")
        a,b=st.columns(2)
        with a: card("☀️ Күн энергиясы","Күн сәулесін фотоэлектр панельдері арқылы электр энергиясына айналдырады.")
        with b: card("🌬️ Жел энергиясы","Жел турбиналары қозғалыс энергиясын электр энергиясына айналдырады.")
    with tab3:
        st.subheader("Эко-көмекші")
        question=st.text_input("Сұрағыңды жаз",placeholder="Мысалы: батарейканы қайда тапсырамын?",key="eco_helper_question")
        if st.button("Жауап алу",key="eco_helper_btn"):
            q=question.lower()
            match=next((r for r in waste_rules if any(t in q for t in r["terms"])),None)
            if match: st.success(match["where"]+" "+match["how"])
            elif "ауа" in q or "алматы" in q: st.info("Қаладағы ауа сапасын «Қазақстан экологиясы» бөлімінен AQI арқылы тексер немесе Қазгидрометтің ресми картасын аш.")
            elif "су" in q: st.info("Кранды қажетсіз ашық қалдырма, ағып тұрған жерді жөнде және суды тиімді пайдалан.")
            elif "қызыл кітап" in q or "барыс" in q: st.info("Қызыл кітап бөлімінен жануарлардың таралуы, биологиясы және қорғау жолдарын оқы.")
            else: st.info("Сұрағыңды нақтырақ жаз: ауа сапасы, су үнемдеу, пластик, батарейка, электроника немесе Қызыл кітап жануары.")
    with tab4:
        a,b=st.columns(2)
        with a: card("📚 Жоба идеялары","Мектептегі қалдық аудиті; су тұтынуды зерттеу; ауладағы жасыл аймақ картасы; жастардың экологиялық санасы туралы сауалнама.")
        with b: card("⚖️ Экологиялық құқық","Қазақстан Республикасының Экологиялық кодексі, экологиялық ақпаратқа қол жеткізу және қоршаған ортаны қорғау жөніндегі нормалар.")
        st.link_button("Әділет — нормативтік құқықтық актілер", "https://adilet.zan.kz/kaz")
        st.link_button("ҚР мемлекеттік органдары", "https://www.gov.kz/")
    action_box("Бүгін бір ресурсты үнемде: суды, электр қуатын немесе қағазды.")

# ---------------- Footer ----------------
st.markdown("---")
st.markdown(f"<div style='text-align:center;padding:10px;color:#718176;font-size:.8rem'><b style='color:#24583e'>ECOQAZAQSTAN</b> · Табиғатқа ортақ жауапкершілік<br>Қатысушы: {USER} · Жеке ұпайлар осы құрылғыдағы дерекқорда сақталады.</div>",unsafe_allow_html=True)
