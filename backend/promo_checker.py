#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
搬瓦工优惠码动态校验器

工作方式：
1. 从手动候选码和可配置的公开来源中发现候选优惠码；
2. 使用官方购物车（与网页 Validate Code 按钮相同的表单流程）逐个实测；
3. 只有官网实际产生折扣的优惠码才会写入 config.json 并标记为有效；
4. 若所有候选码均无效，则保留原优惠码并标记 promo_valid=false，前端会自动划线展示。

说明：搬瓦工没有公开的独立优惠码查询 API，官方结账页面是最终权威来源。
"""

import argparse
import html as html_lib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from http.cookiejar import CookieJar
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
CHANGE_FLAG_PATH = os.path.join(PROJECT_ROOT, ".has_promo_change")

BEIJING_TZ = timezone(timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
WAF_SIGNATURES = (
    "cf-chl",
    "challenge-platform",
    "just a moment",
    "attention required",
    "security check",
    "turnstile",
)
COUPON_BYTES_RE = re.compile(rb"\bBWH[A-Z0-9]{5,16}\b", re.IGNORECASE)
COUPON_TEXT_RE = re.compile(r"^BWH[A-Z0-9]{5,16}$", re.IGNORECASE)

NON_VALID_STATUSES = {
    "invalid",
    "expired",
    "not_applicable",
    "rejected",
    "already_used",
}
DEFINITIVE_STATUSES = NON_VALID_STATUSES | {"valid"}

STATUS_LABELS = {
    "valid": "官网验证有效",
    "invalid": "已失效",
    "expired": "已过期",
    "not_applicable": "当前不可用",
    "rejected": "已失效",
    "already_used": "已使用",
    "unverified": "待校验",
    "network_error": "校验异常",
}


def beijing_now_text():
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")


def parse_attr(tag, name):
    """从 HTML 标签中读取属性值，兼容单引号、双引号与无引号。"""
    pattern = rf'''(?:^|\s){re.escape(name)}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))'''
    match = re.search(pattern, tag, re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    value = next((group for group in match.groups() if group is not None), "")
    return html_lib.unescape(value)


def extract_form_fields(page):
    """提取购物车配置表单中的隐藏字段、输入框和下拉框默认值。"""
    fields = {}
    for tag in re.findall(r"<input\b[^>]*>", page, re.IGNORECASE | re.DOTALL):
        name = parse_attr(tag, "name")
        if not name or re.search(r"\bdisabled\b", tag, re.IGNORECASE):
            continue
        input_type = (parse_attr(tag, "type") or "text").lower()
        if input_type in {"submit", "button", "reset", "file", "image", "checkbox", "radio"}:
            continue
        fields[name] = parse_attr(tag, "value") or ""

    for select_match in re.finditer(
        r"<select\b([^>]*)>(.*?)</select>", page, re.IGNORECASE | re.DOTALL
    ):
        select_tag = f"<select {select_match.group(1)}>"
        name = parse_attr(select_tag, "name")
        if not name:
            continue
        first_value = None
        selected_value = None
        for option in re.findall(r"<option\b[^>]*>", select_match.group(2), re.IGNORECASE):
            value = parse_attr(option, "value")
            if value is None:
                continue
            if first_value is None:
                first_value = value
            if re.search(r"\bselected\b", option, re.IGNORECASE):
                selected_value = value
                break
        fields[name] = selected_value if selected_value is not None else (first_value or "")
    return fields


def normalize_text(document):
    """把 HTML 转为适合提取错误信息和金额的纯文本。"""
    text = re.sub(
        r"<script\b.*?</script>|<style\b.*?</style>",
        " ",
        document,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def money_after_label(text, label):
    match = re.search(
        rf"{re.escape(label)}\s*:?\s*[-]?\s*\$\s*[-]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def extract_error_message(text):
    match = re.search(
        r"The following errors occurred:\s*(.*?)(?=\s+(?:Description|Order Summary|Promotional Code|Product/Service|Shopping Cart|Subtotal)\b|$)",
        text,
        re.IGNORECASE,
    )
    if match:
        message = match.group(1).strip(" -")
        if message:
            return message[:400]

    match = re.search(r"(The promotion code entered[^.]*\.?)", text, re.IGNORECASE)
    return match.group(1).strip()[:400] if match else ""


def classify_status(message, discount_amount):
    if message:
        lower = message.lower()
        if "does not exist" in lower:
            return "invalid"
        if "expired" in lower:
            return "expired"
        if (
            "not applicable" in lower
            or "not valid for" in lower
            or "cannot be used" in lower
            or "not eligible" in lower
        ):
            return "not_applicable"
        if "already" in lower and "use" in lower:
            return "already_used"
        return "rejected"
    if discount_amount is not None and discount_amount > 0:
        return "valid"
    return "not_applicable"


def calculate_discount_details(text, subtotal, discount_amount, total_due, total_recurring, code):
    """根据官方购物车金额计算真实折扣比例，并判断是否循环优惠。"""
    if discount_amount is None:
        if subtotal is not None and total_due is not None and subtotal > total_due:
            discount_amount = subtotal - total_due
        elif subtotal is not None and total_recurring is not None and subtotal > total_recurring:
            discount_amount = subtotal - total_recurring

    if not subtotal or discount_amount is None or discount_amount <= 0:
        return None

    discount_amount = round(float(discount_amount), 2)
    computed = (
        Decimal(str(discount_amount))
        * Decimal("100")
        / Decimal(str(subtotal))
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    percent = float(computed)

    # 如果购物车页面直接展示了折扣百分比，优先采用与金额匹配的页面百分比。
    percentage_candidates = []
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*%", text):
        try:
            value = float(match.group(1))
        except ValueError:
            continue
        if 0 < value <= 50:
            expected_discount = round(subtotal * value / 100.0, 2)
            diff = abs(expected_discount - discount_amount)
            if diff <= 0.02:
                percentage_candidates.append((diff, value))
    if percentage_candidates:
        percent = sorted(percentage_candidates, key=lambda item: item[0])[0][1]

    recurring = False
    if total_recurring is not None and total_recurring < subtotal - 0.005:
        recurring = True
    if re.search(r"recurring\s+discount", text, re.IGNORECASE):
        recurring = True
    for match in re.finditer(re.escape(code), text, re.IGNORECASE):
        context = text[max(0, match.start() - 160): match.end() + 180].lower()
        if "recurring" in context and "discount" in context:
            recurring = True
            break

    text_label = f"{percent:.2f}% {'循环优惠' if recurring else '优惠'}"
    return {
        "discount_amount": discount_amount,
        "discount_percent": percent,
        "discount_rate": round(percent / 100.0, 6),
        "discount_text": text_label,
        "recurring": recurring,
    }


class PromoVerifier:
    """通过搬瓦工官方购物车表单验证优惠码，不登录、不创建订单。"""

    def __init__(self, timeout=20):
        self.timeout = timeout

    def _request(self, opener, url, data=None):
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
            "Connection": "keep-alive",
        }
        encoded = None
        if data is not None:
            encoded = urllib_parse.urlencode(data).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib_request.Request(url, data=encoded, headers=headers)
        with opener.open(req, timeout=self.timeout) as response:
            raw = response.read()
            status = response.getcode()
            final_url = response.geturl()
            charset = response.headers.get_content_charset() or "utf-8"
        if status and status >= 400:
            raise RuntimeError(f"HTTP {status}: {final_url}")
        try:
            page = raw.decode(charset, errors="replace")
        except LookupError:
            page = raw.decode("utf-8", errors="replace")
        lower = page.lower()
        if any(signature in lower for signature in WAF_SIGNATURES):
            raise RuntimeError(f"命中 WAF/Cloudflare 拦截: {final_url}")
        return final_url, page

    def _add_product_to_cart(self, domain, pid):
        opener = urllib_request.build_opener(urllib_request.HTTPCookieProcessor(CookieJar()))
        final_url, page = self._request(opener, f"{domain}/cart.php?a=add&pid={pid}")

        if 'name="configure"' in page.lower() or "a=confproduct" in final_url:
            fields = extract_form_fields(page)
            if not fields.get("token"):
                return None
            fields["configure"] = "true"
            final_url, page = self._request(
                opener, f"{domain}/cart.php?a=confproduct&i=0", fields
            )

        text = normalize_text(page)
        subtotal = money_after_label(text, "Subtotal")
        has_promo_form = re.search(r'name\s*=\s*["\']promocode["\']', page, re.IGNORECASE)
        if subtotal is None or not has_promo_form:
            return None
        return {
            "opener": opener,
            "page": page,
            "text": text,
            "subtotal": subtotal,
            "final_url": final_url,
        }

    @staticmethod
    def _extract_token(page):
        for tag in re.findall(r"<input\b[^>]*>", page, re.IGNORECASE | re.DOTALL):
            if parse_attr(tag, "name") == "token":
                return parse_attr(tag, "value") or ""
        return ""

    def validate_on_domain(self, domain, pid, code):
        cart = self._add_product_to_cart(domain, pid)
        if not cart:
            return None
        token = self._extract_token(cart["page"])
        if not token:
            return None

        _, page = self._request(
            cart["opener"],
            f"{domain}/cart.php?a=view",
            {"token": token, "validatepromo": "true", "promocode": code},
        )
        text = normalize_text(page)
        message = extract_error_message(text)
        subtotal = money_after_label(text, "Subtotal")
        if subtotal is None:
            subtotal = cart["subtotal"]
        discount_amount = money_after_label(text, "Discount")
        total_due = money_after_label(text, "Total Due Today")
        total_recurring = money_after_label(text, "Total Recurring")
        status = classify_status(message, discount_amount)

        # 有时 WHMCS 不单独输出 Discount 标签，但 Total Due Today 已减少。
        if status == "valid" and discount_amount is None and subtotal and total_due and subtotal > total_due:
            discount_amount = subtotal - total_due
        if status == "not_applicable" and not message and subtotal and total_due and subtotal > total_due + 0.005:
            status = "valid"
            discount_amount = subtotal - total_due

        result = {
            "code": code,
            "status": status,
            "message": message,
            "domain": domain,
            "pid": str(pid),
            "subtotal": subtotal,
            "discount_amount": discount_amount,
            "total_due": total_due,
            "total_recurring": total_recurring,
        }
        if status == "valid":
            details = calculate_discount_details(
                text, subtotal, discount_amount, total_due, total_recurring, code
            )
            if details and details["discount_amount"] > 0:
                result.update(details)
            else:
                result["status"] = "not_applicable"
                result["message"] = "官网未显示实际折扣金额"
        return result

    def verify_candidate(self, code, domains, product_ids):
        not_applicable_result = None
        for domain in domains:
            reachable = False
            for pid in product_ids:
                try:
                    result = self.validate_on_domain(domain, pid, code)
                except Exception:
                    result = None
                if result is None:
                    continue
                reachable = True
                if result["status"] == "not_applicable":
                    not_applicable_result = result
                    continue
                return result
            if reachable and not_applicable_result:
                return not_applicable_result
        return {
            "code": code,
            "status": "network_error",
            "message": "官方购物车暂时不可访问或页面结构异常",
            "domain": "",
            "pid": "",
        }


def fetch_public_source(url, timeout):
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
    }
    req = urllib_request.Request(url, headers=headers)
    with urllib_request.urlopen(req, timeout=timeout) as response:
        return response.read(2_000_000)


def discover_candidates(affiliate):
    checker_cfg = affiliate.get("promo_checker", {})
    max_candidates = max(1, int(checker_cfg.get("max_candidates", 12)))
    timeout = max(5, int(checker_cfg.get("timeout_seconds", 20)))
    candidates = []

    def add_candidate(value):
        code = str(value or "").strip().upper()
        if COUPON_TEXT_RE.fullmatch(code) and code not in candidates:
            candidates.append(code)

    add_candidate(affiliate.get("promo_code"))
    for value in checker_cfg.get("manual_candidates", []):
        add_candidate(value)

    for source in checker_cfg.get("discovery_sources", []):
        if not isinstance(source, dict) or source.get("enabled", True) is False:
            continue
        url = source.get("url", "")
        name = source.get("name") or url
        if not url:
            continue
        try:
            raw = fetch_public_source(url, timeout)
            found = []
            for match in COUPON_BYTES_RE.findall(raw):
                code = match.decode("ascii", errors="ignore").upper()
                if code not in found:
                    found.append(code)
            for code in found:
                add_candidate(code)
            print(f"[+] 候选发现来源 {name}: 提取 {len(found)} 个候选码")
        except Exception as exc:
            print(f"[-] 候选来源 {name} 读取失败（已忽略）: {exc}")

    return candidates[:max_candidates]


def should_run(affiliate, force=False):
    checker_cfg = affiliate.get("promo_checker", {})
    if checker_cfg.get("enabled", True) is False and not force:
        print("[*] 优惠码动态检测已在 config.json 中禁用，跳过。")
        return False
    if force:
        return True

    interval_minutes = max(5, int(checker_cfg.get("interval_minutes", 1440)))
    verified_at = (
        affiliate.get("promo_verified_at")
        or affiliate.get("promo_last_check", {}).get("checked_at")
    )
    if not verified_at:
        return True
    try:
        checked_dt = datetime.strptime(verified_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=BEIJING_TZ)
    except Exception:
        return True
    elapsed = (datetime.now(BEIJING_TZ) - checked_dt).total_seconds()
    if elapsed < interval_minutes * 60:
        remaining = int((interval_minutes * 60 - elapsed) // 60)
        print(f"[*] 优惠码上次验证于 {verified_at}，尚未到 {interval_minutes} 分钟周期（约 {remaining} 分钟后重试），跳过。")
        return False
    return True


def select_best_valid(results):
    valid = [item for item in results if item.get("status") == "valid"]
    if not valid:
        return None
    return sorted(
        valid,
        key=lambda item: (
            float(item.get("discount_rate", 0)),
            float(item.get("discount_percent", 0)),
            1 if item.get("recurring") else 0,
        ),
        reverse=True,
    )[0]


def apply_results_to_config(config, candidates, results, checked_at):
    affiliate = config.setdefault("affiliate", {})
    best = select_best_valid(results)
    current_code = str(
        (affiliate.get("promo_code") or (candidates[0] if candidates else ""))
    ).strip().upper()
    by_code = {item["code"]: item for item in results}

    if best:
        affiliate["promo_code"] = best["code"]
        affiliate["promo_valid"] = True
        affiliate["promo_status"] = "valid"
        affiliate["promo_message"] = ""
        affiliate["promo_verified_at"] = checked_at
        affiliate["promo_verified_domain"] = best.get("domain", "")
        affiliate["promo_checked_product_id"] = str(best.get("pid", ""))
        affiliate["promo_recurring"] = bool(best.get("recurring"))
        affiliate["discount_rate"] = float(best.get("discount_rate", 0))
        affiliate["discount_text"] = best.get("discount_text") or "优惠已生效"
    else:
        current_result = by_code.get(current_code)
        if current_result and current_result.get("status") in DEFINITIVE_STATUSES:
            status = current_result["status"]
            affiliate["promo_valid"] = False
            affiliate["promo_status"] = status
            affiliate["promo_message"] = current_result.get("message") or STATUS_LABELS.get(status, "")
            affiliate["promo_verified_at"] = checked_at
            affiliate["promo_verified_domain"] = current_result.get("domain", "")
            affiliate["promo_checked_product_id"] = str(current_result.get("pid", ""))
            affiliate["promo_recurring"] = False
            affiliate["discount_rate"] = 0.0
            affiliate["discount_text"] = STATUS_LABELS.get(status, "已失效")
        elif not current_code:
            affiliate["promo_code"] = ""
            affiliate["promo_valid"] = False
            affiliate["promo_status"] = "unverified"
            affiliate["promo_message"] = "当前没有候选优惠码"
            affiliate["promo_verified_at"] = checked_at
            affiliate["promo_verified_domain"] = ""
            affiliate["promo_checked_product_id"] = ""
            affiliate["promo_recurring"] = False
            affiliate["discount_rate"] = 0.0
            affiliate["discount_text"] = "暂无可用"
        elif affiliate.get("promo_valid") is not True:
            # 原码本次因网络问题未能验证时，不凭空改成“失效”，保持原状态。
            affiliate["promo_valid"] = False
            affiliate.setdefault("promo_status", "invalid")
            affiliate.setdefault("discount_rate", 0.0)
            affiliate.setdefault("discount_text", STATUS_LABELS.get(affiliate.get("promo_status"), "已失效"))

    compact_results = []
    for item in results:
        entry = {
            "code": item.get("code", ""),
            "status": item.get("status", ""),
            "message": item.get("message", ""),
            "domain": item.get("domain", ""),
            "product_id": str(item.get("pid", "")),
        }
        if item.get("status") == "valid":
            entry["discount_percent"] = item.get("discount_percent", 0)
            entry["recurring"] = bool(item.get("recurring"))
        compact_results.append(entry)

    affiliate["promo_last_check"] = {
        "checked_at": checked_at,
        "candidate_count": len(results),
        "valid_count": sum(1 for item in results if item.get("status") == "valid"),
        "results": compact_results,
    }
    return config, best


def main():
    parser = argparse.ArgumentParser(description="搬瓦工优惠码动态校验器")
    parser.add_argument("--force", action="store_true", help="忽略检测周期，立即校验")
    args = parser.parse_args()

    force = args.force or os.environ.get("PROMO_FORCE", "").strip().lower() in {"1", "true", "yes"}
    if not os.path.exists(CONFIG_PATH):
        print(f"[-] 找不到配置文件: {CONFIG_PATH}")
        return 1
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        original_config = json.load(f)
    original_snapshot = json.loads(json.dumps(original_config))

    affiliate = original_config.setdefault("affiliate", {})
    if not should_run(affiliate, force=force):
        return 0

    checker_cfg = affiliate.get("promo_checker", {})
    timeout = max(5, int(checker_cfg.get("timeout_seconds", 20)))
    max_candidates = max(1, int(checker_cfg.get("max_candidates", 12)))
    domains = checker_cfg.get("verify_domains") or [
        "https://bandwagonhost.com",
        "https://bwh81.net",
        "https://bwh88.net",
    ]
    product_ids = [str(pid) for pid in (checker_cfg.get("test_product_ids") or ["45", "88", "165"])]
    candidates = discover_candidates(affiliate)[:max_candidates]
    if not candidates:
        print("[-] 未发现任何候选优惠码，保留现有配置。")
        return 0

    print(f"[*] 开始通过官方购物车校验 {len(candidates)} 个候选优惠码...")
    verifier = PromoVerifier(timeout=timeout)
    results = []
    for index, code in enumerate(candidates, 1):
        result = verifier.verify_candidate(code, domains, product_ids)
        results.append(result)
        status = result.get("status", "")
        message = result.get("message") or ""
        print(f"  [{index}/{len(candidates)}] {code}: {status} {('- ' + message) if message else ''}")
        if index < len(candidates):
            time.sleep(0.5)

    if not any(item.get("status") in DEFINITIVE_STATUSES for item in results):
        print("[-] 所有候选码都因网络/页面异常无法验证，本次不修改配置。")
        return 0

    checked_at = beijing_now_text()
    updated_config, best = apply_results_to_config(
        original_config, candidates, results, checked_at
    )
    updated_affiliate = updated_config.get("affiliate", {})

    if best:
        print(
            f"[✓] 发现官网实测有效优惠码: {best['code']} "
            f"({best.get('discount_text')}, 来自 {best.get('domain')})"
        )
    else:
        print(
            f"[✓] 未发现有效优惠码；当前主优惠码 {updated_affiliate.get('promo_code')} "
            f"标记为 {updated_affiliate.get('promo_status')}（{updated_affiliate.get('discount_text')}）"
        )

    if updated_config == original_snapshot:
        print("[*] 优惠码状态无变化。")
        return 0

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(updated_config, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(CHANGE_FLAG_PATH, "w", encoding="utf-8") as f:
        f.write("1")
    print(f"[✓] 已更新 {CONFIG_PATH} 并生成变动标记。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except urllib_error.URLError as exc:
        print(f"[-] 网络异常，保留现有优惠码配置: {exc}")
        raise SystemExit(0)
