import base64
import io
import json
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from siniflar import (KATEGORILER, NORMAL_KATEGORI, AnalizServisi, DentaVisionHatasi, HataTuru,
                      HataYoneticisi, Kullanici, Rapor, Rontgen, isaretli_goruntu, tum_bulgular)

KLASOR = Path(__file__).resolve().parent

GUVEN_ESIGI = 0.30
CAKISMA_TEMIZLE = True
ETIKET_STILI = "ad"
SECILI_BULGULAR = [ad for ad, kat in tum_bulgular() if kat != NORMAL_KATEGORI]

SAYFALAR = ["Röntgen Yükle", "Analiz Et", "Rapor Oluştur"]
IKONLAR = {"Röntgen Yükle": "🖼️", "Analiz Et": "🔍", "Rapor Oluştur": "📄"}

st.set_page_config(page_title="DentaVision AI", page_icon="🦷", layout="wide", initial_sidebar_state="expanded")


def h(icerik: str) -> None:
    st.markdown("\n".join(s.strip() for s in icerik.splitlines()), unsafe_allow_html=True)


def resim_goster(goruntu) -> None:
    try:
        st.image(goruntu, width="stretch")
    except TypeError:
        st.image(goruntu, use_container_width=True)


def sayfaya_git(sayfa: str) -> None:
    st.session_state.sayfa = sayfa


def dosya_indir(icerik: bytes, dosya_adi: str, tur: str) -> None:
    veri = base64.b64encode(icerik).decode()
    components.html(f"""<script>
    // {time.time_ns()}
    const bayt = Uint8Array.from(atob("{veri}"), c => c.charCodeAt(0));
    const belge = window.parent.document;
    const bag = belge.createElement("a");
    bag.href = window.parent.URL.createObjectURL(new Blob([bayt], {{type: "{tur}"}}));
    bag.download = {json.dumps(dosya_adi)};
    belge.body.appendChild(bag);
    bag.click();
    bag.remove();
    window.parent.setTimeout(() => window.parent.URL.revokeObjectURL(bag.href), 60000);
    </script>""", height=0)


LOGO = base64.b64encode((KLASOR / "logo.svg").read_bytes()).decode() if (KLASOR / "logo.svg").exists() else ""

