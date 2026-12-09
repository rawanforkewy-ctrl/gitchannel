import pytest

from bot import detectors as d

LINKS = [
    "k.com", "k.xx", "abc.qwe", "visit google.com now", "https://x.y", "http://1", "www.site",
    "t.me/joinchat/abc", "tg://resolve?domain=x", "discord.gg/abc", "موقع.com", "اكو رابط k.xx هنا",
    "example dot com", "example[.]com", "example (dot) com", "example نقطة com", "example,com",
    "example،com", "ｇｏｏｇｌｅ．ｃｏｍ", "goo​gle.com", "google .com", "google. com", "192.168.1.1",
    "[click](http://x)", "<a href='x'>y</a>", "file.txt", "Mr.Smith", "K.COM", "sub.domain.co.uk",
    "𝐠𝐨𝐨𝐠𝐥𝐞.𝐜𝐨𝐦",
]
NOT_LINKS = [
    "", "مرحبا بالجميع", "السعر 3.5 دينار", "version 2.0", "e.g", "1.2.3", "hello world",
    "مرحبا.كيفك", "a. b", "dotted line", "10,000 دينار",
]


@pytest.mark.parametrize("text", LINKS)
def test_links_detected(text):
    assert d.contains_link(d.normalize(text)), text


@pytest.mark.parametrize("text", NOT_LINKS)
def test_not_links(text):
    assert not d.contains_link(d.normalize(text)), text


@pytest.mark.parametrize("text", ["07701234567", "+964 770 123 4567", "00964-770-123-4567", "٠٧٧٠١٢٣٤٥٦٧"])
def test_phones(text):
    assert d.contains_phone(d.normalize(text))


@pytest.mark.parametrize("text", ["2024", "سعر 25000", "12:30"])
def test_not_phones(text):
    assert not d.contains_phone(d.normalize(text))


def test_english():
    assert d.contains_english(d.normalize("hello"))
    assert d.contains_english(d.normalize("ｈｉ"))
    assert d.contains_english(d.normalize("𝐡𝐢"))
    assert not d.contains_english(d.normalize("مرحبا ١٢٣"))


def test_word_matcher():
    m = d.WordMatcher(["bomb", "al qaeda", "سلاح", "c++", "إرهاب"])
    f = lambda t: m.find(d.normalize_words(t))  # noqa: E731
    assert f("a BOMB here") == "bomb"
    assert f("bombastic") is None
    assert f("al   qaeda group") == "al qaeda"
    assert f("بيع سِلاح") == "سلاح"  # diacritics ignored
    assert f("بيع سـلاح") == "سلاح"  # tatweel ignored
    assert f("ارهاب") == "إرهاب"  # alef forms unified
    assert f("i like c++") == "c++"
    assert f("nothing") is None
    assert len(m) == 5


@pytest.mark.parametrize("text", [
    "كسرة",
    "كسـ،ـرة",
    "ك س ر ة",
    "الكسرة",
    "الكسرات",
    "kasra",
    "kasrah",
    "ksra",
    "k-s-r-a",
    "كيرنا",
    "كيره",
    "والكسرة",
    "ك.س.ر.ة",
    "كس\nرة",
    "كس\r\nرة",
    "كسر\nة",
    "KASRA", "كككسسسرررة", "kسرة", "ك5س5ر5ة", "بالكسرة", "للكسرة", "ksrh", "kesra", "شوفوا الكسرة هنا",
])
def test_kasra_variants_detected(text):
    assert d.contains_kasra(text), text


COMMON_WORDS = """
شكرا شكراً مشكور ذكرنا تذكرة تذكير ذكرى بكرا بكره باكر مبكر كراج كرة كرسي كراسي كريم الكرم كرامة
انكسر كسر كسرت كسرنا يكسر مكسور كسور كاسر كاسرة كسرى مكسرات كسرتها الكسر تكسير انكسار
السكر سكر سكران عسكر عسكري معسكر مسكرات اكسسوارات كرنب كركم كرز تكرار مكرر كرر يكرر
بركة مبارك تبارك شركة مشاركة اشترك اشتراك مشترك تحرك حركة متحرك مركز مراكز ركن ركب مركب
كتاب كتب مكتبة كلام كلمة اكبر كبير كثير كيف كانت كان يكون مكان سكن مسكن ساكن مسكين
سكوت ساكت كسل كسلان كسب مكسب كسوة اكسجين كسوف سكة سكين مسك تمسك امسك سرك سرير سريع
مسرور سرور اسرار سر يسر تيسير كرسي كوكب كاس كأس كيس اكياس كرتون كرفان كرك كرخ كربلاء
مركزي ركض ركوع سجود ذكر ذاكرة مذكرة مذكور تذكر فكر فكرة مفكر تفكير شكر شاكر يشكر مشكورين
حسرة كسرة_خبز_ليست_مقصودة مسكرة سكرة سكرتير سكرتيرة كوسة كرسيات كهرباء كرامات تكريم اكرام
kiss scar sakura casino christmas caesar crisis across class cars career crest kosher kursk
""".split()
COMMON_WORDS.remove("كسرة_خبز_ليست_مقصودة")


@pytest.mark.parametrize("text", ["مرحبا بالجميع", "ks", "breakfast", "كس", "الكرم جميل", *COMMON_WORDS])
def test_kasra_clean_text_not_detected(text):
    assert not d.contains_kasra(text), text


def test_kasra_not_triggered_by_ordinary_sentences():
    for sentence in ("شكرا لكم على المتابعة وبكرا نكمل", "ذكرنا بالمنشور السابق موعد التذكرة",
                     "انكسر الكرسي بالكراج", "السكر والمكسرات بالسوق"):
        assert not d.contains_kasra(sentence), sentence


def test_flood_and_duplicate():
    r = d.RateTracker()
    assert r.flood("a", 1, [[3, 10]]) is None
    assert r.flood("a", 2, [[3, 10]]) is None
    assert sorted(r.flood("a", 3, [[3, 10]])) == [1, 2, 3]
    assert r.flood("a", 4, [[3, 10]]) is None  # reset after a burst
    assert not r.duplicate("a", "x", 60, 2)
    assert r.duplicate("a", "x", 60, 2)
    assert not r.duplicate("b", "x", 60, 2)
