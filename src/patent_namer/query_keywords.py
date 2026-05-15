from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(slots=True)
class QueryKeywords:
    object_keyword: str = ""
    action_keyword: str = ""

    def as_list(self) -> list[str]:
        result: list[str] = []
        for value in (self.object_keyword, self.action_keyword):
            item = value.strip()
            if item and item not in result:
                result.append(item)
        return result


ACTION_STARTS = (
    "巡检图像识别",
    "表面缺陷视觉检测",
    "视觉检测",
    "图像识别",
    "缺陷检测",
    "缺陷定位",
    "热失控早期预警",
    "热失控",
    "状态采集",
    "环境调控",
    "病害预警",
    "柔性抓取",
    "姿态补偿",
    "交通信号自适应控制",
    "自适应控制",
    "在线监测",
    "反洗控制",
    "温度均衡",
    "安全充电",
    "误差补偿",
    "催化氧化",
    "余热回收",
    "核酸快速检测",
    "自动识别",
    "违规内容检测",
    "网络切换",
    "低时延通信",
    "动态避障",
    "航线规划",
    "故障监测",
    "安全预警",
    "设备管理",
    "边缘网关管理",
)

OBJECT_SUFFIXES = (
    "低空无人机",
    "无人机",
    "动力锂电池包",
    "动力电池包",
    "锂电池包",
    "动力电池",
    "工业物联网设备",
    "物联网设备",
    "葡萄设施栽培",
    "设施栽培",
    "工业机器人",
    "协作机器人",
    "车路协同",
    "膜法水处理系统",
    "水处理系统",
    "工业零件",
    "工程机械",
    "智能终端",
    "精密电子元件",
    "电商商品",
)

CONNECTOR_RE = re.compile(r"(?:与|和|及|并|用于|面向)")
NOISE_RE = re.compile(r"(请|帮我|给我|检索|输出|生成|需要|符合|的|一种|专利|名称|简介)")
SPLIT_RE = re.compile(r"[\s,，;；、/|｜:：。.!！?？（）()《》<>\"'“”‘’\[\]【】]+")


def generate_query_keywords(text: str) -> QueryKeywords:
    clean = _clean_text(text)
    if not clean:
        return QueryKeywords()
    action_start = _find_action_start(clean)
    if action_start:
        index = clean.find(action_start)
        prefix = clean[:index]
        action = _action_from(clean[index:], action_start)
        return QueryKeywords(_object_from_prefix(prefix), action)
    parts = [part for part in SPLIT_RE.split(clean) if part]
    if len(parts) >= 2:
        return QueryKeywords(parts[0], parts[1])
    return QueryKeywords(clean[:12], clean[12:24])


def _clean_text(text: str) -> str:
    compact = NOISE_RE.sub(" ", str(text or ""))
    compact = re.sub(r"\s+", "", compact)
    return compact.strip("，,。;；")


def _find_action_start(text: str) -> str:
    best_index = -1
    best_action = ""
    for action in ACTION_STARTS:
        index = text.find(action)
        if index < 0:
            continue
        if best_index < 0 or index < best_index or (index == best_index and len(action) > len(best_action)):
            best_index = index
            best_action = action
    return best_action


def _object_from_prefix(prefix: str) -> str:
    prefix = prefix.strip("，,。;；的")
    prefix = re.sub(r"^(基于|采用|面向)", "", prefix)
    prefix = re.sub(r"(多传感器|多源|融合|联合)$", "", prefix)
    for suffix in OBJECT_SUFFIXES:
        index = prefix.rfind(suffix)
        if index >= 0:
            return prefix[: index + len(suffix)]
    return prefix[-12:] if len(prefix) > 12 else prefix


def _action_from(tail: str, action_start: str) -> str:
    rest = tail[len(action_start) :]
    match = CONNECTOR_RE.search(rest)
    if match:
        rest = rest[: match.start()]
    action = f"{action_start}{rest}".strip("，,。;；的")
    return action[:16]
