#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deckkit.py —— 学术 PPT 工具箱（页级大纲 → 校验 → 可编辑 pptx → 导出 → 检查 → 源保留式编辑）

子命令：
  validate  按 profile 校验 deck_ir.json（来源可追溯、图表引用可解析、页数/时长预算、
            备注不与页面重复、数值未改写、模板与版式约束、批量一致性等）
  build     由 IR 生成可编辑演示文件：python-pptx 优先（按模板版式与占位符写入）；
            python-pptx 缺失时生成 presentation.fodp（LibreOffice 可直接编辑）并尝试转 pptx，
            同时给出 presentation.md + presentation.html 预览，全部如实标记
  export    导出 PDF + 逐页 PNG 预览（soffice → pdftoppm / PyMuPDF 逐级兜底）
  check     检查 pptx：页数、备注、版式与占位符使用、母版继承、文字溢出风险
  edit      源保留式编辑：在已有 pptx 上按 ops.json 局部改写，保留原有版式与格式
  diff      比较两个版本的 IR，输出逐页差异（用于演示稿迭代）
  all       validate -> build -> export -> check

profile: paper | edit | talk | template
仅依赖 Python 标准库；python-pptx / soffice / pdftoppm 缺失时走降级路径并如实记录。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

PROFILES = ("paper", "edit", "talk", "template")
SLIDE_ROLES = ("title", "outline", "background", "question", "method", "result",
               "conclusion", "limitation", "summary", "qa", "ack", "backup")
DEFAULT_LIMITS = {"bullets_per_slide": 5, "bullet_chars": 60, "claim_chars": 40,
                  "notes_min_chars": 40, "words_per_minute": 130}

# 角色 → 常见模板版式名（英文/中文），用于在模板里挑版式
ROLE_LAYOUT_HINTS = {
    "title": ("title slide", "标题幻灯片", "cover", "封面"),
    "outline": ("title and content", "标题和内容", "content", "正文"),
    "background": ("title and content", "标题和内容"),
    "question": ("title and content", "标题和内容"),
    "method": ("title and content", "标题和内容", "two content", "两栏内容"),
    "result": ("title and content", "标题和内容", "two content", "两栏内容"),
    "conclusion": ("title and content", "标题和内容"),
    "limitation": ("title and content", "标题和内容"),
    "summary": ("title and content", "标题和内容"),
    "qa": ("title only", "仅标题", "section header", "节标题"),
    "ack": ("title only", "仅标题", "section header", "节标题"),
    "backup": ("title only", "仅标题"),
}

_EXTRA_PATHS = {
    "soffice": [r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                "/usr/bin/soffice", "/usr/local/bin/soffice"],
    "libreoffice": ["/usr/bin/libreoffice", "/usr/local/bin/libreoffice"],
    "pdftoppm": ["/usr/bin/pdftoppm", "/usr/local/bin/pdftoppm"],
}


def _load_asset(name, default=None):
    """读取 ../assets/<name>；缺失或损坏时回退默认值，保证脚本可独立运行。"""
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", name)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {} if default is None else default


ASSET_THEME = _load_asset("theme.json")
ASSET_LAYOUT = _load_asset("layout-map.json")
if ASSET_LAYOUT.get("role_layout_hints"):
    ROLE_LAYOUT_HINTS.update(ASSET_LAYOUT["role_layout_hints"])


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(o, p):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=2)


def _which(*names):
    """按 PATH 查找，找不到时回退到常见安装路径。"""
    for n in names:
        p = shutil.which(n) or shutil.which(n + ".exe")
        if p:
            return p
        for cand in _EXTRA_PATHS.get(n, []):
            if cand and os.path.exists(cand):
                return cand
    return None


