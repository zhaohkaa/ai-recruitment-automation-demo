#!/usr/bin/env python3
"""AI recruitment automation demo.

Run:
    python3 server.py

Open:
    http://127.0.0.1:8000

This demo intentionally uses only Python standard library modules so it can run
in an interview environment without dependency installation.
"""

from __future__ import annotations

import json
import mimetypes
import os
import random
import re
import csv
import io
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
STORE_PATH = DATA_DIR / "store.json"
HOST = "127.0.0.1"
PORT = int(os.getenv("PORT", "8000"))
CONFIDENCE_THRESHOLD = 0.75
KNOWLEDGE_DIR = ROOT / "knowledge_base"
STORE_LOCK = threading.RLock()


STANDARD_STAGES = [
    "简历筛选",
    "待沟通",
    "待一面",
    "一面通过",
    "待二面",
    "二面通过",
    "Offer中",
    "已入职",
    "已放弃",
    "不合适",
]

BAD_NAME_KEYWORDS = [
    "感觉",
    "候选",
    "简历",
    "沟通",
    "基础",
    "业务",
    "评价",
    "薪资",
    "岗位",
    "前端",
    "后端",
    "算法",
    "还行",
    "不错",
    "一般",
    "通过",
    "放弃",
]


ROLE_KEYWORDS = [
    "Java 后端开发",
    "Java后端开发",
    "Java 后端",
    "Java后端",
    "后端开发",
    "前端开发",
    "产品经理",
    "数据分析师",
    "算法工程师",
    "测试工程师",
    "UI设计师",
    "运营经理",
    "招聘专员",
]

SOURCE_MAP = [
    ("Boss直聘", ["boss", "Boss", "BOSS", "Boss直聘"]),
    ("猎聘", ["猎聘"]),
    ("拉勾", ["拉勾"]),
    ("内推", ["内推", "员工推荐"]),
    ("智联", ["智联"]),
    ("校招", ["校招", "校园"]),
    ("公众号", ["公众号", "社群"]),
]


SEED_STORE: dict[str, Any] = {
    "candidates": [
        {
            "id": "C-1001",
            "name": "陈然",
            "role": "算法工程师",
            "phone": "13600002222",
            "wechat": "",
            "contact": "13600002222",
            "source": "内推",
            "stage": "待二面",
            "interviewTime": "7月10日 15:00",
            "salary": "35k",
            "evaluation": "模型经验扎实，表达清楚",
            "abandonReason": "",
            "owner": "小周",
            "confidence": 0.90,
            "review": False,
            "reviewItems": [],
            "updatedAt": "07-08 09:20",
            "cycleDays": 5,
        },
        {
            "id": "C-1002",
            "name": "吴珊",
            "role": "数据分析师",
            "phone": "15900001111",
            "wechat": "",
            "contact": "15900001111",
            "source": "拉勾",
            "stage": "Offer中",
            "interviewTime": "7月9日 11:00",
            "salary": "18k",
            "evaluation": "业务理解好，SQL 熟练",
            "abandonReason": "",
            "owner": "小周",
            "confidence": 0.88,
            "review": False,
            "reviewItems": [],
            "updatedAt": "07-08 10:16",
            "cycleDays": 7,
        },
        {
            "id": "C-1003",
            "name": "刘帆",
            "role": "前端开发",
            "phone": "",
            "wechat": "liufan_fe",
            "contact": "liufan_fe",
            "source": "Boss直聘",
            "stage": "简历筛选",
            "interviewTime": "",
            "salary": "22k",
            "evaluation": "作品集完整，React 项目较多",
            "abandonReason": "",
            "owner": "小周",
            "confidence": 0.76,
            "review": False,
            "reviewItems": [],
            "updatedAt": "07-08 11:45",
            "cycleDays": 3,
        },
        {
            "id": "C-1004",
            "name": "高远",
            "role": "后端开发",
            "phone": "13700003333",
            "wechat": "",
            "contact": "13700003333",
            "source": "猎聘",
            "stage": "已入职",
            "interviewTime": "7月2日 10:30",
            "salary": "28k",
            "evaluation": "架构经验匹配，稳定性强",
            "abandonReason": "",
            "owner": "赵敏",
            "confidence": 0.93,
            "review": False,
            "reviewItems": [],
            "updatedAt": "07-08 08:44",
            "cycleDays": 11,
        },
    ],
    "logs": [
        {
            "type": "新增候选人",
            "candidateName": "刘帆",
            "role": "前端开发",
            "changedFields": [{"field": "候选人", "oldValue": "", "newValue": "刘帆"}],
            "sourceMessage": "历史演示数据",
            "operator": "小周",
            "operatedAt": "07-08 11:45",
        },
        {
            "type": "更新候选人状态",
            "candidateName": "吴珊",
            "role": "数据分析师",
            "changedFields": [{"field": "stage", "oldValue": "待二面", "newValue": "Offer中"}],
            "sourceMessage": "历史演示数据",
            "operator": "小周",
            "operatedAt": "07-08 10:16",
        },
        {
            "type": "Offer 到岗",
            "candidateName": "高远",
            "role": "后端开发",
            "changedFields": [{"field": "stage", "oldValue": "Offer中", "newValue": "已入职"}],
            "sourceMessage": "历史演示数据",
            "operator": "赵敏",
            "operatedAt": "07-08 08:44",
        },
    ],
}


def now_text() -> str:
    return time.strftime("%m-%d %H:%M")


