// The only place in the website that knows which languages can be chosen.
// Same codes as LANGUAGES in backend/app/ai/languages.py. The names come from the browser.
export const LANGUAGES: { code: string; note?: string }[] = [
  { code: 'te' },
  { code: 'hi' },
  { code: 'ta', note: 'not tested yet' },
]

function nameIn(screen: string, code: string): string {
  try {
    return new Intl.DisplayNames([screen], { type: 'language' }).of(code) ?? code
  } catch {
    return code
  }
}

/** The language's name in its own words. */
export const ownName = (code: string) => nameIn(code, code)

export const englishName = (code: string) => nameIn('en', code)

/** A title can be English even when the lesson is not. */
export const titleLang = (title: string, language: string) => (/^[\x20-\x7e]*$/.test(title) ? 'en' : language)
