#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HTML 静态预渲染与 SEO 强化构建脚本 (Static Pre-renderer & SEO Builder)
将 products.json 中的最新套餐数据预先渲染进 index.html 中，
使各大搜索引擎爬虫与 AI 智能体在无需运行 JS 的情况下即可抓取完整的 VPS 方案、价格、库存和 FAQ 数据。
"""

import os
import json
import html
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta

# 兼容 Windows 控制台默认 GBK 编码：避免打印 ✓/中文 时报 UnicodeEncodeError
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)

CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
PRODUCTS_PATH = os.path.join(PROJECT_ROOT, "data", "products.json")
INDEX_PATH = os.path.join(PROJECT_ROOT, "index.html")
IP_CHANGE_PATH = os.path.join(PROJECT_ROOT, "ip-change.html")
REFUND_PATH = os.path.join(PROJECT_ROOT, "refund.html")
SITEMAP_PATH = os.path.join(PROJECT_ROOT, "sitemap.xml")
DATA_JS_PATH = os.path.join(PROJECT_ROOT, "static", "js", "data.js")
LLMS_PATH = os.path.join(PROJECT_ROOT, "llms.txt")
LLMS_FULL_PATH = os.path.join(PROJECT_ROOT, "llms-full.txt")
LLMS_EN_PATH = os.path.join(PROJECT_ROOT, "llms-en.txt")
LLMS_FULL_EN_PATH = os.path.join(PROJECT_ROOT, "llms-full-en.txt")
PARTIALS_DIR = os.path.join(PROJECT_ROOT, "frontend", "templates")
APP_JS_SRC = os.path.join(PROJECT_ROOT, "frontend", "js", "app.js")
APP_JS_DEST = os.path.join(PROJECT_ROOT, "static", "js", "app.js")
SITE_NAV_JS_SRC = os.path.join(PROJECT_ROOT, "frontend", "js", "site-nav.js")
SITE_NAV_JS_DEST = os.path.join(PROJECT_ROOT, "static", "js", "site-nav.js")
I18N_JS_SRC = os.path.join(PROJECT_ROOT, "frontend", "js", "i18n.js")
I18N_JS_DEST = os.path.join(PROJECT_ROOT, "static", "js", "i18n.js")
I18N_JSON_PATH = os.path.join(PROJECT_ROOT, "data", "i18n.json")
I18N_DATA_JS_PATH = os.path.join(PROJECT_ROOT, "static", "js", "i18n-data.js")

def escape(val):
    return html.escape(str(val) if val is not None else "")


BILLING_CYCLE_CODE_MAP = {
    "月付": "monthly",
    "每季": "quarterly",
    "季付": "quarterly",
    "半年付": "semiannually",
    "年付": "annually",
    "两年付": "biennially",
    "三年付": "triennially",
}


def get_billingcycle_code(label):
    return BILLING_CYCLE_CODE_MAP.get(str(label or "").strip(), "")


def load_i18n_data():
    with open(I18N_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def write_i18n_data_js():
    i18n = load_i18n_data()
    os.makedirs(os.path.dirname(I18N_DATA_JS_PATH), exist_ok=True)
    content = (
        "// 由 build.py 自动生成的语言包，请修改 data/i18n.json\n"
        "window.SITE_I18N = " + json.dumps(i18n, ensure_ascii=False, indent=2) + ";\n"
    )
    with open(I18N_DATA_JS_PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[✓] 成功生成 i18n-data.js ({len(i18n.get('en', {}))} 个英文词条)")


def format_i18n(text, variables=None):
    out = str(text if text is not None else "")
    if not variables:
        return out
    for key, value in variables.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def translate_data_text_py(text, lang="zh-CN"):
    out = str(text or "")
    if lang != "en":
        return out
    for zh, en in load_i18n_data().get("data_terms_en", []):
        out = out.replace(zh, en)
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = out.replace("( ", "(").replace(" )", ")")
    out = re.sub(r"\s*\+\s*", " + ", out)
    out = re.sub(r"\s+/", "/", out)
    return out.strip()


BILLING_CYCLE_LABEL_EN = {
    "月付": "Monthly",
    "每季": "Quarterly",
    "季付": "Quarterly",
    "半年付": "Semi-annually",
    "年付": "Annually",
    "两年付": "Biennially",
    "三年付": "Triennially",
}


def localize_billing_label(label, lang="zh-CN"):
    raw = str(label or "")
    return BILLING_CYCLE_LABEL_EN.get(raw, raw) if lang == "en" else raw


def localize_html_fragment(content, lang="zh-CN"):
    """将带 data-i18n 标记的静态模板转换为英文静态 HTML，供搜索引擎和 AI 直接读取。"""
    if lang != "en":
        return content
    en = load_i18n_data().get("en", {})
    text = content

    def replace_inner(source, attr_name, is_html=False, from_attr=False):
        pattern = re.compile(
            r'(<([a-zA-Z0-9]+)\b[^>]*\b' + re.escape(attr_name) + r'="([^"]*)"[^>]*>)(.*?)(</\2>)',
            re.DOTALL,
        )

        def repl(match):
            key_or_value = match.group(3)
            original = match.group(4)
            if from_attr:
                replacement = html.unescape(key_or_value)
            else:
                value = en.get(key_or_value)
                if value is None:
                    return match.group(0)
                replacement = value if is_html else escape(value)
            return match.group(1) + replacement + match.group(5)

        return pattern.sub(repl, source)

    text = replace_inner(text, "data-i18n-html-en", is_html=True, from_attr=True)
    text = replace_inner(text, "data-i18n-html", is_html=True, from_attr=False)
    text = replace_inner(text, "data-i18n", is_html=False, from_attr=False)

    def replace_attr(source, data_attr, target_attr):
        tag_pattern = re.compile(r'<[^>]*\b' + re.escape(data_attr) + r'="([^"]+)"[^>]*>', re.DOTALL)

        def repl(match):
            tag = match.group(0)
            key = match.group(1)
            if key not in en:
                return tag
            value = escape(en[key])
            target = re.compile(r'\b' + re.escape(target_attr) + r'="[^"]*"')
            if target.search(tag):
                return target.sub(f'{target_attr}="{value}"', tag, count=1)
            return tag

        return tag_pattern.sub(repl, source)

    text = replace_attr(text, "data-i18n-placeholder", "placeholder")
    text = replace_attr(text, "data-i18n-title", "title")
    text = replace_attr(text, "data-i18n-aria-label", "aria-label")
    return text


def get_promo_state_for_lang(config, lang="zh-CN"):
    base = get_promo_state(config)
    if lang != "en":
        return base
    en = load_i18n_data().get("en", {})
    aff = config.get("affiliate", {})
    rate = float(aff.get("discount_rate") or 0.0)
    verified_at = str(aff.get("promo_verified_at") or "")
    code = base["code"]
    status = base["status"]
    valid = base["valid"]

    if valid:
        pct = f"{rate * 100:.2f}".rstrip("0").rstrip(".")
        recurring = bool(aff.get("promo_recurring", False))
        discount_text = format_i18n(
            en.get("promo.discountRecurring" if recurring else "promo.discount", "{percent}% discount"),
            {"percent": pct},
        )
        badge_text = discount_text
        heading = en.get("promo.headingValid", "Available Promo Code")
        status_text = format_i18n(en.get("promo.validStatus", "Official check: valid · {discount}"), {"discount": discount_text})
        copy_label = en.get("promo.copy", "Copy")
        faq_html = base["faq_html_en"]
        plain_text = (
            f"As of {verified_at or 'the latest official check'}, the official BandwagonHost cart confirms that "
            f"{code} is valid for {discount_text}. Enter it in Promotional Code and click Validate Code."
        )
        noscript_html = f"Verified promo code: <strong>{escape(code)}</strong> ({escape(discount_text)})."
    else:
        discount_text = en.get(f"promo.badge.{status}", "Invalid")
        badge_text = discount_text
        heading = en.get("promo.headingInvalid", "Promo Code Status")
        status_text = en.get(f"promo.invalidStatus.{status}", "Official validation unavailable")
        copy_label = en.get("promo.pending" if status in {"unverified", "network_error"} else "promo.unavailable", "Unavailable")
        faq_html = base["faq_html_en"]
        plain_text = base["faq_html_en"]
        noscript_html = (
            f"No public promo code is currently available; the previous code "
            f'<strong class="line-through">{escape(code or "No code")}</strong> was rejected by official validation.'
        )

    if verified_at:
        status_text += f" · {verified_at}"

    promo = dict(base)
    promo.update({
        "discount_text": discount_text,
        "status_text": status_text,
        "status_title": str(aff.get("promo_message") or "") or status_text,
        "badge_text": badge_text,
        "heading": heading,
        "copy_label": copy_label,
        "code_display": code or en.get("promo.noCode", "No code"),
        "faq_html": faq_html,
        "noscript_html": noscript_html,
        "plain_text": plain_text,
        "meta_description": en.get("meta.home.description", base["meta_description"]),
        "og_description": en.get("meta.home.description", base["og_description"]),
        "twitter_description": en.get("meta.home.description", base["twitter_description"]),
    })
    return promo


def render_partial(relpath, subs, lang="zh-CN"):
    with open(os.path.join(PARTIALS_DIR, relpath), encoding="utf-8") as f:
        content = f.read().rstrip("\n")
    for token, value in subs.items():
        content = content.replace(token, value)
    return localize_html_fragment(content, lang)


def get_promo_action_html(is_home):
    classes = (
        "inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg "
        "bg-blue-600 text-white hover:bg-blue-700 text-xs sm:text-sm font-medium "
        "shadow-sm transition duration-150 active:scale-95"
    )
    if is_home:
        return (
            f'<button onclick="copyPromoCode()" class="{classes}">'
            '<i class="fa-solid fa-tags"></i><span data-i18n="action.promo">优惠码</span></button>'
        )
    return (
        f'<a href="index.html#promo" class="{classes}">'
        '<i class="fa-solid fa-tags"></i><span data-i18n="action.promo">优惠码</span></a>'
    )


def build_shared_subs(
    config,
    updated_at,
    page_title,
    meta_description,
    meta_keywords,
    og_title,
    og_description,
    twitter_title,
    twitter_description,
    canonical_url,
    schema_json_ld,
    nav_mode,
    promo_action_html,
    lang="zh-CN",
):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {}) if is_en else {}
    site = config.get("site", {})
    site_url = site.get("url", "https://tianqiongshaonian.github.io/")
    base_site = site_url.rstrip("/") + "/"
    raw_brand_name = site.get("brand_name", "搬瓦工库存监控")
    brand_name = en.get("brand.name", raw_brand_name) if is_en else raw_brand_name
    subtitle = site.get("subtitle", "BandwagonHost Real-time Stock & Restock Monitor")
    tg_channel = config.get("social", {}).get("tg_channel", "https://t.me/bwg191")
    raw_disclaimer = config.get("footer", {}).get("disclaimer", "免责声明：本站为第三方搬瓦工(BandwagonHost)库存监控工具，非官网运营。实际价格与配置请以结账页面为准。")
    disclaimer = en.get("footer.disclaimer", raw_disclaimer) if is_en else raw_disclaimer

    page_paths = {
        "home": ("", "en/"),
        "ip": ("ip-change.html", "en/ip-change.html"),
        "refund": ("refund.html", "en/refund.html"),
    }
    zh_path, en_path = page_paths.get(nav_mode, ("", "en/"))
    zh_url = base_site + zh_path
    en_url = base_site + en_path
    canonical_url = en_url if is_en else zh_url
    hreflang_links = "\n".join([
        f'  <link rel="alternate" hreflang="zh-CN" href="{escape(zh_url)}">',
        f'  <link rel="alternate" hreflang="en" href="{escape(en_url)}">',
        f'  <link rel="alternate" hreflang="x-default" href="{escape(zh_url)}">',
    ])

    asset_prefix = "../" if is_en else ""
    if is_en:
        nav_home_href = "index.html"
        footer_home_href = "index.html"
        lang_switch_map = {
            "home": "../index.html",
            "ip": "../ip-change.html",
            "refund": "../refund.html",
        }
    else:
        nav_home_href = "./" if nav_mode == "home" else "index.html"
        footer_home_href = site_url
        lang_switch_map = {
            "home": "en/index.html",
            "ip": "en/ip-change.html",
            "refund": "en/refund.html",
        }
    nav_ip_href = "ip-change.html"
    nav_refund_href = "refund.html"
    nav_home_active_class = "is-active" if nav_mode == "home" else ""
    nav_ip_active_class = "is-active" if nav_mode == "ip" else ""
    nav_refund_active_class = "is-active" if nav_mode == "refund" else ""
    header_context_key = f"context.{nav_mode}"
    header_context_title = {
        "home": "库存监控中心",
        "ip": "更换 IP",
        "refund": "退款教程",
    }.get(nav_mode, "库存监控中心")
    if is_en:
        header_context_title = en.get(header_context_key, header_context_title)
    lang_switch_href = lang_switch_map.get(nav_mode, lang_switch_map["home"])
    lang_switch_hreflang = "zh-CN" if is_en else "en"
    lang_switch_label = "中文" if is_en else "EN"
    lang_switch_title = "切换到简体中文" if is_en else "Switch to English"
    og_image_url = base_site + "static/images/og-cover.png"
    llms_href = asset_prefix + ("llms-en.txt" if is_en else "llms.txt")

    return {
        "{html_lang}": "en" if is_en else "zh-CN",
        "{asset_prefix}": asset_prefix,
        "{hreflang_links}": hreflang_links,
        "{og_locale}": "en_US" if is_en else "zh_CN",
        "{escape(og_image_url)}": escape(og_image_url),
        "{escape(lang_switch_href)}": escape(lang_switch_href),
        "{lang_switch_hreflang}": lang_switch_hreflang,
        "{escape(lang_switch_label)}": escape(lang_switch_label),
        "{escape(lang_switch_title)}": escape(lang_switch_title),
        "{footer_home_href}": escape(footer_home_href),
        "{llms_href}": escape(llms_href),
        "{escape(page_title)}": escape(page_title),
        "{escape(canonical_url)}": escape(canonical_url),
        "{escape(site_url)}": escape(site_url),
        "{escape(brand_name)}": escape(brand_name),
        "{escape(subtitle)}": escape(subtitle),
        "{escape(header_context_title)}": escape(header_context_title),
        "{header_context_key}": escape(header_context_key),
        "{page_id}": escape(nav_mode),
        "{escape(tg_channel)}": escape(tg_channel),
        "{escape(updated_at)}": escape(updated_at),
        "{escape(disclaimer)}": escape(disclaimer),
        "{escape(meta_description)}": escape(meta_description),
        "{escape(meta_keywords)}": escape(meta_keywords),
        "{escape(og_title)}": escape(og_title),
        "{escape(og_description)}": escape(og_description),
        "{escape(twitter_title)}": escape(twitter_title),
        "{escape(twitter_description)}": escape(twitter_description),
        "{nav_home_href}": escape(nav_home_href),
        "{nav_ip_href}": escape(nav_ip_href),
        "{nav_refund_href}": escape(nav_refund_href),
        "{nav_home_active_class}": nav_home_active_class,
        "{nav_ip_active_class}": nav_ip_active_class,
        "{nav_refund_active_class}": nav_refund_active_class,
        "{promo_action_html}": promo_action_html,
        "{schema_json_ld}": schema_json_ld,
    }


def get_promo_state(config):
    """集中计算优惠码状态，供静态 HTML、SEO、FAQ 和前端数据共同使用。"""
    affiliate = config.get("affiliate", {})
    code = str(affiliate.get("promo_code") or "").strip()
    rate = float(affiliate.get("discount_rate") or 0.0)
    valid = bool(affiliate.get("promo_valid") is True and code and rate > 0)
    status = "valid" if valid else str(affiliate.get("promo_status") or "unverified")
    verified_at = str(affiliate.get("promo_verified_at") or "")
    message = str(affiliate.get("promo_message") or "")
    discount_text = str(
        affiliate.get("discount_text")
        or ("已失效" if status != "unverified" else "待校验")
    )
    promo_recurring = bool(affiliate.get("promo_recurring", False))
    status_labels = {
        "invalid": "已失效",
        "expired": "已过期",
        "not_applicable": "当前不可用",
        "rejected": "未生效",
        "already_used": "已使用",
        "unverified": "待校验",
        "network_error": "校验异常",
    }
    status_phrases = {
        "invalid": "该优惠码不存在",
        "expired": "该优惠码已过期",
        "not_applicable": "当前套餐不可用",
        "rejected": "未通过官网校验",
        "already_used": "该优惠码已使用",
        "unverified": "等待官网校验",
        "network_error": "官网暂时无法校验",
    }
    status_short_phrases = {
        "invalid": "不存在",
        "expired": "已过期",
        "not_applicable": "当前套餐不可用",
        "rejected": "未通过官网校验",
        "already_used": "已使用",
        "unverified": "等待官网校验",
        "network_error": "官网暂时无法校验",
    }
    status_phrase = status_phrases.get(status, "未通过官网校验")
    status_short = status_short_phrases.get(status, "未通过官网校验")
    badge_text = discount_text if valid else status_labels.get(status, "已失效")
    heading = "最新可用优惠码" if valid else "优惠码状态"
    copy_label = "复制" if valid else ("待校验" if status in {"unverified", "network_error"} else "不可用")
    copy_disabled = "" if valid else " disabled"
    code_display = code or "暂无可用"
    code_class = "text-lg sm:text-xl font-mono font-bold tracking-wider text-amber-200"
    if not valid and code:
        code_class += " line-through"

    status_prefix = f"官网验证有效 · {discount_text}" if valid else f"官网验证：{status_phrase}"
    status_text = status_prefix + (f" · {verified_at}" if verified_at else "")
    status_title = message or status_text
    verified_label = verified_at or "最近一次官网校验"
    code_html_class = (
        "font-mono font-bold text-blue-700 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200"
        + ("" if valid else " line-through")
    )
    code_html = f'<code class="{code_html_class}">{escape(code_display)}</code>'

    if valid:
        promo_faq_html = (
            f"截至 {escape(verified_label)}，官网购物车验证可用的优惠码为 {code_html}。"
            f"在结算页面的 <span class=\"font-medium text-slate-700\">Promotional Code</span> 处输入并点击 Validate Code，"
            f"可享 <strong>{escape(discount_text)}</strong>。优惠码状态会定时重新核验，请以官网结账页显示为准。"
        )
        pct_text = f"{rate * 100:.2f}".rstrip("0").rstrip(".")
        discount_en = f"{pct_text}% recurring discount" if promo_recurring else f"{pct_text}% discount"
        code_html_en = f'<code class="{code_html_class}">{escape(code)}</code>'
        promo_faq_html_en = (
            f"As of {escape(verified_label)}, official cart validation confirms {code_html_en} is valid for "
            f"<strong>{escape(discount_en)}</strong>. Enter it in Promotional Code and click Validate Code. "
            "The status is rechecked regularly; the official checkout price prevails."
        )
        promo_plain_text = (
            f"截至 {verified_label}，经搬瓦工官方购物车验证，当前可用优惠码为 {code}，"
            f"在 Promotional Code 输入并点击 Validate Code 可享 {discount_text}。"
        )
        noscript_promo_html = (
            f"当前官网验证可用的优惠码为：<strong>{escape(code_display)}</strong>（{escape(discount_text)}）。"
        )
        meta_description = (
            "全网最全搬瓦工(BandwagonHost)库存实时监控系统，覆盖香港CN2 GIA、日本软银/GIA、"
            f"美国CN2 GIA-E、The Plan限量版等全系套餐，支持多维度详细检索、即时补货提醒与{discount_text}优惠码。"
        )
        og_description = (
            "全网最全搬瓦工(BandwagonHost)库存实时监控系统，"
            f"实时更新78+款VPS库存状态与官网验证有效的{discount_text}优惠码。"
        )
        twitter_description = (
            "全网最全搬瓦工(BandwagonHost)库存实时监控系统，"
            f"实时更新78+款VPS库存状态与官网验证优惠码。"
        )
    else:
        promo_faq_html = (
            f"截至 {escape(verified_label)}，经搬瓦工官方购物车实测，原优惠码 {code_html} 经官网验证{escape(status_short)}，"
            "当前未发现新的公开可用通用优惠码。结账时请不要填写失效码，实际价格以官网结账页为准；"
            "本站会定时重新检测并自动更新。"
        )
        status_en = {
            "invalid": "does not exist",
            "expired": "has expired",
            "not_applicable": "is not available for the selected plan",
            "rejected": "failed official validation",
            "already_used": "has already been used",
            "unverified": "is waiting for official validation",
            "network_error": "cannot be validated right now",
        }.get(status, "failed official validation")
        code_en = code or "the submitted code"
        promo_faq_html_en = (
            f"As of {escape(verified_label)}, the official BandwagonHost cart confirms that {escape(code_en)} {status_en}. "
            "No public promo code is currently available. Do not enter an invalid code; actual prices follow the official checkout. "
            "This site rechecks automatically."
        )
        promo_plain_text = (
            f"截至 {verified_label}，经搬瓦工官方购物车实测，原优惠码 {code_display} 经官网验证{status_short}，"
            "当前暂无公开可用的通用优惠码，实际价格以官网结账页为准。"
        )
        noscript_promo_html = (
            f"当前暂无可用通用优惠码；原优惠码 <strong class=\"line-through\">{escape(code_display)}</strong> "
            f"经官网验证{escape(status_short)}。"
        )
        meta_description = (
            "搬瓦工(BandwagonHost) VPS 库存监控与补货提醒工具，覆盖香港CN2 GIA、日本软银/GIA、"
            "美国CN2 GIA-E、The Plan限量版等套餐，支持检索、补货提醒与官网优惠码有效性校验。"
        )
        og_description = (
            "搬瓦工(BandwagonHost) VPS 库存监控与补货提醒工具，"
            "实时更新78+款VPS库存状态与官网实时优惠码有效性校验。"
        )
        twitter_description = (
            "搬瓦工(BandwagonHost) VPS 库存监控与补货提醒工具，"
            "实时更新78+款VPS库存状态与官网实时优惠码状态。"
        )

    return {
        "code": code,
        "valid": valid,
        "rate": rate if valid else 0.0,
        "discount_text": discount_text,
        "status": status,
        "status_text": status_text,
        "status_title": status_title,
        "badge_text": badge_text,
        "heading": heading,
        "copy_label": copy_label,
        "copy_disabled": copy_disabled,
        "code_display": code_display,
        "code_class": code_class,
        "faq_html": promo_faq_html,
        "faq_html_en": promo_faq_html_en,
        "noscript_html": noscript_promo_html,
        "plain_text": promo_plain_text,
        "meta_description": meta_description,
        "og_description": og_description,
        "twitter_description": twitter_description,
    }

def render_table_rows(products, aff_id, promo, tg_channel):
    rows = []
    promo_valid = promo["valid"]
    disc_rate = promo["rate"]
    promo_code = promo["code"]
    hidden_class = "" if promo_valid else "hidden"
    current_price_color = "text-blue-600" if promo_valid else "text-slate-900"
    for item in products:
        is_in_stock = int(item.get("status", 0)) == 1
        is_rec = int(item.get("recommended", 0)) == 1
        pid = escape(item.get("pid", ""))
        name = escape(item.get("name", ""))
        circuit_type = escape(item.get("circuit_type", ""))
        cpu = escape(item.get("cpu", ""))
        memory = escape(item.get("memory", ""))
        ssd = escape(item.get("ssd", ""))
        band = escape(item.get("band", ""))
        bandwidth = escape(item.get("bandwidth", ""))
        datacenter = escape(item.get("datacenter", "常规节点"))
        raw_price = float(item.get("price", 0)) if item.get("price") else 0.0
        disc_price = f"{(raw_price * (1 - disc_rate)):.2f}"
        raw_billing_cycle = item.get("billing_cycle", "年付")
        billing_cycle = escape(raw_billing_cycle)
        billing_code = get_billingcycle_code(raw_billing_cycle)
        buy_url = f"https://bwh81.net/aff.php?aff={aff_id}&amp;pid={pid}"
        if billing_code:
            buy_url += f"&amp;billingcycle={billing_code}"
        if promo_valid and promo_code:
            buy_url += f"&amp;promocode={escape(promo_code)}"

        rec_badge = (
            '<span class="inline-flex items-center shrink-0 whitespace-nowrap px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200/60 ml-2">'
            '<i class="fa-solid fa-fire text-amber-500 mr-1 text-[10px]"></i>热门推荐</span>'
            if is_rec else ""
        )

        stock_badge = (
            '<span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/80">'
            '<span class="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-dot mr-1.5"></span>有货</span>'
            if is_in_stock else
            '<span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-rose-50 text-rose-600 border border-rose-200/80">缺货</span>'
        )

        btn = (
            f'<a href="{buy_url}" target="_blank" rel="nofollow noopener" onclick="onBuyClick(event)" class="inline-flex items-center justify-center px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm transition active:scale-95 space-x-1">'
            f'<span>立即抢购</span><i class="fa-solid fa-arrow-up-right-from-square text-[10px]"></i></a>'
            if is_in_stock else
            f'<a href="{tg_channel}" target="_blank" rel="nofollow noopener" class="inline-flex items-center justify-center px-3.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-medium transition space-x-1">'
            f'<i class="fa-brands fa-telegram text-sky-500"></i><span>补货通知</span></a>'
        )

        row = f"""            <tr class="hover:bg-slate-50/80 transition group">
              <td class="py-3 px-3 sm:px-4">
                <div class="font-semibold text-slate-900 flex items-center whitespace-nowrap">
                  <span class="truncate max-w-[180px] sm:max-w-none">{name}</span>
                  {rec_badge}
                </div>
                <div class="text-xs text-slate-500 mt-0.5 whitespace-nowrap">
                  <span class="truncate max-w-[200px] text-[11px]">{circuit_type}</span>
                </div>
              </td>
              <td class="py-3 px-2 sm:px-3 whitespace-nowrap">
                <div class="text-slate-800 font-medium">{cpu} 核 / {memory}</div>
                <div class="text-[11px] text-slate-400 font-mono">{ssd} SSD</div>
              </td>
              <td class="py-3 px-2 sm:px-3 whitespace-nowrap">
                <div class="text-slate-800 font-medium">{band}</div>
                <div class="text-[11px] text-slate-400">{bandwidth}</div>
              </td>
              <td class="py-3 px-2 sm:px-3 max-w-[240px]">
                <div class="text-xs text-slate-600 line-clamp-2 leading-relaxed" title="{datacenter}">
                  {datacenter}
                </div>
              </td>
              <td class="py-3 px-2 sm:px-3 text-right whitespace-nowrap font-mono text-slate-400 {hidden_class}">
                <span class="line-through text-xs">${raw_price:.2f}</span>
              </td>
              <td class="py-3 px-2 sm:px-3 text-right whitespace-nowrap font-mono">
                <span class="text-base font-bold {current_price_color}">${disc_price}</span>
                <span class="text-[10px] text-slate-400 block -mt-1">/{billing_cycle}</span>
              </td>
              <td class="py-3 px-2 sm:px-3 text-center whitespace-nowrap">
                {stock_badge}
              </td>
              <td class="py-3 px-3 sm:px-4 text-center whitespace-nowrap">
                {btn}
              </td>
            </tr>"""
        rows.append(row)
    return "\n".join(rows)


def render_cards(products, aff_id, promo, tg_channel, lang="zh-CN"):
    is_en = lang == "en"
    labels = {
        "recommended": "Popular" if is_en else "推荐",
        "in_stock": "In Stock" if is_en else "有货",
        "out_of_stock": "Out of Stock" if is_en else "缺货",
        "buy": "Buy Now" if is_en else "立即抢购",
        "restock": "Restock Alert" if is_en else "补货通知",
        "cpu": "CPU / RAM" if is_en else "计算 / 内存",
        "ssd": "Fast SSD" if is_en else "高速 SSD",
        "traffic": "Monthly Traffic" if is_en else "月流量",
        "bandwidth": "Network Bandwidth" if is_en else "网络带宽",
        "cores": "cores" if is_en else "核",
        "default_dc": "Standard global datacenters" if is_en else "常规全球机房",
    }
    cards = []
    promo_valid = promo["valid"]
    disc_rate = promo["rate"]
    promo_code = promo["code"]
    price_color = "text-blue-600" if promo_valid else "text-slate-900"
    for item in products:
        is_in_stock = int(item.get("status", 0)) == 1
        is_rec = int(item.get("recommended", 0)) == 1
        pid = escape(item.get("pid", ""))
        name = escape(item.get("name", ""))
        circuit_type = escape(translate_data_text_py(item.get("circuit_type", ""), lang))
        cpu = escape(translate_data_text_py(item.get("cpu", ""), lang))
        memory = escape(translate_data_text_py(item.get("memory", ""), lang))
        ssd = escape(translate_data_text_py(item.get("ssd", ""), lang))
        band = escape(translate_data_text_py(item.get("band", ""), lang))
        bandwidth = escape(translate_data_text_py(item.get("bandwidth", ""), lang))
        datacenter = escape(translate_data_text_py(item.get("datacenter") or labels["default_dc"], lang))
        raw_price = float(item.get("price", 0)) if item.get("price") else 0.0
        disc_price = f"{(raw_price * (1 - disc_rate)):.2f}"
        raw_billing_cycle = item.get("billing_cycle", "年付")
        billing_cycle = escape(localize_billing_label(raw_billing_cycle, lang))
        billing_code = get_billingcycle_code(raw_billing_cycle)
        buy_url = f"https://bwh81.net/aff.php?aff={aff_id}&amp;pid={pid}"
        if billing_code:
            buy_url += f"&amp;billingcycle={billing_code}"
        if promo_valid and promo_code:
            buy_url += f"&amp;promocode={escape(promo_code)}"

        rec_badge = (
            f'<span class="inline-flex items-center shrink-0 whitespace-nowrap px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-700 border border-amber-200/60"><i class="fa-solid fa-fire text-amber-500 mr-1"></i>{escape(labels["recommended"])}</span>'
            if is_rec else ""
        )

        stock_badge = (
            f'<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200"><span class="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-dot mr-1"></span>{escape(labels["in_stock"])}</span>'
            if is_in_stock else
            f'<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-600 border border-rose-200">{escape(labels["out_of_stock"])}</span>'
        )

        btn = (
            f'<a href="{buy_url}" target="_blank" rel="nofollow noopener" onclick="onBuyClick(event)" class="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-sm transition active:scale-95 space-x-1.5 whitespace-nowrap">'
            f'<span>{escape(labels["buy"])}</span><i class="fa-solid fa-arrow-up-right-from-square text-[10px]"></i></a>'
            if is_in_stock else
            f'<a href="{tg_channel}" target="_blank" rel="nofollow noopener" class="inline-flex items-center justify-center px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-medium transition space-x-1.5 whitespace-nowrap">'
            f'<i class="fa-brands fa-telegram text-sky-500"></i><span>{escape(labels["restock"])}</span></a>'
        )
        old_price_html = (
            f'\n            <div class="text-[10px] text-slate-400 line-through font-mono">${raw_price:.2f}</div>'
            if promo_valid else ""
        )

        card = f"""      <div class="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex flex-col justify-between hover:shadow-md transition space-y-3.5">
        <div>
          <div class="flex items-start justify-between gap-2">
            <div class="space-y-1 flex-1 min-w-0">
              <div class="flex items-center space-x-1.5 flex-wrap gap-y-1">
                <span class="font-bold text-slate-900 text-sm sm:text-base leading-tight break-words">{name}</span>
                {rec_badge}
              </div>
              <div class="text-xs text-slate-500 font-medium mt-1 break-words leading-tight">
                <span class="text-[12px] text-slate-600">{circuit_type}</span>
              </div>
            </div>
            <div class="shrink-0">
              {stock_badge}
            </div>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-2 bg-slate-50/80 rounded-xl p-2.5 text-xs">
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">{escape(labels["cpu"])}</span>
            <p class="font-semibold text-slate-800 break-words">{cpu} {escape(labels["cores"])} / {memory}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">{escape(labels["ssd"])}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">{ssd}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">{escape(labels["traffic"])}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">{band}</p>
          </div>
          <div class="space-y-0.5">
            <span class="text-[10px] text-slate-400 uppercase font-semibold">{escape(labels["bandwidth"])}</span>
            <p class="font-semibold text-slate-800 font-mono break-words">{bandwidth}</p>
          </div>
        </div>

        <div class="text-[11px] text-slate-600 leading-relaxed bg-slate-50/70 p-2.5 rounded-xl border border-slate-200/60 break-words">
          <div class="flex items-start space-x-1.5">
            <i class="fa-solid fa-location-dot text-blue-500 mt-0.5 shrink-0 text-[11px]"></i>
            <span class="leading-normal">{datacenter}</span>
          </div>
        </div>

        <div class="pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
          <div class="min-w-0">{old_price_html}
            <div class="flex items-baseline space-x-0.5">
              <span class="text-xl font-extrabold {price_color} font-mono">${disc_price}</span>
              <span class="text-xs text-slate-500 font-medium whitespace-nowrap">/{billing_cycle}</span>
            </div>
          </div>
          <div class="shrink-0">
            {btn}
          </div>
        </div>
      </div>"""
        cards.append(card)
    return "\n".join(cards)


def strip_html_text(value):
    text = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", " ", str(value or ""), flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def build_schema_json(products, config, in_stock_count, total_count, lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {})
    site = config.get("site", {})
    site_url = site.get("url", "https://tianqiongshaonian.github.io/")
    brand_name = en.get("brand.name", "BandwagonHost Monitor") if is_en else site.get("brand_name", "搬瓦工库存监控")
    promo = get_promo_state_for_lang(config, lang)
    promo_code = promo["code"]
    promo_valid = promo["valid"]
    promo_discount_text = promo["discount_text"]

    item_elements = []
    top_items = [p for p in products if p.get("recommended") == 1 or p.get("status") == 1][:12]
    for idx, item in enumerate(top_items, 1):
        price = item.get("price", "0")
        if is_en:
            promo_suffix = (
                f" Official promo code {promo_code} is currently valid for {promo_discount_text}."
                if promo_valid else ""
            )
            item_name = f"BandwagonHost - {item.get('name', '')} ({translate_data_text_py(item.get('circuit_type', ''), 'en')})"
            item_description = (
                f"CPU: {translate_data_text_py(item.get('cpu', ''), 'en')} cores / "
                f"RAM: {translate_data_text_py(item.get('memory', ''), 'en')} / "
                f"SSD: {translate_data_text_py(item.get('ssd', ''), 'en')} / "
                f"Monthly traffic: {translate_data_text_py(item.get('band', ''), 'en')} / "
                f"Bandwidth: {translate_data_text_py(item.get('bandwidth', ''), 'en')}. "
                f"Datacenter: {translate_data_text_py(item.get('datacenter', ''), 'en')}.{promo_suffix}"
            )
        else:
            promo_suffix = (
                f"当前官网验证可用优惠码 {promo_code}，可享 {promo_discount_text}。"
                if promo_valid else ""
            )
            item_name = f"搬瓦工 BandwagonHost - {item.get('name', '')} ({item.get('circuit_type', '')})"
            item_description = (
                f"配置：{item.get('cpu', '')}核CPU / {item.get('memory', '')}内存 / "
                f"{item.get('ssd', '')}SSD / {item.get('band', '')}月流量 / "
                f"{item.get('bandwidth', '')}带宽。机房：{item.get('datacenter', '')}。{promo_suffix}"
            )
        offer_url = (
            f"https://bwh81.net/aff.php?aff={config.get('affiliate',{}).get('aff_id','78613')}"
            f"&pid={item.get('pid','')}"
        )
        offer_billing_code = get_billingcycle_code(item.get("billing_cycle", "年付"))
        if offer_billing_code:
            offer_url += f"&billingcycle={offer_billing_code}"
        if promo_valid and promo_code:
            offer_url += f"&promocode={promo_code}"
        item_elements.append({
            "@type": "ListItem",
            "position": idx,
            "item": {
                "@type": "Product",
                "name": item_name,
                "description": item_description,
                "offers": {
                    "@type": "Offer",
                    "price": str(price),
                    "priceCurrency": "USD",
                    "availability": "https://schema.org/InStock" if int(item.get("status", 0)) == 1 else "https://schema.org/OutOfStock",
                    "url": offer_url
                }
            }
        })

    if is_en:
        home_url = site_url.rstrip("/") + "/en/"
        website_description = promo["meta_description"]
        faq_entities = [
            {"@type": "Question", "name": en.get("faq.q1", "What is the latest available BandwagonHost promo code?"), "acceptedAnswer": {"@type": "Answer", "text": promo["plain_text"]}},
            {"@type": "Question", "name": en.get("faq.q2", "What should I do if a plan is out of stock?"), "acceptedAnswer": {"@type": "Answer", "text": strip_html_text(en.get("faq.a2", "")) + " Stock is checked every 5 minutes by GitHub Actions."}},
            {"@type": "Question", "name": en.get("faq.q3", "Can I change datacenters or change IP for free?"), "acceptedAnswer": {"@type": "Answer", "text": strip_html_text(en.get("faq.a3", ""))}},
            {"@type": "Question", "name": en.get("faq.q4", "Which payment methods are supported and is there a refund policy?"), "acceptedAnswer": {"@type": "Answer", "text": strip_html_text(en.get("faq.a4", ""))}},
            {"@type": "Question", "name": "Which BandwagonHost datacenter should Telecom, Unicom, and Mobile users choose?", "acceptedAnswer": {"@type": "Answer", "text": "Telecom: Hong Kong CN2 GIA, Tokyo CN2 GIA, or Los Angeles DC6/DC9 CN2 GIA-E. Unicom: Osaka SoftBank, Netherlands AS9929, or US West DC6 CN2 GIA-E. Mobile: Hong Kong CN2 GIA or US West DC6 CN2 GIA-E."}},
        ]
        itemlist_name = "Popular BandwagonHost VPS Plans"
        itemlist_description = "Selected BandwagonHost CN2 GIA, Japan SoftBank, and The Plan limited-edition plans with real-time stock."
    else:
        home_url = site_url if site_url.endswith("/") else site_url + "/"
        website_description = promo["meta_description"]
        faq_entities = [
            {"@type": "Question", "name": "搬瓦工最新可用优惠码是多少？如何使用？", "acceptedAnswer": {"@type": "Answer", "text": promo["plain_text"]}},
            {"@type": "Question", "name": "搬瓦工缺货了怎么办？如何第一时间接收补货通知？", "acceptedAnswer": {"@type": "Answer", "text": f"搬瓦工热门传家宝（如 The Plan、香港 CN2 GIA、美西限量版）补货频率不定期。本站每 5 分钟在云端自动探测库存，一旦发现有货将第一时间向 Telegram 补货频道 ({config.get('social',{}).get('tg_channel','https://t.me/bwg191')}) 自动推送提醒并置顶消息。"}},
            {"@type": "Question", "name": "搬瓦工支持免费更换机房和 IP 吗？", "acceptedAnswer": {"@type": "Answer", "text": "支持。绝大多数 CN2 GIA-E 与 The Plan 套餐支持在 KiwiVM 控制面板点击 'Migrate to another DC' 一键免费迁移至其他机房（如在 DC6、DC9、日本软银、荷兰 9929 之间自由切换），系统会自动分配新机房 IP，数据完整保留且完全免费。"}},
            {"@type": "Question", "name": "电信、联通、移动网络分别推荐选择搬瓦工哪个机房？", "acceptedAnswer": {"@type": "Answer", "text": "1. 电信用户：首选香港 CN2 GIA、日本东京 CN2 GIA 或美西洛杉矶 DC6/DC9 CN2 GIA-E；2. 联通用户：首选日本大阪软银 (Softbank)、荷兰 AS9929、美西 DC6 CN2 GIA-E；3. 移动用户：首选香港 CN2 GIA、美西 DC6 CN2 GIA-E。"}},
            {"@type": "Question", "name": "搬瓦工支持哪些支付方式？是否支持退款？", "acceptedAnswer": {"@type": "Answer", "text": "搬瓦工官方全面支持支付宝 (Alipay)、微信支付、PayPal 以及各类银联/国际信用卡。新注册用户在购买首台 VPS 的 30 天内，只要未违反服务条款且 IP 正常，可在官网提交工单申请全额退款。"}},
        ]
        itemlist_name = "搬瓦工热门高性价比 VPS 方案列表"
        itemlist_description = "精选搬瓦工最受欢迎的 CN2 GIA、日本软银及 The Plan 限量版套餐配置与实时库存"

    schema_website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": brand_name,
        "url": home_url,
        "inLanguage": "en" if is_en else "zh-CN",
        "description": website_description,
        "potentialAction": {
            "@type": "SearchAction",
            "target": {
                "@type": "EntryPoint",
                "urlTemplate": f"{home_url}?q={{search_term_string}}"
            },
            "query-input": "required name=search_term_string"
        }
    }
    schema_faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq_entities}
    schema_itemlist = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": itemlist_name,
        "description": itemlist_description,
        "numberOfItems": len(item_elements),
        "itemListElement": item_elements
    }
    return json.dumps([schema_website, schema_faq, schema_itemlist], ensure_ascii=False, indent=2)


def write_data_js(config, products):
    """生成前端运行时数据脚本 static/js/data.js。

    将最新配置与套餐数据注入全局变量 window.appConfig / window.appData，
    供静态页面引用的外部脚本 static/js/app.js 读取并水合交互界面。
    数据与逻辑彻底分离，index.html 不再内联任何脚本。
    """
    os.makedirs(os.path.dirname(DATA_JS_PATH), exist_ok=True)
    content = (
        "// 由 build.py 自动生成的运行时数据 (每次构建自动刷新，请勿手改)\n"
        "window.appConfig = " + json.dumps(config, ensure_ascii=False, indent=2) + ";\n"
        "window.appData = {\n  products: " + json.dumps(products, ensure_ascii=False, indent=2) + "\n};\n"
    )
    with open(DATA_JS_PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[✓] 成功生成 data.js (包含全局配置与 {len(products)} 款套餐数据)")





def build_ip_change_schema_json(config, lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {})
    site = config.get("site", {})
    site_url = site.get("url", "https://tianqiongshaonian.github.io/")
    brand_name = en.get("brand.name", "BandwagonHost Monitor") if is_en else site.get("brand_name", "搬瓦工库存监控")
    page_url = site_url.rstrip("/") + ("/en/ip-change.html" if is_en else "/ip-change.html")
    ip_cfg = config.get("ip_change", {})
    ip_change_url = ip_cfg.get("official_url", "https://bwh81.net/ipchange.php")
    fee_usd = str(ip_cfg.get("fee_usd", "7.39"))
    if is_en:
        description = en.get(
            "meta.ip.description",
            f"BandwagonHost IP change guide: official URL {ip_change_url}, current fee US${fee_usd}, random IPv4, global reachability check, old IP removal and backup notes.",
        )
        page_name = en.get("ip.title", "Change IP - BandwagonHost")
        how_name = "BandwagonHost Official Request IP Change Process"
        tool_name = "Official BandwagonHost Request IP Change page"
        steps = [
            {"@type": "HowToStep", "name": "Open the official IP change page", "text": f"Visit {ip_change_url} and log in to your BandwagonHost account. Back up your VPS first.", "url": ip_change_url},
            {"@type": "HowToStep", "name": "Submit the request and pay", "text": f"The official page currently shows a fee of US${fee_usd}. Actual pricing and eligibility are subject to the official page and invoice."},
            {"@type": "HowToStep", "name": "Wait for a random IPv4 and global reachability check", "text": "After payment, BandwagonHost assigns a new random IPv4 from its available pool and verifies that it is reachable from all continents."},
            {"@type": "HowToStep", "name": "Remove the old IP and update configuration", "text": "The old IP is removed. Update DNS, SSH, and firewall settings, and read the support ticket and automated email carefully."},
        ]
    else:
        description = (
            f"搬瓦工更换 IP 官方说明：官方网址 {ip_change_url}，当前申请费用 US${fee_usd}。"
            "付款后官方分配新的随机 IPv4，验证全球可达性并删除原 IP；数据保留，建议提前备份。"
        )
        page_name = "搬瓦工更换 IP"
        how_name = "搬瓦工官方 Request IP Change 更换 IP 流程"
        tool_name = "搬瓦工官方 Request IP Change 页面"
        steps = [
            {"@type": "HowToStep", "name": "打开官方换 IP 页面", "text": f"访问 {ip_change_url} 并登录搬瓦工账号，建议先备份 VPS 数据。", "url": ip_change_url},
            {"@type": "HowToStep", "name": "提交申请并支付费用", "text": f"官方当前页面显示申请费用为 US${fee_usd}，实际金额与资格以登录后的官方页面和账单为准。"},
            {"@type": "HowToStep", "name": "等待分配新 IPv4 和检查全球可达性", "text": "收到付款后，官方从可用地址池分配一个新的随机 IPv4，并核实其可从所有大洲访问。"},
            {"@type": "HowToStep", "name": "删除旧 IP 并更新配置", "text": "原 IP 会被删除；请记录新 IP 并更新 DNS、SSH 和防火墙配置，留意工单与自动回复邮件。"},
        ]
    web_page = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": page_name,
        "url": page_url,
        "inLanguage": "en" if is_en else "zh-CN",
        "description": description,
        "isPartOf": {"@type": "WebSite", "name": brand_name, "url": site_url},
    }
    how_to = {
        "@context": "https://schema.org",
        "@type": "HowTo",
        "name": how_name,
        "description": description,
        "tool": [{"@type": "HowToTool", "name": tool_name}],
        "step": steps,
    }
    return json.dumps([web_page, how_to], ensure_ascii=False, indent=2)


def build_refund_schema_json(config, lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {})
    site = config.get("site", {})
    site_url = site.get("url", "https://tianqiongshaonian.github.io/").rstrip("/") + "/"
    brand_name = en.get("brand.name", "BandwagonHost Monitor") if is_en else site.get("brand_name", "搬瓦工库存监控")
    page_url = site_url + ("en/refund.html" if is_en else "refund.html")
    refund_cfg = config.get("refund_guide", {})
    refund_url = refund_cfg.get("official_url", "https://bwh81.net/refund.php")
    primary_url = refund_cfg.get("primary_url", "https://bandwagonhost.com/refund.php")
    published_at = str(refund_cfg.get("published_at") or "2026-12-19")
    modified_at = str(refund_cfg.get("updated_at") or (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d"))
    og_image_url = site_url + "static/images/og-cover.png"
    logo_url = site_url + "static/images/apple-touch-icon.png"
    if is_en:
        description = en.get(
            "meta.refund.description",
            f"BandwagonHost refund guide: 30-day money-back guarantee, official refund page {refund_url}, billing review, and important notes.",
        )
        headline = en.get("refund.title", "BandwagonHost Refund Guide")
        how_name = "How to Request a BandwagonHost Refund"
        steps = [
            {"@type": "HowToStep", "name": "Check purchase date and eligibility", "text": "The purchase must be within 30 days and comply with BandwagonHost's Terms of Service. Final approval is subject to official review."},
            {"@type": "HowToStep", "name": "Log in to the Client Area", "text": "Log in to the official BandwagonHost Client Area with the account used for the purchase."},
            {"@type": "HowToStep", "name": "Open the official refund page", "text": f"Visit {refund_url}; the primary site URL is {primary_url}.", "url": refund_url},
            {"@type": "HowToStep", "name": "Select an order and submit the request", "text": "Follow the page instructions to select the order and submit a full refund request. The system forwards it to the billing department."},
            {"@type": "HowToStep", "name": "Check email and ticket replies", "text": "Watch your registration email and Client Area ticket replies. Reply in the original ticket if more information is needed."},
        ]
    else:
        description = (
            "搬瓦工退款教程：官方提供 30 天退款保障（受服务条款约束），"
            f"可通过官方退款页面 {refund_url} 提交全额退款申请，系统会将请求转交账单部门。"
        )
        headline = "搬瓦工退款教程"
        how_name = "搬瓦工如何申请退款"
        steps = [
            {"@type": "HowToStep", "name": "确认购买时间与资格", "text": "确认购买在 30 天内，并符合搬瓦工 Terms of Service；最终是否可退以官方审核为准。"},
            {"@type": "HowToStep", "name": "登录客户中心并打开官方退款页面", "text": f"登录搬瓦工客户中心，然后访问 {refund_url}；主站入口为 {primary_url}。", "url": refund_url},
            {"@type": "HowToStep", "name": "选择订单并提交退款申请", "text": "按页面提示选择要退款的订单并提交全额退款请求，系统会将请求转交账单部门。"},
            {"@type": "HowToStep", "name": "查看邮件与工单", "text": "留意注册邮箱和客户中心工单回复；如官方要求补充信息，在原工单中回复即可。"},
        ]
    blog_post = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": headline,
        "description": description,
        "url": page_url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": page_url},
        "datePublished": published_at,
        "dateModified": modified_at,
        "inLanguage": "en" if is_en else "zh-CN",
        "image": {"@type": "ImageObject", "url": og_image_url, "width": 1200, "height": 630},
        "author": {"@type": "Organization", "name": brand_name},
        "publisher": {
            "@type": "Organization",
            "name": brand_name,
            "logo": {"@type": "ImageObject", "url": logo_url, "width": 180, "height": 180},
        },
    }
    how_to = {
        "@context": "https://schema.org",
        "@type": "HowTo",
        "name": how_name,
        "description": description,
        "tool": [{"@type": "HowToTool", "name": "BandwagonHost official website" if is_en else "搬瓦工官方网站"}],
        "step": steps,
    }
    return json.dumps([blog_post, how_to], ensure_ascii=False, indent=2)


def replace_marker_block(path, start_marker, end_marker, content):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        re.DOTALL,
    )
    if not pattern.search(text):
        print(f"[-] 未在 {os.path.basename(path)} 找到标记 {start_marker}，跳过同步")
        return
    replacement = f"{start_marker}\n{content.rstrip()}\n{end_marker}"
    updated = pattern.sub(replacement, text, count=1)
    if updated != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(updated)


def update_llms_status(config):
    """让 llms.txt / llms-full.txt 中的优惠码状态也随 config.json 自动更新。"""
    promo = get_promo_state(config)
    code = promo["code"] or ""
    verified_at = "最近一次官网校验"
    # 直接从配置取原始时间，避免在纯文本说明中使用 HTML 转义实体
    verified_raw = str(config.get("affiliate", {}).get("promo_verified_at") or "")
    verified_display = verified_raw or verified_at

    if promo["valid"]:
        status_line = (
            f"- **官网验证优惠码**: `{code}`（{promo['discount_text']}，"
            f"最近校验：{verified_display}）"
        )
        usage_line = (
            f"- **如何使用优惠码**: 选定方案进入购物车，在 `Promotional Code` 输入框填写 "
            f"`{code}` 并点击 `Validate Code`，官网将按实际折扣结算；最终价格以官网为准。"
        )
        feature_line = (
            f"  3. 定时通过搬瓦工官方购物车实测优惠码，当前有效码为 `{code}`"
            f"（{promo['discount_text']}），失效后自动划线并继续寻找可用码。"
        )
        full_usage = (
            f"1. 访问监控站点击有货方案的【立即抢购】按钮进入结账页面。\n"
            f"2. 在购物车页面的 `Promotional Code` 输入框填入：`{code}`。\n"
            f"3. 点击 `Validate Code`，官网当前实测折扣为 **{promo['discount_text']}**；"
            f"若优惠码后续失效，页面会自动划线并停止将其作为有效码展示。"
        )
    else:
        phrase = {
            "invalid": "不存在",
            "expired": "已过期",
            "not_applicable": "当前不可用",
            "rejected": "未通过校验",
            "already_used": "已使用",
            "unverified": "等待官网校验",
            "network_error": "官网暂时无法校验",
        }.get(promo["status"], "未通过官网校验")
        status_line = (
            f"- **官网验证优惠码**: 原优惠码 `{code or '暂无可用'}` 当前{phrase}"
            f"（最近校验：{verified_display}）；暂无公开可用的通用优惠码。"
        )
        usage_line = (
            "- **优惠码校验**: 本站定时通过搬瓦工官方购物车 `Validate Code` 流程实测；"
            "当前没有可用通用优惠码，请勿填写失效码，实际价格以官网结账页为准。"
        )
        feature_line = (
            "  3. 定时通过官方购物车实测优惠码；当前无公开可用码时自动把原码划线显示，"
            "发现新的有效码后自动切换。"
        )
        full_usage = (
            f"截至 {verified_display}，官网购物车实测显示原优惠码 `{code or '暂无可用'}` {phrase}，"
            "当前暂无公开可用的通用优惠码。页面会自动划线显示失效码；"
            "如后续发现有效码，将自动更新并展示。"
        )

    replace_marker_block(
        LLMS_PATH, "<!-- PROMO_STATUS_START -->", "<!-- PROMO_STATUS_END -->", status_line
    )
    replace_marker_block(
        LLMS_PATH, "<!-- PROMO_USAGE_START -->", "<!-- PROMO_USAGE_END -->", usage_line
    )
    replace_marker_block(
        LLMS_FULL_PATH, "<!-- PROMO_FEATURE_START -->", "<!-- PROMO_FEATURE_END -->", feature_line
    )
    replace_marker_block(
        LLMS_FULL_PATH, "<!-- PROMO_USAGE_FULL_START -->", "<!-- PROMO_USAGE_FULL_END -->", full_usage
    )

    promo_en = get_promo_state_for_lang(config, "en")
    code_en = promo_en["code"] or "No code"
    verified_en = verified_raw or "latest official check"
    if promo_en["valid"]:
        status_en = f"- **Official promo status**: `{code_en}` is valid ({promo_en['discount_text']}); last verified: {verified_en}."
        usage_en = f"- **How to use**: enter `{code_en}` in Promotional Code and click Validate Code; the official checkout price prevails."
        feature_en = f"  3. The official promo code `{code_en}` is currently valid ({promo_en['discount_text']}); invalid codes are struck through automatically."
        full_usage_en = (
            f"1. Open an in-stock plan and continue to the official cart.\n"
            f"2. Enter `{code_en}` in Promotional Code and click Validate Code.\n"
            f"3. The official cart currently applies **{promo_en['discount_text']}**; final pricing follows official checkout."
        )
    else:
        status_en_phrase = {
            "invalid": "not recognized",
            "expired": "expired",
            "not_applicable": "not available for the selected plan",
            "rejected": "not accepted by official validation",
            "already_used": "already used",
            "unverified": "waiting for official validation",
            "network_error": "temporarily unable to validate",
        }.get(promo_en["status"], "not accepted by official validation")
        status_en = f"- **Official promo status**: `{code_en}` is {status_en_phrase} (last verified: {verified_en}); no public promo code is currently available."
        usage_en = "- **Promo validation**: the site checks candidate codes through the official BandwagonHost cart; no public code is currently available, so use the official checkout price."
        feature_en = "  3. Official cart validation updates the displayed promo status; invalid codes are struck through and replaced automatically when a valid code appears."
        full_usage_en = (
            f"As of {verified_en}, official cart validation confirms that `{code_en}` is {status_en_phrase}. "
            "No public promo code is currently available; do not enter an invalid code. Actual prices follow the official checkout."
        )

    replace_marker_block(LLMS_EN_PATH, "<!-- PROMO_STATUS_START -->", "<!-- PROMO_STATUS_END -->", status_en)
    replace_marker_block(LLMS_EN_PATH, "<!-- PROMO_USAGE_START -->", "<!-- PROMO_USAGE_END -->", usage_en)
    replace_marker_block(LLMS_FULL_EN_PATH, "<!-- PROMO_FEATURE_START -->", "<!-- PROMO_FEATURE_END -->", feature_en)
    replace_marker_block(LLMS_FULL_EN_PATH, "<!-- PROMO_STATUS_START -->", "<!-- PROMO_STATUS_END -->", status_en)
    replace_marker_block(LLMS_FULL_EN_PATH, "<!-- PROMO_USAGE_FULL_START -->", "<!-- PROMO_USAGE_FULL_END -->", full_usage_en)
    print("[✓] 已同步中英文 llms 文件的优惠码状态")


def generate_index_html(lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {}) if is_en else {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    with open(PRODUCTS_PATH, "r", encoding="utf-8") as f:
        prod_data = json.load(f)

    products = prod_data.get("products", prod_data) if isinstance(prod_data, dict) else prod_data
    updated_at = prod_data.get("updated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    in_stock_count = sum(1 for p in products if int(p.get("status", 0)) == 1)
    total_count = len(products)

    aff_id = str(config.get("affiliate", {}).get("aff_id", "78613"))
    promo = get_promo_state_for_lang(config, lang)
    tg_channel = config.get("social", {}).get("tg_channel", "https://t.me/bwg191")
    site_url = config.get("site", {}).get("url", "https://tianqiongshaonian.github.io/")
    site_title = (
        en.get("meta.home.title", "BandwagonHost Stock Monitor - Real-time VPS Stock & Promo Status")
        if is_en else config.get("site", {}).get("title", "搬瓦工库存监控 - BandwagonHost VPS 实时库存与全网补货通知")
    )
    meta_description = (
        en.get("meta.home.description", promo["meta_description"])
        if is_en else promo["meta_description"]
    )
    og_description = en.get("meta.home.description", promo["og_description"]) if is_en else promo["og_description"]
    meta_keywords = (
        "BandwagonHost, VPS stock, promo code, CN2 GIA, The Plan, restock alerts, Hong Kong VPS, Japan VPS"
        if is_en else "搬瓦工,搬瓦工库存,搬瓦工优惠码,BandwagonHost,CN2 GIA,The Plan,搬瓦工补货通知,搬瓦工DC6,搬瓦工DC9,香港CN2 GIA,日本软银,VPS库存监控"
    )

    cards_html = render_cards(products, aff_id, promo, tg_channel, lang=lang)
    schema_json_ld = build_schema_json(products, config, in_stock_count, total_count, lang=lang)

    # 共享运行时资源只需要在中文构建时生成一次
    if not is_en:
        write_data_js(config, products)
        update_llms_status(config)
        if os.path.exists(APP_JS_SRC):
            os.makedirs(os.path.dirname(APP_JS_DEST), exist_ok=True)
            shutil.copy2(APP_JS_SRC, APP_JS_DEST)
            print(f"[✓] 成功复制 app.js -> {APP_JS_DEST}")
        if os.path.exists(SITE_NAV_JS_SRC):
            os.makedirs(os.path.dirname(SITE_NAV_JS_DEST), exist_ok=True)
            shutil.copy2(SITE_NAV_JS_SRC, SITE_NAV_JS_DEST)
            print(f"[✓] 成功复制 site-nav.js -> {SITE_NAV_JS_DEST}")
        if os.path.exists(I18N_JS_SRC):
            os.makedirs(os.path.dirname(I18N_JS_DEST), exist_ok=True)
            shutil.copy2(I18N_JS_SRC, I18N_JS_DEST)
            print(f"[✓] 成功复制 i18n.js -> {I18N_JS_DEST}")

    canonical_url = site_url.rstrip("/") + ("/en/" if is_en else "/")
    subs = build_shared_subs(
        config=config,
        updated_at=updated_at,
        page_title=site_title,
        meta_description=meta_description,
        meta_keywords=meta_keywords,
        og_title=site_title,
        og_description=og_description,
        twitter_title=site_title,
        twitter_description=og_description,
        canonical_url=canonical_url,
        schema_json_ld=schema_json_ld,
        nav_mode="home",
        promo_action_html=get_promo_action_html(is_home=True),
        lang=lang,
    )
    price_header = en.get("price.discounted" if promo["valid"] else "price.current", "Discounted Price" if promo["valid"] else "Current Price") if is_en else ("折后价" if promo["valid"] else "现价")
    subs.update({
        "{escape(promo_heading)}": escape(promo["heading"]),
        "{escape(promo_badge_text)}": escape(promo["badge_text"]),
        "{promo_code_class}": promo["code_class"],
        "{escape(promo_status_title)}": escape(promo["status_title"]),
        "{escape(promo_status_text)}": escape(promo["status_text"]),
        "{escape(promo_code_display)}": escape(promo["code_display"]),
        "{promo_copy_disabled}": promo["copy_disabled"],
        "{escape(promo_copy_label)}": escape(promo["copy_label"]),
        "{promo_faq_html}": promo["faq_html"],
        "{escape(promo_faq_html_en)}": escape(promo["faq_html_en"]),
        "{noscript_promo_html}": promo["noscript_html"],
        "{original_price_col_class}": "" if promo["valid"] else "hidden",
        "{escape(current_price_header)}": escape(price_header),
        "{in_stock_count}": str(in_stock_count),
        "{total_count}": str(total_count),
        "{cards_html}": cards_html,
        "{table_rows_html}": "",
    })

    html_content = "\n\n".join([
        render_partial("head.html", subs, lang=lang),
        '<div class="site-layout">',
        render_partial("sidebar.html", subs, lang=lang),
        '<div class="site-main-column">',
        render_partial("header.html", subs, lang=lang),
        render_partial("stat-cards.html", subs, lang=lang),
        render_partial("filter-bar.html", subs, lang=lang),
        render_partial("products.html", subs, lang=lang),
        render_partial("no-results.html", subs, lang=lang),
        render_partial("guide.html", subs, lang=lang),
        render_partial("faq.html", subs, lang=lang),
        render_partial("noscript.html", subs, lang=lang),
        render_partial("footer.html", subs, lang=lang),
        '</div>',
        '</div>',
        render_partial("toast.html", subs, lang=lang),
    ])

    output_path = os.path.join(PROJECT_ROOT, "en", "index.html") if is_en else INDEX_PATH
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[✓] 成功生成 {'en/index.html' if is_en else 'index.html'} (包含 {len(products)} 款套餐及 Schema.org 结构化数据)")


def generate_ip_change_html(lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {}) if is_en else {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    site = config.get("site", {})
    brand_name = en.get("brand.name", "BandwagonHost Monitor") if is_en else site.get("brand_name", "搬瓦工库存监控")
    site_url = site.get("url", "https://tianqiongshaonian.github.io/")
    canonical_url = site_url.rstrip("/") + ("/en/ip-change.html" if is_en else "/ip-change.html")
    updated_at = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")
    ip_cfg = config.get("ip_change", {})
    ip_change_url = ip_cfg.get("official_url", "https://bwh81.net/ipchange.php")
    fee_usd = str(ip_cfg.get("fee_usd", "7.39"))
    if is_en:
        page_title = en.get("meta.ip.title", "Change IP - BandwagonHost Official Request IP Change Guide")
        meta_description = en.get("meta.ip.description", f"BandwagonHost IP change guide: official URL {ip_change_url}, current fee US${fee_usd}.")
        og_description = meta_description
        twitter_description = meta_description
        meta_keywords = "BandwagonHost change IP, Request IP Change, ipchange.php, KiwiVM, random IPv4, VPS IP change"
    else:
        page_title = f"搬瓦工更换 IP - {brand_name}"
        meta_description = (
            f"搬瓦工更换 IP 官方说明：官方网址 {ip_change_url}，当前费用 US${fee_usd}。"
            "提交后分配随机 IPv4、验证全球可达性并删除原 IP；数据保留，建议提前备份。"
        )
        og_description = f"搬瓦工更换 IP：官方入口 {ip_change_url}，当前费用 US${fee_usd}，含随机 IPv4、全球可达性验证和备份提醒。"
        twitter_description = f"搬瓦工更换 IP 官方网址与流程说明，当前费用 US${fee_usd}。"
        meta_keywords = "搬瓦工更换IP,搬瓦工换IP,Request IP Change,BandwagonHost换IP,ipchange.php,搬瓦工教程"
    schema_json_ld = build_ip_change_schema_json(config, lang=lang)

    subs = build_shared_subs(
        config=config,
        updated_at=updated_at,
        page_title=page_title,
        meta_description=meta_description,
        meta_keywords=meta_keywords,
        og_title=page_title,
        og_description=og_description,
        twitter_title=page_title,
        twitter_description=twitter_description,
        canonical_url=canonical_url,
        schema_json_ld=schema_json_ld,
        nav_mode="ip",
        promo_action_html=get_promo_action_html(is_home=False),
        lang=lang,
    )
    subs.update({
        "{kiwivm_url}": "https://kiwivm.64clouds.com/main.php",
        "{ip_change_url}": escape(ip_change_url),
        "{ip_change_fee_usd}": escape(fee_usd),
    })

    html_content = "\n\n".join([
        render_partial("head.html", subs, lang=lang),
        '<div class="site-layout">',
        render_partial("sidebar.html", subs, lang=lang),
        '<div class="site-main-column">',
        render_partial("header.html", subs, lang=lang),
        render_partial("ip-change.html", subs, lang=lang),
        render_partial("footer.html", subs, lang=lang),
        '</div>',
        '</div>',
        '</body>\n</html>',
    ])

    output_path = os.path.join(PROJECT_ROOT, "en", "ip-change.html") if is_en else IP_CHANGE_PATH
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[✓] 成功生成 {'en/ip-change.html' if is_en else 'ip-change.html'}（简洁更换 IP 说明页）")


def generate_refund_html(lang="zh-CN"):
    is_en = lang == "en"
    en = load_i18n_data().get("en", {}) if is_en else {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    site = config.get("site", {})
    brand_name = en.get("brand.name", "BandwagonHost Monitor") if is_en else site.get("brand_name", "搬瓦工库存监控")
    site_url = site.get("url", "https://tianqiongshaonian.github.io/")
    canonical_url = site_url.rstrip("/") + ("/en/refund.html" if is_en else "/refund.html")
    updated_at = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")
    refund_cfg = config.get("refund_guide", {})
    refund_url = refund_cfg.get("official_url", "https://bwh81.net/refund.php")
    primary_url = refund_cfg.get("primary_url", "https://bandwagonhost.com/refund.php")
    if is_en:
        page_title = en.get("meta.refund.title", "BandwagonHost Refund Guide - 30-Day Money-Back Guarantee")
        meta_description = en.get("meta.refund.description", "BandwagonHost refund guide: 30-day money-back guarantee, official refund page, and step-by-step instructions.")
        og_description = meta_description
        twitter_description = meta_description
        meta_keywords = "BandwagonHost refund, BandwagonHost refund guide, 30-day money-back guarantee, refund.php"
    else:
        page_title = f"搬瓦工退款教程 - {brand_name}"
        meta_description = (
            "搬瓦工退款教程：官方提供 30 天退款保障（受服务条款约束）。"
            f"登录客户中心后访问 {refund_url} 选择订单提交全额退款申请，并留意邮件与工单回复。"
        )
        og_description = "搬瓦工退款教程：30 天退款保障、官方退款入口、申请步骤和注意事项。"
        twitter_description = "搬瓦工退款教程：30 天退款保障与官方 refund.php 申请步骤。"
        meta_keywords = "搬瓦工退款,搬瓦工退款教程,BandwagonHost退款,搬瓦工30天退款,refund.php,搬瓦工工单"
    schema_json_ld = build_refund_schema_json(config, lang=lang)

    subs = build_shared_subs(
        config=config,
        updated_at=updated_at,
        page_title=page_title,
        meta_description=meta_description,
        meta_keywords=meta_keywords,
        og_title=page_title,
        og_description=og_description,
        twitter_title=page_title,
        twitter_description=twitter_description,
        canonical_url=canonical_url,
        schema_json_ld=schema_json_ld,
        nav_mode="refund",
        promo_action_html=get_promo_action_html(is_home=False),
        lang=lang,
    )
    subs.update({
        "{refund_url}": escape(refund_url),
        "{refund_primary_url}": escape(primary_url),
    })

    html_content = "\n\n".join([
        render_partial("head.html", subs, lang=lang),
        '<div class="site-layout">',
        render_partial("sidebar.html", subs, lang=lang),
        '<div class="site-main-column">',
        render_partial("header.html", subs, lang=lang),
        render_partial("refund.html", subs, lang=lang),
        render_partial("footer.html", subs, lang=lang),
        '</div>',
        '</div>',
        '</body>\n</html>',
    ])

    output_path = os.path.join(PROJECT_ROOT, "en", "refund.html") if is_en else REFUND_PATH
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[✓] 成功生成 {'en/refund.html' if is_en else 'refund.html'}（搬瓦工退款教程博文）")


def get_git_lastmod(paths, fallback):
    try:
        result = subprocess.check_output(
            ["git", "log", "-1", "--format=%cI", "--", *paths],
            cwd=PROJECT_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if result:
            return result
    except Exception:
        pass
    return fallback


def max_iso_date(*values):
    parsed = []
    for value in values:
        if not value:
            continue
        try:
            parsed.append(datetime.fromisoformat(str(value).replace("Z", "+00:00")))
        except Exception:
            continue
    if not parsed:
        return (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat(timespec="seconds")
    return max(parsed).isoformat(timespec="seconds")


def update_sitemap():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    with open(PRODUCTS_PATH, "r", encoding="utf-8") as f:
        prod_data = json.load(f)
    site_url = config.get("site", {}).get("url", "https://tianqiongshaonian.github.io/").rstrip("/") + "/"
    ip_cfg = config.get("ip_change", {})
    refund_cfg = config.get("refund_guide", {})
    now_date = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d")
    home_fallback = now_date + "T00:00:00+08:00"
    products_updated = str(prod_data.get("updated_at") or "").strip()
    if products_updated:
        home_fallback = products_updated.replace(" ", "T") + "+08:00"
    ip_fallback = str(ip_cfg.get("updated_at") or ip_cfg.get("published_at") or now_date) + "T00:00:00+08:00"
    refund_fallback = str(refund_cfg.get("updated_at") or refund_cfg.get("published_at") or now_date) + "T00:00:00+08:00"
    home_mod = max_iso_date(
        home_fallback,
        get_git_lastmod(
            ["data/products.json", "frontend/templates/guide.html", "frontend/templates/faq.html", "frontend/build.py"],
            home_fallback,
        ),
    )
    ip_mod = max_iso_date(
        ip_fallback,
        get_git_lastmod(["frontend/templates/ip-change.html", "frontend/build.py"], ip_fallback),
    )
    refund_mod = max_iso_date(
        refund_fallback,
        get_git_lastmod(["frontend/templates/refund.html", "frontend/build.py"], refund_fallback),
    )

    pages = [
        ("", "en/", home_mod, "hourly", "1.0", "0.9"),
        ("ip-change.html", "en/ip-change.html", ip_mod, "weekly", "0.8", "0.7"),
        ("refund.html", "en/refund.html", refund_mod, "monthly", "0.8", "0.7"),
    ]

    entries = []
    for zh_path, en_path, lastmod, changefreq, zh_priority, en_priority in pages:
        zh_url = site_url + zh_path
        en_url = site_url + en_path
        alternates = "\n".join([
            f'    <xhtml:link rel="alternate" hreflang="zh-CN" href="{escape(zh_url)}"/>',
            f'    <xhtml:link rel="alternate" hreflang="en" href="{escape(en_url)}"/>',
            f'    <xhtml:link rel="alternate" hreflang="x-default" href="{escape(zh_url)}"/>',
        ])
        for loc, priority in ((zh_url, zh_priority), (en_url, en_priority)):
            entries.append(
                f"  <url>\n"
                f"    <loc>{escape(loc)}</loc>\n"
                f"    <lastmod>{escape(lastmod)}</lastmod>\n"
                f"    <changefreq>{changefreq}</changefreq>\n"
                f"    <priority>{priority}</priority>\n"
                f"{alternates}\n"
                f"  </url>"
            )

    sitemap_content = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml"\n'
        '        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"\n'
        '        xsi:schemaLocation="http://www.sitemaps.org/schemas/sitemap/0.9\n'
        '        http://www.sitemaps.org/schemas/sitemap/0.9/sitemap.xsd">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    with open(SITEMAP_PATH, "w", encoding="utf-8") as f:
        f.write(sitemap_content)
    print("[✓] 成功更新 sitemap.xml（6 个中英文 URL + hreflang 互链）")


if __name__ == "__main__":
    write_i18n_data_js()
    generate_index_html("zh-CN")
    generate_ip_change_html("zh-CN")
    generate_refund_html("zh-CN")
    generate_index_html("en")
    generate_ip_change_html("en")
    generate_refund_html("en")
    update_sitemap()
