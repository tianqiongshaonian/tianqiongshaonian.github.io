// 搬瓦工库存监控 - 前端交互逻辑 (独立脚本，由 index.html 通过 <script src> 引用)
// 运行时数据由 static/js/data.js 注入到全局: window.appConfig / window.appData
// 该文件为可维护的源代码；index.html 由 scripts/build_html.py 自动生成，勿手改 index.html。

let appConfig = window.appConfig || {};
const SITE_ASSET_PREFIX = (document.body && document.body.dataset.assetPrefix) || '';
let appData = window.appData || { products: [] };

let currentTag = 'all';
let searchQuery = '';

// 从 localStorage 读取用户偏好（排序与视图模式）
let currentSort = localStorage.getItem('bwh_stock_sort') || 'default';
let currentView = localStorage.getItem('bwh_stock_view') || (window.innerWidth < 1024 ? 'card' : 'table');
const CARD_ONLY_VIEWPORT = window.matchMedia('(max-width: 1023px)');

function isCardOnlyViewport() {
  return CARD_ONLY_VIEWPORT.matches;
}

function getEffectiveView() {
  return isCardOnlyViewport() ? 'card' : currentView;
}


function i18nT(key, vars) {
  return window.SiteI18n ? window.SiteI18n.t(key, vars) : key;
}

function isEnglish() {
  return window.SiteI18n && window.SiteI18n.getLang() === 'en';
}

function localizeDataText(text) {
  return window.SiteI18n ? window.SiteI18n.translateDataText(text) : String(text || '');
}

function localizeBillingCycle(label) {
  return window.SiteI18n ? window.SiteI18n.translateBillingCycle(label) : String(label || '');
}


// 根据官网实时校验结果生成统一的优惠码状态，避免前端出现“失效码仍显示折扣”的情况
function getPromoState() {
  const aff = appConfig.affiliate || {};
  const code = String(aff.promo_code || '').trim();
  const rate = Number(aff.discount_rate) || 0;
  const valid = aff.promo_valid === true && code.length > 0 && rate > 0;
  const status = valid ? 'valid' : String(aff.promo_status || 'unverified');
  const verifiedAt = String(aff.promo_verified_at || '');
  const message = String(aff.promo_message || '');
  const recurring = aff.promo_recurring === true;

  let discountText = '';
  if (valid) {
    if (isEnglish()) {
      const pct = (rate * 100).toFixed(2).replace(/\.?0+$/, '');
      discountText = i18nT(recurring ? 'promo.discountRecurring' : 'promo.discount', { percent: pct });
    } else {
      discountText = String(aff.discount_text || '优惠已生效');
    }
  } else {
    discountText = i18nT(`promo.badge.${status}`);
    if (discountText.startsWith('promo.')) discountText = isEnglish() ? 'Invalid' : '已失效';
  }

  let heading = i18nT(valid ? 'promo.headingValid' : 'promo.headingInvalid');
  if (heading.startsWith('promo.')) heading = isEnglish() ? 'Promo Code' : '优惠码';

  let statusText = '';
  if (valid) {
    statusText = i18nT('promo.validStatus', { discount: discountText });
  } else {
    statusText = i18nT(`promo.invalidStatus.${status}`);
    if (statusText.startsWith('promo.')) {
      statusText = isEnglish() ? 'Official validation unavailable' : '官网验证未通过';
    }
  }
  if (verifiedAt) statusText += ` · ${verifiedAt}`;

  let copyLabel = valid ? i18nT('promo.copy') : (['unverified', 'network_error'].includes(status) ? i18nT('promo.pending') : i18nT('promo.unavailable'));
  if (copyLabel.startsWith('promo.')) copyLabel = valid ? (isEnglish() ? 'Copy' : '复制') : (isEnglish() ? 'Unavailable' : '不可用');

  const codeDisplay = code || i18nT('promo.noCode');
  return {
    code,
    valid,
    rate: valid ? rate : 0,
    discountText,
    status,
    statusText,
    statusTitle: message || statusText,
    badgeText: valid ? discountText : (i18nT(`promo.badge.${status}`).startsWith('promo.') ? (isEnglish() ? 'Invalid' : '已失效') : i18nT(`promo.badge.${status}`)),
    heading,
    copyLabel,
    codeDisplay: codeDisplay.startsWith('promo.') ? (code || (isEnglish() ? 'No code' : '暂无可用')) : codeDisplay
  };
}

