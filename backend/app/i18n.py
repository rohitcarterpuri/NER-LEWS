"""Alert message templates. Non-English texts were drafted by the developer/AI and are
FLAGGED FOR NATIVE-SPEAKER REVIEW before any real deployment (see DECISIONS.md)."""

LANGS = {
    "en": {"name": "English", "native": "English", "review": "source"},
    "hi": {"name": "Hindi", "native": "हिन्दी", "review": "pending native review"},
    "as": {"name": "Assamese", "native": "অসমীয়া", "review": "pending native review"},
    "bn": {"name": "Bengali", "native": "বাংলা", "review": "pending native review"},
    "ne": {"name": "Nepali", "native": "नेपाली", "review": "pending native review"},
    "lus": {"name": "Mizo", "native": "Mizo ṭawng", "review": "pending native review (low confidence)"},
}

LEVEL_NAMES = {
    "en": ["Low", "Moderate", "High", "Severe"],
    "hi": ["निम्न", "मध्यम", "उच्च", "गंभीर"],
    "as": ["নিম্ন", "মধ্যম", "উচ্চ", "গুৰুতৰ"],
    "bn": ["নিম্ন", "মাঝারি", "উচ্চ", "গুরুতর"],
    "ne": ["न्यून", "मध्यम", "उच्च", "गम्भीर"],
    "lus": ["Hniam", "Pangngai", "Sâng", "Hlauhawm em em"],
}

TEMPLATE = {
    "en": "LANDSLIDE {level} ALERT - {district}: heavy rain has raised landslide risk. {advice} - NER-LEWS {time}",
    "hi": "भूस्खलन {level} चेतावनी - {district}: भारी वर्षा से भूस्खलन का खतरा बढ़ गया है। {advice} - NER-LEWS {time}",
    "as": "ভূমিস্খলন {level} সতৰ্কবাণী - {district}: প্ৰবল বৰষুণৰ ফলত ভূমিস্খলনৰ আশংকা বৃদ্ধি পাইছে। {advice} - NER-LEWS {time}",
    "bn": "ভূমিধস {level} সতর্কতা - {district}: ভারী বৃষ্টিতে ভূমিধসের ঝুঁকি বেড়েছে। {advice} - NER-LEWS {time}",
    "ne": "पहिरो {level} चेतावनी - {district}: भारी वर्षाले पहिरोको जोखिम बढेको छ। {advice} - NER-LEWS {time}",
    "lus": "LEI MIN {level} VAUKHÂNNA - {district}: ruahpui avangin lei min theihna a sâng ta. {advice} - NER-LEWS {time}",
}

ADVICE = {  # index by level (2=High, 3=Severe; 1=Moderate used for advisories)
    "en": {1: "Stay alert and follow local updates.",
           2: "Avoid travel on hill roads; keep away from slopes and streams.",
           3: "Move to a safe place away from slopes now; follow district administration instructions."},
    "hi": {1: "सतर्क रहें और स्थानीय सूचनाओं पर ध्यान दें।",
           2: "पहाड़ी सड़कों पर यात्रा से बचें; ढलानों और नालों से दूर रहें।",
           3: "तुरंत ढलानों से दूर सुरक्षित स्थान पर जाएँ; जिला प्रशासन के निर्देशों का पालन करें।"},
    "as": {1: "সজাগ থাকক আৰু স্থানীয় বাতৰিৰ প্ৰতি লক্ষ্য ৰাখক।",
           2: "পাহাৰীয়া পথত যাত্ৰা নকৰিব; ঢাল আৰু জুৰিৰ পৰা আঁতৰত থাকক।",
           3: "এতিয়াই ঢালৰ পৰা আঁতৰি সুৰক্ষিত স্থানলৈ যাওক; জিলা প্ৰশাসনৰ নিৰ্দেশনা মানি চলক।"},
    "bn": {1: "সতর্ক থাকুন এবং স্থানীয় খবরের দিকে নজর রাখুন।",
           2: "পাহাড়ি রাস্তায় যাতায়াত এড়িয়ে চলুন; ঢাল ও ঝোরা থেকে দূরে থাকুন।",
           3: "এখনই ঢাল থেকে দূরে নিরাপদ স্থানে যান; জেলা প্রশাসনের নির্দেশ মেনে চলুন।"},
    "ne": {1: "सतर्क रहनुहोस् र स्थानीय सूचनामा ध्यान दिनुहोस्।",
           2: "पहाडी सडकमा यात्रा नगर्नुहोस्; भिर र खोलाबाट टाढा रहनुहोस्।",
           3: "तुरुन्तै भिरबाट टाढा सुरक्षित ठाउँमा जानुहोस्; जिल्ला प्रशासनको निर्देशन पालना गर्नुहोस्।"},
    "lus": {1: "Fimkhur la, hmun dinhmun thar ngaihven rawh.",
            2: "Tlang kawngpuiah zin suh; tlang pang leh lui kam hnaih suh.",
            3: "Tûnah hian tlang pang hla takah hmun him zawkah insawn rawh; district administration thupêk zawm rawh."},
}


def render(lang: str, district: str, level: int, time: str) -> str:
    lang = lang if lang in TEMPLATE else "en"
    return TEMPLATE[lang].format(level=LEVEL_NAMES[lang][level].upper() if lang in ("en", "lus") else LEVEL_NAMES[lang][level],
                                 district=district, advice=ADVICE[lang][max(1, level)], time=time)


def render_all(district: str, level: int, time: str) -> dict:
    return {l: render(l, district, level, time) for l in TEMPLATE}
