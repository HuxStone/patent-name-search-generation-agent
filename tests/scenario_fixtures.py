from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class NamingScenario:
    title: str
    mode: str
    field: str
    count: int = 5
    region_query: str = ""
    classifications: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    search_source: str = "cprs"
    manual_steps: str = ""


def builtin_scenarios() -> list[NamingScenario]:
    return [
        NamingScenario("普通-低空无人机巡检图像识别", "normal", "低空无人机巡检图像识别与输电线路缺陷定位", keywords=["低空无人机", "巡检图像", "缺陷定位"], manual_steps="检索后人工勾选图像识别方案清楚、摘要可读的发明专利。"),
        NamingScenario("普通-锂电池热失控预警", "normal", "动力锂电池包多传感器热失控早期预警", keywords=["动力电池", "热失控", "预警"], manual_steps="人工排除结构支架类结果，优先选择温度/气体/电压联合判断方案。"),
        NamingScenario("普通-工业机器人柔性抓取", "normal", "工业机器人面向异形工件的柔性抓取与姿态补偿", keywords=["工业机器人", "柔性抓取", "姿态补偿"], manual_steps="人工选择控制方法或末端执行器方案明确的发明专利。"),
        NamingScenario("普通-智慧农业病虫害识别", "normal", "设施农业作物叶片病虫害图像识别与分级处置", keywords=["设施农业", "病虫害识别", "分级处置"], manual_steps="人工确认摘要包含图像采集、特征提取或模型识别流程。"),
        NamingScenario("普通-车路协同交通信号控制", "normal", "车路协同环境下交叉口交通信号自适应控制", keywords=["车路协同", "交通信号", "自适应控制"], manual_steps="人工优先选择以路侧感知和车辆轨迹预测为核心的发明专利。"),
        NamingScenario("普通-水处理膜污染监测", "normal", "膜法水处理系统中膜污染在线监测与反洗控制", keywords=["膜污染", "在线监测", "反洗控制"], manual_steps="人工排除单纯材料配方结果，优先选择监测控制方案。"),
        NamingScenario("优审-新能源汽车电池均衡", "priority", "新能源汽车动力电池温度均衡与安全充电控制", classifications=["B60L58/26"], keywords=["动力电池", "温度均衡", "安全充电"], manual_steps="人工确认候选分类号命中优审范围，并勾选电池热管理方案。"),
        NamingScenario("优审-人工智能图像质检", "priority", "基于深度学习的工业零件表面缺陷视觉检测", classifications=["G06V20/10"], keywords=["深度学习", "表面缺陷", "视觉检测"], manual_steps="人工优先选择算法流程、训练样本和缺陷定位逻辑清晰的发明专利。"),
        NamingScenario("优审-高端装备数控加工", "priority", "复杂曲面零件五轴数控加工误差补偿", classifications=["G05B19/404"], keywords=["五轴加工", "误差补偿", "复杂曲面"], manual_steps="人工检查是否属于控制/加工补偿方案，排除普通夹具结构。"),
        NamingScenario("优审-节能环保废气治理", "priority", "挥发性有机物废气催化氧化与余热回收处理", classifications=["B01D53/86"], keywords=["挥发性有机物", "催化氧化", "余热回收"], manual_steps="人工选择污染物处理路径清楚、技术效果直接的发明专利。"),
        NamingScenario("优审-新材料复合涂层", "priority", "耐腐蚀导电复合涂层制备及界面改性", classifications=["C09D5/08"], keywords=["复合涂层", "耐腐蚀", "界面改性"], manual_steps="人工确认候选不是单纯用途描述，需有涂层组成或制备工艺。"),
        NamingScenario("优审-生物医药检测芯片", "priority", "微流控芯片用于病原体核酸快速检测", classifications=["C12Q1/70"], keywords=["微流控", "核酸检测", "病原体"], manual_steps="人工确认摘要含样本处理、扩增或检测信号读取方案。"),
        NamingScenario("预审-杭州数字经济图像识别", "preexam", "电商商品图像自动识别与违规内容检测", region_query="杭州", classifications=["G06V"], keywords=["图像识别", "违规内容检测", "电商商品"], manual_steps="人工在保护中心下拉框确认浙江/杭州归属，再选择对应预审分类号。"),
        NamingScenario("预审-无锡物联网设备管理", "preexam", "工业物联网设备状态采集与边缘网关管理", region_query="无锡", classifications=["H04L"], keywords=["工业物联网", "边缘网关", "设备状态"], manual_steps="人工确认归属江苏保护中心，分类号和类名自动带出后再检索。"),
        NamingScenario("预审-温州农业栽培装备", "preexam", "葡萄设施栽培环境调控与病害预警", region_query="温州", classifications=["A01G"], keywords=["葡萄", "设施栽培", "病害预警"], manual_steps="人工确认浙江温州保护中心及农业类预审分类范围。"),
        NamingScenario("预审-徐州工程机械安全监测", "preexam", "工程机械液压系统故障监测与安全预警", region_query="徐州", classifications=["G01M"], keywords=["工程机械", "液压系统", "故障监测"], manual_steps="人工切换保护中心时检查分类号和类名是否同步刷新。"),
        NamingScenario("预审-深圳智能终端通信", "preexam", "智能终端多网络切换与低时延通信控制", region_query="深圳", classifications=["H04W"], keywords=["智能终端", "网络切换", "低时延通信"], manual_steps="人工确认深圳保护中心后，必要时手动修正分类号关键词。"),
        NamingScenario("预审-苏州智能制造视觉检测", "preexam", "精密电子元件装配缺陷机器视觉检测", region_query="苏州", classifications=["G06T"], keywords=["机器视觉", "装配缺陷", "精密电子"], manual_steps="人工选择预审分类后，勾选视觉检测方案明确的候选。"),
        NamingScenario("Google-机器人抓取检索式", "normal", "协作机器人柔性夹爪力控抓取与滑移检测", classifications=["B25J15/00"], keywords=["协作机器人", "柔性夹爪", "滑移检测"], search_source="google_patents", manual_steps="人工复制 Google Patents 检索式或链接到浏览器查看候选专利。"),
        NamingScenario("Google-低空经济航线规划", "normal", "低空物流无人机航线规划与动态避障", classifications=["G05D1/10"], keywords=["低空物流", "航线规划", "动态避障"], search_source="google_patents", manual_steps="人工检查 Google Patents 结果后，再将合适候选录入或改写。"),
    ]


def scenario_preview_text(scenario: NamingScenario) -> str:
    mode_labels = {"normal": "普通发明", "priority": "优审发明", "preexam": "预审发明"}
    lines = [
        f"场景：{scenario.title}",
        f"需求模式：{mode_labels.get(scenario.mode, scenario.mode)}",
        f"检索源：{'Google Patents' if scenario.search_source == 'google_patents' else 'CPRS'}",
        f"数量：{scenario.count}",
        f"地区/保护中心关键词：{scenario.region_query or '未限定'}",
        f"分类号：{'，'.join(scenario.classifications) or '未限定'}",
        f"关键词：{'，'.join(scenario.keywords) or '未限定'}",
        f"技术领域/方案：{scenario.field}",
        f"人工操作：{scenario.manual_steps}",
    ]
    return "\n".join(lines)
