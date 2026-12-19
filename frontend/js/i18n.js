// 全站语言支持：由静态页面语言决定，默认简体中文，英文页面生成在 /en/
(function () {
  const I18N = window.SITE_I18N || {};
  const EN = I18N.en || {};
  const ZH = I18N.zh || {};

  const BILLING_EN = {
    '月付': 'Monthly',
    '每季': 'Quarterly',
    '季付': 'Quarterly',
    '半年付': 'Semi-annually',
    '年付': 'Annually',
    '两年付': 'Biennially',
    '三年付': 'Triennially'
  };

  const DATA_TERMS_EN = I18N.data_terms_en || [];

  let currentLang = (document.documentElement.lang || 'zh-CN').toLowerCase().startsWith('en') ? 'en' : 'zh-CN';
  let metaInitialized = false;
  let originalTitle = '';

  function format(text, vars) {
    let out = String(text == null ? '' : text);
    if (!vars) return out;
    Object.keys(vars).forEach((key) => {
      out = out.split(`{${key}}`).join(String(vars[key]));
    });
    return out;
  }

  function t(key, vars) {
    const dict = currentLang === 'en' ? EN : ZH;
    const fallback = ZH[key] != null ? ZH[key] : EN[key];
    return format(dict[key] != null ? dict[key] : fallback != null ? fallback : key, vars);
  }

  function translateDataText(text) {
    let out = String(text || '');
    if (currentLang !== 'en') return out;
    DATA_TERMS_EN.forEach(([zh, en]) => {
      out = out.split(zh).join(en);
    });
    return out
      .replace(/\s+/g, ' ')
      .replace(/\s+([,.;:!?])/g, '$1')
      .replace(/\(\s+/g, '(')
      .replace(/\s+\)/g, ')')
      .replace(/\s*\+\s*/g, ' + ')
      .replace(/\s+\//g, '/')
      .trim();
  }

  function translateBillingCycle(label) {
    const raw = String(label || '');
    return currentLang === 'en' ? (BILLING_EN[raw] || raw) : raw;
  }

  function translateTextElements() {
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      if (!('i18nOriginal' in el.dataset)) el.dataset.i18nOriginal = el.textContent;
      const original = el.dataset.i18nOriginal;
      const key = el.getAttribute('data-i18n');
      el.textContent = currentLang === 'en' ? (EN[key] != null ? EN[key] : original) : original;
    });

    document.querySelectorAll('[data-i18n-html]').forEach((el) => {
      if (!('i18nOriginalHtml' in el.dataset)) el.dataset.i18nOriginalHtml = el.innerHTML;
      const original = el.dataset.i18nOriginalHtml;
      const key = el.getAttribute('data-i18n-html');
      el.innerHTML = currentLang === 'en' ? (EN[key] != null ? EN[key] : original) : original;
    });

    document.querySelectorAll('[data-i18n-html-en]').forEach((el) => {
      if (!('i18nOriginalHtml' in el.dataset)) el.dataset.i18nOriginalHtml = el.innerHTML;
      const original = el.dataset.i18nOriginalHtml;
      el.innerHTML = currentLang === 'en' ? (el.getAttribute('data-i18n-html-en') || original) : original;
    });
  }

  function translateAttributes() {
    const attrs = [
      ['data-i18n-placeholder', 'placeholder', 'i18nOriginalPlaceholder'],
      ['data-i18n-title', 'title', 'i18nOriginalTitle'],
      ['data-i18n-aria-label', 'aria-label', 'i18nOriginalAriaLabel']
    ];
    attrs.forEach(([dataAttr, targetAttr, cacheKey]) => {
      document.querySelectorAll(`[${dataAttr}]`).forEach((el) => {
        if (!(cacheKey in el.dataset)) el.dataset[cacheKey] = el.getAttribute(targetAttr) || '';
        const original = el.dataset[cacheKey];
        const key = el.getAttribute(dataAttr);
        el.setAttribute(targetAttr, currentLang === 'en' ? (EN[key] != null ? EN[key] : original) : original);
      });
    });
  }

  function initMetaCache() {
    if (metaInitialized) return;
    metaInitialized = true;
    originalTitle = document.title;
    ['description', 'og:title', 'og:description', 'twitter:title', 'twitter:description'].forEach((name) => {
      const sel = name.startsWith('og:') ? `meta[property="${name}"]` : `meta[name="${name}"]`;
      const el = document.querySelector(sel);
      if (el) el.dataset.i18nOriginalMeta = el.getAttribute('content') || '';
    });
  }

  function applyMeta() {
    if (currentLang !== 'en') {
      document.title = originalTitle;
      document.querySelectorAll('meta[data-i18n-original-meta]').forEach((el) => {
        el.setAttribute('content', el.dataset.i18nOriginalMeta || '');
      });
      return;
    }
    const page = document.body && document.body.dataset.page ? document.body.dataset.page : 'home';
    const title = EN[`meta.${page}.title`] || originalTitle;
    const desc = EN[`meta.${page}.description`];
    document.title = title;
    if (desc) {
      const values = {
        description: desc,
        'og:title': title,
        'og:description': desc,
        'twitter:title': title,
        'twitter:description': desc
      };
      Object.keys(values).forEach((name) => {
        const sel = name.startsWith('og:') ? `meta[property="${name}"]` : `meta[name="${name}"]`;
        const el = document.querySelector(sel);
        if (el) el.setAttribute('content', values[name]);
      });
    }
  }

  function applyLanguage(lang, options) {
    currentLang = lang === 'en' ? 'en' : 'zh-CN';
    document.documentElement.lang = currentLang;
    document.documentElement.dataset.lang = currentLang;
    initMetaCache();
    translateTextElements();
    translateAttributes();
    applyMeta();
    if (options && options.notify !== false) {
      document.dispatchEvent(new CustomEvent('site-language-change', { detail: { lang: currentLang } }));
    }
    return currentLang;
  }

  window.SiteI18n = {
    getLang: () => currentLang,
    applyLanguage,
    t,
    translateDataText,
    translateBillingCycle
  };

  const initialLang = (document.documentElement.lang || 'zh-CN').toLowerCase().startsWith('en') ? 'en' : 'zh-CN';
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => applyLanguage(initialLang, { notify: false }), { once: true });
  } else {
    applyLanguage(initialLang, { notify: false });
  }
})();