h("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');
:root {--baslik:'Plus Jakarta Sans','Inter',sans-serif; --metin:'Inter',sans-serif;
       --beyaz:#FFFFFF; --acik:#EAF8FF; --soluk:#B9D3E6; --silik:#7FA3BF; --mavi:#36D7F2; --cizgi:#1D4068;}
html, body, .stApp, [class*="css"], p, span, label, input, button, textarea {font-family:var(--metin);
       -webkit-font-smoothing:antialiased; -moz-osx-font-smoothing:grayscale;}
.stApp {background: radial-gradient(1100px 520px at 90% -10%, #0D5690 0%, rgba(13,86,144,0) 62%),
        linear-gradient(180deg,#071A33 0%,#06152B 100%);}
[data-testid="stHeader"] {background:transparent;}
.block-container {padding-top:1.8rem; max-width:1300px;}
#MainMenu, footer {visibility:hidden;}
h1,h2,h3,h4 {font-family:var(--baslik) !important; color:var(--beyaz) !important; font-weight:800 !important;}
.stApp p, .stApp li {color:var(--acik); font-size:15.5px;}

[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {color:var(--beyaz) !important; font-weight:700 !important;
       font-size:15px !important;}
[data-testid="stTextInput"] input {font-size:16px; font-weight:600; color:#fff; background:#0E2748; border-radius:10px;}
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {font-size:15.5px; font-weight:600; background:#0E2748; border-radius:10px;}
[data-testid="stRadio"] label p {font-size:15.5px !important; font-weight:600 !important; color:var(--acik) !important;}
[data-testid="stCaptionContainer"] p {color:var(--soluk) !important; font-size:13.5px !important; font-weight:500;}
[data-testid="stAlert"] p {font-size:15px !important; font-weight:600;}

[data-testid="stSidebar"] {background:linear-gradient(180deg,#0B2245 0%,#081A36 100%); border-right:1px solid var(--cizgi);}
.logo {display:flex; align-items:center; gap:13px; padding:6px 4px 20px; border-bottom:1px solid var(--cizgi); margin-bottom:18px;}
.logo .ad {font-family:var(--baslik); color:#fff; font-weight:800; font-size:24px; line-height:1.05; letter-spacing:-.6px;}
.logo .ad span {color:var(--mavi);}
.logo .alt {color:var(--silik); font-size:10.5px; font-weight:800; letter-spacing:2px; margin-top:5px;}
[data-testid="stSidebar"] [role="radiogroup"] {gap:8px;}
[data-testid="stSidebar"] [role="radiogroup"] label {width:100%; padding:14px 16px; border-radius:13px; margin:0;
        border:1px solid transparent; transition:all .15s ease; cursor:pointer;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {display:none;}
[data-testid="stSidebar"] [role="radiogroup"] label p {font-family:var(--baslik); color:#D3E6F3 !important;
        font-size:16.5px !important; font-weight:700 !important; letter-spacing:-.1px;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background:rgba(54,215,242,.09);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        background:linear-gradient(100deg,#1677C9,#2A9BE0); border-color:#5BBDF2; box-shadow:0 8px 22px rgba(22,119,201,.38);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {color:#fff !important; font-weight:800 !important;}
.yan-not {color:var(--silik); font-size:12.5px; font-weight:600; line-height:1.6; margin-top:24px; padding-top:16px;
        border-top:1px solid var(--cizgi);}

.bant {position:relative; overflow:hidden; border:1px solid var(--cizgi); border-radius:22px; padding:28px 34px; margin-bottom:26px;
       background:linear-gradient(115deg,#0A2040 0%,#0D365A 55%,#0D5690 100%); box-shadow:0 14px 40px rgba(0,0,0,.25);}
.bant:after {content:""; position:absolute; right:-70px; top:-90px; width:320px; height:320px; border-radius:50%;
       background:radial-gradient(circle,rgba(54,215,242,.30),rgba(54,215,242,0) 70%);}
.bant .b {font-family:var(--baslik); color:#fff; font-size:46px; font-weight:800; letter-spacing:-1.6px; line-height:1.02;}
.bant .b span {color:var(--mavi);}
.bant .a {font-family:var(--baslik); color:#E3F6FF; font-size:20px; font-weight:700; margin-top:8px; letter-spacing:-.2px;}
.sayfa-baslik {font-family:var(--baslik); color:#fff; font-size:31px; font-weight:800; letter-spacing:-.8px; margin:2px 0 4px;}
.sayfa-alt {color:var(--soluk); font-size:16px; font-weight:500; margin-bottom:18px;}
.kart-baslik {font-family:var(--baslik); color:#fff; font-size:18px; font-weight:800; margin:2px 0 12px; letter-spacing:-.3px;}

[data-testid="stVerticalBlockBorderWrapper"] {background:rgba(10,32,64,.80); border-color:var(--cizgi) !important; border-radius:18px;}
.kontrol {display:flex; align-items:center; padding:13px 15px; border-radius:12px; background:#102C50;
          margin-bottom:8px; font-size:15.5px; font-weight:700; color:#fff;}
.ik {display:inline-flex; width:26px; height:26px; border-radius:8px; align-items:center; justify-content:center;
     font-weight:900; font-size:13px; margin-right:12px;}
.ik.ok {background:rgba(85,229,189,.18); color:#55E5BD;}
.ik.uyari {background:rgba(255,180,91,.18); color:#FFB45B;}
.ozet {display:flex; gap:12px; flex-wrap:wrap; margin:0 0 18px;}
.ozet .o {background:#0E2748; border:1px solid var(--cizgi); border-radius:14px; padding:12px 18px; color:#fff;
          font-size:15.5px; font-weight:700;}
.ozet .o b {font-family:var(--baslik); font-size:24px; font-weight:800; margin-right:8px;}
.bulgu {display:flex; align-items:center; gap:12px; background:#102C50; border:1px solid #1B4270; border-radius:12px;
        padding:13px 15px; margin-bottom:9px; color:#fff; font-weight:700; font-size:16px;}
.bulgu .no {display:inline-flex; min-width:30px; height:30px; border-radius:9px; align-items:center; justify-content:center;
            color:#08162C; font-weight:900; font-size:14px;}
.bulgu .k {font-family:var(--baslik); color:#fff; font-weight:800; font-size:15px; margin-left:auto;
           background:rgba(255,255,255,.07); border-radius:8px; padding:3px 9px;}
.bos {text-align:center; padding:50px 20px; color:var(--soluk); font-size:17px; font-weight:600;}
.bos .i {font-size:46px; margin-bottom:6px;}
.yasal {color:var(--soluk); font-size:13.5px; font-weight:500; margin-top:14px; line-height:1.55;}
.yasal b {color:#fff;}
.dosya-adi {margin-top:10px; padding:9px 12px; border-radius:10px; background:#0E2748; border:1px dashed #2F5F8A;
            color:var(--acik); font-size:12.5px; font-weight:600; word-break:break-all;}

.stButton > button, .stDownloadButton > button {width:100%; min-height:52px; border-radius:13px; border:none;
        background:linear-gradient(100deg,#1677C9,#36D7F2); box-shadow:0 8px 22px rgba(22,119,201,.30);}
.stButton > button p, .stDownloadButton > button p {font-family:var(--baslik); font-size:17px !important;
        font-weight:800 !important; color:#fff !important; letter-spacing:-.1px;}
.stButton > button:hover, .stDownloadButton > button:hover {box-shadow:0 0 26px rgba(54,215,242,.45); transform:translateY(-1px);}
.stButton > button:disabled {background:#1D3A5C; box-shadow:none;}
.stButton > button:disabled p {color:#7FA3BF !important;}
.stTabs [data-baseweb="tab-list"] {gap:8px;}
.stTabs [data-baseweb="tab"] p {font-family:var(--baslik); font-size:15.5px !important; font-weight:700 !important;}
.stTabs [aria-selected="true"] p {color:#fff !important;}
[data-testid="stFileUploaderDropzone"] {background:#0E2748; border:2px dashed #2F5F8A; border-radius:16px; padding:22px;}
[data-testid="stFileUploaderDropzone"] span, [data-testid="stFileUploaderDropzone"] small {font-weight:600;}
[data-testid="stImage"] img {border-radius:14px; border:1px solid var(--cizgi);}
</style>
""")


def dosya_imzasi(yol: Path) -> str:
    return f"{yol.stat().st_size}-{yol.stat().st_mtime_ns}" if yol.exists() else "yok"


@st.cache_resource(show_spinner="Model yükleniyor...", max_entries=1)
def servis_olustur(model_yolu: str, model_imzasi: str):
    return AnalizServisi(model_yolu).modeliYukle()


MODEL_YOLU = KLASOR / "best.pt"
MODEL_IMZASI = dosya_imzasi(MODEL_YOLU)

try:
    servis = servis_olustur(str(MODEL_YOLU), MODEL_IMZASI)
except DentaVisionHatasi as hata:
    st.error(f"**{hata.hataTuru.value}:** {hata.mesaj}")
    st.stop()


@st.cache_data(show_spinner=False, max_entries=30)
def analiz_calistir(_rontgen: Rontgen, kimlik: str, model_imzasi: str, guven: float, cakisma_temizle: bool,
                    secili_bulgular: list[str]):
    return servis.analizEt(_rontgen, guven, cakisma_temizle, secili_bulgular)


def rontgeni_temizle() -> None:
    st.session_state.rontgen = None
    st.session_state.analiz = None
    st.session_state.hasta_adi = ""


for anahtar, deger in {"sayfa": SAYFALAR[0], "kullanici": Kullanici(), "rontgen": None, "analiz": None,
                       "hasta_adi": ""}.items():
    if anahtar not in st.session_state:
        st.session_state[anahtar] = deger

hy = HataYoneticisi()

with st.sidebar:
    logo_img = f'<img src="data:image/svg+xml;base64,{LOGO}" width="46" height="46">' if LOGO else "🦷"
    h(f"""<div class="logo">{logo_img}<div><div class="ad">DentaVision <span>AI</span></div>
    <div class="alt">DİŞ RÖNTGENİ ANALİZİ</div></div></div>""")
    st.radio("Menü", SAYFALAR, key="sayfa", label_visibility="collapsed",
             format_func=lambda s: f"{IKONLAR[s]}   {s}")
    h("""<div class="yan-not">Akademik prototiptir.<br>Klinik teşhis yerine geçmez.</div>""")

sayfa = st.session_state.sayfa

h("""<div class="bant"><div class="b">DentaVision <span>AI</span></div>
<div class="a">Yapay Zekâ Destekli Diş Röntgeni Analiz Sistemi</div></div>""")


def sayfa_basligi(baslik: str, alt: str) -> None:
    h(f'<div class="sayfa-baslik">{IKONLAR.get(baslik, "")} {baslik}</div><div class="sayfa-alt">{alt}</div>')


if sayfa == "Röntgen Yükle":
    sayfa_basligi("Röntgen Yükle", "Panoramik diş röntgenini yükleyin veya örnek bir röntgen seçin.")
    sol, sag = st.columns([1.4, 1], gap="large")

    with sol:
        with st.container(border=True):
            kaynak = st.radio("Kaynak", ["Kendi dosyam", "Örnek röntgen"], horizontal=True,
                              label_visibility="collapsed", on_change=rontgeni_temizle)
            yeni = None
            if kaynak == "Örnek röntgen":
                ornekler = sorted(p for p in (KLASOR / "ornekler").glob("*") if p.suffix.lower() in Rontgen.UZANTILAR)
                if ornekler:
                    secim = st.selectbox("Örnek röntgen", ornekler, label_visibility="collapsed",
                                         format_func=lambda p: f"Örnek röntgen {ornekler.index(p) + 1}")
                    yeni = Rontgen(str(secim), gorunen_ad=f"Örnek röntgen {ornekler.index(secim) + 1}")
                else:
                    st.info("Örnek röntgen bulunamadı.")
            else:
                dosya = st.file_uploader("Panoramik röntgen (JPG, PNG, BMP)", type=None,
                                         label_visibility="collapsed", on_change=rontgeni_temizle)
                if dosya is not None:
                    yeni = Rontgen(dosya.name, veri=dosya.getvalue())

            if yeni is not None:
                _, engel = hy.hataYakala(yeni.yukle, HataTuru.DESTEKLENMEYEN_DOSYA, "Dosya yüklenemedi.")
                if engel:
                    st.error(f"**{engel.hataTuru.value}:** {engel.mesaj}")
                    rontgeni_temizle()
                else:
                    if st.session_state.rontgen is None or st.session_state.rontgen.kimlik != yeni.kimlik:
                        rontgeni_temizle()
                        st.session_state.rontgen = yeni
                    resim_goster(yeni.goruntu)
            elif st.session_state.rontgen is not None:
                resim_goster(st.session_state.rontgen.goruntu)
                st.caption(f"Yüklü röntgen: {st.session_state.rontgen.ad}")

    with sag:
        rontgen = st.session_state.rontgen
        with st.container(border=True):
            h('<div class="kart-baslik">Ön kontrol</div>')
            if rontgen is None:
                h('<div class="kontrol"><span><span class="ik uyari">…</span>Röntgen bekleniyor</span></div>')
            else:
                kontroller = rontgen.dogrula(hy)
                simge = {"ok": "✓", "uyari": "!"}
                h("".join(f'<div class="kontrol"><span><span class="ik {c["durum"]}">{simge.get(c["durum"], "!")}'
                          f'</span>{c["kontrol"]}</span></div>' for c in kontroller))
                for u in hy.uyarilar:
                    st.warning(u.mesaj)
                h('<div class="yasal">Bu kontrol yalnızca görüntü kalitesine bakar; '
                  'dosyanın gerçekten bir diş röntgeni olduğunu doğrulamaz.</div>')
            st.write("")
            st.button("🔍  Analiz Et", type="primary", disabled=rontgen is None,
                      on_click=sayfaya_git, args=("Analiz Et",))

elif sayfa == "Analiz Et":
    sayfa_basligi("Analiz Et", "Yapay zekâ röntgendeki olası bulguları tespit eder ve görüntü üzerinde işaretler.")
    rontgen = st.session_state.rontgen
    if rontgen is None:
        with st.container(border=True):
            h('<div class="bos"><div class="i">🖼️</div>Önce bir röntgen yükleyin.</div>')
            st.button("Röntgen Yükle", on_click=sayfaya_git, args=("Röntgen Yükle",))
    elif not st.session_state.kullanici.yetkiKontrol("analiz_baslat"):
        st.error(f"**{HataTuru.YETKI_YOK.value}:** Bu kullanıcının analiz başlatma yetkisi yok.")
    else:
        with st.spinner("Röntgen analiz ediliyor..."):
            bulgular, hata = hy.hataYakala(lambda: analiz_calistir(rontgen, rontgen.kimlik, MODEL_IMZASI,
                                                                   GUVEN_ESIGI, CAKISMA_TEMIZLE, SECILI_BULGULAR),
                                           HataTuru.ANALIZ_BASARISIZ,
                                           "Analiz sırasında bir hata oluştu, lütfen tekrar deneyin.")
        if hata:
            st.error(f"**{hata.hataTuru.value}:** {hata.mesaj}")
        else:
            st.session_state.analiz = bulgular
            isaretli = isaretli_goruntu(rontgen.goruntu, bulgular, ETIKET_STILI)

            sayim = {}
            for b in bulgular:
                sayim[b.kategori] = sayim.get(b.kategori, 0) + 1
            if sayim:
                h('<div class="ozet">' + "".join(
                    f'<div class="o"><b style="color:{KATEGORILER[k]["renk"]}">{v}</b>{k}</div>'
                    for k, v in sayim.items() if k in KATEGORILER) + "</div>")

            sol, sag = st.columns([1.75, 1], gap="large")
            with sol:
                with st.container(border=True):
                    t1, t2 = st.tabs(["İşaretli röntgen", "Orijinal"])
                    with t1:
                        resim_goster(isaretli)
                    with t2:
                        resim_goster(rontgen.goruntu)
            with sag:
                with st.container(border=True):
                    h(f'<div class="kart-baslik">Tespit edilen bulgular ({len(bulgular)})</div>')
                    if not bulgular:
                        h('<div class="bos"><div class="i">🔍</div>Model bu röntgende bulgu tespit etmedi.<br>'
                          'Bu sonuç hastanın sağlıklı olduğu anlamına gelmez.</div>')
                    h("".join(f'<div class="bulgu"><span class="no" style="background:{b.renk}">{b.no}</span>'
                              f'{b.ad}<span class="k">{b.yuzde}</span></div>' for b in bulgular))
                    st.write("")
                    st.button("📄  Rapor Oluştur", type="primary", on_click=sayfaya_git, args=("Rapor Oluştur",))
                    h('<div class="yasal">Sonuçlar yapay zekâ tahminidir; yüzdeler hastalık olasılığı değil, '
                      'modelin güven skorudur. Nihai değerlendirme hekime aittir.</div>')

else:
    sayfa_basligi("Rapor Oluştur", "Tespit edilen bulgular ve güven skorlarıyla ön değerlendirme raporu.")
    rontgen, bulgular = st.session_state.rontgen, st.session_state.analiz
    if rontgen is None or bulgular is None:
        with st.container(border=True):
            h('<div class="bos"><div class="i">📄</div>Rapor oluşturmak için önce bir röntgeni analiz edin.</div>')
            hedef = "Röntgen Yükle" if rontgen is None else "Analiz Et"
            st.button(hedef, on_click=sayfaya_git, args=(hedef,))
    elif not st.session_state.kullanici.yetkiKontrol("rapor_olustur"):
        st.error(f"**{HataTuru.YETKI_YOK.value}:** Bu kullanıcının rapor oluşturma yetkisi yok.")
    else:
        k = st.session_state.kullanici
        sol, sag = st.columns([1, 2.3], gap="large")
        with sol:
            with st.container(border=True):
                h('<div class="kart-baslik">Rapor bilgileri</div>')
                if "hasta_girdisi" not in st.session_state:
                    st.session_state.hasta_girdisi = st.session_state.hasta_adi
                st.text_input("Hasta adı", key="hasta_girdisi", placeholder="Örn. Ahmet Yılmaz")
                st.session_state.hasta_adi = st.session_state.hasta_girdisi
                k.ad = st.text_input("Hekim adı", value=k.ad)
                png = io.BytesIO()
                isaretli_goruntu(rontgen.goruntu, bulgular, ETIKET_STILI).save(png, format="PNG")
                rapor = Rapor(bulgular, rontgen.ad, k, png.getvalue(), hasta_adi=st.session_state.hasta_adi,
                              guven_esigi=GUVEN_ESIGI)
                rapor_html = rapor.olustur()
                st.write("")
                indir = st.button("⬇️  Raporu indir")
                indir_pdf = st.button("📕  PDF olarak kaydet")
                h(f'<div class="dosya-adi">{Path(rapor.dosyaAdi()).stem}</div>'
                  '<div class="yasal"><b>Raporu indir</b> tarayıcıda açılan HTML dosyasını, <b>PDF olarak kaydet</b> '
                  'yazdırmaya hazır PDF dosyasını indirir.</div>')
                if indir:
                    dosya_indir(rapor_html.encode("utf-8"), rapor.dosyaAdi(), "text/html")
                if indir_pdf:
                    pdf, hata = hy.hataYakala(rapor.pdfOlustur, HataTuru.PDF_OLUSTURULAMADI, "PDF oluşturulamadı.")
                    if hata:
                        st.error(f"**{hata.hataTuru.value}:** {hata.mesaj}")
                    else:
                        dosya_indir(pdf, rapor.dosyaAdi("pdf"), "application/pdf")
        with sag:
            components.html(rapor_html, height=920, scrolling=True)
