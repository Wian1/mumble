/**
 * Language packs: per-language UI data that is not content.
 */
export interface LanguagePack {
  /** BCP-47 code of the target language. */
  code: string;
  name: string;
  /** Voice to ask the browser's speech synthesis for until recorded audio exists (ADR 0007). */
  speechLang: string;
  /** Section 6.3 step 6: characters phone keyboards make hard to type (ADR 0001 for French). */
  accentBar: readonly string[];
}

export const LANGUAGE_PACKS: Readonly<Record<string, LanguagePack>> = {
  fr: {
    code: 'fr',
    name: 'French',
    speechLang: 'fr-FR',
    accentBar: [
      'à',
      'â',
      'æ',
      'ç',
      'é',
      'è',
      'ê',
      'ë',
      'î',
      'ï',
      'ô',
      'œ',
      'ù',
      'û',
      'ü',
      'ÿ',
      '«',
      '»',
    ],
  },
};

export function languagePack(code: string): LanguagePack {
  const pack = LANGUAGE_PACKS[code.split('-')[0]?.toLowerCase() ?? ''];
  if (!pack) throw new RangeError(`no language pack for ${code}`);
  return pack;
}