function getBillingCycleCode(label) {
  const map = {
    '月付': 'monthly',
    '每季': 'quarterly',
    '季付': 'quarterly',
    '半年付': 'semiannually',
    '年付': 'annually',
    '两年付': 'biennially',
    '三年付': 'triennially'
  };
  return map[String(label || '').trim()] || '';
}

function buildBuyUrl(affId, pid, billingCycleLabel) {
  const promo = getPromoState();
  let url = `https://bwh81.net/aff.php?aff=${encodeURIComponent(affId)}&pid=${encodeURIComponent(pid)}`;
  const billingCycle = getBillingCycleCode(billingCycleLabel);
  if (billingCycle) {
    url += `&billingcycle=${encodeURIComponent(billingCycle)}`;
  }
  if (promo.valid && promo.code) {
    url += `&promocode=${encodeURIComponent(promo.code)}`;
  }
  return url;
}

function updatePromoUi() {
  const promo = getPromoState();
  const heading = document.getElementById('promoCardHeading');
  const badge = document.getElementById('discountTag');
  const codeEl = document.getElementById('promoCodeText');
  const statusEl = document.getElementById('promoStatusText');
  const copyBtn = document.getElementById('copyBtn');
  const copyLabel = document.getElementById('copyBtnLabel');

  if (heading) heading.textContent = promo.heading;
  if (badge) badge.textContent = promo.badgeText;
  if (codeEl) {
    codeEl.textContent = promo.codeDisplay;
    codeEl.title = promo.statusTitle;
    codeEl.classList.toggle('line-through', !promo.valid && Boolean(promo.code));
    codeEl.style.opacity = !promo.valid && promo.code ? '0.72' : '';
  }
  if (statusEl) statusEl.textContent = promo.statusText;
  if (copyBtn) {
    copyBtn.disabled = !promo.valid;
    copyBtn.style.cursor = promo.valid ? '' : 'not-allowed';
    copyBtn.style.opacity = promo.valid ? '' : '0.68';
  }
  if (copyLabel) copyLabel.textContent = promo.copyLabel;

  const originalPriceHeader = document.getElementById('tableOriginalPriceHeader');
  const currentPriceHeader = document.getElementById('tableCurrentPriceHeader');
  if (originalPriceHeader) originalPriceHeader.classList.toggle('hidden', !promo.valid);
  if (currentPriceHeader) currentPriceHeader.textContent = i18nT(promo.valid ? 'price.discounted' : 'price.current');
}

// 初始化：加载 config.json（仅一次）+ products.json（定时刷新）
async function init() {
  // 还原排序下拉选框状态
  const sortSelect = document.getElementById('sortSelect');
  if (sortSelect) sortSelect.value = currentSort;

  const initialQuery = new URLSearchParams(window.location.search).get('q');
  if (initialQuery) {
    searchInput.value = initialQuery;
    searchQuery = initialQuery;
    clearBtn.classList.remove('hidden');
  }

  updateViewToggleButtons();
  applyConfig(appConfig);
  renderAll();

  // config.json 每次加载时读取，以同步官网优惠码校验状态
  await loadConfig();
  await loadProducts();
  // 每隔 5 分钟静默拉取最新库存数据（与后端探测频率对齐）
  setInterval(loadProducts, 300000);
}

async function loadConfig() {
  try {
    const timestamp = new Date().getTime();
    const confRes = await fetch(`${SITE_ASSET_PREFIX}data/config.json?t=${timestamp}`, { cache: 'no-cache' });
    if (confRes.ok) {
      const loadedConf = await confRes.json();
      appConfig = Object.assign(appConfig, loadedConf);
      applyConfig(appConfig);
      renderAll();
    }
  } catch (e) {
    console.warn('使用内置默认 config 配置:', e);
  }
}