def est_words(text):
    """中英混合文本的粗略词数估计：CJK 按字计，其余按空白分词。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    latin = len(re.findall(r"[A-Za-z0-9_\-]+", text or ""))
    return cjk + latin


def sim_ratio(a, b):
    """字符级相似度（用于判断备注是否只是重复页面文字）。"""
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / max(len(sa | sb), 1)


# ------------------------------------------------------------------ validate
def validate(ir, profile):
    errors, warnings = [], []
    lim = dict(DEFAULT_LIMITS)
    lim.update((ir.get("limits") or {}))
    meta = ir.get("meta") or {}
    slides = ir.get("slides") or []
    figures = {f.get("ref"): f for f in (ir.get("figures") or [])}

    if not slides:
        errors.append("slides 为空")
    if not meta.get("case_id") and not ir.get("case_id"):
        errors.append("缺少 case_id")

    limit = meta.get("slide_limit")
    if limit and len(slides) > limit:
        errors.append(f"页数 {len(slides)} 超过任务上限 {limit}")

    # 论文主线要素覆盖
    roles = [s.get("role") for s in slides]
    if profile in ("paper", "talk"):
        for need in ("question", "method", "result", "conclusion"):
            if need not in roles:
                warnings.append(f"缺少主线页 role={need}（主线不完整）")

    seen_ids = set()
    for i, s in enumerate(slides):
        sid = s.get("id") or f"slides[{i}]"
        if sid in seen_ids:
            errors.append(f"页 id 重复: {sid}")
        seen_ids.add(sid)
        if s.get("role") not in SLIDE_ROLES:
            errors.append(f"页 {sid} 的 role={s.get('role')} 不在 {SLIDE_ROLES}")
        if not s.get("claim"):
            errors.append(f"页 {sid} 缺少 claim（每页必须有唯一主张）")
        elif len(s["claim"]) > lim["claim_chars"]:
            warnings.append(f"页 {sid} 的主张 {len(s['claim'])} 字，超过 {lim['claim_chars']}，标题易溢出")
        if not (s.get("source") or {}).get("locator"):
            errors.append(f"页 {sid} 缺少 source.locator（无法回溯到论文/材料）")

        bullets = s.get("bullets") or []
        if len(bullets) > lim["bullets_per_slide"]:
            warnings.append(f"页 {sid} 要点 {len(bullets)} 条，超过 {lim['bullets_per_slide']}")
        for j, b in enumerate(bullets):
            txt = b.get("text", "")
            if not txt:
                errors.append(f"页 {sid} 的 bullets[{j}] 缺少 text")
            if not (b.get("source") or {}).get("locator"):
                errors.append(f"页 {sid} 的 bullets[{j}] 缺少 source.locator")
            if len(txt) > lim["bullet_chars"]:
                warnings.append(f"页 {sid} 的 bullets[{j}] {len(txt)} 字，超过 {lim['bullet_chars']}，窄文本框易溢出")
            q = (b.get("source") or {}).get("quote") or ""
            for num in re.findall(r"\d+(?:\.\d+)?%?", txt):
                if q and num not in q and not b.get("derived"):
                    errors.append(f"页 {sid} 的要点中出现数值 {num}，但未在原文 quote 中找到（未标 derived）")

        # 图表引用必须可解析
        for ev in (s.get("evidence") or []):
            ref = ev.get("ref")
            if ev.get("type") in ("figure", "table") and ref not in figures:
                errors.append(f"页 {sid} 引用了 {ev.get('type')} {ref}，但该图表不在 figures 台账中（防止引用不存在的图）")
            if not (ev.get("locator") or (ev.get("source") or {}).get("locator")):
                errors.append(f"页 {sid} 的证据 {ref} 缺少 locator")

        fig = s.get("figure") or {}
        if fig:
            if fig.get("ref") and fig["ref"] not in figures:
                errors.append(f"页 {sid} 的 figure.ref={fig['ref']} 不在 figures 台账中")
            if not fig.get("caption"):
                errors.append(f"页 {sid} 的 figure 缺少 caption（需保留原图注与编号）")
            if fig.get("redraw") and not fig.get("redraw_source"):
                errors.append(f"页 {sid} 声明重绘但未给 redraw_source（重绘数据来源）")
            if not fig.get("redraw") and not fig.get("path") and not fig.get("substitute"):
                warnings.append(f"页 {sid} 引用原图但未给 path：若无法提取原图，请给 substitute 说明替代方案")

        notes = s.get("notes") or ""
        if len(notes) < lim["notes_min_chars"]:
            warnings.append(f"页 {sid} 讲解备注过短（{len(notes)} 字），应说明过渡、强调点与补充证据")
        page_text = " ".join([s.get("claim", "")] + [b.get("text", "") for b in bullets])
        if notes and sim_ratio(notes, page_text) > 0.85:
            errors.append(f"页 {sid} 的备注与页面文字高度重复（相似度 {sim_ratio(notes, page_text):.2f}）：备注应讲过渡与补充，不复述页面")

    # 时长预算
    if profile in ("talk", "paper", "template"):
        dur = meta.get("duration_min")
        if dur:
            total = sum(est_words(s.get("notes", "")) for s in slides)
            est_min = total / max(lim["words_per_minute"], 1)
            if est_min > dur * 1.15:
                warnings.append(f"按备注估算讲述时长 {est_min:.1f} 分钟，超过设定 {dur} 分钟：需压缩页面或备注")
            elif est_min < dur * 0.6:
                warnings.append(f"按备注估算讲述时长 {est_min:.1f} 分钟，明显低于设定 {dur} 分钟：内容偏薄")
        else:
            warnings.append("meta.duration_min 未声明：无法核算页数与讲述时长是否匹配")

    # 听众适配（talk profile）
    if profile == "talk":
        if not meta.get("audience"):
            errors.append("meta.audience 未声明：无法判断背景铺垫与术语解释比例")
        if not (ir.get("qa") or []):
            errors.append("缺少 qa（问答准备）：需针对机制、数据、对照与局限预判追问")
        for i, q in enumerate(ir.get("qa") or []):
            if not q.get("question"):
                errors.append(f"qa[{i}] 缺少 question")
            if not (q.get("answer_points") or q.get("backup_slide")):
                errors.append(f"qa[{i}] 缺少 answer_points 或 backup_slide")
            if q.get("backup_slide") and q["backup_slide"] not in seen_ids:
                errors.append(f"qa[{i}] 的 backup_slide={q['backup_slide']} 不存在")
        for s in slides:
            if not s.get("evidence_strength"):
                warnings.append(f"页 {s.get('id')} 未标 evidence_strength：结论强度应与证据匹配")

    # 编辑迭代（edit profile）
    if profile == "edit":
        versions = ir.get("versions") or []
        if not versions:
            warnings.append("未记录 versions：多轮修改应保留可回退的版本记录")
        for v in versions:
            if not v.get("changes"):
                errors.append(f"版本 {v.get('version')} 缺少 changes（改了什么）")
            if not v.get("reason"):
                errors.append(f"版本 {v.get('version')} 缺少 reason（为什么改）")
        for s in slides:
            if s.get("edit_ops") and not s.get("edit_log"):
                errors.append(f"页 {s.get('id')} 有 edit_ops 但缺少 edit_log")

    # 模板适配（template profile）
    if profile == "template":
        tpl = meta.get("template")
        if not tpl:
            errors.append("meta.template 未声明：模板适配任务必须给出模板路径与结构说明")
        else:
            if not tpl.get("path") and not tpl.get("provided_by_case"):
                errors.append("template 缺少 path 或 provided_by_case")
            layouts = {l.get("name") for l in (tpl.get("layouts") or [])}
            for s in slides:
                lay = s.get("layout")
                if layouts and lay not in layouts:
                    errors.append(f"页 {s.get('id')} 的 layout={lay} 不在模板版式列表 {sorted(layouts)} 中")
                if not s.get("placeholders"):
                    warnings.append(f"页 {s.get('id')} 未声明 placeholders：无法核对内容是否写入正确占位符")
                if s.get("master_inherited") is False:
                    warnings.append(f"页 {s.get('id')} 声明未继承母版：需说明原因与补救方式")
        style = ir.get("style") or {}
        for key in ("font_latin", "font_cjk", "title_size_pt", "body_size_pt"):
            if not style.get(key):
                warnings.append(f"style.{key} 未声明：批量一致性无法核对")
        for s in slides:
            if s.get("figure") and s.get("figure", {}).get("aspect_locked") is False:
                warnings.append(f"页 {s.get('id')} 的图片未锁定宽高比：存在拉伸变形风险")

    # 批量一致性
    footers = {s.get("footer") for s in slides if s.get("footer") is not None}
    if len(footers) > 1:
        warnings.append(f"页脚不统一：{footers}（整册应一致）")
    nums = [(i, s.get("page_number")) for i, s in enumerate(slides) if s.get("page_number") is not None]
    if nums:
        if len(nums) != len(slides) and not (ir.get("style") or {}).get("page_number_rule"):
            warnings.append("部分页未编号：若封面按模板惯例免页码，请在 style.page_number_rule 中说明")
        for (i, n), (j, m) in zip(nums, nums[1:]):
            if m - n != j - i:
                warnings.append(f"页码不连续：第 {i + 1} 页为 {n}，第 {j + 1} 页为 {m}（整册应统一编号规则）")
                break

    report = {"profile": profile, "errors": errors, "warnings": warnings,
              "counts": {"slides": len(slides), "figures": len(figures),
                         "qa": len(ir.get("qa") or []), "versions": len(ir.get("versions") or [])},
              "estimated_speaking_min": round(sum(est_words(s.get("notes", "")) for s in slides)
                                              / max(lim["words_per_minute"], 1), 2)}
    return report, len(errors) == 0


# ------------------------------------------------------------------ build
def _pick_layout(prs, slide_ir):
    """按 IR 的 layout 名 → 角色提示 → 占位符配对 → 空白版式 的顺序挑版式。"""
    from pptx.enum.shapes import PP_PLACEHOLDER
    layouts = list(prs.slide_layouts)
    want = (slide_ir.get("layout") or "").strip().lower()
    if want:
        for l in layouts:
            if l.name.strip().lower() == want:
                return l, "exact"
        for l in layouts:
            if want in l.name.strip().lower():
                return l, "partial"
    for h in ROLE_LAYOUT_HINTS.get(slide_ir.get("role"), ()):
        for l in layouts:
            if h.lower() in l.name.strip().lower():
                return l, "role-hint"
    title_types = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
    body_types = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE)
    for l in layouts:
        types = {ph.placeholder_format.type for ph in l.placeholders}
        if any(t in title_types for t in types) and any(t in body_types for t in types):
            return l, "placeholder-pair"
    return (layouts[6] if len(layouts) > 6 else layouts[-1]), "blank-fallback"


def _set_text(tf, text, size_pt=None, bold=None):
    """写入文本；尽量保留版式默认样式，仅在显式给定时覆盖字号/加粗。"""
    tf.word_wrap = True
    tf.clear()
    lines = text.split("\n") if isinstance(text, str) else [str(text)]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        if size_pt:
            run.font.size = size_pt
        if bold is not None:
            run.font.bold = bold


def _set_bullets(tf, bullets, size_pt=None):
    tf.word_wrap = True
    tf.clear()
    for i, b in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = b.get("text", "") if isinstance(b, dict) else str(b)
        if size_pt:
            run.font.size = size_pt


def build_pptx(ir, out_pptx, base=None):
    """按模板版式与占位符生成可编辑 pptx。

    base: 可选的既有 pptx（作为起始演示文稿），优先于 meta.template.path。
    """
    from pptx import Presentation
    from pptx.util import Pt, Inches
    from pptx.enum.shapes import PP_PLACEHOLDER

    meta = ir.get("meta") or {}
    tpl = (meta.get("template") or {}).get("path")
    src = base if (base and os.path.exists(base)) else (tpl if tpl and os.path.exists(tpl) else None)
    prs = Presentation(src) if src else Presentation()
    if not src:
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    style = ir.get("style") or {}
    title_pt = float(style.get("title_size_pt") or ASSET_THEME.get("title_size_pt") or 28)
    body_pt = float(style.get("body_size_pt") or ASSET_THEME.get("body_size_pt") or 18)

    title_types = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
    body_types = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE)
    pic_types = (PP_PLACEHOLDER.PICTURE, PP_PLACEHOLDER.OBJECT)

    per_slide = []
    for s in (ir.get("slides") or []):
        layout, how = _pick_layout(prs, s)
        slide = prs.slides.add_slide(layout)
        assigned = set()
        used = {"title": None, "body": None, "picture": None, "declared": []}

        # 1) IR 显式声明的占位符优先（template profile）
        for key, val in (s.get("placeholders") or {}).items():
            text = val.get("text") if isinstance(val, dict) else val
            if text is None:
                continue
            target = None
            for ph in slide.placeholders:
                idx = str(ph.placeholder_format.idx)
                if idx == str(key) or ph.name.strip().lower() == str(key).strip().lower():
                    target = ph
                    break
            if target is not None and target.has_text_frame:
                _set_text(target.text_frame, text)
                assigned.add(str(target.placeholder_format.idx))
                used["declared"].append(str(key))

        # 2) 标题占位符
        title_ph = None
        for ph in slide.placeholders:
            if ph.placeholder_format.type in title_types and str(ph.placeholder_format.idx) not in assigned:
                title_ph = ph
                break
        if title_ph is not None and title_ph.has_text_frame:
            _set_text(title_ph.text_frame, s.get("claim", ""), size_pt=None, bold=None)
            assigned.add(str(title_ph.placeholder_format.idx))
            used["title"] = title_ph.name
        else:
            tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(12.1), Inches(1.0))
            _set_text(tb.text_frame, s.get("claim", ""), size_pt=Pt(title_pt), bold=True)

        # 3) 正文占位符
        body_ph = None
        for ph in slide.placeholders:
            if (ph.placeholder_format.type in body_types
                    and str(ph.placeholder_format.idx) not in assigned
                    and ph is not title_ph):
                body_ph = ph
                break
        bullets = s.get("bullets") or []
        if body_ph is not None and body_ph.has_text_frame and bullets:
            _set_bullets(body_ph.text_frame, bullets, size_pt=None)
            assigned.add(str(body_ph.placeholder_format.idx))
            used["body"] = body_ph.name
        elif bullets:
            bx = slide.shapes.add_textbox(Inches(0.6), Inches(1.6), Inches(7.4), Inches(5.2))
            _set_bullets(bx.text_frame, bullets, size_pt=Pt(body_pt))

        # 4) 图片：优先图片占位符（保持占位符框内的原始比例）
        fig = s.get("figure") or {}
        fig_path = fig.get("path")
        if fig_path and os.path.exists(fig_path):
            pic_ph = None
            for ph in slide.placeholders:
                if ph.placeholder_format.type in pic_types and str(ph.placeholder_format.idx) not in assigned:
                    pic_ph = ph
                    break
            try:
                if pic_ph is not None:
                    pic_ph.insert_picture(fig_path)
                    used["picture"] = pic_ph.name
                    assigned.add(str(pic_ph.placeholder_format.idx))
                else:
                    slide.shapes.add_picture(fig_path, Inches(8.2), Inches(1.6), width=Inches(4.5))
                    used["picture"] = "textbox-area"
            except Exception as e:
                used["picture_error"] = str(e)[:120]
        if fig.get("caption"):
            cb = slide.shapes.add_textbox(Inches(8.2), Inches(6.3), Inches(4.5), Inches(0.6))
            _set_text(cb.text_frame, fig["caption"], size_pt=Pt(12))

        # 5) 备注
        if s.get("notes"):
            slide.notes_slide.notes_text_frame.text = s["notes"]

        per_slide.append({"id": s.get("id"), "layout": layout.name, "matched_by": how,
                          "placeholders_used": used})

    os.makedirs(os.path.dirname(os.path.abspath(out_pptx)), exist_ok=True)
    prs.save(out_pptx)
    return {"builder": "python-pptx", "pptx": out_pptx, "slides": len(ir.get("slides") or []),
            "template_source": src, "layouts_available": [l.name for l in prs.slide_layouts],
            "per_slide": per_slide,
            "note": "内容写入模板版式占位符；未命中的版式会回退到空白版式并在 per_slide 中标注"}


def _xml_esc(t):
    return (str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def build_fodp(ir, path):
    """生成 LibreOffice 可直接打开编辑的 .fodp（平面 ODF 演示文稿）。"""
    def para(text):
        return "<text:p>%s</text:p>" % _xml_esc(text)

    pages = []
    for i, s in enumerate(ir.get("slides") or []):
        frames = []
        frames.append(
            '<draw:frame draw:style-name="grTitle" svg:x="1.5cm" svg:y="0.9cm" '
            'svg:width="24cm" svg:height="2cm"><draw:text-box>%s</draw:text-box></draw:frame>'
            % para(s.get("claim", "")))
        body = "".join(para(b.get("text", "")) for b in (s.get("bullets") or []))
        if body:
            frames.append(
                '<draw:frame draw:style-name="grBody" svg:x="1.5cm" svg:y="3.2cm" '
                'svg:width="24cm" svg:height="9cm"><draw:text-box>%s</draw:text-box></draw:frame>' % body)
        fig = s.get("figure") or {}
        if fig.get("caption"):
            frames.append(
                '<draw:frame draw:style-name="grCaption" svg:x="1.5cm" svg:y="12.6cm" '
                'svg:width="24cm" svg:height="1.2cm"><draw:text-box>%s</draw:text-box></draw:frame>'
                % para(fig["caption"]))
        if s.get("notes"):
            frames.append(
                '<draw:frame draw:style-name="grNotes" svg:x="1.5cm" svg:y="14cm" '
                'svg:width="24cm" svg:height="3cm"><draw:text-box>%s</draw:text-box></draw:frame>'
                % para("备注：" + s["notes"]))
        pages.append('<draw:page draw:name="slide%d" draw:style-name="dp1">%s</draw:page>'
                     % (i + 1, "".join(frames)))

    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<office:document '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
        'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
        'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" '
        'office:version="1.2" '
        'office:mimetype="application/vnd.oasis.opendocument.presentation">'
        '<office:automatic-styles>'
        '<style:style style:name="dp1" style:family="drawing-page">'
        '<style:drawing-page-properties presentation:background-visible="true"/>'
        '</style:style>'
        '<style:style style:name="grTitle" style:family="graphic">'
        '<style:graphic-properties draw:fill="none" draw:stroke="none"/>'
        '<style:text-properties fo:font-size="28pt" fo:font-weight="bold"/>'
        '</style:style>'
        '<style:style style:name="grBody" style:family="graphic">'
        '<style:graphic-properties draw:fill="none" draw:stroke="none"/>'
        '<style:text-properties fo:font-size="18pt"/>'
        '</style:style>'
        '<style:style style:name="grCaption" style:family="graphic">'
        '<style:graphic-properties draw:fill="none" draw:stroke="none"/>'
        '<style:text-properties fo:font-size="12pt" fo:color="#666666"/>'
        '</style:style>'
        '<style:style style:name="grNotes" style:family="graphic">'
        '<style:graphic-properties draw:fill="none" draw:stroke="none"/>'
        '<style:text-properties fo:font-size="11pt" fo:color="#555555"/>'
        '</style:style>'
        '</office:automatic-styles>'
        '<office:body><office:presentation>%s</office:presentation></office:body>'
        '</office:document>' % "".join(pages))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path


def build_fallback(ir, outdir):
    """无 python-pptx 时：输出可编辑 .fodp + presentation.md + presentation.html，并尝试转 pptx。"""
    os.makedirs(outdir, exist_ok=True)
    fodp = build_fodp(ir, os.path.join(outdir, "presentation.fodp"))
    md = [f"# {(ir.get('meta') or {}).get('title', 'deck')}", ""]
    html = ["<!doctype html><meta charset='utf-8'><title>deck preview</title>",
            "<style>body{font-family:sans-serif;margin:24px}.slide{border:1px solid #ccc;border-radius:8px;"
            "padding:16px;margin:16px 0;page-break-after:always}h2{margin:0 0 8px}"
            ".notes{color:#555;border-top:1px dashed #ccc;margin-top:12px;padding-top:8px}</style>"]
    for s in (ir.get("slides") or []):
        md.append(f"## {s.get('id')} · {s.get('role')} · {s.get('claim')}")
        for b in (s.get("bullets") or []):
            md.append(f"- {b.get('text')}  `[{((b.get('source') or {}).get('locator'))}]`")
        if s.get("figure"):
            md.append(f"- 图：{s['figure'].get('caption')}（{s['figure'].get('ref')}）")
        md.append(f"> 备注：{s.get('notes', '')}")
        md.append("")
        html.append(f"<section class='slide'><h2>{s.get('claim')}</h2><ul>")
        for b in (s.get("bullets") or []):
            html.append(f"<li>{b.get('text')}</li>")
        html.append("</ul>")
        if s.get("figure"):
            html.append(f"<p><em>{s['figure'].get('caption')}</em></p>")
        html.append(f"<div class='notes'>备注：{s.get('notes','')}</div></section>")
    with open(os.path.join(outdir, "presentation.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    with open(os.path.join(outdir, "presentation.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(html))

    rep = {"builder": "fodp", "pptx": None, "fodp": fodp,
           "files": ["presentation.fodp", "presentation.md", "presentation.html"],
           "note": "未安装 python-pptx：已交付 LibreOffice 可编辑的 presentation.fodp 与预览"}
    soffice = _which("soffice", "libreoffice")
    if soffice:
        try:
            p = subprocess.run([soffice, "--headless", "--convert-to", "pptx", fodp, "--outdir", outdir],
                               capture_output=True, text=True, timeout=300)
            pptx = os.path.join(outdir, "presentation.pptx")
            if os.path.exists(pptx) and os.path.getsize(pptx) > 0:
                rep["builder"] = "fodp+soffice"
                rep["pptx"] = pptx
                rep["files"].append("presentation.pptx")
            else:
                rep["soffice_stderr"] = (p.stderr or "")[:200]
        except Exception as e:
            rep["soffice_error"] = str(e)[:200]
    return rep


def build(ir, outdir, base=None):
    out_pptx = os.path.join(outdir, "presentation.pptx")
    try:
        return build_pptx(ir, out_pptx, base=base)
    except ImportError as e:
        r = build_fallback(ir, outdir)
        r["fallback_reason"] = f"python-pptx 不可用: {str(e)[:120]}"
        return r
    except Exception as e:
        r = build_fallback(ir, outdir)
        r["fallback_reason"] = f"pptx 生成失败: {str(e)[:160]}"
        return r


# ------------------------------------------------------------------ export
def _previews_from_pdf(pdf, outdir, dpi=110):
    """PDF → 逐页 PNG。pdftoppm 优先，其次 PyMuPDF，最后 soffice（仅首页，如实标注）。"""
    out = []
    tried = []
    ppm = _which("pdftoppm")
    if ppm:
        prefix = os.path.join(outdir, "slide")
        try:
            p = subprocess.run([ppm, "-r", str(dpi), "-png", pdf, prefix],
                               capture_output=True, text=True, timeout=300)
            files = sorted(f for f in os.listdir(outdir)
                           if f.startswith("slide") and f.lower().endswith(".png"))
            if p.returncode == 0 and files:
                return [os.path.join(outdir, f) for f in files], tried + [{"tool": "pdftoppm", "status": "ok"}]
            tried.append({"tool": "pdftoppm", "status": "failed", "stderr": (p.stderr or "")[:200]})
        except Exception as e:
            tried.append({"tool": "pdftoppm", "status": "failed", "reason": str(e)[:150]})
    else:
        tried.append({"tool": "pdftoppm", "status": "unavailable", "reason": "not on PATH"})
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            fp = os.path.join(outdir, "slide-%02d.png" % (i + 1))
            pix.save(fp)
            out.append(fp)
        doc.close()
        if out:
            return out, tried + [{"tool": "pymupdf", "status": "ok"}]
        tried.append({"tool": "pymupdf", "status": "failed", "reason": "no pages"})
    except Exception as e:
        tried.append({"tool": "pymupdf", "status": "unavailable", "reason": str(e)[:150]})
    soffice = _which("soffice", "libreoffice")
    if soffice:
        try:
            p = subprocess.run([soffice, "--headless", "--convert-to", "png", pdf, "--outdir", outdir],
                               capture_output=True, text=True, timeout=300)
            cand = [f for f in os.listdir(outdir)
                    if f.lower().endswith(".png") and os.path.splitext(f)[0] == os.path.splitext(os.path.basename(pdf))[0]]
            if p.returncode == 0 and cand:
                return ([os.path.join(outdir, f) for f in cand],
                        tried + [{"tool": "soffice-png", "status": "ok",
                                  "note": "soffice 仅导出首页 PNG，逐页预览需 pdftoppm/PyMuPDF"}])
            tried.append({"tool": "soffice-png", "status": "failed", "stderr": (p.stderr or "")[:200]})
        except Exception as e:
            tried.append({"tool": "soffice-png", "status": "failed", "reason": str(e)[:150]})
    else:
        tried.append({"tool": "soffice-png", "status": "unavailable", "reason": "not on PATH"})
    return out, tried


def export(outdir):
    pptx = os.path.join(outdir, "presentation.pptx")
    fodp = os.path.join(outdir, "presentation.fodp")
    src = pptx if os.path.exists(pptx) else (fodp if os.path.exists(fodp) else None)
    rep = {"status": "unavailable", "source": src, "pdf": None, "previews": [], "attempts": []}
    if not src:
        rep["reason"] = "无 presentation.pptx / presentation.fodp，无法导出 PDF/PNG"
        return rep
    soffice = _which("soffice", "libreoffice")
    pdf = os.path.join(outdir, "presentation.pdf")
    if not soffice:
        rep["attempts"].append({"tool": "soffice", "status": "unavailable", "reason": "not on PATH"})
        rep["note"] = ("未找到 soffice（LibreOffice）：无法导出 PDF/PNG。可复现命令："
                       "soffice --headless --convert-to pdf presentation.pptx --outdir .")
        return rep
    try:
        p = subprocess.run([soffice, "--headless", "--convert-to", "pdf", src, "--outdir", outdir],
                           capture_output=True, text=True, timeout=300)
        if p.returncode == 0 and os.path.exists(pdf) and os.path.getsize(pdf) > 0:
            rep["pdf"] = pdf
            rep["attempts"].append({"tool": "soffice", "status": "ok"})
        else:
            rep["attempts"].append({"tool": "soffice", "status": "failed", "stderr": (p.stderr or "")[:300]})
            rep["status"] = "failed"
            return rep
    except Exception as e:
        rep["attempts"].append({"tool": "soffice", "status": "failed", "reason": str(e)[:200]})
        rep["status"] = "failed"
        return rep
    previews, tried = _previews_from_pdf(pdf, outdir)
    rep["previews"] = previews
    rep["attempts"].extend(tried)
    rep["status"] = "ok" if previews else "partial"
    if not previews:
        rep["note"] = "PDF 已导出，但缺少逐页 PNG 预览（需 pdftoppm 或 PyMuPDF）"
    return rep


# ------------------------------------------------------------------ check
def check(outdir, ir):
    rep = {"pptx": {"exists": os.path.exists(os.path.join(outdir, "presentation.pptx"))}}
    if rep["pptx"]["exists"]:
        try:
            from pptx import Presentation
            from pptx.util import Emu
            prs = Presentation(os.path.join(outdir, "presentation.pptx"))
            rep["pptx"]["slides"] = len(prs.slides)
            notes_ok, overflow, layout_usage = 0, [], []
            for i, sl in enumerate(prs.slides):
                if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip():
                    notes_ok += 1
                layout_usage.append({"slide": i + 1,
                                     "layout": sl.slide_layout.name if sl.slide_layout else None,
                                     "placeholders": len(sl.placeholders),
                                     "shapes": len(sl.shapes)})
                for shp in sl.shapes:
                    if shp.has_text_frame:
                        txt = shp.text_frame.text
                        if shp.width and len(txt) > 0:
                            chars_per_line = max(int(Emu(shp.width).inches * 10), 1)
                            if len(txt) / chars_per_line > 8:
                                overflow.append({"slide": i + 1, "chars": len(txt),
                                                 "box_in": round(Emu(shp.width).inches, 2)})
            rep["pptx"]["slides_with_notes"] = notes_ok
            rep["pptx"]["overflow_risk"] = overflow
            rep["pptx"]["layouts"] = len(prs.slide_layouts)
            rep["pptx"]["has_master"] = len(prs.slide_masters) > 0
            rep["pptx"]["layout_usage"] = layout_usage
            rep["pptx"]["slides_using_placeholders"] = sum(1 for u in layout_usage if u["placeholders"] > 0)
        except Exception as e:
            rep["pptx"]["parse_error"] = str(e)[:160]
    for name in ("presentation.pdf", "presentation.fodp", "presentation.md", "presentation.html"):
        p = os.path.join(outdir, name)
        rep[name] = {"exists": os.path.exists(p), "bytes": os.path.getsize(p) if os.path.exists(p) else 0}
    previews = sorted(f for f in (os.listdir(outdir) if os.path.isdir(outdir) else [])
                      if f.lower().endswith(".png"))
    rep["previews"] = {"count": len(previews), "files": previews[:50]}
    return rep


# ------------------------------------------------------------------ edit
def _replace_shape_text(shape, text):
    """替换形状文本但保留首个 run 的字体/字号/颜色等格式（源保留式编辑）。"""
    tf = shape.text_frame
    if not tf.paragraphs:
        tf.text = text
        return
    p0 = tf.paragraphs[0]
    if p0.runs:
        r0 = p0.runs[0]
        r0.text = text
        for r in p0.runs[1:]:
            r._r.getparent().remove(r._r)
        for p in tf.paragraphs[1:]:
            p._p.getparent().remove(p._p)
    else:
        tf.text = text


def _delete_slide(prs, index):
    xml_slides = prs.slides._sldIdLst
    slides = list(xml_slides)
    rId = slides[index].rId
    prs.part.drop_rel(rId)
    xml_slides.remove(slides[index])


def _move_slide(prs, old_index, new_index):
    xml_slides = prs.slides._sldIdLst
    slides = list(xml_slides)
    el = slides[old_index]
    xml_slides.remove(el)
    xml_slides.insert(new_index, el)


def _find_shape(slide, op):
    if op.get("placeholder") is not None:
        for ph in slide.placeholders:
            if str(ph.placeholder_format.idx) == str(op["placeholder"]):
                return ph
    if op.get("shape"):
        for shp in slide.shapes:
            if shp.name == op["shape"]:
                return shp
    find = op.get("find")
    if find:
        for shp in slide.shapes:
            if shp.has_text_frame and find in shp.text_frame.text:
                return shp
    return None


def edit_deck(src, ops, out_pptx):
    """在既有 pptx 上按 ops 局部改写，未触及的版式/母版/格式原样保留。"""
    from pptx import Presentation

    prs = Presentation(src)
    log, skipped = [], []
    for i, op in enumerate(ops or []):
        kind = op.get("op")
        idx = op.get("slide")
        try:
            if kind == "delete_slide":
                _delete_slide(prs, int(idx) - 1)
                log.append({"op": kind, "slide": idx, "status": "ok"})
                continue
            if kind == "move_slide":
                _move_slide(prs, int(idx) - 1, int(op["to"]) - 1)
                log.append({"op": kind, "slide": idx, "to": op["to"], "status": "ok"})
                continue
            if kind == "add_slide":
                layout, how = _pick_layout(prs, op)
                slide = prs.slides.add_slide(layout)
                title_ph = next((ph for ph in slide.placeholders
                                 if ph.placeholder_format.idx == 0), None)
                if title_ph is not None and title_ph.has_text_frame:
                    _set_text(title_ph.text_frame, op.get("claim", ""))
                else:
                    from pptx.util import Inches, Pt
                    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(12.1), Inches(1.0))
                    _set_text(tb.text_frame, op.get("claim", ""), size_pt=Pt(28), bold=True)
                bullets = op.get("bullets") or []
                if bullets:
                    body_ph = next((ph for ph in slide.placeholders
                                    if ph.placeholder_format.idx == 1 and ph.has_text_frame), None)
                    if body_ph is not None:
                        _set_bullets(body_ph.text_frame, bullets)
                    else:
                        from pptx.util import Inches, Pt
                        bx = slide.shapes.add_textbox(Inches(0.6), Inches(1.6), Inches(12.1), Inches(5.0))
                        _set_bullets(bx.text_frame, bullets, size_pt=Pt(18))
                if op.get("notes"):
                    slide.notes_slide.notes_text_frame.text = op["notes"]
                log.append({"op": kind, "layout": layout.name, "matched_by": how, "status": "ok"})
                continue

            slide = prs.slides[int(idx) - 1]
            if kind in ("set_text", "replace_text"):
                if kind == "set_text":
                    target = _find_shape(slide, op)
                    if target is None or not target.has_text_frame:
                        skipped.append({"op": kind, "slide": idx, "reason": "未找到目标形状"})
                        continue
                    before = target.text_frame.text
                    _replace_shape_text(target, op.get("text", ""))
                    log.append({"op": kind, "slide": idx, "shape": target.name,
                                "before": before, "after": op.get("text", ""), "status": "ok"})
                else:
                    find, repl = op.get("find", ""), op.get("text", "")
                    hits = 0
                    for shp in slide.shapes:
                        if shp.has_text_frame and find in shp.text_frame.text:
                            before = shp.text_frame.text
                            _replace_shape_text(shp, before.replace(find, repl))
                            hits += 1
                            log.append({"op": kind, "slide": idx, "shape": shp.name,
                                        "before": before, "after": shp.text_frame.text, "status": "ok"})
                    if not hits:
                        skipped.append({"op": kind, "slide": idx, "reason": f"未找到文本 {find}"})
            elif kind == "set_notes":
                before = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
                slide.notes_slide.notes_text_frame.text = op.get("text", "")
                log.append({"op": kind, "slide": idx, "before": before, "after": op.get("text", ""),
                            "status": "ok"})
            elif kind == "replace_picture":
                target = _find_shape(slide, op)
                path = op.get("path")
                if target is None or not path or not os.path.exists(path):
                    skipped.append({"op": kind, "slide": idx, "reason": "未找到图片形状或文件不存在"})
                    continue
                left, top, width = target.left, target.top, target.width
                target._element.getparent().remove(target._element)
                slide.shapes.add_picture(path, left, top, width=width)
                log.append({"op": kind, "slide": idx, "path": path, "status": "ok",
                            "note": "按原宽度重新插入，保持新图原始宽高比"})
            else:
                skipped.append({"op": kind, "reason": "不支持的 op"})
        except Exception as e:
            skipped.append({"op": kind, "slide": idx, "reason": str(e)[:160]})

    os.makedirs(os.path.dirname(os.path.abspath(out_pptx)), exist_ok=True)
    prs.save(out_pptx)
    return {"source": src, "edited": out_pptx, "ops_total": len(ops or []),
            "ops_applied": len(log), "ops_skipped": skipped, "log": log,
            "slides_after": len(prs.slides),
            "note": "未触及的版式、母版、主题与格式均原样保留；每次编辑另存新文件以便回退"}


# ------------------------------------------------------------------ diff
def diff(ir_a, ir_b):
    a = {s.get("id"): s for s in (ir_a.get("slides") or [])}
    b = {s.get("id"): s for s in (ir_b.get("slides") or [])}
    out = {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)), "changed": []}
    for sid in sorted(set(a) & set(b)):
        ch = {}
        for k in ("role", "claim", "notes", "layout"):
            if a[sid].get(k) != b[sid].get(k):
                ch[k] = {"before": a[sid].get(k), "after": b[sid].get(k)}
        if [x.get("text") for x in (a[sid].get("bullets") or [])] != [x.get("text") for x in (b[sid].get("bullets") or [])]:
            ch["bullets"] = {"before": [x.get("text") for x in (a[sid].get("bullets") or [])],
                             "after": [x.get("text") for x in (b[sid].get("bullets") or [])]}
        if a[sid].get("figure") != b[sid].get("figure"):
            ch["figure"] = {"before": a[sid].get("figure"), "after": b[sid].get("figure")}
        if ch:
            out["changed"].append({"id": sid, "fields": ch})
    return out



def records(ir, outdir, profile):
    """按平台 execution-contract 生成 plan / claim-source / time / change 四份记录。"""
    slides = ir.get("slides") or []
    meta = ir.get("meta") or {}
    plan = {"case_id": ir.get("case_id"), "profile": profile, "slide_count": len(slides),
            "slides": [{"index": i + 1, "id": s.get("id"), "role": s.get("role"),
                        "layout": s.get("layout"), "claim": s.get("claim"),
                        "bullets": len(s.get("bullets") or []),
                        "figure": (s.get("figure") or {}).get("ref")}
                       for i, s in enumerate(slides)]}
    claims = []
    for i, s in enumerate(slides):
        sid = s.get("id") or ("S%d" % (i + 1))
        if s.get("claim"):
            claims.append({"slide": sid, "kind": "claim", "text": s["claim"], "source": s.get("source")})
        for b in (s.get("bullets") or []):
            if isinstance(b, dict):
                claims.append({"slide": sid, "kind": "bullet", "text": b.get("text"), "source": b.get("source")})
            else:
                claims.append({"slide": sid, "kind": "bullet", "text": str(b), "source": None})
    missing = [c for c in claims if not c.get("source")]
    claim_rec = {"total": len(claims), "with_source": len(claims) - len(missing),
                 "missing_source": [c.get("text") for c in missing][:50], "claims": claims}
    est = None
    vp = os.path.join(outdir, "validation_report.json")
    if os.path.exists(vp):
        try:
            est = load_json(vp).get("estimated_speaking_min")
        except Exception:
            est = None
    time_rec = {"target_min": meta.get("duration_min"), "estimated_speaking_min": est,
                "notes_chars": sum(len(s.get("notes") or "") for s in slides),
                "note": "estimated_speaking_min 取自 validation_report.json；与 target_min 偏差超过 20% 需调整页数或备注"}
    change_rec = {"edits": [], "skipped": [], "note": "未执行 edit；如已执行，records 会自动汇总 edit_report.json"}
    ep = os.path.join(outdir, "edit_report.json")
    if os.path.exists(ep):
        try:
            e = load_json(ep)
            change_rec = {"edits": e.get("ops_applied") or [], "skipped": e.get("ops_skipped") or [],
                          "source": "edit_report.json"}
        except Exception:
            pass
    for name, obj in (("plan_record.json", plan), ("claim_source_record.json", claim_rec),
                      ("time_record.json", time_rec), ("change_record.json", change_rec)):
        save_json(obj, os.path.join(outdir, name))
    return {"slides": len(slides), "claims": len(claims), "missing_source": len(missing)}


def main():
    ap = argparse.ArgumentParser(description="deckkit: 学术 PPT 校验/构建/导出/检查/源保留式编辑/版本比对")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "build", "export", "check", "all", "diff", "edit", "records"):
        p = sub.add_parser(name)
        if name == "edit":
            p.add_argument("--src", required=True, help="起始演示文稿（pptx）")
            p.add_argument("--ops", required=True, help="编辑操作 JSON")
            p.add_argument("--out", required=True, help="另存的 pptx 路径")
            p.add_argument("--outdir", default="output")
            continue
        p.add_argument("--ir", required=True)
        p.add_argument("--outdir", default="output")
        p.add_argument("--profile", default="paper", choices=PROFILES)
        if name == "diff":
            p.add_argument("--ir-b", required=True)
        if name in ("build", "all"):
            p.add_argument("--base", default=None, help="可选：作为起始演示文稿的既有 pptx")
    a = ap.parse_args()

    if a.cmd == "edit":
        ops = load_json(a.ops)
        if isinstance(ops, dict):
            ops = ops.get("ops") or []
        r = edit_deck(a.src, ops, a.out)
        save_json(r, os.path.join(a.outdir, "edit_report.json"))
        print(json.dumps({"stage": "edit", "applied": r["ops_applied"],
                          "skipped": len(r["ops_skipped"]), "out": r["edited"]}, ensure_ascii=False))
        return

    ir = load_json(a.ir)
    outdir = a.outdir

    if a.cmd == "diff":
        d = diff(ir, load_json(a.ir_b))
        save_json(d, os.path.join(outdir, "version_diff.json"))
        print(json.dumps({"stage": "diff", "added": len(d["added"]), "removed": len(d["removed"]),
                          "changed": len(d["changed"])}, ensure_ascii=False))
        return
    if a.cmd in ("validate", "all"):
        rep, ok = validate(ir, a.profile)
        save_json(rep, os.path.join(outdir, "validation_report.json"))
        print(json.dumps({"stage": "validate", "profile": a.profile, "ok": ok,
                          "errors": len(rep["errors"]), "warnings": len(rep["warnings"]),
                          "est_min": rep["estimated_speaking_min"]}, ensure_ascii=False))
        if not ok:
            print(json.dumps(rep["errors"], ensure_ascii=False, indent=1))
            sys.exit(2)
    if a.cmd in ("build", "all"):
        r = build(ir, outdir, base=getattr(a, "base", None))
        save_json(r, os.path.join(outdir, "build_report.json"))
        print(json.dumps({"stage": "build", "builder": r.get("builder"),
                          "pptx": bool(r.get("pptx")), "fodp": bool(r.get("fodp"))}, ensure_ascii=False))
    if a.cmd in ("export", "all"):
        r = export(outdir)
        save_json(r, os.path.join(outdir, "export_report.json"))
        print(json.dumps({"stage": "export", "status": r["status"],
                          "pdf": bool(r.get("pdf")), "previews": len(r.get("previews") or [])},
                         ensure_ascii=False))
    if a.cmd in ("records", "all"):
        rr = records(ir, outdir, a.profile)
        print(json.dumps({"stage": "records", **rr}, ensure_ascii=False))
    if a.cmd in ("check", "all"):
        c = check(outdir, ir)
        save_json(c, os.path.join(outdir, "check_report.json"))
        print(json.dumps({"stage": "check", "pptx": c["pptx"].get("exists"),
                          "slides": c["pptx"].get("slides"),
                          "previews": c["previews"]["count"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
