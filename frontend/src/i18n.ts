// UI strings. Alert *messages* come from the backend in all 6 languages; UI chrome is translated
// for English + Hindi (others fall back to English). Non-English text pending native review.
export type Lang = 'en' | 'hi' | 'as' | 'bn' | 'ne' | 'lus'
export const LANG_LABELS: Record<Lang, string> = { en: 'English', hi: 'हिन्दी', as: 'অসমীয়া', bn: 'বাংলা', ne: 'नेपाली', lus: 'Mizo' }

const T: Record<string, Partial<Record<Lang, string>>> = {
  title: { en: 'NER Landslide Early Warning', hi: 'पूर्वोत्तर भूस्खलन पूर्व चेतावनी' },
  overview: { en: 'Overview', hi: 'सारांश' },
  live: { en: 'Live', hi: 'लाइव' },
  simulate: { en: 'Simulate', hi: 'सिमुलेशन' },
  roads: { en: 'Roads', hi: 'सड़कें' },
  priority: { en: 'Priority', hi: 'प्राथमिकता' },
  report: { en: 'Field report', hi: 'फील्ड रिपोर्ट' },
  system: { en: 'System', hi: 'सिस्टम' },
  alerts: { en: 'Alerts', hi: 'चेतावनियाँ' },
  districts: { en: 'Districts by risk', hi: 'जोखिम अनुसार जिले' },
  login: { en: 'Log in', hi: 'लॉग इन' },
  logout: { en: 'Log out', hi: 'लॉग आउट' },
  simulated: { en: 'SIMULATED', hi: 'सिम्युलेटेड' },
  ner: { en: 'NER', hi: 'पूर्वोत्तर' },
  sikkim: { en: 'Sikkim pilot', hi: 'सिक्किम पायलट' },
  guide: { en: 'Demo guide', hi: 'डेमो गाइड' },
  no_alerts: { en: 'No alerts yet.', hi: 'अभी कोई चेतावनी नहीं।' },
  alert_lang: { en: 'Alert language', hi: 'चेतावनी की भाषा' },
}
export const t = (k: string, lang: Lang) => T[k]?.[lang] ?? T[k]?.en ?? k