let _lastUpdatedAt = '';
async function loadProducts() {
  try {
    const timestamp = new Date().getTime();
    const prodRes = await fetch(`${SITE_ASSET_PREFIX}data/products.json?t=${timestamp}`, { cache: 'no-cache' });
    if (!prodRes.ok) throw new Error('网络请求异常');
    const prodData = await prodRes.json();

    // 如果数据未变化（时间戳相同），跳过重渲染
    const newUpdatedAt = prodData.updated_at || '';
    if (newUpdatedAt && newUpdatedAt === _lastUpdatedAt) return;
    _lastUpdatedAt = newUpdatedAt;

    appData.products = prodData.products || prodData || [];

    if (prodData.updated_at) {
      const updatedEl = document.getElementById('statUpdatedTime');
      if (updatedEl) updatedEl.textContent = prodData.updated_at;
    }

    renderStats();
    renderAll();
  } catch (err) {
    console.error('加载 products.json 失败:', err);
  }
}

// 将 config.json 的设置应用到 DOM
function applyConfig(cfg) {
  if (cfg.site) {
    if (cfg.site.title) document.title = cfg.site.title;
    if (cfg.site.brand_name) document.getElementById('brandName').textContent = cfg.site.brand_name;
    const brandSubtitle = document.getElementById('brandSubtitle');
    if (cfg.site.subtitle && brandSubtitle) brandSubtitle.textContent = cfg.site.subtitle;
  }
  if (cfg.social && cfg.social.tg_channel) {
    document.getElementById('tgChannelBtn').href = cfg.social.tg_channel;
  }
  if (cfg.footer && cfg.footer.disclaimer) {
    const disclaimer = document.getElementById('footerDisclaimer');
    if (disclaimer) disclaimer.textContent = cfg.footer.disclaimer;
  }
  if (window.SiteI18n) {
    window.SiteI18n.applyLanguage(window.SiteI18n.getLang(), { notify: false });
  }
  updatePromoUi();
}

// 统计面板 (类型安全转换)
function renderStats() {
  const total = appData.products.length;
  const inStock = appData.products.filter(p => Number(p.status) === 1).length;
  document.getElementById('statTotal').textContent = total;
  document.getElementById('statInStock').textContent = inStock;
}

// 深度分词多条件搜索引擎
function getFilteredAndSortedProducts() {
  let filtered = appData.products.filter(item => {
    const isItemInStock = Number(item.status) === 1;
    const isItemRecommended = Number(item.recommended) === 1;

    if (currentTag === 'instock' && !isItemInStock) return false;
    if (currentTag === 'recommend' && !isItemRecommended) return false;
    if (currentTag !== 'all' && currentTag !== 'instock' && currentTag !== 'recommend') {
      if (!item.tags || !item.tags.includes(currentTag)) return false;
    }
    return true;
  });

  if (searchQuery.trim()) {
    const terms = searchQuery.trim().toLowerCase().split(/\s+/);

    filtered = filtered.filter(item => {
      const statusText = Number(item.status) === 1 ? "有货 in stock instock 现货 补货" : "缺货 out of stock outofstock 售罄";
      const recommendText = Number(item.recommended) === 1 ? "推荐 热门 hot recommend" : "";

      let aliases = "";
      const dc = (item.datacenter || "").toLowerCase();
      const circuit = (item.circuit_type || "").toLowerCase();
      const name = (item.name || "").toLowerCase();

      if (dc.includes("hk") || circuit.includes("hk") || name.includes("hk")) aliases += " 香港 hongkong hk ";
      if (dc.includes("dc6") || dc.includes("dc9") || circuit.includes("gia-e") || circuit.includes("gia")) aliases += " 美西 美国洛杉矶 la us usa cn2gia ";
      if (dc.includes("tokyo") || dc.includes("osaka") || circuit.includes("tokyo") || circuit.includes("osaka") || name.includes("tokyo") || name.includes("osaka")) aliases += " 日本 东京 大阪 japan jp softbank 软银 ";
      if (dc.includes("sg") || circuit.includes("sg") || name.includes("sg")) aliases += " 新加坡 singapore sg ";
      if (dc.includes("dubai") || circuit.includes("dubai")) aliases += " 迪拜 dubai ";
      if (dc.includes("amsterdam") || circuit.includes("amsterdam") || name.includes("amsterdam")) aliases += " 荷兰 阿姆斯特丹 nl ";
      if (name.includes("plan") || circuit.includes("plan") || name.includes("chicken") || name.includes("box")) aliases += " 传家宝 神机 限量版 limited ";

      const fullIndex = [
        item.name || '',
        item.pid || '',
        'pid:' + item.pid,
        item.circuit_type || '',
        item.datacenter || '',
        item.cpu ? `${item.cpu}核 ${item.cpu}core ${item.cpu}c` : '',
        item.memory || '',
        item.ssd || '',
        item.band || '',
        item.bandwidth || '',
        item.price || '',
        `$${item.price}`,
        statusText,
        recommendText,
        aliases
      ].join(' ').toLowerCase();

      return terms.every(term => fullIndex.includes(term));
    });
  }

  if (currentSort === 'price-asc') {
    filtered.sort((a, b) => (parseFloat(a.price) || 0) - (parseFloat(b.price) || 0));
  } else if (currentSort === 'price-desc') {
    filtered.sort((a, b) => (parseFloat(b.price) || 0) - (parseFloat(a.price) || 0));
  } else if (currentSort === 'mem-asc') {
    filtered.sort((a, b) => parseMemoryMB(a.memory) - parseMemoryMB(b.memory));
  } else if (currentSort === 'mem-desc') {
    filtered.sort((a, b) => parseMemoryMB(b.memory) - parseMemoryMB(a.memory));
  }

  return filtered;
}