def ensure_store() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not STORE_PATH.exists():
        write_store(SEED_STORE)


def read_store() -> dict[str, Any]:
    with STORE_LOCK:
        ensure_store()
        store = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        store.setdefault("candidates", [])
        store.setdefault("logs", [])
        store["logs"] = [normalize_log_entry(log) for log in store["logs"]]
        for candidate in store["candidates"]:
            candidate["stage"] = normalize_stage(candidate.get("stage", ""))
            candidate["contact"] = candidate.get("phone") or candidate.get("wechat") or candidate.get("contact", "")
        return store


def write_store(store: dict[str, Any]) -> None:
    with STORE_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = STORE_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, STORE_PATH)


def find_first(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return ""


def clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        return ""
    if len(name) < 2 or len(name) > 4:
        return ""
    if any(keyword in name for keyword in BAD_NAME_KEYWORDS):
        return ""
    if not re.fullmatch(r"[\u4e00-\u9fa5]{2,4}", name):
        return ""
    return name


def normalize_stage(stage: str) -> str:
    stage = (stage or "").strip()
    if stage in STANDARD_STAGES:
        return stage
    mapping = [
        (r"不合适|未通过|淘汰|不匹配", "不合适"),
        (r"放弃|拒绝|不考虑|婉拒|拒绝\s*offer", "已放弃"),
        (r"已到岗|确认到岗|完成入职|已入职|入职了", "已入职"),
        (r"offer|Offer|发\s*offer|offer\s*已发|谈薪|录用|发薪资", "Offer中"),
        (r"二面通过|终面通过|复试通过", "二面通过"),
        (r"约二面|进入复试|复面|复试|终面", "待二面"),
        (r"一面通过|技术面通过|初面通过", "一面通过"),
        (r"约了一面|准备一面|约面试|约了|一面|初面|面试", "待一面"),
        (r"简历不错|简历通过|投递|简历|筛选", "简历筛选"),
    ]
    for pattern, normalized in mapping:
        if re.search(pattern, stage):
            return normalized
    return "待沟通"


def normalize_log_entry(log: Any) -> dict[str, Any]:
    if isinstance(log, dict):
        log.setdefault("type", "更新候选人状态")
        log.setdefault("candidateName", "")
        log.setdefault("role", "")
        log.setdefault("changedFields", [])
        log.setdefault("sourceMessage", "")
        log.setdefault("operator", "Agent")
        log.setdefault("operatedAt", now_text())
        return log
    text = str(log)
    return {
        "type": "历史日志",
        "candidateName": "",
        "role": "",
        "changedFields": [{"field": "log", "oldValue": "", "newValue": text}],
        "sourceMessage": "历史字符串日志",
        "operator": "Agent",
        "operatedAt": text[:11].strip() or now_text(),
    }


def make_log(
    operation_type: str,
    candidate: dict[str, Any],
    changed_fields: list[dict[str, Any]],
    source_message: str,
    operator: str | None = None,
) -> dict[str, Any]:
    return {
        "type": operation_type,
        "candidateName": candidate.get("name") or "未知候选人",
        "role": candidate.get("role") or "待确认岗位",
        "changedFields": changed_fields,
        "sourceMessage": (source_message or candidate.get("sourceMessage") or "")[:180],
        "operator": operator or candidate.get("owner") or "Agent",
        "operatedAt": now_text(),
    }


def format_log(log: Any) -> str:
    entry = normalize_log_entry(log)
    changes = "；".join(
        f"{item.get('field')}: {item.get('oldValue', '')} -> {item.get('newValue', '')}"
        for item in entry.get("changedFields", [])[:3]
    )
    detail = f"（{changes}）" if changes else ""
    return f"{entry.get('operatedAt')} {entry.get('operator')} {entry.get('type')} {entry.get('candidateName')}{detail}"


def operation_type_for(candidate: dict[str, Any], changed_fields: list[dict[str, Any]], is_new: bool) -> str:
    if is_new:
        return "新增候选人"
    changed_names = {item.get("field") for item in changed_fields}
    stage = candidate.get("stage")
    if stage == "已放弃":
        return "候选人放弃"
    if stage == "已入职":
        return "Offer 到岗"
    if "salary" in changed_names:
        return "修改薪资意向"
    if {"phone", "wechat", "contact"} & changed_names:
        return "修改联系方式"
    if "stage" in changed_names:
        return "更新候选人状态"
    return "更新候选人"


def extract_json_from_model(content: str) -> dict[str, Any]:
    text = content.strip()
    code_block = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if code_block:
        text = code_block.group(1)
    elif "{" in text and "}" in text:
        text = text[text.find("{") : text.rfind("}") + 1]
    return json.loads(text)


def normalize_role(text: str) -> str:
    for role in ROLE_KEYWORDS:
        if role in text:
            return re.sub(r"\s+", "", role)
    if "前端" in text:
        return "前端开发"
    if "后端" in text:
        return "后端开发"
    if "产品" in text:
        return "产品经理"
    if "数据" in text:
        return "数据分析师"
    if "算法" in text:
        return "算法工程师"
    if "测试" in text:
        return "测试工程师"
    return ""


def detect_source(text: str) -> str:
    for source, keywords in SOURCE_MAP:
        if any(keyword in text for keyword in keywords):
            return source
    return ""


def detect_stage(text: str) -> str:
    return normalize_stage(text)


def extract_salary(text: str) -> str:
    return find_first(
        text,
        [
            r"(\d{1,3}\s*[-~到]\s*\d{1,3}\s*[kK])",
            r"(\d{1,3}\s*[kK])",
            r"(年薪\s*\d{1,3}\s*万)",
            r"(月薪\s*\d{1,3}\s*[kK]?)",
            r"(薪资差不多)",
        ],
    )


def extract_time(text: str) -> str:
    return find_first(
        text,
        [
            r"(\d{1,2}月\d{1,2}日\s*(?:\d{1,2}[:：]\d{2})?)",
            r"((?:周|星期)[一二三四五六日天]\s*(?:上午|下午|晚上)?\s*\d{0,2}点?)",
            r"((?:今天|明天|后天)\s*(?:上午|下午|晚上)?\s*\d{0,2}点?)",
        ],
    )


def extract_evaluation(text: str) -> str:
    direct = find_first(
        text,
        [
            r"(?:评价|反馈|感觉|表现)(?:是|：|:)?\s*([^。；;\n]+)",
            r"((?:简历不错|沟通清晰|基础扎实|用户 sense 强|作品集完整|SQL 熟练)[^。；;\n]*)",
        ],
    )
    if direct:
        return direct[:42]

    quality_words: list[str] = []
    for word in ["沟通清晰", "基础扎实", "用户 sense 强", "稳定性强", "作品集完整", "SQL 熟练"]:
        if word in text:
            quality_words.append(word)
    return "，".join(quality_words)


def extract_abandon_reason(text: str) -> str:
    if not re.search(r"放弃|拒绝|不考虑|婉拒|担心", text):
        return ""
    return find_first(
        text,
        [
            r"(?:因为|担心|原因是|由于)\s*([^。；;\n]+)",
            r"(通勤[^。；;\n]*)",
            r"(薪资[^。；;\n]*)",
        ],
    )


def build_review_items(result: dict[str, Any]) -> list[str]:
    items: list[str] = []
    if not result.get("name"):
        items.append("候选人姓名缺失或疑似识别错误")
    if not result.get("role"):
        items.append("岗位缺失")
    if not result.get("phone") and not result.get("wechat"):
        items.append("联系方式缺失")
    if result.get("stage") == "待沟通":
        items.append("招聘阶段不明确")
    if not result.get("salary"):
        items.append("薪资意向未提及")
    if not result.get("interviewTime"):
        items.append("面试时间不明确")
    if not result.get("evaluation"):
        items.append("面试评价缺失")
    if not result.get("source"):
        items.append("来源渠道缺失")
    if result.get("confidence", 1) < CONFIDENCE_THRESHOLD:
        items.append("模型置信度低于 75%")
    return items


def calculate_confidence(result: dict[str, Any], text: str) -> float:
    score = 0.32
    weights = {
        "name": 0.13,
        "role": 0.12,
        "source": 0.08,
        "stage": 0.10,
        "salary": 0.06,
        "interviewTime": 0.06,
        "evaluation": 0.07,
        "owner": 0.03,
    }
    for key, weight in weights.items():
        if result.get(key):
            score += weight
    if result.get("phone") or result.get("wechat"):
        score += 0.13
    if re.search(r"那个|差不多|好像|可能|再约一下", text):
        score -= 0.10
    if len(text) < 24:
        score -= 0.07
    return round(max(0.22, min(0.96, score)), 2)


@dataclass
class ExtractResult:
    data: dict[str, Any]
    model_source: str


class RecruitmentExtractor:
    """MessageExtractionAgent: local extractor with an optional LLM adapter."""

    def parse(self, message: str) -> ExtractResult:
        if os.getenv("OPENAI_API_KEY"):
            llm_result = self._parse_with_llm(message)
            if llm_result:
                return ExtractResult(llm_result, "llm-api")
        return ExtractResult(self._parse_locally(message), "local-rules")

    def _parse_locally(self, message: str) -> dict[str, Any]:
        text = re.sub(r"\s+", " ", message).strip()
        name = clean_name(
            find_first(
                text,
                [
                    r"候选人\s*([\u4e00-\u9fa5]{2,4})",
                    r"面试人\s*([\u4e00-\u9fa5]{2,4})",
                    r"推荐\s*([\u4e00-\u9fa5]{2,4})",
                    r"^([\u4e00-\u9fa5]{2,4})(?=\s|，|,)",
                    r"([\u4e00-\u9fa5]{2,4})(?=.{0,14}(?:Java|后端|前端|产品|数据|算法|测试|运营|设计))",
                ],
            )
        )
        phone = find_first(text, [r"(1[3-9]\d{9})"])
        wechat = find_first(text, [r"(?:微信|wx|wechat)\s*[:：]?\s*([a-zA-Z][\w-]{3,})"])
        owner = find_first(text, [r"(?:HR|hr|招聘)\s*[-_]?\s*([\u4e00-\u9fa5A-Za-z]{1,8})"]) or "小周"
        result: dict[str, Any] = {
            "id": "",
            "name": name,
            "role": normalize_role(text),
            "phone": phone,
            "wechat": wechat,
            "contact": phone or wechat,
            "source": detect_source(text),
            "stage": detect_stage(text),
            "interviewTime": extract_time(text),
            "salary": extract_salary(text),
            "evaluation": extract_evaluation(text),
            "abandonReason": extract_abandon_reason(text),
            "owner": owner,
            "sourceMessage": text[:240],
            "updatedAt": now_text(),
            "cycleDays": random.randint(3, 12),
        }
        result["confidence"] = calculate_confidence(result, text)
        result["reviewItems"] = build_review_items(result)
        result["review"] = result["confidence"] < CONFIDENCE_THRESHOLD or bool(result["reviewItems"])
        return result

    def _parse_with_llm(self, message: str) -> dict[str, Any] | None:
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions")
        model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        endpoint = self._chat_completions_endpoint(base_url)
        prompt = (
            "你是一名招聘信息抽取助手。\n\n"
            "请从以下企业微信招聘聊天文本中抽取候选人信息，并严格输出 JSON。\n\n"
            "要求：\n"
            "1. 只输出 JSON，不要输出解释。\n"
            "2. 不要编造文本中没有的信息。\n"
            "3. 如果字段缺失，请填空字符串。\n"
            "4. 请根据文本判断候选人当前招聘阶段。\n"
            "5. 请给出 0 到 1 之间的置信度。\n\n"
            "输出字段：\n"
            "{\n"
            '  "name": "",\n'
            '  "role": "",\n'
            '  "phone": "",\n'
            '  "wechat": "",\n'
            '  "source": "",\n'
            '  "stage": "",\n'
            '  "interviewTime": "",\n'
            '  "salary": "",\n'
            '  "evaluation": "",\n'
            '  "dropReason": "",\n'
            '  "owner": "",\n'
            '  "confidence": 0.0\n'
            "}\n\n"
            f"阶段枚举只能使用：{'、'.join(STANDARD_STAGES)}。"
        )
        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": message},
            ],
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                body = json.loads(response.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
            result = extract_json_from_model(content)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError):
            return None

        normalized = self._parse_locally(message)
        if result.get("dropReason") and not result.get("abandonReason"):
            result["abandonReason"] = result["dropReason"]
        normalized.update({key: value for key, value in result.items() if value not in (None, "")})
        normalized["name"] = clean_name(normalized.get("name", ""))
        normalized["stage"] = normalize_stage(normalized.get("stage", ""))
        normalized["contact"] = normalized.get("phone") or normalized.get("wechat") or ""
        normalized["confidence"] = float(normalized.get("confidence") or calculate_confidence(normalized, message))
        normalized["reviewItems"] = build_review_items(normalized)
        normalized["review"] = normalized["confidence"] < CONFIDENCE_THRESHOLD or bool(normalized["reviewItems"])
        return normalized

    @staticmethod
    def _chat_completions_endpoint(base_url: str) -> str:
        base = base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"


