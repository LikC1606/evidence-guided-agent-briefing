#!/usr/bin/env python3
"""Render the editable EGAB defense deck and its PDF.

From the repository root, use Python with python-pptx 1.0.2 installed:
    python docs/defense/build_deck.py --out /path/to/defense
The PDF export uses LibreOffice and the Noto Sans CJK SC font.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[2]
WIDTH, HEIGHT = 13 + 1 / 3, 7.5
FONT = "Noto Sans CJK SC"
BG, INK, MUTED, LINE = "F7F8F4", "12251E", "4D6157", "CBD7CE"
WHITE, PALE, GREEN, DEEP = "FFFFFF", "E9F1E6", "237548", "123B2A"
DARK, SOFT, LIME = "142921", "B1CDC1", "C6EDAD"
LIGHT_CONTROL, BAR_CONTROL = "DFE7E0", "74897C"
COUNTS = "selective-status"
RECEIPTS = "selective-pagination"
APPWORLD = "https://aclanthology.org/2024.acl-long.850/"


def case_audits():
    root = ROOT / "paper/results"
    return [json.loads((root / f"appworld-agent-selective-{split}-20261119.json").read_text())
            for split in ("normal", "challenge")]


def rgb(value):
    return RGBColor.from_string(value)


def rect(slide, x, y, w, h, fill, border=None):
    shape = slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    if border:
        shape.line.color.rgb = rgb(border)
        shape.line.width = Pt(0.8)
    else:
        shape.line.fill.background()
    return shape


def text(slide, value, x, y, w, h, *, size=18, color=INK, bold=False,
         align=PP_ALIGN.LEFT, url=None):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.margin_top = frame.margin_left = frame.margin_bottom = frame.margin_right = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.word_wrap = False
    for index, line in enumerate(value.split("\n")):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.space_before = p.space_after = Pt(0)
        p.line_spacing = 1.15
        p.alignment = align
        run = p.add_run()
        run.text = line
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
        for tag in ("a:ea", "a:cs"):
            face = OxmlElement(tag)
            face.set("typeface", FONT)
            run._r.get_or_add_rPr().append(face)
        if url:
            run.hyperlink.address = url
    return shape


def add_slide(prs, number, section, title, *, sub=None, notes, source=None, dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(DARK if dark else BG)
    foreground, secondary, rule = (WHITE, SOFT, "406354") if dark else (INK, MUTED, LINE)
    if section:
        text(slide, section, 0.73, 0.42, 11.9, 0.28, size=12, color=secondary, bold=True)
    if title:
        text(slide, title, 0.73, 0.87, 12, 0.70, size=33, color=foreground, bold=True)
    if sub:
        text(slide, sub, 0.75, 1.70, 11.86, 0.48, size=17, color=secondary)
    rect(slide, 0.73, 6.98, 11.87, 0.013, rule)
    text(slide, source or "EGAB · 跨应用 Agent", 0.74, 7.10, 11.26, 0.27, size=10.5, color=secondary)
    text(slide, f"{number:02}", 12.02, 7.08, 0.57, 0.30, size=11.5, color=secondary,
         bold=True, align=PP_ALIGN.RIGHT)
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def cover(prs):
    slide = add_slide(prs, 1, "创新类项目答辩", None, dark=True,
                      notes="约 25 秒。介绍 EGAB。一个跨应用任务可能要求查多处信息，再向指定对象执行操作。我们研究如何在提交或写入前发现可能漏读的记录。")
    text(slide, "EGAB", 0.69, 0.87, 6.8, 1.37, size=78, color=WHITE, bold=True)
    text(slide, "基于分页证据的\n跨应用任务执行 Agent", 0.76, 2.56, 7.12, 1.65,
         size=35, color=WHITE, bold=True)
    text(slide, "AppWorld 原生执行与评测", 0.77, 5.96, 6.90, 0.50,
         size=20, color=SOFT)

    rect(slide, 8.44, 1.26, 4.14, 5.10, "1D3D30", "406354")
    text(slide, "写入前检查读取范围", 8.77, 1.57, 3.45, 0.38,
         size=16, color=WHITE, bold=True)
    for y, title, detail, color in (
        (2.22, "已读页", "返回条数达到页容量", "27513E"),
        (3.39, "后续页", "同一查询范围尚未读取", "27513E"),
        (4.56, "待执行动作", "暂缓并交给同一 Agent 复核", LIME),
    ):
        dark_text = color == LIME
        rect(slide, 8.76, y, 3.50, 0.92, color)
        text(slide, title, 8.95, y + 0.13, 3.10, 0.28, size=15,
             color=DEEP if dark_text else WHITE, bold=True)
        text(slide, detail, 8.95, y + 0.48, 3.10, 0.30, size=12,
             color=DEEP if dark_text else SOFT)


def problem(prs):
    slide = add_slide(prs, 2, "立项背景与目标", "API 返回成功，任务仍可能漏做", notes=(
        "约 55 秒。许多跨应用操作先查对象和状态，再执行通知或更新。API 的成功返回只能说明该次调用成功。"
        "当 Agent 查到一页就继续，它可能忽略后续页中的相关记录。我们要实现一个能读、能写、能在关键动作前复核的原型，"
        "并在原版 AppWorld 任务中验证它是否能减少遗漏及其额外成本。"))
    rect(slide, 0.74, 1.95, 5.15, 4.61, DEEP)
    text(slide, "常见跨应用任务", 1.07, 2.32, 4.42, 0.47, size=20, color=WHITE, bold=True)
    for pos, app, action in (
        (3.04, "读取联系人", "从源应用确定可能相关的人"),
        (4.14, "查询账户", "逐个核对目标应用中的账户状态"),
        (5.24, "发送通知", "按核对结果完成应用中的实际操作"),
    ):
        rect(slide, 1.08, pos + 0.10, 0.08, 0.53, LIME)
        text(slide, app, 1.29, pos, 4.06, 0.34, size=18, color=WHITE, bold=True)
        text(slide, action, 1.29, pos + 0.40, 4.15, 0.34, size=14, color=SOFT)

    for y, headline, copy in (
        (2.12, "问题", "若只有第一页，Agent 可能误判目标集合，\n遗漏动作或给出错误答案。"),
        (3.49, "原型目标", "让 Agent 调用原生 API 查找和修改状态，\n在关键动作前指出可能改变结果的缺页。"),
        (4.86, "评估目标", "用官方完整测试集检验任务完成率，\n同时记录模型调用和 API 尝试。"),
    ):
        text(slide, headline, 6.38, y, 5.75, 0.38, size=18, color=GREEN, bold=True)
        text(slide, copy, 6.39, y + 0.43, 5.90, 0.75, size=17)


def method(prs):
    slide = add_slide(prs, 3, "技术路线", "用工具回执找出还没读过的页",
                      sub="同一查询的分页位置、页容量、返回条数来自实际 API 调用。",
                      notes=("约 65 秒。模型生成代码，运行器执行原生 API 并记录成功的列表读取。"
                             "一个满页且尚未读过同一查询的下一页，就留下未核查的位置。"
                             "准备写入或提交时，运行器择机暂缓动作，告诉同一个模型哪一页缺证据。"
                             "模型根据任务自行补读、改写或照原动作执行。完整任务最后交给原生终态评分。"))
    y = 2.47
    for i, (tag, title, body) in enumerate((
        ("01", "生成动作", "根据用户指令\n生成 Python 单元"),
        ("02", "执行原生 API", "读写模拟应用\n记录查询范围和页码"),
        ("03", "检查候选动作", "写入或提交前\n查找同一查询的缺页"),
        ("04", "评分终态", "AppWorld 原生测试\n核查动作结果与回答"),
    )):
        x = 0.74 + 3.04 * i
        fill = PALE if i == 2 else WHITE
        rect(slide, x, y, 2.73, 1.90, fill, LINE)
        text(slide, tag, x + 0.17, y + 0.18, 2.34, 0.28, size=12, color=GREEN, bold=True)
        text(slide, title, x + 0.17, y + 0.57, 2.35, 0.38, size=17, bold=True)
        text(slide, body, x + 0.17, y + 1.08, 2.35, 0.68, size=14, color=MUTED)
        if i < 3:
            text(slide, "→", x + 2.77, y + 0.79, 0.24, 0.32, size=13, bold=True, color=GREEN)

    rect(slide, 0.74, 4.85, 11.85, 1.39, DEEP)
    text(slide, "发现缺页时暂缓动作", 0.98, 5.07, 4.20, 0.38, size=20, color=WHITE, bold=True)
    text(slide, "把待执行动作和未读页码返回同一 Agent。", 0.99, 5.59, 5.52, 0.37, size=15, color=SOFT)
    text(slide, "Agent 可补读、改写或继续执行", 6.59, 5.20, 5.78, 0.74,
         size=20, color=LIME, bold=True, align=PP_ALIGN.RIGHT)


def demo(prs):
    slide = add_slide(prs, 4, "原型演示 · 官方 Dev 0d8a4ee_2", "复核让 Agent 回到还没查完的记录",
                      sub="核对联系人与 Venmo 账户，给符合条件的人发送 AppWorld 模拟短信。",
                      notes=("约 75 秒。打开随包演示页。这个画面回放的是同一官方 Dev 任务的配对轨迹。"
                             "对照也在第 20 轮被暂缓，但只收到请求次数。收到分页回执的一组在第 21 轮补查后续页，"
                             "第 24 轮在 Phone 发了两条模拟短信，第 25 轮提交。两组原生检查通过数分别为 2/5 和 5/5。"))
    rect(slide, 0.74, 2.91, 11.82, 0.019, LINE)
    for i, (turn, title, detail) in enumerate((
        ("第 20 轮", "暂缓提交", "指出 Venmo 查询有未读页"),
        ("第 21 轮", "查询后续页", "补查用户账户记录"),
        ("第 24 轮", "发送短信", "Phone 写入 2 条模拟短信"),
        ("第 25 轮", "提交任务", "原生测试检查最终应用状态"),
    )):
        x = 0.75 + i * 3.05
        text(slide, turn, x, 2.42, 2.80, 0.37, size=15, color=GREEN, bold=True)
        rect(slide, x, 2.85, 0.15, 0.15, GREEN)
        text(slide, title, x, 3.20, 2.89, 0.45, size=19, bold=True)
        text(slide, detail, x, 3.81, 2.88, 0.30, size=12.5, color=MUTED)

    for x, fill, key, fraction in ((0.74, LIGHT_CONTROL, "同触发 · 请求次数", "2 / 5"),
                                  (6.77, PALE, "同触发 · 分页回执", "5 / 5")):
        rect(slide, x, 4.57, 5.82, 1.77, fill)
        text(slide, key, x + 0.24, 4.81, 5.34, 0.38, size=16, bold=True)
        text(slide, fraction, x + 0.24, 5.25, 2.37, 0.78, size=31, color=GREEN, bold=True)
        text(slide, "原生检查通过数", x + 2.29, 5.61, 3.10, 0.34, size=13, color=MUTED)


def main_results(prs, audits):
    slide = add_slide(prs, 5, "完整官方测试集", "同一复核时机，分页回执完成更多任务",
                      sub="两组共用 Qwen3.5-27B、原始任务、初始状态、触发规则和预算。",
                      notes=("约 70 秒。四种策略在两个完整测试集上共获得 2340 个原生评分。"
                             "主对照只改变是否提供页级信息。Normal 从 113/168 到 130/168，Challenge 从 202/417 到 228/417。"
                             "两组沿同一轨迹到首次复核。配对区间按场景重采样，反映同一模型和设置下场景差异。"),
                      source="AppWorld 0.1.0 · 按场景配对重采样 10,000 次 · 原生测试全部通过才算完成一题")
    text(slide, "任务完成率", 0.77, 2.28, 2.15, 0.35, size=15, bold=True)
    for x, label, color in ((6.27, "同触发 · 请求次数", BAR_CONTROL),
                            (9.60, "同触发 · 分页回执", GREEN)):
        rect(slide, x, 2.40, 0.15, 0.15, color)
        text(slide, label, x + 0.25, 2.29, 2.74, 0.32, size=13, color=MUTED)

    for i, (name, audit) in enumerate(zip(("Test Normal", "Test Challenge"), audits)):
        y = 2.91 + 1.86 * i
        before = audit["arms"][COUNTS]["tgc"]
        after = audit["arms"][RECEIPTS]["tgc"]
        pair = audit["comparisons"][f"{RECEIPTS}_vs_{COUNTS}"]["tgc"]
        rect(slide, 0.74, y, 11.85, 1.66, WHITE, LINE)
        text(slide, name, 0.94, y + 0.21, 2.15, 0.36, size=15, bold=True)
        text(slide, f"{after['count']} 道原版任务", 0.94, y + 0.69, 2.15, 0.32,
             size=12.5, color=MUTED)
        for row, m, color in ((0, before, BAR_CONTROL), (1, after, GREEN)):
            row_y = y + 0.28 + row * 0.61
            x, w = 3.08, 4.37
            rect(slide, x, row_y + 0.11, w, 0.20, PALE)
            rect(slide, x, row_y + 0.11, w * m["pct"] / 100, 0.20, color)
            summary = f"{m['pct']:.1f}%  {m['successes']}/{m['count']}"
            text(slide, summary, x + w + 0.23, row_y, 1.70, 0.35, size=12.5,
                 color=INK if row else MUTED, bold=bool(row))
        low, high = pair["ci95_pp"]
        text(slide, f"+{pair['delta_pp']:.2f} 个百分点", 9.65, y + 0.20, 2.79, 0.48,
             size=18, color=GREEN, bold=True)
        text(slide, f"95% 区间 [{low:.2f}, {high:.2f}]", 9.65, y + 0.76, 2.79, 0.35,
             size=12, color=MUTED)


def cross_app(prs, audits):
    slide = add_slide(prs, 6, "收益与代价", "跨应用任务也有增益，复核有调用成本",
                      notes=("约 55 秒。左侧仍是同触发的请求次数对照。跨应用任务按官方要求的应用数筛选。"
                             "右侧比较总是复核同样的待执行动作与按需复核。按需复核少用 101 和 183 次模型，"
                             "同时 API 尝试增加 69 和 772 次。完成差异的场景配对区间包含零。"),
                      source="跨应用子集使用 AppWorld 原生所需应用数标签 · 两套测试集均完整覆盖")
    rect(slide, 0.74, 1.93, 5.64, 4.52, DEEP)
    text(slide, "跨应用任务完成数", 1.02, 2.18, 5.02, 0.48, size=21, color=WHITE, bold=True)
    text(slide, "同触发 · 请求次数 → 分页回执", 1.03, 2.82, 5.00, 0.37, size=14, color=SOFT)
    for i, (split, audit) in enumerate(zip(("Normal", "Challenge"), audits)):
        y = 3.48 + i * 1.27
        arm = audit["cross_app"]["arms"]
        before, after = arm[COUNTS]["tgc"], arm[RECEIPTS]["tgc"]
        text(slide, split, 1.04, y, 4.91, 0.31, size=13, color=SOFT, bold=True)
        text(slide, f"{before['successes']}/{before['count']}  →  {after['successes']}/{after['count']}",
             1.03, y + 0.33, 4.93, 0.69, size=27, color=LIME, bold=True)

    text(slide, "按需复核与固定复核", 6.75, 2.20, 5.64, 0.44, size=21, bold=True)
    text(slide, "两组都使用分页回执", 6.76, 2.82, 5.64, 0.37, size=14, color=MUTED)
    for i, (split, audit) in enumerate(zip(("Normal", "Challenge"), audits)):
        y = 3.45 + i * 1.00
        before, after = audit["arms"]["pagination"], audit["arms"][RECEIPTS]
        model = before["model_calls"]["total"] - after["model_calls"]["total"]
        api = after["api_attempts"]["total"] - before["api_attempts"]["total"]
        rect(slide, 6.75, y, 5.76, 0.74, WHITE, LINE)
        text(slide, split, 6.94, y + 0.20, 1.47, 0.34, size=14.5, bold=True)
        text(slide, f"少 {model} 次模型调用，多 {api} 次 API 尝试", 8.47, y + 0.22, 3.85, 0.32,
             size=12.3, color=MUTED)
    text(slide, "任务完成率差异的 95% 区间均包含零。", 6.79, 5.70, 5.52, 0.52,
         size=16, color=GREEN, bold=True)


def engineering(prs):
    slide = add_slide(prs, 7, "原型优化与边界", "复用和恢复改善执行过程",
                      sub="主实验采用单一模型主干与种子。当前证据集中在 AppWorld 的分页任务。",
                      notes=("约 55 秒。读页复用只在查询和状态相同的时候使用已观察结果。固定动作回放中，"
                             "585 道官方测试任务少 440 次实际请求。空动作恢复在 642 道任务的配对评测中"
                             "把无有效代码的回复从 32 次降到 10 次，每题通过状态相同。写入失败后的恢复提示在 Dev 没有救回失败任务。"))
    for i, (tag, number, detail) in enumerate((
        ("复用已读页", "−440 次", "固定动作回放\n585 道测试题合计节省的\n实际 API 派发数（2.11%）"),
        ("空动作恢复", "32 → 10", "642 道官方任务\n无有效代码的回复次数\n任务通过状态逐题一致"),
        ("写入失败恢复", "0 题", "57 道官方 Dev 任务\n两种写入恢复提示都没有\n把原先失败的题变成通过"),
    )):
        x = 0.75 + i * 4.02
        rect(slide, x, 2.44, 3.81, 3.78, WHITE, LINE)
        rect(slide, x, 2.44, 3.81, 0.06, GREEN)
        text(slide, tag, x + 0.24, 2.83, 3.30, 0.42, size=18, bold=True)
        text(slide, number, x + 0.24, 3.52, 3.34, 0.74, size=34, color=GREEN, bold=True)
        text(slide, detail, x + 0.24, 4.62, 3.35, 1.30, size=15, color=MUTED)


def delivery(prs):
    slide = add_slide(prs, 8, "原型与评测交付", "从执行轨迹查到每项评分", dark=True,
                      notes=("约 55 秒。现场运行可选一个原版 Dev 任务，运行器展示工具名、动作是否暂缓及终态评分。"
                             "离线演示页可逐轮展示归档的两条配对轨迹。正式测试的配对结果、成本、开发结果"
                             "和失败尝试也都可回查。主贡献是在关键动作前把已有工具回执变成可继续核对的具体页。"))
    rect(slide, 0.75, 1.94, 5.65, 4.54, "1D3D30", "406354")
    text(slide, "现场演示", 1.06, 2.27, 4.98, 0.62, size=27, color=WHITE, bold=True)
    text(slide, "运行官方 Dev 单题\n查看工具调用、复核和原生评分", 1.07, 3.12, 4.89, 1.11,
         size=18, color=SOFT)
    text(slide, "selective-pages", 1.07, 5.09, 4.89, 0.55, size=21, color=LIME, bold=True)
    text(slide, "组合策略的运行入口", 1.07, 5.75, 4.80, 0.33, size=14, color=SOFT)

    rect(slide, 6.70, 1.94, 5.89, 4.54, "1D3D30", "406354")
    text(slide, "离线回放与复算", 7.02, 2.27, 5.15, 0.62, size=27, color=WHITE, bold=True)
    text(slide, "逐轮对照归档动作和回执\n回查两个官方测试集的配对结果", 7.03, 3.12, 5.11, 1.11,
         size=18, color=SOFT)
    text(slide, "轨迹与原生评分", 7.03, 5.09, 5.11, 0.55, size=21, color=LIME, bold=True)
    text(slide, "随包演示页和仓库评测报告", 7.03, 5.75, 5.09, 0.33, size=14, color=SOFT)


def appendix(prs, audits):
    slide = add_slide(prs, 9, "备查", "评价口径和四组对照",
                      sub="Qwen3.5-27B BF16 · seed 42 · 每题至多 30 轮、800 次 API 尝试",
                      notes=("问答备查。模型调用包含重放的共享前缀用量。任务计分需通过所有原生终态检查，"
                             "场景计分需完成该场景下所有变体。共享触发点以后，两组可按自己的反馈选择下一步。"
                             "方法对比是本研究内的匹配实验，外部系统设置可另外参照。"),
                      source="EGAB · AppWorld 原生评测 · 场景完成要求该场景的所有变体通过")
    rect(slide, 0.74, 2.30, 11.85, 0.53, DEEP)
    for name, x, w in (("策略", 0.95, 5.15), ("Test Normal", 6.34, 2.40),
                       ("Test Challenge", 9.37, 2.90)):
        text(slide, name, x, 2.42, w, 0.29, size=13, color=WHITE, bold=True)
    for i, (key, label) in enumerate((
        ("guided", "Guided ReAct"), (COUNTS, "按需复核，给出请求次数"),
        ("pagination", "固定复核，给出分页回执"), (RECEIPTS, "按需复核，给出分页回执"),
    )):
        y = 2.83 + i * 0.52
        rect(slide, 0.74, y, 11.85, 0.51, PALE if key == RECEIPTS else WHITE, LINE)
        text(slide, label, 0.95, y + 0.10, 4.95, 0.31, size=13.5, bold=key == RECEIPTS)
        for x, audit in zip((6.34, 9.37), audits):
            metric = audit["arms"][key]["tgc"]
            text(slide, f"{metric['successes']}/{metric['count']}", x, y + 0.10, 2.45, 0.31,
                 size=13.5, bold=key == RECEIPTS)
    text(slide, "基准原文　Trivedi 等，ACL 2024", 0.76, 5.36, 10.56, 0.36,
         size=14, color=GREEN, url=APPWORLD)
    text(slide, "主实验　paper/results/appworld-agent-selective-test-20261119.md", 0.77, 5.87,
         11.02, 0.33, size=12.5, color=MUTED)
    text(slide, "部署与回放　research/appworld-selective-pages.md", 0.77, 6.30,
         11.02, 0.32, size=12.5, color=MUTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(WIDTH), Inches(HEIGHT)
    prs.core_properties.title = "EGAB · 基于分页证据的跨应用任务执行 Agent"
    prs.core_properties.subject = "创新类项目答辩"
    prs.core_properties.author = "EGAB"
    audits = case_audits()
    cover(prs)
    problem(prs)
    method(prs)
    demo(prs)
    main_results(prs, audits)
    cross_app(prs, audits)
    engineering(prs)
    delivery(prs)
    appendix(prs, audits)
    stable_name = "EGAB-答辩"
    temp_home = os.environ.get("TMPDIR", "/data/lzh/default-storage/tmp")
    with TemporaryDirectory(prefix="egab-deck-", dir=temp_home) as work:
        staging = Path(work)
        deck = staging / (stable_name + ".pptx")
        prs.save(deck)
        subprocess.run(["soffice", f"-env:UserInstallation={(staging / 'libreoffice').as_uri()}",
                        "--headless", "--convert-to", "pdf", "--outdir", str(staging), str(deck)],
                       check=True, timeout=90)
        pdf = deck.with_suffix(".pdf")
        for artifact in (deck, pdf):
            (output / artifact.name).write_bytes(artifact.read_bytes())
            print(output / artifact.name)


if __name__ == "__main__":
    main()