function parseMemoryMB(memStr) {
  if (!memStr) return 0;
  const str = String(memStr).toUpperCase();
  const val = parseFloat(str) || 0;
  if (str.includes('G')) return val * 1024;
  return val;
}

function renderAll() {
  const filtered = getFilteredAndSortedProducts();
  const matchCountEl = document.getElementById('matchCount');
  if (matchCountEl) matchCountEl.textContent = filtered.length;

  const noResults = document.getElementById('noResults');
  const tableContainer = document.getElementById('tableViewContainer');
  const cardContainer = document.getElementById('cardViewContainer');

  if (filtered.length === 0) {
    tableContainer.classList.add('hidden');
    cardContainer.classList.add('hidden');
    noResults.classList.remove('hidden');
    return;
  }

  noResults.classList.add('hidden');

  if (getEffectiveView() === 'table') {
    tableContainer.classList.remove('hidden');
    cardContainer.classList.add('hidden');
    renderTable(filtered);
  } else {
    tableContainer.classList.add('hidden');
    cardContainer.classList.remove('hidden');
    renderCards(filtered);
  }
}

function renderTable(products) {
  const tbody = document.getElementById('productTableBody');
  const affId = appConfig.affiliate?.aff_id || '78613';
  const promo = getPromoState();
  const tgChannel = appConfig.social?.tg_channel || 'https://t.me/bwg191';
  const hiddenPriceClass = promo.valid ? '' : 'hidden';
  const currentPriceColor = promo.valid ? 'text-blue-600' : 'text-slate-900';
  const coresLabel = i18nT('unit.cores');

  const rows = products.map(item => {
    const isInStock = Number(item.status) === 1;
    const buyUrl = buildBuyUrl(affId, item.pid, item.billing_cycle);
    const rawPrice = parseFloat(item.price) || 0;
    const discPrice = (rawPrice * (1 - promo.rate)).toFixed(2);
    const rawPriceText = rawPrice.toFixed(2);
    const billingCycle = localizeBillingCycle(item.billing_cycle || '年付');
    const itemName = localizeDataText(item.name);
    const circuitType = localizeDataText(item.circuit_type);
    const datacenter = localizeDataText(item.datacenter || i18nT('product.defaultNode'));
    const cpuText = localizeDataText(item.cpu);
    const memoryText = localizeDataText(item.memory);
    const ssdText = localizeDataText(item.ssd);
    const bandText = localizeDataText(item.band);
    const bandwidthText = localizeDataText(item.bandwidth);

    const recommendBadge = Number(item.recommended) === 1
      ? `<span class="inline-flex items-center shrink-0 whitespace-nowrap px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200/60 ml-2"><i class="fa-solid fa-fire text-amber-500 mr-1 text-[10px]"></i>${escapeHtml(i18nT('product.recommended'))}</span>`
      : '';

    return `
      <tr class="hover:bg-slate-50/80 transition group">
        <td class="py-3 px-3 sm:px-4">
          <div class="font-semibold text-slate-900 flex items-center whitespace-nowrap">
            <span class="truncate max-w-[180px] sm:max-w-none">${escapeHtml(itemName)}</span>
            ${recommendBadge}
          </div>
          <div class="text-xs text-slate-500 mt-0.5 whitespace-nowrap">
            <span class="truncate max-w-[200px] text-[11px]">${escapeHtml(circuitType)}</span>
          </div>
        </td>
        <td class="py-3 px-2 sm:px-3 whitespace-nowrap">
          <div class="text-slate-800 font-medium">${escapeHtml(cpuText)} ${escapeHtml(coresLabel)} / ${escapeHtml(memoryText)}</div>
          <div class="text-[11px] text-slate-400 font-mono">${escapeHtml(ssdText)} SSD</div>
        </td>
        <td class="py-3 px-2 sm:px-3 whitespace-nowrap">
          <div class="text-slate-800 font-medium">${escapeHtml(bandText)}</div>
          <div class="text-[11px] text-slate-400">${escapeHtml(bandwidthText)}</div>
        </td>
        <td class="py-3 px-2 sm:px-3 max-w-[240px]">
          <div class="text-xs text-slate-600 line-clamp-2 leading-relaxed" title="${escapeHtml(datacenter)}">
            ${escapeHtml(datacenter)}
          </div>
        </td>
        <td class="py-3 px-2 sm:px-3 text-right whitespace-nowrap font-mono text-slate-400 ${hiddenPriceClass}">
          <span class="line-through text-xs">$${rawPriceText}</span>
        </td>
        <td class="py-3 px-2 sm:px-3 text-right whitespace-nowrap font-mono">
          <span class="text-base font-bold ${currentPriceColor}">$${discPrice}</span>
          <span class="text-[10px] text-slate-400 block -mt-1">/${escapeHtml(billingCycle)}</span>
        </td>
        <td class="py-3 px-2 sm:px-3 text-center whitespace-nowrap">
          ${
            isInStock
              ? `<span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/80"><span class="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-dot mr-1.5"></span>${escapeHtml(i18nT('product.inStock'))}</span>`
              : `<span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-rose-50 text-rose-600 border border-rose-200/80">${escapeHtml(i18nT('product.outOfStock'))}</span>`
          }
        </td>
        <td class="py-3 px-3 sm:px-4 text-center whitespace-nowrap">
          ${
            isInStock
              ? `<a href="${buyUrl}" target="_blank" rel="nofollow noopener" onclick="onBuyClick(event)" class="inline-flex items-center justify-center px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition active:scale-95 space-x-1">
                  <span>${escapeHtml(i18nT('product.buyNow'))}</span>
                  <i class="fa-solid fa-arrow-up-right-from-square text-[10px]"></i>
                </a>`
              : `<a href="${escapeHtml(tgChannel)}" target="_blank" rel="nofollow noopener" class="inline-flex items-center justify-center px-3.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-medium transition space-x-1">
                  <i class="fa-brands fa-telegram text-sky-500"></i>
                  <span>${escapeHtml(i18nT('product.restock'))}</span>
                </a>`
          }
        </td>
      </tr>
    `;
  }).join('');
  tbody.innerHTML = rows;
}

function renderCards(products) {
  const container = document.getElementById('cardViewContainer');
  const affId = appConfig.affiliate?.aff_id || '78613';
  const promo = getPromoState();
  const tgChannel = appConfig.social?.tg_channel || 'https://t.me/bwg191';
  const priceColor = promo.valid ? 'text-blue-600' : 'text-slate-900';
  const coresLabel = i18nT('unit.cores');

  const cards = products.map(item => {
    const isInStock = Number(item.status) === 1;
    const buyUrl = buildBuyUrl(affId, item.pid, item.billing_cycle);
    const rawPrice = parseFloat(item.price) || 0;
    const discPrice = (rawPrice * (1 - promo.rate)).toFixed(2);
    const rawPriceText = rawPrice.toFixed(2);
    const billingCycle = localizeBillingCycle(item.billing_cycle || '年付');
    const itemName = localizeDataText(item.name);
    const circuitType = localizeDataText(item.circuit_type);
    const datacenter = localizeDataText(item.datacenter || i18nT('card.defaultDatacenter'));
    const cpuText = localizeDataText(item.cpu);
    const memoryText = localizeDataText(item.memory);
    const ssdText = localizeDataText(item.ssd);
    const bandText = localizeDataText(item.band);
    const bandwidthText = localizeDataText(item.bandwidth);
    const oldPriceHtml = promo.valid
      ? `<div class="text-[10px] text-slate-400 line-through font-mono">$${rawPriceText}</div>`
      : '';

    const recommendBadge = Number(item.recommended) === 1
      ? `<span class="inline-flex items-center shrink-0 whitespace-nowrap px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-700 border border-amber-200/60"><i class="fa-solid fa-fire text-amber-500 mr-1"></i>${escapeHtml(i18nT('product.recommended'))}</span>`
      : '';

    return `
      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs flex flex-col justify-between hover:shadow-md transition space-y-3.5">
        <div>
          <div class="flex items-start justify-between gap-2">
            <div class="space-y-1 flex-1 min-w-0">
              <div class="flex items-center space-x-1.5 flex-wrap gap-y-1">
                <span class="font-bold text-slate-900 text-sm sm:text-base leading-tight break-words">${escapeHtml(itemName)}</span>
                ${recommendBadge}
              </div>
              <div class="text-xs text-slate-500 font-medium mt-1 break-words leading-tight">
                <span class="text-[12px] text-slate-600">${escapeHtml(circuitType)}</span>
              </div>
            </div>

            <div class="shrink-0">
              ${
                isInStock
                  ? `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200"><span class="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-dot mr-1"></span>${escapeHtml(i18nT('product.inStock'))}</span>`
                  : `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-600 border border-rose-200">${escapeHtml(i18nT('product.outOfStock'))}</span>`
              }
            </div>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-2 bg-slate-50/80 rounded-xl p-2.5 text-xs">
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">${escapeHtml(i18nT('card.cpu'))}</span>
            <p class="font-semibold text-slate-800 break-words">${escapeHtml(cpuText)} ${escapeHtml(coresLabel)} / ${escapeHtml(memoryText)}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">${escapeHtml(i18nT('card.ssd'))}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">${escapeHtml(ssdText)}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">${escapeHtml(i18nT('card.traffic'))}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">${escapeHtml(bandText)}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">${escapeHtml(i18nT('card.bandwidth'))}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">${escapeHtml(bandwidthText)}</p>
          </div>
        </div>

        <div class="text-[11px] text-slate-600 leading-relaxed bg-slate-50/70 p-2.5 rounded-xl border border-slate-200/60 break-words">
          <div class="flex items-start space-x-1.5">
            <i class="fa-solid fa-location-dot text-blue-500 mt-0.5 shrink-0 text-[11px]"></i>
            <span class="leading-normal">${escapeHtml(datacenter)}</span>
          </div>
        </div>

        <div class="pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
          <div class="min-w-0">
            ${oldPriceHtml}
            <div class="flex items-baseline space-x-0.5">
              <span class="text-xl font-extrabold ${priceColor} font-mono">$${discPrice}</span>
              <span class="text-xs text-slate-500 font-medium whitespace-nowrap">/${escapeHtml(billingCycle)}</span>
            </div>
          </div>

          <div class="shrink-0">
            ${
              isInStock
                ? `<a href="${buyUrl}" target="_blank" rel="nofollow noopener" onclick="onBuyClick(event)" class="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs transition active:scale-95 space-x-1.5 whitespace-nowrap">
                    <span>${escapeHtml(i18nT('product.buyNow'))}</span>
                    <i class="fa-solid fa-arrow-up-right-from-square text-[10px]"></i>
                  </a>`
                : `<a href="${escapeHtml(tgChannel)}" target="_blank" rel="nofollow noopener" class="inline-flex items-center justify-center px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-medium transition space-x-1.5 whitespace-nowrap">
                    <i class="fa-brands fa-telegram text-sky-500"></i>
                    <span>${escapeHtml(i18nT('product.restock'))}</span>
                  </a>`
            }
          </div>
        </div>

      </div>
    `;
  }).join('');
  container.innerHTML = cards;
}

function switchView(view) {
  if (isCardOnlyViewport()) return;
  currentView = view;
  localStorage.setItem('bwh_stock_view', view);
  updateViewToggleButtons();
  renderAll();
}

function updateViewToggleButtons() {
  const cardBtn = document.getElementById('viewCardBtn');
  const tableBtn = document.getElementById('viewTableBtn');
  if (!cardBtn || !tableBtn) return;
  if (getEffectiveView() === 'card') {
    cardBtn.className = 'px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-white text-blue-600 shadow-xs transition';
    tableBtn.className = 'px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-500 hover:text-slate-900 transition';
  } else {
    tableBtn.className = 'px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-white text-blue-600 shadow-xs transition';
    cardBtn.className = 'px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-500 hover:text-slate-900 transition';
  }
}

function changeSort(sortVal) {
  currentSort = sortVal;
  localStorage.setItem('bwh_stock_sort', sortVal);
  renderAll();
}

document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => {
      b.className = 'tab-btn px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-xl text-slate-600 hover:bg-slate-100 whitespace-nowrap transition';
    });
    btn.className = 'tab-btn px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-xl bg-blue-600 text-white whitespace-nowrap transition';
    currentTag = btn.getAttribute('data-tag');
    renderAll();
  });
});

// 搜索输入防抖处理 (120ms Debounce)
let searchDebounceTimer = null;
const searchInput = document.getElementById('searchInput');
const clearBtn = document.getElementById('clearSearchBtn');

searchInput.addEventListener('input', (e) => {
  const val = e.target.value;
  if (val.trim()) {
    clearBtn.classList.remove('hidden');
  } else {
    clearBtn.classList.add('hidden');
  }

  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    searchQuery = val;
    renderAll();
  }, 120);
});

function clearSearch() {
  searchInput.value = '';
  searchQuery = '';
  clearBtn.classList.add('hidden');
  renderAll();
  searchInput.focus();
}

function copyPromoCode() {
  const promo = getPromoState();
  if (!promo.valid) {
    showToast(
      ['unverified', 'network_error'].includes(promo.status)
        ? i18nT('promo.copyPendingToast')
        : i18nT('promo.copyInvalidToast')
    );
    return;
  }
  const code = promo.code;
  navigator.clipboard.writeText(code).then(() => {
    showToast(i18nT('promo.copySuccessToast', { code }));
    const label = document.getElementById('copyBtnLabel');
    if (label) {
      label.textContent = i18nT('promo.copied');
      setTimeout(() => {
        label.textContent = i18nT('promo.copy');
      }, 2000);
    }
  }).catch(() => {
    showToast(i18nT('promo.copyFailToast'));
  });
}

// 用户点击立即抢购时：仅在优惠码有效时自动复制，失效码不会再被带入购买链接
function onBuyClick(event) {
  const promo = getPromoState();
  if (!promo.valid) {
    showToast(i18nT('promo.buyInvalidToast'));
    return;
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(promo.code).then(() => {
      showToast(i18nT('promo.buyValidToast', { code: promo.code, discount: promo.discountText }));
    }).catch(() => {});
  }
}

function showToast(msg) {
  const toast = document.getElementById('toast');
  document.getElementById('toastMessage').textContent = msg;
  toast.classList.remove('translate-y-16', 'opacity-0');
  setTimeout(() => {
    toast.classList.add('translate-y-16', 'opacity-0');
  }, 2500);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str).replace(/[&<>"']/g, m => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[m]);
}

document.addEventListener('site-language-change', () => {
  updatePromoUi();
  renderAll();
});

const handleViewportChange = () => {
  updateViewToggleButtons();
  renderAll();
};
if (CARD_ONLY_VIEWPORT.addEventListener) {
  CARD_ONLY_VIEWPORT.addEventListener('change', handleViewportChange);
} else {
  CARD_ONLY_VIEWPORT.addListener(handleViewportChange);
}

init();
