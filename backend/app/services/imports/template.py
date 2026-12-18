"""Excel 导入模板：路口与设备双 Sheet，附填写说明与示例行。"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

INTERSECTION_SHEET = "路口"
DEVICE_SHEET = "设备"
GUIDE_SHEET = "填写说明"

INTERSECTION_HEADERS = ["路口编码", "路口名称", "所属区域编码", "经度", "纬度", "状态", "描述"]
DEVICE_HEADERS = [
    "路口编码",
    "设备编号",
    "设备名称",
    "设备类型编码",
    "厂商",
    "型号",
    "序列号",
    "MAC地址",
    "状态",
    "描述",
]

# 表头必填标记只出现在填写说明中，数据表保持纯表头，便于程序按列名定位
_GUIDE_LINES = [
    ("填写说明", None),
    ("1. 工作表「路口」必填，工作表「设备」无数据时可留空；请勿修改表头名称、新增或重命名工作表。", None),
    (
        "2. 每行一条记录，整行为空会被忽略。路口必填：路口编码、路口名称；"
        "设备必填：路口编码、设备编号、设备名称、设备类型编码。",
        None,
    ),
    ("3. 路口编码为 2-50 位字母、数字、下划线或短横线，全局唯一；设备编号在同一路口内唯一。", None),
    (
        "4. 状态留空取默认值。路口状态：PLANNING（规划中）、ACTIVE（已启用）、"
        "SUSPENDED（已暂停）、DISABLED（已停用）。",
        None,
    ),
    (
        "   设备状态：PLANNED（待实施）、ONLINE（在线）、OFFLINE（离线）、FAULT（故障）、RETIRED（已退役）。",
        None,
    ),
    (
        "5. 所属区域编码取自系统区域字典（如 TJ-HP）；"
        "设备类型编码取自设备类型字典（如 SIGNAL、E_POLICE、CCTV）。",
        None,
    ),
    ("6. 经度范围 -180~180，纬度范围 -90~90；MAC 地址格式 AA:BB:CC:DD:EE:FF 或 AA-BB-CC-DD-EE-FF。", None),
    (
        "7. 导入模式：CREATE 仅新增（已存在即报错）；UPDATE 仅更新（不存在即报错）；"
        "INCREMENTAL 存在则更新、不存在则新增。",
        None,
    ),
    (
        "8. UPDATE 模式按整行覆盖，留空的可选字段会被清空；先上传预校验，"
        "错误修正后再提交，提交失败整体回滚。",
        None,
    ),
    ("9. 单次导入行数上限由系统参数 import.max_rows 控制，默认 20000 行。", None),
    ("", None),
    ("示例（路口）", "example"),
    (INTERSECTION_HEADERS, "example"),
    (
        ["TJ-HP-0001", "南京路与曲阜道交口", "TJ-HP", 117.200123, 39.116789, "PLANNING", "一期新建路口"],
        "example",
    ),
    ("", None),
    ("示例（设备）", "example"),
    (DEVICE_HEADERS, "example"),
    (
        [
            "TJ-HP-0001",
            "SIGNAL-01",
            "东进口信号机",
            "SIGNAL",
            "海信",
            "XHJ-2000",
            "SN20260001",
            "AA:BB:CC:DD:EE:01",
            "PLANNED",
            "东进口",
        ],
        "example",
    ),
]

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="2F6FEB")
_SAMPLE_FILL = PatternFill("solid", fgColor="EEF3FD")


def _write_header(sheet, headers: list[str]) -> None:
    sheet.append(headers)
    for index in range(1, len(headers) + 1):
        cell = sheet.cell(row=1, column=index)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(vertical="center", horizontal="center")
        sheet.column_dimensions[get_column_letter(index)].width = max(
            12, min(26, len(headers[index - 1]) * 2 + 6)
        )
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 22


def build_template() -> bytes:
    """生成导入模板，返回 xlsx 二进制内容。"""
    workbook = Workbook()
    intersections = workbook.active
    intersections.title = INTERSECTION_SHEET
    _write_header(intersections, INTERSECTION_HEADERS)

    devices = workbook.create_sheet(DEVICE_SHEET)
    _write_header(devices, DEVICE_HEADERS)

    guide = workbook.create_sheet(GUIDE_SHEET)
    guide.column_dimensions["A"].width = 120
    for index, (content, kind) in enumerate(_GUIDE_LINES, start=1):
        if kind == "example" and isinstance(content, list):
            guide.append(content)
            for column in range(1, len(content) + 1):
                cell = guide.cell(row=index, column=column)
                cell.fill = _SAMPLE_FILL
                cell.border = None
            continue
        guide.cell(row=index, column=1, value=content)
        if kind == "example":
            cell = guide.cell(row=index, column=1)
            cell.font = Font(bold=True, color="2F6FEB")
        elif index == 1:
            guide.cell(row=index, column=1).font = Font(bold=True, size=14)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