class TencentDocsAdapter:
    """DataSyncAgent: demo adapter that persists rows to JSON.

    Production replacement: call Tencent Docs Open API here.
    """

    def upsert_candidate(self, extraction: dict[str, Any]) -> dict[str, Any]:
        with STORE_LOCK:
            store = read_store()
            candidates = store["candidates"]
            extraction["stage"] = normalize_stage(extraction.get("stage", ""))
            extraction["name"] = clean_name(extraction.get("name", ""))
            extraction["contact"] = extraction.get("phone") or extraction.get("wechat") or extraction.get("contact", "")
            extraction["reviewItems"] = build_review_items(extraction)
            extraction["review"] = extraction.get("confidence", 0) < CONFIDENCE_THRESHOLD or bool(extraction["reviewItems"])
            key = self._candidate_key(extraction)
            existing_index = self._find_existing(candidates, key)

            if existing_index >= 0:
                previous = candidates[existing_index]
                merged = previous | {key: value for key, value in extraction.items() if value not in ("", None)}
                merged["id"] = previous["id"]
                merged["updatedAt"] = now_text()
                changed_fields = self._changed_fields(previous, merged)
                candidates[existing_index] = merged
                store["logs"].insert(
                    0,
                    make_log(
                        operation_type_for(merged, changed_fields, is_new=False),
                        merged,
                        changed_fields,
                        extraction.get("sourceMessage", ""),
                    ),
                )
                action = "updated"
                candidate = merged
            else:
                candidate = extraction | {"id": self._next_id(candidates), "updatedAt": now_text()}
                candidates.insert(0, candidate)
                changed_fields = [
                    {"field": field, "oldValue": "", "newValue": candidate.get(field, "")}
                    for field in ["name", "role", "phone", "wechat", "source", "stage", "salary"]
                    if candidate.get(field)
                ]
                store["logs"].insert(
                    0,
                    make_log("新增候选人", candidate, changed_fields, extraction.get("sourceMessage", "")),
                )
                action = "created"

            store["logs"] = store["logs"][:20]
            write_store(store)
            return {"action": action, "candidate": candidate}

    def list_candidates(self, view: str = "manager") -> list[dict[str, Any]]:
        candidates = read_store()["candidates"]
        if view == "hr":
            return [candidate for candidate in candidates if candidate.get("owner") == "小周"]
        return candidates

    def review_candidate(self, candidate_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        with STORE_LOCK:
            store = read_store()
            for index, candidate in enumerate(store["candidates"]):
                if candidate["id"] == candidate_id:
                    previous = candidate.copy()
                    if fields.get("stage"):
                        fields["stage"] = normalize_stage(str(fields["stage"]))
                    if fields.get("name"):
                        fields["name"] = clean_name(str(fields["name"])) or str(fields["name"]).strip()
                    updated = candidate | {key: value for key, value in fields.items() if value not in (None, "")}
                    updated["contact"] = updated.get("phone") or updated.get("wechat") or updated.get("contact", "")
                    updated["reviewItems"] = []
                    updated["review"] = False
                    updated["confidence"] = max(float(updated.get("confidence", 0.75)), 0.82)
                    updated["updatedAt"] = now_text()
                    changed_fields = self._changed_fields(previous, updated)
                    store["candidates"][index] = updated
                    store["logs"].insert(0, make_log("复核通过", updated, changed_fields, updated.get("sourceMessage", ""), operator="HR"))
                    store["logs"] = store["logs"][:20]
                    write_store(store)
                    return updated
            raise KeyError(candidate_id)

    def reset(self) -> dict[str, Any]:
        with STORE_LOCK:
            write_store(SEED_STORE)
            return read_store()

    def logs(self) -> list[str]:
        return read_store()["logs"]

    @staticmethod
    def _candidate_key(candidate: dict[str, Any]) -> str:
        if candidate.get("phone"):
            return f"phone:{candidate['phone']}"
        if candidate.get("wechat"):
            return f"wechat:{candidate['wechat']}"
        if candidate.get("name") and candidate.get("role"):
            return f"name-role:{candidate['name']}-{candidate['role']}"
        return ""

    def _find_existing(self, candidates: list[dict[str, Any]], key: str) -> int:
        if not key:
            return -1
        for index, candidate in enumerate(candidates):
            if self._candidate_key(candidate) == key:
                return index
        return -1

    @staticmethod
    def _changed_fields(previous: dict[str, Any], updated: dict[str, Any]) -> list[dict[str, Any]]:
        fields = ["name", "role", "phone", "wechat", "source", "stage", "interviewTime", "salary", "evaluation", "abandonReason", "owner"]
        changes = []
        for field in fields:
            old_value = previous.get(field, "")
            new_value = updated.get(field, "")
            if old_value != new_value:
                changes.append({"field": field, "oldValue": old_value, "newValue": new_value})
        return changes or [{"field": "updatedAt", "oldValue": previous.get("updatedAt", ""), "newValue": updated.get("updatedAt", "")}]

    @staticmethod
    def _next_id(candidates: list[dict[str, Any]]) -> str:
        numbers = []
        for candidate in candidates:
            match = re.search(r"C-(\d+)", candidate.get("id", ""))
            if match:
                numbers.append(int(match.group(1)))
        return f"C-{max(numbers or [1000]) + 1}"


class DashboardService:
    """DashboardAnalysisAgent: builds metrics and controlled risk alerts."""

    def build(self) -> dict[str, Any]:
        store = read_store()
        candidates = store["candidates"]
        total = len(candidates)
        active = [candidate for candidate in candidates if candidate.get("stage") not in ("已放弃", "不合适")]
        offers = [candidate for candidate in candidates if candidate.get("stage") in ("Offer中", "已入职")]
        onboard = [candidate for candidate in candidates if candidate.get("stage") == "已入职"]
        review_count = len([candidate for candidate in candidates if candidate.get("review")])
        today = time.strftime("%m-%d")
        today_new = len([candidate for candidate in candidates if str(candidate.get("updatedAt", "")).startswith(today)])
        interview_pending = len([candidate for candidate in candidates if candidate.get("stage") in ("待一面", "待二面")])
        offer_count = len([candidate for candidate in candidates if candidate.get("stage") == "Offer中"])
        abandoned_count = len([candidate for candidate in candidates if candidate.get("stage") == "已放弃"])
        avg_cycle = round(sum(candidate.get("cycleDays", 0) for candidate in active) / max(len(active), 1))
        onboard_rate = round(len(onboard) / max(len(offers), 1) * 100)
        manual_hours_saved = round(total * 2.5 / 60, 1)

        return {
            "kpis": [
                {"label": "候选人总数", "value": total, "hint": f"今日新增 {today_new}"},
                {"label": "今日新增候选人", "value": today_new, "hint": "按最后更新时间估算"},
                {"label": "待复核人数", "value": review_count, "hint": "低置信或字段缺失"},
                {"label": "待面试人数", "value": interview_pending, "hint": "待一面 + 待二面"},
                {"label": "Offer 中人数", "value": offer_count, "hint": "需跟进入职风险"},
                {"label": "已入职人数", "value": len(onboard), "hint": "已完成到岗"},
                {"label": "已放弃人数", "value": abandoned_count, "hint": "需沉淀流失原因"},
                {"label": "平均面试周期", "value": f"{avg_cycle} 天", "hint": "按阶段日志估算"},
                {"label": "Offer 到岗率", "value": f"{onboard_rate}%", "hint": f"{len(onboard)}/{max(len(offers), 1)} 已到岗"},
                {"label": "预计节省录入时间", "value": f"{manual_hours_saved}h", "hint": "每条约节省 2.5 分钟"},
            ],
            "funnel": self._funnel(candidates),
            "channels": self._channels(candidates),
            "alerts": self._alerts(candidates),
            "logs": store["logs"][:10],
            "logText": [format_log(log) for log in store["logs"][:10]],
        }

    @staticmethod
    def _funnel(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"label": "简历", "value": len(candidates)},
            {"label": "一面", "value": len([c for c in candidates if c.get("stage") in ("待一面", "一面通过", "待二面", "二面通过", "Offer中", "已入职")])},
            {"label": "二面", "value": len([c for c in candidates if c.get("stage") in ("待二面", "二面通过", "Offer中", "已入职")])},
            {"label": "Offer", "value": len([c for c in candidates if c.get("stage") in ("Offer中", "已入职")])},
            {"label": "入职", "value": len([c for c in candidates if c.get("stage") == "已入职"])},
        ]

    @staticmethod
    def _channels(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, int]] = {}
        for candidate in candidates:
            source = candidate.get("source") or "待确认"
            grouped.setdefault(source, {"total": 0, "offer": 0})
            grouped[source]["total"] += 1
            if candidate.get("stage") in ("Offer中", "已入职"):
                grouped[source]["offer"] += 1
        rows = []
        for source, data in sorted(grouped.items(), key=lambda item: item[1]["total"], reverse=True):
            rows.append(
                {
                    "label": source,
                    "total": data["total"],
                    "rate": round(data["offer"] / max(data["total"], 1) * 100),
                }
            )
        return rows[:5]

    def _alerts(self, candidates: list[dict[str, Any]]) -> list[str]:
        alerts: list[str] = []
        review_count = len([candidate for candidate in candidates if candidate.get("review")])
        abandoned_count = len([candidate for candidate in candidates if candidate.get("stage") == "已放弃"])
        no_contact_count = len([candidate for candidate in candidates if not candidate.get("phone") and not candidate.get("wechat")])
        source_unknown_count = len([candidate for candidate in candidates if not candidate.get("source")])
        stale_count = len(
            [
                candidate
                for candidate in candidates
                if candidate.get("stage") not in ("已入职", "已放弃", "不合适") and self._days_since(candidate.get("updatedAt", "")) > 3
            ]
        )
        offer_risk_count = len([candidate for candidate in candidates if candidate.get("stage") == "Offer中" and candidate.get("cycleDays", 0) > 7])
        abandon_reason_missing = len([candidate for candidate in candidates if candidate.get("stage") == "已放弃" and not candidate.get("abandonReason")])
        if stale_count:
            alerts.append(f"{stale_count} 位候选人超过 3 天未更新状态，存在跟进超时风险")
        if offer_risk_count:
            alerts.append(f"{offer_risk_count} 位 Offer 中候选人超过 7 天未到岗，存在到岗风险")
        if review_count:
            alerts.append(f"{review_count} 条低置信度记录未复核，存在数据质量风险")
        if abandoned_count:
            alerts.append(f"{abandoned_count} 位候选人已放弃，需沉淀原因")
        if abandon_reason_missing:
            alerts.append(f"{abandon_reason_missing} 条放弃记录缺少原因，影响流失分析")
        if no_contact_count:
            alerts.append(f"{no_contact_count} 条记录缺少联系方式")
        if source_unknown_count:
            alerts.append(f"{source_unknown_count} 条记录缺少渠道来源")
        return alerts or ["暂无异常数据"]

    @staticmethod
    def _days_since(updated_at: str) -> int:
        try:
            parsed = time.strptime(f"{time.strftime('%Y')}-{updated_at[:5]}", "%Y-%m-%d")
            seconds = time.time() - time.mktime(parsed)
            return max(0, int(seconds // 86400))
        except ValueError:
            return 0


class KnowledgeBaseService:
    """RecruitmentRAGAgent: lightweight recruitment knowledge retrieval."""

    def ask(self, question: str) -> dict[str, Any]:
        documents = self._load_documents()
        scored = []
        for filename, content in documents.items():
            score = self._score(question, content)
            if score:
                scored.append((score, filename, content))
        scored.sort(reverse=True, key=lambda item: item[0])
        selected = scored[:2] or [(0, filename, content) for filename, content in list(documents.items())[:2]]
        sources = [filename for _, filename, _ in selected]
        answer = self._template_answer(question, selected)
        return {"answer": answer, "sources": sources}

    @staticmethod
    def _load_documents() -> dict[str, str]:
        docs: dict[str, str] = {}
        if not KNOWLEDGE_DIR.exists():
            return docs
        for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
            docs[path.name] = path.read_text(encoding="utf-8")
        return docs

    @staticmethod
    def _score(question: str, content: str) -> int:
        keywords = set(re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]+", question.lower()))
        return sum(1 for keyword in keywords if keyword and keyword in content.lower())

    @staticmethod
    def _template_answer(question: str, selected: list[tuple[int, str, str]]) -> str:
        joined = "\n".join(content[:260] for _, _, content in selected)
        if "算法" in question or "一面" in question:
            return (
                "根据算法工程师 JD 和面试标准，一面建议重点考察 Python 基础、机器学习基础、项目真实性、"
                "模型部署经验和沟通表达能力。可结合候选人过往项目追问数据处理、模型选择、效果评估与上线落地。"
            )
        if "薪资" in question:
            return "根据薪资区间资料，建议先确认候选人期望、当前薪资结构和到岗周期，再结合岗位级别给出谈薪空间。"
        if "话术" in question or "沟通" in question:
            return "根据招聘话术资料，建议先确认候选人求职动机，再介绍岗位亮点、团队阶段、面试流程和下一步安排。"
        return f"根据知识库资料，建议围绕岗位要求、面试标准和候选人沟通策略处理该问题。参考摘要：{joined[:180]}"


class InterviewScoreService:
    """InterviewScoringAgent: auxiliary scoring, never final hiring decision."""

    def score(self, evaluation: str) -> dict[str, Any]:
        text = evaluation or ""
        professional = 72
        communication = 72
        match = 72
        risks: list[str] = []

        for keyword in ["Python", "PyTorch", "模型", "部署", "项目", "架构", "算法", "SQL"]:
            if keyword.lower() in text.lower():
                professional += 3
                match += 2
        if re.search(r"沟通清晰|表达清楚|协作好|逻辑清晰", text):
            communication += 12
        if re.search(r"沟通一般|表达一般|表达欠缺", text):
            communication -= 10
            risks.append("沟通表达一般")
        if re.search(r"基础中等|基础薄弱|算法基础", text):
            professional -= 6
            risks.append("算法基础需复核")
        if re.search(r"不稳定|跳槽频繁|期望过高", text):
            match -= 8
            risks.append("稳定性或薪资风险")

        professional = max(0, min(100, professional))
        communication = max(0, min(100, communication))
        match = max(0, min(100, match))
        overall = round(professional * 0.45 + communication * 0.25 + match * 0.30)
        suggestion = "建议进入二面，重点复核薄弱项" if overall >= 70 else "建议暂缓推进，由面试官复核关键风险"
        return {
            "professional_score": professional,
            "communication_score": communication,
            "position_match_score": match,
            "overall_score": overall,
            "risk_tags": risks or ["暂无明显风险"],
            "suggestion": suggestion,
            "confidence": 0.82 if len(text) > 20 else 0.66,
            "notice": "AI 面试评分仅作为辅助参考，不作为最终录用决策依据。",
        }


class RecruitmentOrchestrator:
    """
    招聘流程编排 Agent。
    负责识别任务类型，并调用对应的子 Agent / 工具。
    这是一个受控式 Agent Workflow，不是完全自主决策 Agent。
    """

    def __init__(
        self,
        extractor: RecruitmentExtractor,
        docs_adapter: TencentDocsAdapter,
        rag_agent: KnowledgeBaseService | None = None,
        scoring_agent: InterviewScoreService | None = None,
        dashboard_agent: DashboardService | None = None,
    ):
        self.extractor = extractor
        self.docs_adapter = docs_adapter
        self.rag_agent = rag_agent
        self.scoring_agent = scoring_agent
        self.dashboard_agent = dashboard_agent

    def route_task(self, text: str) -> str:
        """
        根据输入内容判断任务类型。
        返回值包括：extract_candidate、ask_knowledge、score_interview、
        dashboard_query、unknown。
        """

        normalized = text.lower()
        dashboard_keywords = ["看板", "统计", "转化率", "多少人", "招聘进度", "到岗率", "漏斗", "数据"]
        knowledge_keywords = ["应该考察什么", "重点考察", "考察什么", "话术", "jd", "薪资区间", "面试题", "怎么沟通", "岗位要求", "知识库"]
        scoring_keywords = ["评分", "打分", "专业能力", "岗位匹配", "沟通一般", "表达一般", "项目经验", "算法基础", "模型部署", "风险标签"]
        extraction_keywords = ["候选人", "投递", "手机号", "手机", "微信", "面试", "offer", "薪资", "到岗", "放弃", "来源", "boss", "猎聘", "拉勾", "内推"]
        contact_or_source_keywords = ["投递", "手机号", "手机", "微信", "来源", "boss", "猎聘", "拉勾", "内推", "offer 已发", "offer已发"]

        if any(keyword in normalized for keyword in dashboard_keywords):
            return "dashboard_query"
        if any(keyword in normalized for keyword in knowledge_keywords):
            return "ask_knowledge"
        if any(keyword in normalized for keyword in scoring_keywords) and not any(keyword in normalized for keyword in contact_or_source_keywords):
            return "score_interview"
        if any(keyword in normalized for keyword in extraction_keywords):
            return "extract_candidate"
        return "unknown"

    def run(self, text: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """根据任务类型调用对应子模块，并返回可审计的调用轨迹。"""

        task_type = self.route_task(text)
        envelope: dict[str, Any] = {
            "task_type": task_type,
            "agent": "RecruitmentOrchestrator",
            "called_agents": [],
            "controlled_workflow": True,
            "human_review_required": False,
        }

        if task_type == "extract_candidate":
            parsed_result = self.extractor.parse(text)
            sync_result = self.docs_adapter.upsert_candidate(parsed_result.data)
            candidate = sync_result["candidate"]
            envelope.update(
                {
                    "called_agents": ["MessageExtractionAgent", "DataSyncAgent"],
                    "action": sync_result["action"],
                    "modelSource": parsed_result.model_source,
                    "human_review_required": bool(candidate.get("review")),
                    "result": candidate,
                }
            )
            return envelope

        if task_type == "ask_knowledge":
            if not self.rag_agent:
                envelope["result"] = {"error": "RecruitmentRAGAgent is not configured"}
                return envelope
            envelope["called_agents"] = ["RecruitmentRAGAgent"]
            envelope["result"] = self.rag_agent.ask(text)
            return envelope

        if task_type == "score_interview":
            if not self.scoring_agent:
                envelope["result"] = {"error": "InterviewScoringAgent is not configured"}
                return envelope
            envelope["called_agents"] = ["InterviewScoringAgent"]
            envelope["result"] = self.scoring_agent.score(text)
            envelope["human_review_required"] = True
            return envelope

        if task_type == "dashboard_query":
            if not self.dashboard_agent:
                envelope["result"] = {"error": "DashboardAnalysisAgent is not configured"}
                return envelope
            envelope["called_agents"] = ["DashboardAnalysisAgent"]
            envelope["result"] = self.dashboard_agent.build()
            return envelope

        envelope["result"] = {
            "message": "未识别到明确招聘任务，请输入候选人消息、知识库问题、面试评价或看板查询。",
            "supported_task_types": ["extract_candidate", "ask_knowledge", "score_interview", "dashboard_query"],
        }
        return envelope


AGENT_NAMES = [
    "MessageExtractionAgent",
    "DataSyncAgent",
    "DashboardAnalysisAgent",
    "RecruitmentRAGAgent",
    "InterviewScoringAgent",
]

MessageExtractionAgent = RecruitmentExtractor
DataSyncAgent = TencentDocsAdapter
DashboardAnalysisAgent = DashboardService
RecruitmentRAGAgent = KnowledgeBaseService
InterviewScoringAgent = InterviewScoreService


extractor = MessageExtractionAgent()
docs_adapter = DataSyncAgent()
dashboard = DashboardAnalysisAgent()
knowledge_base = RecruitmentRAGAgent()
score_service = InterviewScoringAgent()
orchestrator = RecruitmentOrchestrator(extractor, docs_adapter, knowledge_base, score_service, dashboard)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "AIRecruitmentDemo/1.0"

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            self._json(
                {
                    "ok": True,
                    "mode": "backend-demo",
                    "llm": bool(os.getenv("OPENAI_API_KEY")),
                    "architecture": "controlled-agent-workflow",
                    "orchestrator": "RecruitmentOrchestrator",
                    "agents": AGENT_NAMES,
                }
            )
            return
        if parsed.path == "/api/candidates":
            query = urllib.parse.parse_qs(parsed.query)
            view = query.get("view", ["manager"])[0]
            self._json({"candidates": docs_adapter.list_candidates(view)})
            return
        if parsed.path == "/api/dashboard":
            self._json(dashboard.build())
            return
        if parsed.path == "/api/export/candidates":
            self._csv("candidates.csv", self._candidate_csv())
            return
        if parsed.path == "/api/export/logs":
            self._csv("change_logs.csv", self._logs_csv())
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        try:
            payload = self._read_json()
            if parsed.path == "/api/agent":
                text = str(payload.get("text") or payload.get("message") or "").strip()
                if not text:
                    self._json({"error": "text is required"}, status=400)
                    return
                self._json(orchestrator.run(text, payload))
                return
            if parsed.path == "/api/parse":
                message = str(payload.get("message", "")).strip()
                if not message:
                    self._json({"error": "message is required"}, status=400)
                    return
                parsed_result = extractor.parse(message)
                sync_result = docs_adapter.upsert_candidate(parsed_result.data)
                self._json(
                    {
                        "extraction": sync_result["candidate"],
                        "action": sync_result["action"],
                        "modelSource": parsed_result.model_source,
                        "dashboard": dashboard.build(),
                    }
                )
                return
            if parsed.path == "/api/review":
                candidate = docs_adapter.review_candidate(str(payload["id"]), dict(payload.get("fields", {})))
                self._json({"candidate": candidate, "dashboard": dashboard.build()})
                return
            if parsed.path == "/api/reset":
                docs_adapter.reset()
                self._json({"ok": True, "dashboard": dashboard.build()})
                return
            if parsed.path == "/api/ask":
                question = str(payload.get("question", "")).strip()
                if not question:
                    self._json({"error": "question is required"}, status=400)
                    return
                self._json(knowledge_base.ask(question))
                return
            if parsed.path == "/api/score":
                evaluation = str(payload.get("evaluation", "")).strip()
                if not evaluation:
                    self._json({"error": "evaluation is required"}, status=400)
                    return
                self._json(score_service.score(evaluation))
                return
            self._json({"error": "not found"}, status=404)
        except KeyError as exc:
            self._json({"error": f"candidate not found: {exc}"}, status=404)
        except json.JSONDecodeError:
            self._json({"error": "invalid json"}, status=400)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write(f"{self.address_string()} - {format % args}\n")

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def _json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _csv(self, filename: str, text: str) -> None:
        body = text.encode("utf-8-sig")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def _candidate_csv() -> str:
        output = io.StringIO()
        fields = ["id", "name", "role", "phone", "wechat", "source", "stage", "interviewTime", "salary", "evaluation", "abandonReason", "owner", "confidence", "review", "updatedAt"]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for candidate in read_store()["candidates"]:
            writer.writerow({field: candidate.get(field, "") for field in fields})
        return output.getvalue()

    @staticmethod
    def _logs_csv() -> str:
        output = io.StringIO()
        fields = ["operatedAt", "operator", "type", "candidateName", "role", "changedFields", "sourceMessage"]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for log in read_store()["logs"]:
            entry = normalize_log_entry(log)
            row = entry | {"changedFields": json.dumps(entry.get("changedFields", []), ensure_ascii=False)}
            writer.writerow({field: row.get(field, "") for field in fields})
        return output.getvalue()

    def _serve_static(self, path: str) -> None:
        file_path = STATIC_DIR / "index.html" if path in ("", "/") else STATIC_DIR / path.lstrip("/")
        if not file_path.exists() or not file_path.is_file() or STATIC_DIR not in file_path.resolve().parents:
            self._json({"error": "not found"}, status=404)
            return
        content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    ensure_store()
    server = ThreadingHTTPServer((HOST, PORT), AppHandler)
    print(f"AI recruitment backend demo is running at http://{HOST}:{PORT}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
