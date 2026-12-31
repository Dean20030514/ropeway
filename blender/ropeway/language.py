# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The language of what Blender's interface shows (root plan item 79).

Every text is English in the code, and stays English for the AI tools, the console and the answers to Daz Studio. Two
kinds of text become Simplified Chinese when Blender's interface is:

- names, descriptions and fixed labels: the TRANSLATIONS tables of the modules (`{English: Chinese}`), which `register`
  gives to Blender: Blender looks them up itself;
- messages, most of them put together from names and numbers: MESSAGES, by their sentence. `ui` (reports and labels) and
  `draw_text` (labels that may need several lines) look them up as they are shown.

No `bpy` when this module is imported: `tests/test_language.py` checks both outside Blender, and
`tests/blender/test_language_synth.py` what Blender looks up. Where Blender has a translation of its own (Pose, Motion,
Start), it wins.
"""

import functools
import re

# What Blender calls its Simplified Chinese: chosen by hand, and as "Automatic" makes it on a Chinese Windows
LOCALES = ("zh_HANS", "zh_Hans")


def some(names, limit=6):
    """`names` for a sentence: the first `limit`, then how many more there are."""
    names = list(names)
    more = len(names) - limit
    return ", ".join(names[:limit]) + (f" and {more} more" if more > 0 else "")


# ---------------------------------------------------------------- shown by Blender

def register(package, *tables):
    """Give Blender the modules' `{English: Chinese}` tables. A button's text and an operator's name are looked up in
    the context "Operator", everything else in "*", and neither falls back on the other: every text goes into both."""
    import bpy
    strings = {(context, english): chinese_ for table in tables for english, chinese_ in table.items()
               for context in ("*", "Operator")}
    bpy.app.translations.register(package, dict.fromkeys(LOCALES, strings))


def is_chinese():
    """Whether Blender's interface is in Simplified Chinese."""
    import bpy
    return bpy.context.preferences.view.use_translate_interface and bpy.app.translations.locale in LOCALES


def ui(text):
    """A message as the interface shows it."""
    return chinese(text) if is_chinese() else text


# one Chinese character may start a line, but not the punctuation after it; other text only after a space
_TOKENS = re.compile(r"(?:[\u2e80-\u9fff\uff00-\uffef]|[^\s\u2e80-\u9fff\uff00-\uffef]+)[，。；：、）”！？]*\s*|\s+")


def wrap(text, fits):
    """`text` in lines that `fits(line)` accepts; a word too long for a line of its own stays whole."""
    lines, line = [], ""
    for token in _TOKENS.findall(text):
        if line and not fits(line + token.rstrip()):
            lines.append(line.rstrip())
            line = ""
        line += token
    return [*lines, line.rstrip()] if line.strip() else lines


def draw_text(layout, context, text, icon="NONE", beside=0):
    """A label for a message, in as many lines as the region's width needs. `beside`: the width of what is next to it."""
    text = ui(text)
    if hasattr(layout, "label_multiline"):  # Blender 5.3
        layout.label_multiline(text=text, icon=icon, translate=False)
        return
    import blf
    prefs = context.preferences
    scale = prefs.system.ui_scale
    blf.size(0, prefs.ui_styles[0].widget.points * scale)
    room = context.region.width - (56 + beside + (32 if icon != "NONE" else 0)) * scale  # margins, the tabs, the icon
    col = layout.column(align=True)
    for k, line in enumerate(wrap(text, lambda s: blf.dimensions(0, s)[0] <= room)):
        col.label(text=line, icon=icon if k == 0 or icon == "NONE" else "BLANK1", translate=False)


# ---------------------------------------------------------------- the messages

MOST_JOINTS = 100  # a text with more is not put together from ours, and trying each would take minutes


@functools.lru_cache(maxsize=512)
def chinese(text):
    """`text` in Chinese: the sentence of MESSAGES it was made from, filled in again; two messages joined by "; " or
    ". ", or one after the name of what it is about, each on its own. Text no sentence fits stays as it is (what Python
    or Windows says of an error, most often)."""
    found = _fill(text)
    if found is not None:
        return found
    if sum(text.count(joint) for joint in ("; ", ". ", ": ")) > MOST_JOINTS:
        return text
    for joint, joined in (("; ", "；"), (". ", "。")):
        for at in _places(text, joint):
            first = _fill(text[:at])
            if first is not None:
                return first.rstrip("。") + joined + chinese(text[at + len(joint):])
    for at in _places(text, ": "):
        rest = chinese(text[at + 2:])
        if rest != text[at + 2:]:
            return f"{text[:at]}：{rest}"
    for joint, joined in (("; ", "；"), (". ", "。")):
        for at in _places(text, joint):
            rest = _fill(text[at + len(joint):])
            if rest is not None:
                return text[:at] + joined + rest
    return text


def _places(text, joint):
    return [m.start() for m in re.finditer(re.escape(joint), text)]


# what the marks of a sentence stand for, and how each is filled in again
_NUMBER = r"([-+]?[\d.,]+(?:e[-+]?\d+)?)"
_MORE = re.compile(r"^(.*) and (\d+) more$", re.DOTALL)  # `some`
_LIST = re.compile(r", (?![^()]*\))")  # commas inside brackets belong to one entry
_MARKS = {
    # a name, a path, another program's words: never across "; ", which joins two messages
    "{}": (r"((?:(?!; ).)+?)", lambda s: _MORE.sub(r"\1 和另外 \2 个", s)),
    "{#}": (_NUMBER, str),
    "{*}": (r"(.+?)", lambda s: chinese(s)),  # another message
    "{,}": (r"(.+?)", lambda s: "、".join(chinese(part) for part in _LIST.split(s))),  # messages in a list
}
_MARK = re.compile(r"\{[#*,]?\}")


@functools.cache
def _sentences():
    """(its own words between the marks, pattern, fills, Chinese) of each message with marks: first those that add
    something after another message (`{*}; {} made again`), then the one with the most words of its own."""
    out = []
    for english, chinese_ in MESSAGES.items():
        marks = _MARK.findall(english)
        if marks:
            words = _MARK.split(english)
            parts = [re.escape(p) for p in words]
            pattern = parts[0] + "".join(_MARKS[m][0] + p for m, p in zip(marks, parts[1:]))
            order = (not re.fullmatch(r"\{\*\}.*[^}]", english), -len("".join(words)))
            out.append((order, words, re.compile(pattern, re.DOTALL), [_MARKS[m][1] for m in marks], chinese_))
    return [entry[1:] for entry in sorted(out, key=lambda e: e[0])]


@functools.lru_cache(maxsize=4096)
def _fill(text):
    """The Chinese of a text that is one whole message, else None."""
    if text in MESSAGES:
        return MESSAGES[text]
    for words, pattern, fills, chinese_ in _sentences():
        if not (text.startswith(words[0]) and text.endswith(words[-1]) and all(w in text for w in words)):
            continue  # most sentences: looking for their words is much faster than the pattern
        m = pattern.fullmatch(text)
        if m:
            return chinese_.format(*(fill(s) for fill, s in zip(fills, m.groups())))
    return None


# Each message: `{}` a name or other text that stays as it is, `{#}` a number, `{*}` another message, `{,}` a list of
# messages; the Chinese has them as {0}, {1}, ... Messages of the compiled module (crates/dbb-format) and of Daz Studio's
# side (daz/scripts) that the interface shows are here too.
MESSAGES = {
    # ---- the sidebar and the operators (daz.py)
    "Imported {*} in {#} s": "已导入{0}，用时 {1} 秒",
    "Posed {*} in {#} s": "已给{0}摆好姿势，用时 {1} 秒",
    "Added sliders to {*} in {#} s": "已给{0}补上滑块，用时 {1} 秒",
    "Updated the shape of {*} in {#} s": "已更新{0}的体形，用时 {1} 秒",
    "Updated {#} materials of {*} in {#} s": "已更新{1}的 {0} 个材质，用时 {2} 秒",
    "Updated the shape and {#} materials of {*} in {#} s": "已更新{1}的体形和 {0} 个材质，用时 {2} 秒",
    "{#} objects": " {0} 个物体",
    "{#} cameras": " {0} 台相机",
    "{#} lights": " {0} 盏灯",
    "{#} objects and {#} cameras": " {0} 个物体、{1} 台相机",
    "{#} objects and {#} lights": " {0} 个物体、{1} 盏灯",
    "{#} cameras and {#} lights": " {0} 台相机、{1} 盏灯",
    "{#} objects and {#} cameras and {#} lights": " {0} 个物体、{1} 台相机、{2} 盏灯",
    "{*} with {,}": "{0}（{1}）",
    "{#} groups": "{0} 个群组",
    "{#} instances of {}": "{1} 的实例 {0} 个",
    "instances of {#} others": "另外 {0} 种实例",
    "{#} warnings": "{0} 条警告",
    "{#} notes": "{0} 条说明",
    "{#} warnings, {#} notes": "{0} 条警告，{1} 条说明",
    "Not listening": "没有在接收",
    "Not listening: {*}": "没有在接收：{0}",
    "cannot write the mailbox presence: {*}": "写不了信箱文件夹：{0}",
    "Versions differ (Daz Studio {}, Blender {}): close both programs, run ropeway.exe of the newer package and choose 1":
        "两端版本不同（DAZ Studio 是 {0}，Blender 是 {1}）：请关掉两个程序，双击较新的发布包里的 ropeway.exe，选 1",
    "Select what to send: a figure from Daz Studio, a mesh or a camera": "请先选中要发送的：从 DAZ Studio 来的人物、网格或相机",
    "Select a figure from Daz Studio": "请先选中从 DAZ Studio 来的人物",
    "{} cannot go to Daz Studio: select a figure from there, a mesh or a camera":
        "{0} 发不到 DAZ Studio：请选中从那里来的人物、网格或相机",
    "{} is no figure from Daz Studio: select one": "{0} 不是从 DAZ Studio 来的人物：请选中一个",
    # what Python says when a file cannot be read or written
    "[Errno {#}] No such file or directory: {}": "找不到文件或文件夹 {1}",
    "FileNotFoundError: [Errno {#}] No such file or directory: {}": "找不到文件或文件夹 {1}",
    "[Errno {#}] Permission denied: {}": "没有权限，或文件正被别的程序使用：{1}",
    "PermissionError: [Errno {#}] Permission denied: {}": "没有权限，或文件正被别的程序使用：{1}",
    "[Errno {#}] No space left on device": "磁盘空间不够",
    "OSError: [Errno {#}] No space left on device": "磁盘空间不够",
    "Shape key {} is Daz's own morph: not sent": "形态键 {0} 是 DAZ 自带的形变，不发送",
    "Shape key {} moves no vertex: not sent": "形态键 {0} 没有移动任何顶点，不发送",
    "Not sent, as they are muted: {}": "静音的没有发送：{0}",
    "Not sent: {}": "没有发送：{0}",
    "For {}": "给 {0}",
    "No figure from Daz Studio is in this scene: send it as a prop": "这个场景里没有从 DAZ Studio 来的人物：请作为道具发送",
    "Choose a Daz content directory: what is sent is saved in it": "请选一个 DAZ 内容目录，送过去的东西存在里面",
    "This folder does not exist": "这个文件夹不存在",
    "This folder cannot be made: choose another one": "没法建立这个文件夹：请换一个",
    "Wrote {,}. In Daz: Load from Blender, then pick {}": "已写出{0}。在 DAZ 里运行 Load from Blender，选 {1}",
    "Wrote {,}, but could not send it ({}). In Daz: Load from Blender, then pick {}":
        "已写出{0}，但发送不出去（{1}）。在 DAZ 里运行 Load from Blender，选 {2}",
    "Wrote {,}. {*}": "已写出{0}。{1}",
    "Only this frame went; for the animation: Send with Options... > Animation":
        "只送了当前这一帧；要把动画一起送：带选项发送... > 动画",
    "{*} into {}": "{0}（存到 {1}）",
    "morph {}": "形变 {0}",
    "pose {}": "姿势 {0}",
    "displacement map {}": "置换贴图 {0}",
    "clothing {}": "服装 {0}",
    "shape {}": "体形 {0}",
    "camera {}": "相机 {0}",
    "Sent to Daz Studio; the Ropeway tab in the sidebar shows its answer":
        "已发给 DAZ Studio；它的回复会显示在侧栏的 Ropeway 标签里",
    "Saves into {}": "存到 {0}",
    "No Daz content directory yet: Send to Daz asks": "还没有 DAZ 内容目录：发送到 DAZ 时会问",
    "... and {#} more (in the system console)": "……还有 {0} 条（在系统控制台里）",
    "{}: shape applied, {#} bones and {#} meshes at the new rest shape":
        "{0}：体形已应用，{1} 根骨骼和 {2} 个网格换成新的静止体形",
    "{*}; {} made again": "{0}；{1} 已重新生成",
    "{}: {#} ARKit names keyed from {#} rows, frames {#} to {#}":
        "{0}：{1} 个 ARKit 名字已按 {2} 行录制打好关键帧，第 {3} 到 {4} 帧",
    "{*}; head on {}": "{0}；头部转动写在 {1} 上",
    "{}: {#} frames, {#} fps": "{0}：收到 {1} 帧，{2} 帧/秒",
    "Stop Recording ({#})": "停止录制（{0}）",
    "Shape locked: {} was made at this shape": "体形已锁定：{0} 是按这个体形生成的",
    "{}: controls at the old joints until the shape is applied": "{0}：应用体形之前，控制器停在旧关节",
    "Rigify was off: enabled it (Edit > Preferences > Add-ons)": "Rigify 原来没有启用，已经启用（编辑 > 偏好设置 > 插件）",
    "{}: {#} Daz bones follow it; IK Stretch starts off (stretched limbs deform differently in Daz)":
        "{0}：{1} 根 DAZ 骨骼跟着它动；IK 拉伸默认关闭（拉长的四肢在 DAZ 里变形不同）",
    "{}: frames {#}-{#}, {#} controls keyed, {#} limbs left at FK, their IK controls aligned at the joints":
        "{0}：第 {1} 到 {2} 帧，{3} 个控制器已打关键帧，{4} 条肢体留在 FK，IK 控制器已在关节处对齐",
    "{}: in the figure's pose, the limbs at FK": "{0}：已摆成人物当前的姿势，四肢在 FK",
    "{}: not in the figure's pose ({*})": "{0}：没能摆成人物当前的姿势（{1}）",
    "not matched: {}; set them in the sidebar (Ropeway > Motion)": "没有对上：{0}；请在侧栏里设置（Ropeway > 运动）",
    "unknown names": "骨骼名字认不出来源",
    "DAZ-style BVH": "DAZ 式 BVH",
    "{} ({*}): {#} bones matched to {}, {#} not; Ropeway > Motion > Apply Motion keys them":
        "{0}（{1}）：{2} 根骨骼对上了 {3}，{4} 根没有；点 Ropeway > 运动 > 套用动作 打关键帧",
    "{}: {#} bones keyed in {#} s, frames {#}-{#}, hips scaled {#}":
        "{0}：{1} 根骨骼已打关键帧，用时 {2} 秒，第 {3} 到 {4} 帧，髋部位移缩放 {5}",
    "{*}; the Rigify rig took them ({#} controls)": "{0}；已转到 Rigify 控制骨架（{1} 个控制器）",
    "Onto {}": "套用到 {0}",
    "All Bones ({#} of {#} matched)": "所有骨骼（{1} 根里对上 {0} 根）",

    # ---- one-click send (link.py)
    "Blender posed {*}: {}": "Blender 已给{0}摆好姿势：{1}",
    "Blender added sliders to {*}: {}": "Blender 已给{0}补上滑块：{1}",
    "Blender updated the shape of {}": "Blender 已更新体形：{0}",
    "Blender updated {#} materials of {}": "Blender 已更新 {0} 个材质：{1}",
    "Blender updated the shape and {#} materials of {}": "Blender 已更新体形和 {0} 个材质：{1}",
    "Blender imported {*}: {}": "Blender 已导入{0}：{1}",
    "{#} cameras and lights sent before gave way to these": "{0} 个以前发来的相机和灯光已换成这次的",
    "the new file's own {,} hidden, unchanged": "新建文件自带、没动过的 {0} 已藏起来（没有删）",
    "lights sent before that are not in this package still shine: {,}": "以前发来、这个包里没有的灯光还亮着：{0}",
    ("Daz Studio's lights look right in Cycles only: how they fade, light profiles and spot lights with a shape"):
        "DAZ 的灯光只有在 Cycles 里才对：光的衰减、IES 光域网、有形状的聚光灯",
    "Blender could not import it: {*}": "Blender 导入不了：{0}",
    "Sent from Daz Studio at {}, not imported yet: {}": "DAZ Studio 在 {0} 发来，还没有导入：{1}",
    "The package from Daz Studio is gone: send it again": "DAZ Studio 发来的交换包已经不在了：请重新发送",
    "Waiting for Daz Studio to load it": "等 DAZ Studio 载入",
    "Daz Studio is not listening: open the scene there and run Load from Blender, it offers this package":
        "DAZ Studio 没有在接收：在 DAZ 里打开场景，再运行 Load from Blender，它会提供这个包",
    "Daz Studio was closed before it loaded the package: open the scene there and run Load from Blender, it offers this "
    "package":
        "DAZ Studio 还没载入这个包就关了：在 DAZ 里打开场景，再运行 Load from Blender，它会提供这个包",
    "Daz Studio did not take the package within {#} s (busy?); it loads it when it can, or run Load from Blender":
        "DAZ Studio 在 {0} 秒内没有接手（可能正忙）；它空下来会载入，也可以在 DAZ 里运行 Load from Blender",
    "Daz Studio took the package but has not answered yet": "DAZ Studio 已接手，还没有回复",
    "nobody loaded it in Daz Studio within a day: send it again": "一天之内没有在 DAZ Studio 里载入它：请重新发送",
    "Send to Daz: {*}": "发送到 DAZ：{0}",
    "cannot read Daz Studio's answer: {}": "读不了 DAZ Studio 的回复：{0}",

    # ---- what a failed import left (rollback.py)
    "nothing was changed": "什么都没有改动",
    "could not put back: {*}": "没能还原：{0}",
    "new data-blocks and the scene settings were put back, but the figures it updates may be partly changed":
        "新建的数据块和场景设置已还原，但要更新的人物可能改了一部分",

    # ---- the extension itself (__init__.py)
    "Ropeway could not load": "Ropeway 没能载入",
    "Ropeway's compiled module (dbb_format) did not load: {}. It is built for 64-bit Windows and Linux (this is {}); on "
    "Windows, Smart App Control or an antivirus may block it: double-click ropeway.exe and choose 3, which says what is "
    "wrong.":
        "Ropeway 的编译模块（dbb_format）没能载入：{0}。它只支持 64 位 Windows 和 Linux（这里是 {1}）。在 Windows 上，"
        "可能是智能应用控制或杀毒软件拦住了它：双击 ropeway.exe 选 3，它会说明哪里不对。",
    "Restart Blender to finish updating Ropeway": "重启 Blender 以完成 Ropeway 的更新",

    # ---- importing (importer.py, animation.py, hair.py, cameras.py)
    "{}: not a daz_to_blender package": "{0}：不是 DAZ 发给 Blender 的交换包",
    "{}: {#} UV sets, Blender keeps {#}; left out: {}": "{0}：有 {1} 套 UV，Blender 只能保留 {2} 套；没有导入：{3}",
    "{}: UV set {} left out (Blender could not add a UV map)": "{0}：UV 组 {1} 没有导入（Blender 加不了 UV 贴图）",
    "{}: shell target {} not imported; shell not drawn": "{0}：外壳所在的物体 {1} 没有导入，外壳不显示",
    "{}: {#} ARKit names have no slider (send their groups from Daz to use them): {}":
        "{0}：{1} 个 ARKit 名字没有滑块（要用的话从 DAZ 发送它们所在的滑块组）：{2}",
    "{}: {#} ARKit names have no counterpart on this figure: {}": "{0}：这代人物没有 {1} 个 ARKit 名字对应的控制项：{2}",
    ("{}: its {#} ARKit names move the figure's own face controls, which only come close to ARKit's shapes, and a "
     "control for both sides moves both"):
        "{0}：{1} 个 ARKit 名字用的是人物自己的面部控制项，和 ARKit 的形状只是接近；分不出左右的控制项两边一起动",
    "{}: control {}: {*}": "{0}：控制项 {1}：{2}",
    "{}: controls not driven: {*}": "{0}：控制项没有生效：{1}",
    "{}: controls not evaluated: {*}": "{0}：控制项算不出来：{1}",
    "{}: imported on its own, not attached ({*})": "{0}：单独导入，没有接到人物上（{1}）",
    "{}: {#} control inputs read bones of {}; they stay at rest": "{0}：{1} 个控制项的输入来自 {2} 的骨骼，按静止时的值计算",
    "{}: its own bones ({}) follow the Daz bones; the Rigify rig {} has no controls for them":
        "{0}：它自己的骨骼（{1}）跟着 DAZ 骨骼动；Rigify 控制骨架 {2} 没有它们的控制器",
    "the Daz pose is applied: the animation starts from it": "已套用 DAZ 姿势：动画从这个姿势开始",
    "{}: blended skinning approximated with dual quaternions": "{0}：混合蒙皮用双四元数近似",
    "{}: HD shape not used ({*}); subdivided without its detail": "{0}：没有用上 HD 形状（{1}）；只细分，没有 HD 细节",
    "{}: HD shape off by up to {#} cm": "{0}：HD 形状最多偏差 {1} 厘米",
    "{}: {} has no shape key to follow for {}": "{0}：{1} 没有可跟随的形态键：{2}",
    "{} has no slider {}: send {} again with the same slider groups": "{0} 没有滑块 {1}：请按同样的滑块组重新发送 {2}",
    "{}: animated slider {} not imported": "{0}：动画滑块 {1} 没有导入",
    "{}: rotates by axis and angle; its animated rotation is keyed as a quaternion":
        "{0}：用轴角旋转，动画旋转按四元数打关键帧",
    "{}: {}'s animated translation is lost where Daz drives another of its axes":
        "{0}：{1} 的位移动画在 DAZ 驱动它其他轴的地方丢失",
    "{}: simulation cache not played (a geograft is drawn as part of its target)":
        "{0}：不播放模拟缓存（几何嫁接体算作它所在人物的一部分）",
    "{}: simulation cache not played ({#} points for {#} vertices)": "{0}：不播放模拟缓存（缓存 {1} 个点，网格 {2} 个顶点）",
    "the simulated shape is left out: it belongs to the Daz pose, which is not applied":
        "没有带上模拟出来的形状：它是 DAZ 那个姿势的，而这次没有套用 DAZ 姿势",
    "{}: the simulated shape is left out: {} stands in another pose than in Daz Studio (send its pose, then the "
    "clothing again)": "{0}：没有用上模拟出的形状：{1} 现在的姿势和 DAZ Studio 里的不一样（请先发送姿势，再重新发送服装）",
    "{} is scaled to 0 in Daz Studio, so the pose cannot be taken over": "{0} 在 DAZ Studio 里缩放为 0，姿势没法带过来",
    "{}: still in the simulated shape sent before, which does not follow the figure: {}":
        "{0}：下面这些还是之前发来的模拟形状，不跟着人物动：{1}",
    "{}: not kept out of {}, which is kept out of it": "{0}：没有让它避开 {1}，因为 {1} 已经在避开它",
    "{}: animated slider parts not worked out: {*}": "{0}：动画滑块带动的部分算不出来：{1}",
    "{}: {} does not inherit its parent's scale, which is not the same on every axis: approximated":
        "{0}：{1} 不继承上级骨骼的缩放，而上级各轴缩放不同：按近似处理",
    "{}: surface {} not imported; the strands stay where they are": "{0}：发根所在的表面 {1} 没有导入，发丝留在原处",
    "{}: surface {} has other vertices than its mesh; strands not bound":
        "{0}：发根所在的表面 {1} 和它的网格顶点不一致，发丝没有绑定",
    "{}: parented to {}, which has no bone {}": "{0}：父级是 {1}，但它没有骨骼 {2}",

    # why a follower was not attached, or a figure to update not found
    "no bone {}": "没有骨骼 {0}",
    "joint {} moved": "关节 {0} 的位置不同",
    "another rest shape": "静止体形不同",
    "{} in this scene is deformed by the Rigify rig {}, not by its Daz bones (a Rigify rig not made by Ropeway)":
        "场景里的 {0} 由 Rigify 骨架 {1} 带动，不是由它的 DAZ 骨骼带动（不是 Ropeway 生成的 Rigify 骨架）",
    "no {} from Daz Studio in this scene": "场景里没有从 DAZ Studio 导入的 {0}",
    "{} in this scene has another shape ({*}): its shape was applied in Blender, which Daz Studio does not have, or sent "
    "to Daz Studio without being applied in Blender":
        "场景里的 {0} 体形不同（{1}）：在 Blender 里应用过体形而 DAZ Studio 没有，或者体形发到了 DAZ Studio 而 Blender 里没有应用",
    "{} in this scene has another shape ({*}): changed in Daz Studio since, or exported with other morphs":
        "场景里的 {0} 体形不同（{1}）：之后在 DAZ Studio 里改过，或者导出时带的形变不同",
    "{#} figures {} fit: select the one to attach to": "有 {0} 个 {1} 都符合：请选中要接到的那一个",
    "{} is hidden and {} brings bones of its own": "{0} 被隐藏了，而 {1} 自带骨骼要加进去",
    "sliders move bones of {}'s own": "滑块会移动 {0} 自己的骨骼",
    "modifiers {} come before it": "前面有别的修改器：{0}",
    "strands are bound to it": "有发丝绑在它上面",
    "expression cut to {#} characters": "表达式被截到 {0} 个字符",
    "not a simple expression": "不是简单表达式",

    # ---- updates of figures in the scene (update.py, sliders.rs)
    "{*}. Send the whole figure from Daz Studio first": "{0}。请先从 DAZ Studio 发送整个人物",
    "{}: the package updates {} twice": "{0}：交换包里有两份对 {1} 的更新",
    "{}: an older version of Ropeway imported it, and this one can neither update it nor send it back: send the whole "
    "figure from Daz Studio again, as a new one":
        "{0}：这个人物是旧版 Ropeway 导入的，现在的版本不能更新它，也不能把它发回去：请从 DAZ Studio 重新发送整个人物，当作新的导入",
    "{*}; nothing changed. Send the whole figure from Daz Studio": "{0}；什么都没有改动。请从 DAZ Studio 发送整个人物",
    "{}: new sliders need helper bones on {}, which is hidden or cannot be selected; show it and send again":
        "{0}：新滑块要在 {1} 上加辅助骨骼，但它被隐藏或不能选中；请让它显示出来再发送",
    "{}: the action {} is set aside (kept) so that what Daz Studio sent shows":
        "{0}：动作 {1} 已取下（仍保留），这样才看得到 DAZ Studio 发来的内容",
    "{}: {#} sliders not in {}, left out: {}": "{0}：{1} 个滑块在 {2} 里没有，已略过：{3}",
    "{}: {#} bones not in {}, left out: {}": "{0}：{1} 根骨骼在 {2} 里没有，已略过：{3}",
    "{}: {#} bones of clothing have other joint centres in {}, left out (send the clothing whole again): {}":
        "{0}：服装的 {1} 根骨骼在 {2} 里关节位置不同，已略过（请整个重新发送服装）：{3}",
    "{}: not on {} in this scene, left out (send it whole)": "{0}：场景里的 {1} 身上没有它，已略过（请整个发送它）",
    "{}: the pose is on the Daz bones, not on the Rigify controls ({*})": "{0}：姿势在 DAZ 骨骼上，不在 Rigify 控制器上（{1}）",
    "{}: the slider {} is not one of {}'s": "{0}：滑块 {1} 不是 {2} 的滑块",
    "{}: {} reads the bone {}, which {} does not have": "{0}：{1} 要读骨骼 {2}，而 {3} 没有这根骨骼",
    "{}: {} has no bone {}": "{0}：{1} 没有骨骼 {2}",
    "{}: no control {}": "{0}：没有控制项 {1}",
    "{}: no control {} for {}": "{0}：没有 {2} 要用的控制项 {1}",

    # ---- figures sent again in another shape (resend.py)
    "the package has no figure to update: clothing goes with its figure": "包里没有要更新的人物：服装要和它的人物一起发送",
    "the package has {#} figures {} and this scene only one to update: send one at a time":
        "包里有 {0} 个 {1}，场景里要更新的只有一个：请一次发送一个",
    "{*}, so there is nothing to update: send the whole figure": "{0}，所以没有可更新的：请发送整个人物",
    "{#} figures {} are in this scene: select the one to update": "场景里有 {0} 个 {1}：请选中要更新的那一个",
    "{} is linked from another file": "{0} 是从别的文件链接来的",
    "another object uses the same data as {} or {}: make it single-user first":
        "还有别的物体和 {0} 或 {1} 共用同一份数据：请先让它成为独立用户",
    "another object uses the mesh of {}: make it single-user first":
        "还有别的物体和 {0} 共用同一份网格：请先让它成为独立用户",
    "the package lacks its sliders {}: tick the same groups in Daz Studio":
        "包里缺少它的滑块 {0}：请在 DAZ Studio 里勾选同样的滑块组",
    "{}: not updated ({*})": "{0}：没有更新（{1}）",
    "it is not on the figure in this scene, or has another mesh": "场景里的人物身上没有它，或者它的网格不同",
    "{} has {#} vertices, its Daz mesh {#}": "{0} 有 {1} 个顶点，它的 DAZ 网格有 {2} 个",
    "the faces or the vertex order of {} are not those of its Daz mesh": "{0} 的面或顶点顺序和它的 DAZ 网格不一样",
    "its bones are not those of {}: {}": "它的骨骼和 {0} 的不一样：{1}",
    "bones have other axes, parents or rotation orders in Daz Studio now: {}":
        "这些骨骼的轴向、上级或旋转顺序在 DAZ Studio 里变了：{0}",
    "{} has a shape key of your own named like a morph Daz Studio sends now: rename {}":
        "{0} 上你自己的形态键和 DAZ Studio 这次发来的形变重名：请给 {1} 改名",
    "the package lacks its morphs {}: send it with the morphs it was sent with before":
        "包里缺少它的形变 {0}：请带上以前发送时的那些形变",
    "the package has none of its corrective morphs: send it with them": "包里没有它的矫正形变：请带上它们发送",
    "{} is not in this view layer": "{0} 不在当前视图层里",
    "{}: the shape sliders you set in Blender keep their values: {}": "{0}：你在 Blender 里调过的体形滑块保持原值：{1}",
    "{}: skewed in Daz Studio, not in Blender": "{0}：在 DAZ 里是斜切变形的，Blender 里没有斜切",
    "{#} hidden, as in Daz Studio: {}": "{0} 个和 DAZ 里一样隐藏着：{1}",
    "{#} hidden in the viewport, as in Daz Studio: {}": "{0} 个和 DAZ 里一样只在视口里隐藏：{1}",
    "{#} hidden in renders, as in Daz Studio: {}": "{0} 个和 DAZ 里一样只在渲染时隐藏：{1}",
    "{}: {#} faces hidden, as in Daz Studio": "{0}：{1} 个面和 DAZ 里一样隐藏着",
    "{}: the parts hidden in Daz Studio are shown, strands grow on it":
        "{0}：上面长着发丝，DAZ 里隐藏的部位在这里照样显示",
    "{}: not kept out of {}, parts of which are hidden": "{0}：没有加碰撞，{1} 有隐藏的部位",
    "{}: shape keys keep the values you gave them: {}": "{0}：你调过的形态键保持原值：{1}",
    "{}: Daz's own morphs keep the values they have in Daz Studio, yours here are not sent: {}":
        "{0}：DAZ 自带的形变在 DAZ 里保持原来的值，你在这里改的没有发过去：{1}",
    "{}: it was moved as a whole in Blender, so the pose moves it in Daz Studio too":
        "{0}：它在 Blender 里整个挪过位置，所以 DAZ 里的也跟着挪",
    "Shape key {} is at 0: Daz Studio shows nothing of it before you turn its slider up there ({})":
        "形态键 {0} 的值是 0：要在 DAZ 里把它的滑块（{1}）调高才看得出来",
    "Shape key {} is muted: Daz Studio shows nothing of it before you turn its slider up there ({})":
        "形态键 {0} 是静音的：要在 DAZ 里把它的滑块（{1}）调高才看得出来",
    "{}: shape keys keep their shape, not the one Daz Studio sends now (edited in Blender): {}":
        "{0}：这些形态键保持现在的形状，没有换成 DAZ 现在发来的（在 Blender 里改过）：{1}",
    "{}: morphs this shape does not use any more are at 0: {}": "{0}：新体形不再用到的形变已设为 0：{1}",
    "{}: not in the package, so not fitted to the new shape: {}": "{0}：包里没有，所以没有贴合新体形：{1}",
    "{}: not from Daz Studio, so not fitted to the new shape: {}": "{0}：不是从 DAZ Studio 来的，所以没有贴合新体形：{1}",
    "{}: bound to the shape before, bind them again: {}": "{0}：绑定的是原来的体形，请重新绑定：{1}",
    "{}: Daz's HD detail is not updated; import the figure again to get what Daz Studio has now":
        "{0}：DAZ 的 HD 细节没有更新；要换成 DAZ Studio 现在的，请重新导入人物",
    "only the shape is updated; left out: {}": "这次只更新体形，没有导入：{0}",
    "only the materials are updated; left out: {}": "这次只更新材质，没有导入：{0}",
    "only the shape and the materials are updated; left out: {}": "这次只更新体形和材质，没有导入：{0}",
    "the package's animation is not applied: an update keeps the pose and animation in Blender (Pose and animation in "
    "Daz Studio's send dialog brings them)":
        "包里的动画没有套用：更新时 Blender 里的姿势和动画保持不变（要带过来，在 DAZ Studio 的发送窗口选“姿势和动画”）",
    "not in this scene, so not updated: {}": "这个场景里没有，所以没更新：{0}",
    "{}: materials you edited in Blender stay as they are, not as in Daz Studio now: {}":
        "{0}：你在 Blender 里改过的材质留着，没有换成 DAZ Studio 现在的：{1}",
    "{}: these surfaces have another material in Blender, which stays: {}":
        "{0}：这些表面在 Blender 里换成了别的材质，留着没动：{1}",
    "{}: materials linked from another file stay as they are: {}": "{0}：从别的文件链接来的材质留着没动：{1}",
    "the shape you set in Blender was not applied to the rest pose again: {*}": "你在 Blender 里调的体形没能重新应用：{0}",
    "{} was made again without {}": "{0} 已重新生成，但少了 {1}",

    # ---- the controls' formulas (formula.rs, sliders.rs, drivers.rs)
    "unknown control {}": "控制项 {0} 不存在",
    "cycle through control {}": "控制项 {0} 的公式循环引用",
    "a spline needs at least one key": "样条曲线至少要有一个点",
    "spline keys must have increasing x": "样条曲线各点的 x 必须递增",
    "unknown op {}": "未知的运算 {0}",
    "unknown interpolation {}": "未知的插值方式 {0}",
    "scale must not be 0": "缩放不能为 0",
    "{}: a spline of control {} cannot be inlined": "{0}：按控制项 {1} 取值的样条曲线写不进一个表达式",
    "control {} is 0 and divides": "控制项 {0} 为 0，却被用作除数",
    "{}: expression of {#} characters is longer than {#}": "{0}：表达式有 {1} 个字符，超过了 {2} 个",
    "a control reads bone {}, which the pose does not have": "控制项要读骨骼 {0}，但姿势里没有它",
    "the rest pose's bone channels do not settle": "静止姿势下骨骼通道的值算不稳定",
    "{} scale not driven: {*}": "{0} 的缩放没有驱动：{1}",
    "{} not driven: {*}": "{0} 没有驱动：{1}",
    "the figure's scale is 0 and is not driven": "人物的缩放为 0，没有驱动",

    # ---- materials, lights and the world (shading.py, lighting.py, material.rs, lights.rs)
    "{} / {}: {*}": "{0} / {1}：{2}",
    "{} / {}: UV set {} is not on the mesh; textures use its active UV map":
        "{0} / {1}：网格上没有 UV 组 {2}，贴图改用当前的 UV 贴图",
    "texture not found: {}": "找不到贴图：{0}",
    "{}: Principled BSDF has no input {} in this Blender": "{0}：这个版本 Blender 的原理化 BSDF 没有输入 {1}",
    "emission in lm or W taken over 1 m^2 (no surface area)": "以 lm 或 W 为单位的发光按 1 平方米换算（求不出表面积）",
    "emission in {} converted as cd/m^2": "以 {0} 为单位的发光按 cd/m^2 换算",
    "{}: light profile not used (only on point lights)": "{0}：没有用上灯光配光文件（只有点光能用）",
    "{}: light profile not used ({}: not found, not an IES file or not type C photometry)":
        "{0}：没有用上灯光配光文件（{1}：找不到、不是 IES 文件，或不是 C 型光度数据）",
    "a {} spot light becomes a rectangular spot light": "{0} 形的聚光灯改成矩形聚光灯",
    "a Two Sided cylinder light also shines from its inside (not measured)": "双面圆柱灯的内侧也发光（没有实测对照）",
    "Tone Mapping is off in Daz Studio, so the scene's view transform stays as it is":
        "DAZ Studio 里关了色调映射（Tone Mapping），所以场景的视图变换不变",
    "this Blender's color management has no view transform Standard: it stays {}":
        "这个 Blender 的色彩管理里没有 Standard 视图变换：保持 {0} 不变",
    "not carried over from Daz Studio's tone mapping, so colors differ by it: {}":
        "DAZ Studio 色调映射里的这几项带不过来，颜色会有相应的差别：{0}",
    "replaced in the scene's Color Management: {}": "场景的色彩管理里这几项换掉了：{0}",
    "sun and sky: Daz's haze ({#}) is not carried over": "太阳和天空：DAZ 的雾霾（{0}）没有带过来",
    "environment map not found: {}": "找不到环境贴图：{0}",
    "Daz renders without its lights in this Environment Mode: {#} lights are hidden for rendering":
        "DAZ 在这种环境模式下渲染不用灯光：{0} 盏灯已设为渲染时隐藏",

    # ---- packages (package.rs, schema.rs: what is wrong inside stays as it is)
    "{}: format_version {} cannot be read by this plugin (it reads {})":
        "{0}：这个版本读不了格式 {1} 的交换包（能读 {2}）：两端请装同一版本的 Ropeway",
    "{}: not an exchange package (manifest.json has no format {})": "{0}：不是交换包（manifest.json 里没有格式 {1}）",
    "{}: {} is missing": "{0}：缺少 {1}",
    "{}: invalid package{}": "{0}：交换包内容不对{1}",
    "{}: invalid manifest{}": "{0}：manifest.json 内容不对{1}",
    "invalid package{}": "交换包内容不对{0}",
    "invalid package": "交换包内容不对",
    "refusing to write an invalid package to {}": "交换包内容不对，没有写出：{0}",
    "{}: not valid UTF-8 JSON: {}": "{0}：不是有效的 UTF-8 JSON：{1}",
    "{#} bytes, expected {#} for {#} points": "有 {0} 字节，{2} 个点应为 {1} 字节",

    # ---- the figure's shape (shapes.py)
    "The figure has no shape sliders (send it from Daz Studio with a shape group)":
        "人物没有体形滑块（请从 DAZ Studio 连同体形组一起发送）",
    "The shape sliders are at the rest shape already": "体形滑块已经是静止体形",
    "The shape is locked by the Rigify rig {}: Unlock Shape first": "体形被 Rigify 控制骨架 {0} 锁定：请先点“解锁体形”",
    "{} deforms two meshes from the same Daz object ({}): delete the copy, or take its Armature modifier off":
        "{0} 带动了来自同一个 DAZ 物体（{1}）的两个网格：请删掉副本，或去掉副本的骨架修改器",
    "{}: its figure's mesh, with the formulas it was imported with, is not in the scene":
        "{0}：人物的网格（连同导入时的公式）不在场景里",
    "{} is hidden or cannot be selected: its rest bones are edited, show it first":
        "{0} 被隐藏或不能选中：要改它的静止骨骼，请先让它显示出来",
    "{}: at this shape the end of {} passes its joint centre, which turns the bone around; nothing changed":
        "{0}：在这个体形下，{1} 的末端越过了它的关节，骨骼会反向；什么都没有改动",
    "{}: the shape was applied, but the Rigify rig {} was not made again ({*}): Edit > Undo takes it back":
        "{0}：体形已应用，但 Rigify 控制骨架 {1} 没能重新生成（{2}）：可用 编辑 > 撤销 退回",

    # ---- Rigify (rigify_rig.py)
    "Rigify is not enabled (Edit > Preferences > Add-ons > Rigify)": "Rigify 没有启用（编辑 > 偏好设置 > 插件 > Rigify）",
    "select the armature of a figure imported from Daz": "请选中从 DAZ 导入的人物的骨架",
    "{} already has the Rigify rig {}": "{0} 已经有 Rigify 控制骨架 {1}",
    "{}'s shape sliders differ from the shape sent from Daz ({}): Reset Daz Sliders first":
        "{0} 的体形滑块和从 DAZ 发来时不同（{1}）：请先点“DAZ 滑块归零”",
    "{} is not a Genesis 9, 8, 8.1 or 3 armature (missing {})": "{0} 不是 Genesis 9、8、8.1、3 的骨架（缺少 {1}）",
    "Rigify did not add its human metarig": "Rigify 没有加上它的人体元骨架",
    "Rigify's human metarig has no bone {}": "Rigify 的人体元骨架没有骨骼 {0}",
    "Rigify could not generate the rig: {}": "Rigify 生成不了控制骨架：{0}",
    "Rigify generated no rig": "Rigify 没有生成控制骨架",
    "the generated rig has no bone {}": "生成的控制骨架没有骨骼 {0}",
    "{} has no Rigify control rig": "{0} 没有 Rigify 控制骨架",
    "{} turns in the order {}": "骨骼 {0} 的旋转顺序是 {1}，不支持",
    "no bone of {} follows {}": "{0} 没有骨骼跟着 {1} 动",
    "{} has no bone {}: the Rigify rig cannot be made again": "{0} 没有骨骼 {1}：Rigify 控制骨架不能重新生成",
    "{} has no keys on the bones the Rigify rig moves": "{0} 上由 Rigify 控制骨架带动的骨骼没有关键帧",
    "the armature has no Rigify control rig (Object > Add Rigify Control Rig (Daz))":
        "骨架没有 Rigify 控制骨架（物体 > 添加 Rigify 控制骨架 (DAZ)）",
    "no single control moves {}": "没有单独一个控制器能带动 {0}",

    # ---- sending to Daz Studio (exporter.py, dson.rs)
    "select a mesh or armature imported from Daz": "请选中从 DAZ 导入的网格或骨架",
    "{} is a {}, not a mesh or armature imported from Daz": "{0} 的类型是 {1}，不是从 DAZ 导入的网格或骨架",
    "{}: no mesh imported from Daz belongs to this armature": "{0}：没有从 DAZ 导入的网格属于这副骨架",
    "{} was not imported from Daz with a geometry asset; morphs need one":
        "{0} 从 DAZ 导入时没有几何体资产；做形变需要它",
    '{} has a Multiresolution modifier: its sculpted detail is not in the shape keys. Turn on "Bake sculpted detail" to '
    'send it as displacement maps, or sculpt on a shape key at the base level':
        "{0} 有多级精度修改器：它上面雕刻的细节不在形态键里。勾选“烘焙雕刻细节”作为置换贴图发送，或在基础级别的形态键上雕刻",
    "{} uses Dynamic Topology sculpting, which adds and removes vertices. Turn it off and sculpt on a shape key of the "
    "original mesh": "{0} 开着动态拓扑雕刻，会增删顶点。请关掉它，在原网格的形态键上雕刻",
    "{} has {#} vertices but the Daz figure has {#}: {*}": "{0} 有 {1} 个顶点，而 DAZ 人物有 {2} 个：{3}",
    "something added or removed vertices (edit-mode changes, an applied modifier, Remesh, Dynamic Topology)":
        "有操作增删了顶点（编辑模式的改动、应用了修改器、重构网格、动态拓扑雕刻）",
    "it looks like {#} applied Subdivision level(s); undo it and sculpt on a shape key at the base level (an unapplied "
    "Subdivision Surface modifier is fine)":
        "看起来应用了 {0} 级细分；请撤销，在基础级别的形态键上雕刻（细分修改器不应用就没有问题）",
    "vertices were removed (Decimate, Remesh, deleting or merging in edit mode)":
        "有顶点被删掉了（精简、重构网格、编辑模式里删除或合并）",
    "{}: the vertex count matches Daz but the faces or the vertex order changed (Sort Mesh Elements, Remesh, edit-mode "
    "changes). Daz morphs need the original order: start again from a fresh import":
        "{0}：顶点数和 DAZ 一致，但面或顶点顺序变了（排序网格元素、重构网格、编辑模式的改动）。DAZ 形变需要原来的顺序："
        "请重新导入后再做",
    "{} has no shape key {}": "{0} 没有形态键 {1}",
    "{}: absolute shape keys cannot become Daz morphs": "{0}：绝对形态键不能变成 DAZ 形变",
    "{} is the reference shape (Basis); pick the shape key you sculpted": "{0} 是基准形状（Basis）；请选你雕刻的那个形态键",
    "{}: the geograft's vertex pairs ({}) are missing; import it again": "{0}：几何嫁接体的顶点对应（{1}）没有了；请重新导入",
    "{}: bone parents form a loop": "{0}：骨骼的父子关系成环",
    "{} has no bones imported from Daz": "{0} 没有从 DAZ 导入的骨骼",
    "the animation starts at frame {#}, and Daz Studio's timeline at 0: set the frame range's Start to 0 or more":
        "动画从第 {0} 帧开始，而 DAZ Studio 的时间线从 0 开始：请把帧范围的起始帧设成 0 或更大",
    "the frame range {#} to {#} is empty: set End after Start": "帧范围 {0} 到 {1} 是空的：请把结束帧设在起始帧之后",
    "{}: the figure's own movement is not exported (it was imported from a package without the figure node's rotation "
    "order; import it from Daz again)":
        "{0}：人物整体的移动没有导出（导入它的交换包里没有人物节点的旋转顺序；请从 DAZ 重新导入）",
    "{}: no sculpted detail to bake (it differs from its reference by at most {#} cm along the normals)":
        "{0}：没有可烘焙的雕刻细节（沿法线和基准最多差 {1} 厘米）",
    "the Daz content directory {} does not exist": "DAZ 内容目录 {0} 不存在",
    "{}: {#} sliders cannot be named in a Daz pose preset and keep their value in Daz, e.g. {}":
        "{0}：{1} 个滑块写不进 DAZ 姿势预设，在 DAZ 里保持原来的值，例如 {2}",
    "{}: {#} shape sliders cannot be named in a Daz shape preset and keep their value in Daz, e.g. {}":
        "{0}：{1} 个体形滑块写不进 DAZ 体形预设，在 DAZ 里保持原来的值，例如 {2}",
    "{}: its figure's mesh is not in the scene, so its pose preset holds what Blender shows, and Daz adds what formulas "
    "give (twist bones, eyes, sliders' parts) when the preset is loaded on its own; \"Load from Blender\" corrects it":
        "{0}：场景里没有这个人物的身体网格，所以姿势预设里是 Blender 显示的姿势，单独载入预设时 DAZ 会再加上公式给的部分"
        "（扭转骨骼、眼睛、滑块带动的部分）；用 Load from Blender 载入会自动改正",
    "{}: the formulas' parts stay in the pose preset ({*})": "{0}：公式给的部分留在了姿势预设里（{1}）",
    "Choose a package folder": "请选一个交换包文件夹",
    "put the package folder outside the content directory (Daz would list it as content)":
        "请把交换包文件夹放到内容目录外面（否则 DAZ 会把它列成内容）",
    "no camera to export: select one": "没有可导出的相机：请选中一台",
    "no camera could be exported": "没有相机能导出",
    "two shape keys become the Daz name {}; rename one": "两个形态键在 DAZ 里会同名（{0}）；请改掉一个的名字",
    "shape key {} would replace {} in Daz, both become {}; rename one":
        "形态键 {0} 会盖掉 DAZ 里的 {1}（两个在 DAZ 里都叫 {2}）；请改掉一个的名字",
    "{} has a shape key {} already; give the sculpt on the Basis another name":
        "{0} 已经有形态键 {1}；请给 Basis 上的雕刻换个名字",
    "Give the sculpt on the Basis a name": "请给 Basis 上的雕刻起个名字",
    "{}: what was sculpted on the Basis is the shape key {} now": "{0}：Basis 上的雕刻现在是形态键 {1}",
    "{}: what is sculpted on its Basis is not sent (Send to Daz in Blender's sidebar sends it as a shape key)":
        "{0}：直接雕在 Basis 上的改动没有发送（用 Blender 侧栏的“发送到 DAZ”会把它作为形态键送出）",
    "shape key {} does not move any vertex: sculpt on it or pick another one":
        "形态键 {0} 没有移动任何顶点：请在它上面雕刻，或者换一个",
    "{} is already a Daz morph of {}; rename the shape key": "{1} 已经有叫 {0} 的 DAZ 形变；请给形态键改名",
    "the animation is written as a pose preset: turn on the pose too": "动画是作为姿势预设写出的：请把姿势也勾上",
    "{} has no armature to take a pose from": "{0} 没有骨架，取不到姿势",
    "nothing to export: pick a shape key, the pose or the sculpted detail (the shape goes when it differs from the one "
    "Daz has)": "没有可导出的内容：请选形态键、姿势或雕刻细节（体形和 DAZ 里不同时会自动带上）",
    "{}: what is sculpted on {} above the base level is not sent ({*})": "{0}：{1} 上基础级别以上的雕刻没有发送（{2}）",
    'turn on "Bake sculpted detail"': "要发送请勾选“烘焙雕刻细节”",
    "{} may use only letters, digits and '_'": "{0} 只能用字母、数字和 '_'",
    "folder name {} may use only letters, digits, spaces, '_', '-', '.'": "文件夹名 {0} 只能用字母、数字、空格、'_'、'-'、'.'",
    "{} is not inside the content directory {}": "{0} 不在内容目录 {1} 里面",
    "group {} must start with '/'": "分组 {0} 必须以 '/' 开头",

    # ---- cameras to Daz Studio (cameras.py, camera.rs)
    "the render's pixels are not square ({#}:{#}); Daz renders square ones: its image is framed as if they were":
        "渲染的像素不是正方形（{0}:{1}）；DAZ 只用正方形像素，画面按正方形取景",
    "{}: not exported ({*})": "{0}：没有导出（{1}）",
    "{}: {} change over the frames and Daz cannot key them: the values at frame {#} hold for every frame":
        "{0}：{1} 在这些帧里有变化，但 DAZ 不能给它们打关键帧：每一帧都用第 {2} 帧的值",
    "its axes are skewed or mirrored (a parent scaled unevenly?): Daz gets them straightened":
        "它的坐标轴有切变或镜像（上级缩放不均匀？）：发给 DAZ 的已经摆正",
    "Daz's Lens Shift cannot shift a {#} mm lens on a {#} mm frame: no shift":
        "DAZ 的镜头偏移对 {1} 毫米画幅上的 {0} 毫米镜头不起作用：没有偏移",
    "a {} camera has no Daz counterpart": "DAZ 里没有和 {0} 相机对应的类型",

    # ---- the sculpted detail (bake.py)
    "{} has {#} Multires modifiers; keep the one with the sculpt": "{0} 有 {1} 个多级精度修改器；请只留有雕刻的那个",
    "{}: the package its Daz HD shape came from ({}) is gone; the detail is measured from that shape, so import the figure "
    "again": "{0}：它的 DAZ HD 形状所在的交换包（{1}）已经没有了；细节要以那个形状为基准，请重新导入人物",
    "{}: the package its Daz HD shape came from cannot be read any more ({}); import the figure again":
        "{0}：它的 DAZ HD 形状所在的交换包读不了（{1}）；请重新导入人物",
    "{}: the package has no HD shape for it any more; import the figure again":
        "{0}：交换包里已经没有它的 HD 形状；请重新导入人物",
    "{}: the subdivided mesh has faces that are not quads": "{0}：细分后的网格里有不是四边形的面",
    "{} has no UV map to bake into": "{0} 没有 UV 贴图，烘焙不了",
    "map size {} is not one of {}": "贴图尺寸 {0} 不在可选范围 {1} 里",
    "{} has no Multires modifier with sculpted detail to bake": "{0} 没有带雕刻细节的多级精度修改器可烘焙",
    "{}: {} has {#} levels, fewer than Daz's HD shape ({#}); the detail is measured at that level":
        "{0}：{1} 有 {2} 级，少于 DAZ 的 HD 形状（{3} 级）；细节要在那一级上量",
    "{}: detail above level {#} (Daz's HD level) is not baked": "{0}：第 {1} 级（DAZ 的 HD 级别）以上的细节没有烘焙",
    "{}: material {#} has detail but no UV area to bake it into": "{0}：第 {1} 号材质有细节，但没有 UV 面积可烘焙",
    "{}: the reference has {#} points, the sculpt {#}": "{0}：基准有 {1} 个点，雕刻有 {2} 个",

    # ---- clothing to Daz Studio (clothing.py)
    "{} was not imported from Daz with a geometry asset; pick a Daz figure":
        "{0} 从 DAZ 导入时没有几何体资产；请选一个 DAZ 人物",
    "{} is not a figure of its own (no armature, or fitted to another figure); pick the figure the clothing is for":
        "{0} 不是独立的人物（没有骨架，或者穿在别的人物身上）；请选服装要穿到的人物",
    "{} is posed ({} moves the figure up to {#} cm); Daz fits clothing to the figure's rest pose. Set Pose Position to "
    "Rest Position (Armature properties) or clear the pose, fit the clothing there and export again":
        "{0} 摆着姿势（{1} 让人物最多移动 {2} 厘米），而 DAZ 是在静止姿势下穿衣服的。请把姿态位置设为“静置位置”（骨架属性）"
        "或清除姿势，在那个姿势下把服装贴合好再导出",
    "select the mesh to send to Daz as clothing": "请选中要作为服装发到 DAZ 的网格",
    "{} came from Daz; send changes to it as morphs (File > Export > To Daz Studio: Shape and Pose)":
        "{0} 是从 DAZ 来的；它的改动请作为形变发送（文件 > 导出 > 发到 DAZ Studio：形变和姿势）",
    "pick the Daz figure the clothing is for": "请选服装要穿到的 DAZ 人物",
    "there is no weight projection {}": "没有名为 {0} 的权重来源",
    "{} has a vertex at an invalid position": "{0} 有顶点的位置无效",
    "{} has no faces": "{0} 没有面",
    "{}: image {} is {*}; save it as a picture file to send it to Daz": "{0}：图像 {1} {2}；存成图片文件才能发到 DAZ",
    "{} was in this scene already ({}): {} is another one. To change the one that was there instead, choose \"Pose and "
    "animation\" or \"New shape or materials\" in Daz Studio's Send to Blender":
        "{0} 原来就在这个场景里（{1}），这次又多了一个：{2}。想改原来那个，下次在 DAZ Studio 的 Send to Blender 里选“姿势和动画”"
        "或“新的体形或材质”",
    "{} was in this scene already ({}): {} is another one. Update the Old One in Blender's sidebar gives the one that was "
    "there this shape and these materials instead":
        "{0} 原来就在这个场景里（{1}），这次又多了一个：{2}。点侧栏里的“更新原来那个”，就改成让原来那个换上这次的体形和材质",
    "{} came in beside {}": "{1} 旁边又来了一个 {0}",
    "{}, which came in beside it, is deleted": "新来的 {0} 已删除",
    "so are the cameras, lights and props that were there already: {}": "原来就有的相机、灯和道具，新来的那份也一起删除：{0}",
    "Changed since they came in, so they stay: {}": "导入以后被改动过，所以留着：{0}",
    "New in this package, so they stay: {}": "这次新带来的，所以留着：{0}",
    "It is in the scene, but not all that follows an import was done: {}": "已经导入场景，但导入后的收尾没有全部做完：{0}",
    "{} was changed since it came in, so nothing was done: both figures stay": "{0} 导入以后被改动过，所以什么都没做，两个人物都留着",
    "If it fits the figure at rest already, click Send at Rest Pose in the sidebar's Ropeway tab":
        "如果服装在静止姿势下已经合身，点侧栏“Ropeway”页的“切到静止姿势发送”",
    "a film, an image sequence or a UDIM set": "是影片、图像序列或 UDIM 贴图组",
    "not readable ({})": "读不出来（{0}）",
    "missing ({})": "找不到文件（{0}）",
    "{}: no Principled BSDF; Daz gets its viewport colour": "{0}：没有原理化 BSDF；发到 DAZ 的是视图显示颜色",
    "{}: only the active UV map ({}) is sent": "{0}：只发送当前的 UV 贴图（{1}）",
    "{} is not shown: enable it in the viewport, and its collection in the view layer":
        "{0} 没有显示：请在视图里启用它，并在视图层里启用它所在的集合",
    "{} has no UV map; Daz gets it without UVs": "{0} 没有 UV 贴图；到了 DAZ 里也没有 UV",
    "{}: Daz does not get {,}": "{0}：没有带到 DAZ 的有{1}",
    "the other shaders of its surface": "表面的其他着色器",
    "displacement": "置换",
    "subsurface scattering": "次表面散射",
    "transmission (glass)": "透射（玻璃）",
    "coat": "涂层",
    "sheen": "光泽层",
    "thin film": "薄膜",
    "anisotropy": "各向异性",
    "emission": "自发光",
    "bump and other normals without a normal map": "凹凸等不是法线贴图的法线",
    "the tiling, moving or turning of its pictures": "贴图的平铺、移动和旋转",
    "what nodes make of {}": "节点对 {0} 做的处理",

    # ---- props (props.py)
    "{} is not a mesh: not sent": "{0} 不是网格，没有发送",
    "{} came from Daz: not sent": "{0} 是从 DAZ 来的，没有发送",
    "select the meshes made in Blender to send to Daz as props": "请选中要作为道具发到 DAZ 的网格（在 Blender 里做的）",
    "{}: {}, its parent, is not sent; in Daz it stands where it is, on its own":
        "{0}：它的父级 {1} 不发送；到了 DAZ 里位置不变，但不跟着别的物体动",
    "{}: the instances its geometry nodes make are not sent; add a Realize Instances node to send them":
        "{0}：几何节点生成的实例没有发送；要发送请加一个“实现实例”节点",
    "To send: {}": "要发送：{0}",
    "In Daz it takes the place of what was sent before: {}": "在 DAZ 里换掉上次发的：{0}",
    "saved in the content library too, as last time": "和上次一样，也存进内容库",
    "not saved in the content library, as last time": "和上次一样，不存进内容库",
    "Sent before: {}. The new one takes its place in Daz; one that you moved there stays where you put it":
        "以前发送过：{0}。新的会换掉 DAZ 里那个；你在 DAZ 里挪过的，位置照 DAZ 的",
    "prop {}": "道具 {0}",
    "prop {} (saved)": "道具 {0}（已保存）",
    "prop {} in place of the older one (with Blender's materials)": "道具 {0}（换掉了旧的，材质用 Blender 的）",
    "prop {} in place of the older one (with Blender's materials, where it was in Daz Studio)":
        "道具 {0}（换掉了旧的，材质用 Blender 的，位置照 DAZ 里的）",
    "prop {} (saved) in place of the older one (with Blender's materials)":
        "道具 {0}（已保存，换掉了旧的，材质用 Blender 的）",
    "prop {} (saved) in place of the older one (with Blender's materials, where it was in Daz Studio)":
        "道具 {0}（已保存，换掉了旧的，材质用 Blender 的，位置照 DAZ 里的）",
    "{}: the scene has {#} of it, copied in Daz Studio; they stay as they are, and the one that came is another":
        "{0}：场景里有 {1} 个它（在 DAZ 里复制过），它们没有变；这次来的是另一份",
    "{}: the scene has {#} of it, copied in Daz Studio; they stay as they are, and the one that came is another, {}":
        "{0}：场景里有 {1} 个它（在 DAZ 里复制过），它们没有变；这次来的是另一份，叫 {2}",
    "{}: there was one of this name in the scene already; it stays as it is, and the one that came is another":
        "{0}：场景里原来就有同名的物体，它没有变；这次来的是另一份",
    "{}: there was one of this name in the scene already; it stays as it is, and the one that came is another, {}":
        "{0}：场景里原来就有同名的物体，它没有变；这次来的是另一份：{1}",
    "{} is not a Daz content directory, so Daz does not list the props saved there; add it in Edit > Preferences > Content "
    "> Content Directory Manager":
        "{0} 不是 DAZ 的内容目录，所以 DAZ 的内容库里看不到存在那里的道具；可以在 DAZ 的 Edit > Preferences > Content > "
        "Content Directory Manager 里加上它",
    "{}: with Blender's face groups kept, the projection template makes Daz deform it differently (about 1 cm in big "
    "poses)": "{0}：保留了 Blender 的面组，用投影模板时 DAZ 里的变形会不同（大幅度姿势下约 1 厘米）",
    "{}: shape keys not at the values Daz had ({}); Daz fits the clothing to the figure as Daz shows it":
        "{0}：有形态键的值和 DAZ 发来时不同（{1}）；DAZ 会按它自己显示的人物来穿衣服",
    "{}: Daz's library has {} from another figure or project, which stays as it is; this one is saved as {}":
        "{0}：DAZ 内容库里已有别的人物或别的项目存的 {1}，它保持不变；这一个存成 {2}",

    # ---- motions (motion.py; the names of what is missing stay as they are)
    "{}: not a .bvh or .fbx file": "{0}：不是 .bvh 或 .fbx 文件",
    "{} has no skeleton": "{0} 里没有骨架",
    "{} has no animation on its skeleton": "{0} 的骨架上没有动画",
    '{} has no skinned mesh: its rest pose is the file\'s first pose, not its T pose (a Mixamo download "Without Skin"); '
    'download it with skin':
        "{0} 里没有蒙皮网格：它的静止姿势是文件的第一个姿势，不是 T 姿势（在 Mixamo 选了 Without Skin 下载）；请选带蒙皮下载",
    "the motion or the figure lacks the hip, the head (or neck or chest) or a left and right thigh or upper arm: cannot "
    "tell which way it faces": "动作或人物缺少髋、头（或颈、胸），或左右大腿、上臂：判断不出朝向",
    "the motion's rest pose faces {#} degrees off the figure's axes: turned as measured":
        "动作的静止姿势和人物的朝向差 {0} 度：已按量到的角度转正",
    "no foot or toe bones on both: the hip's motion is not scaled": "两边没有都能对上的脚或脚趾骨骼：髋部位移没有缩放",
    "{} has no animation": "{0} 没有动画",
    "frame range {#}-{#} is empty": "帧范围 {0}-{1} 是空的",
    "no bone of {} is matched to {}": "{0} 没有骨骼对上 {1}",
    "{#} frames: Daz's formulas keep a bone up to {#} degrees from the motion":
        "有 {0} 帧：DAZ 的公式让某根骨骼和动作最多差 {1} 度",

    # ---- face capture (capture.py, facecap.rs)
    "{} has no ARKit names (send its face slider groups from Daz)": "{0} 没有 ARKit 名字（请从 DAZ 发送它的面部滑块组）",
    "{#} columns are not ARKit names, left out: {}": "{0} 列不是 ARKit 名字，已略过：{1}",
    "{#} names have no slider on {}, left out: {}": "{0} 个名字在 {1} 上没有滑块，已略过：{2}",
    "Eye rotation columns are not used: the eyes follow the eyeLook names": "没有用眼球旋转那几列：眼睛跟着 eyeLook 名字动",
    "the file has no head rotation": "文件里没有头部旋转",
    ("head rotation needs the neck and head bones of Genesis 9 (neck1, neck2, head) or of Genesis 8 and 3 (neckLower, "
     "neckUpper, head)"):
        "头部旋转需要 Genesis 9 的颈和头骨骼（neck1、neck2、head），或 Genesis 8、3 的（neckLower、neckUpper、head）",
    "a Rigify rig poses the neck and head: head rotation is left out (key its neck and head controls)":
        "颈和头由 Rigify 控制骨架带动：没有写头部旋转（请给它的颈和头控制器打关键帧）",
    "{} rotates by axis and angle: head rotation needs Euler or quaternion bones":
        "{0} 用轴角旋转：头部旋转需要欧拉或四元数旋转的骨骼",
    "not a Live Link Face CSV or a Face Cap TXT recording": "不是 Live Link Face 的 CSV，也不是 Face Cap 的 TXT 录制",
    "could not convert string to float: {}": "不是数字：{0}",
    "timecode {} is not HH:MM:SS:FF": "时间码 {0} 不是 HH:MM:SS:FF 格式",
    "empty file": "文件是空的",
    "a Live Link Face CSV starts with Timecode,BlendShapeCount": "Live Link Face 的 CSV 应以 Timecode,BlendShapeCount 开头",
    "no rows after the header": "表头后面没有数据行",
    "rows {} have fewer columns than the header": "第 {0} 行的列数比表头少",
    "line {#}: neither info, bs nor k": "第 {0} 行不是 info、bs 或 k",
    "no bs line (the blend shape names)": "没有 bs 行（混合形状的名字）",
    "no k lines (the frames)": "没有 k 行（各帧的数据）",
    "lines {} have fewer values than the bs line names": "第 {0} 行的数值比 bs 行的名字少",
    "neutral row {#} outside the {#} rows": "中性帧所在的第 {0} 行超出了文件的 {1} 行",
    "{}: its modifiers change the vertex count ({#} -> {#})": "{0}：它的修改器改变了顶点数（{1} -> {2}）",

    # ---- a figure for a game engine (engine.py)
    "{}: {#} meshes, {#} triangles, {#} materials, {#} shape keys, largest picture {#} x {#} ({#} s)":
        "{0}：{1} 个网格，{2} 个三角形，{3} 个材质，{4} 个形态键，最大的贴图 {5} x {6}（{7} 秒）",
    "A game you publish needs the Interactive License of every Daz product in it, sold separately for each":
        "要发布的游戏里用到的每个 DAZ 产品都需要 Interactive License，按产品另外购买",
    "The folder {} does not exist": "文件夹 {0} 不存在",
    "Blender's FBX add-on is off: turn on Import-Export: FBX format in the preferences":
        "Blender 自带的 FBX 插件没有打开：请在偏好设置里打开 Import-Export: FBX format",
    "{} has no bones from Daz Studio": "{0} 没有 DAZ Studio 的骨骼",
    "{} deforms no mesh that is shown": "{0} 没有带动任何显示着的网格",
    "{}: the shape key name {} is too long for Blender": "{0}：形态键名字 {1} 对 Blender 来说太长",
    "Blender's FBX export failed: {}": "Blender 的 FBX 导出失败：{0}",
    "{} cannot be written: {}": "无法写入 {0}：{1}",
    "a formula of {} cannot be written": "{0} 的公式没有办法写出来",
    "Hidden, so not in the file: {}": "没有写进文件，因为隐藏着：{0}",
    "A figure of its own, so not in the file: {}": "没有写进文件，因为是另一个人物：{0}",
    "Strand hair is not in the file: {}": "发丝没有写进文件：{0}",
    "Shells are not in the file: {}": "外壳没有写进文件：{0}",
    "Not a mesh, so not in the file: {}": "没有写进文件，因为不是网格：{0}",
    "Held by no bone, so not in the file: {}": "没有写进文件，因为没有挂在骨骼上：{0}",
    "Held by the Rigify rig, not by a bone of the figure, so not in the file: {}":
        "没有写进文件，因为挂在 Rigify 骨架上，而不是人物的骨骼上：{0}",
    "Held by a bone of your own, which is not in the file, so neither are they: {}":
        "没有写进文件，因为挂在你自己加的骨骼上，那根骨骼也不在文件里：{0}",
    "Bones of your own are not in the file, so Daz's have their part of these meshes: {}":
        "你自己加的骨骼不在文件里，它们在这些网格上的权重分给了 DAZ 的骨骼：{0}",
    "The file has these meshes without what their modifiers do: {}": "这些网格写进文件时没有带上修改器的效果：{0}",
    "Without correctives, as a formula of {} cannot be worked out ({}): {}": "没有带修正形态，因为 {0} 有一条公式算不出来（{1}）：{2}",
    "{} is mirrored by a negative scale, which no engine's skeleton can have: make its scale positive first":
        "{0} 的缩放是负数（镜像），引擎的骨架不支持：请先把缩放改成正数",
    "Set to 0 in the file, as they are no part of the body's shape: {}": "文件里按 0 处理，因为不属于体形：{0}",
    "The animation has the bones they turn, not their shapes: {}": "动画里只有它们转动的骨骼，没有它们的形态：{0}",
    "They turn bones of the body, so they are no shape keys in the file: {}":
        "没有导出成形态键，因为会转动身体的骨骼：{0}",
    "{}: up to {#} bones on a vertex, more than {#}: the {#} heaviest stay, the others had up to {#}%":
        "{0}：一个顶点最多由 {1} 根骨骼带动，超过 {2} 根：保留权重最大的 {3} 根，去掉的最多占 {4}%",
    "{}: no bone moves {#} of its vertices": "{0}：有 {1} 个顶点不受任何骨骼带动",
    ("Unity keeps {#} bones on a vertex unless two settings say more: Skin Weights in the model's Rig tab, Custom with at "
     "least {#} bones, and Skin Weights in Project Settings > Quality, Unlimited in every level the game uses"):
        "Unity 默认一个顶点只留 {0} 根骨骼，要改两处：模型 Rig 标签页的 Skin Weights 选 Custom，至少填 {1} 根；"
        "Project Settings > Quality 里游戏用到的每一档，Skin Weights 都选 Unlimited",
    ("Unreal keeps {#} bones on a vertex, and this file has up to {#}: turn on Unlimited Bone Influences in Project "
     "Settings > Engine > Rendering, restart the editor and import the file again"):
        "Unreal 默认一个顶点只留 {0} 根骨骼，这个文件最多有 {1} 根：请在 Project Settings > Engine > Rendering 里打开 "
        "Unlimited Bone Influences，重启编辑器，再重新导入",
    "{} has no face that can be seen": "{0} 没有一个看得见的面",
    "Their opacity is 0, so the faces they lie on are not in the file: {}": "不透明度是 0，用到它们的面没有写进文件：{0}",
    "Nothing of these meshes can be seen, so they are not in the file: {}": "没有写进文件，因为整个网格都看不见：{0}",
    "The files of these pictures are gone, so what shows them is wrong: {}": "这些贴图的文件不见了，用到它们的地方会不对：{0}",
    "The file cannot point to these pictures, as they are in Blender only; save them as files first: {}":
        "这些贴图只在 Blender 里，FBX 没法链接过去，请先把它们存成文件：{0}",
    "The file has the UV map of each mesh that is rendered, not these: {}": "每个网格只写进了渲染用的那套 UV，没有这些：{0}",
    ("The body's shape does not change in the file: these sliders stay at the value they have now, whatever their keys say: "
     "{}"):
        "文件里体形不会随动画变化，这些滑块停在现在的值，它们的关键帧没有带上：{0}",
    ("Deleted, as the earlier export of this name wrote them and this one did not; a material in the engine may still use "
     "them: {}"):
        "删掉了上次导出留下、这次没有再写的文件（引擎里的材质可能还在用）：{0}",
    "Nothing of the earlier export was deleted, as this cannot be read: {}": "先前导出留下的文件一个也没有删，因为这个读不懂：{0}",

    # ---- ... its pictures (engine_textures.py)
    "Blender's Cycles add-on is off: turn on Render: Cycles Render Engine in the preferences":
        "Blender 自带的 Cycles 插件没有打开：请在偏好设置里打开 Render: Cycles Render Engine",
    "Cycles could not paint the pictures: {}": "Cycles 没有烘出贴图：{0}",
    "Not painted, as they have nodes that cannot be: {}": "没有烘贴图，因为里面有烘不了的节点：{0}",
    "Not painted, as their faces have no place in the UV map: {}": "没有烘贴图，因为它们的面没有展 UV：{0}",
    ("They do not look the same on every UV tile their faces lie on, which one picture cannot show, so parts of them are "
     "wrong: {}"):
        "它们的面跨了几个 UV 格，每格的样子不同，一张贴图放不下，有一部分对不上：{0}",
    "Their glow is not in the pictures: {}": "贴图里没有它们的自发光：{0}",
    "Painted, but not as Blender shows them, for they read what no picture has: {}":
        "烘出来的贴图和 Blender 里看到的不一样，因为材质用到了贴图里放不下的东西：{0}",

    # ---- iFacialMocap (live.py)
    "'{}' is not an IP address: type the address iFacialMocap shows on the phone":
        "“{0}”不是 IP 地址：请填 iFacialMocap 在手机上显示的地址",
    "{} is on the internet and Blender's Allow Online Access is off (Preferences > System > Network)":
        "{0} 是互联网地址，而 Blender 的“允许在线访问”没有开（偏好设置 > 系统 > 网络）",
    "Port {#} is in use: another program receives iFacialMocap (close it, or change the port here and in the app)":
        "端口 {0} 被占用：有别的程序在接收 iFacialMocap（关掉它，或者在这里和手机应用里都换一个端口）",
    "Cannot listen on port {#}: {}": "不能在端口 {0} 上接收：{1}",
    "Cannot reach the phone at {}: {}": "连不上手机 {0}：{1}",
    "Waiting for iFacialMocap at {} (port {#})": "正在等 {0} 上的 iFacialMocap（端口 {1}）",
    "Stopped receiving ({#} frames)": "已停止接收（共 {0} 帧）",
    "{} is gone: stopped receiving": "{0} 已不在场景里：已停止接收",
    "Receiving stopped: {}": "接收中断：{0}",
    "Receiving from {} again": "又开始收到 {0} 的数据",
    "Receiving from {}": "正在接收 {0} 的数据",
    "No frames from {} since the start: is iFacialMocap open, on the same network, and is this computer's firewall letting "
    "port {#} in?": "一直没有收到 {0} 的数据：iFacialMocap 开着吗？在同一个网络吗？这台电脑的防火墙放行端口 {1} 了吗？",
    "No frames from {} for {#} s: is iFacialMocap still open, and on the same network?":
        "已有 {1} 秒没有收到 {0} 的数据：iFacialMocap 还开着吗？还在同一个网络吗？",
    "Not receiving: start receiving first": "没有在接收：请先开始接收",
    "Recording": "正在录制",
    "Nothing recorded": "没有录到内容",
    "Recorded {#} frames of {#} ARKit names, frames {#} to {#}": "录到 {0} 帧、{1} 个 ARKit 名字，第 {2} 到 {3} 帧",

    # ---- Daz Studio's answers (daz/scripts/dbb_link.js, dbb_import.js)
    "Daz Studio loaded {,}": "DAZ Studio 已载入{0}",
    "morph {} on {}": "形变 {0}（{1}）",
    "morph {} (updated)": "形变 {0}（已更新）",
    "morph {} (updated) on {}": "形变 {0}（{1}，已更新）",
    "shape {} ({#} sliders)": "体形 {0}（{1} 个滑块）",
    "shape {} ({#} sliders) on {}": "体形 {0}（{2}，{1} 个滑块）",
    "pose {} ({#} channels)": "姿势 {0}（{1} 个通道）",
    "pose {} ({#} channels) on {}": "姿势 {0}（{2}，{1} 个通道）",
    "pose {} ({#} channels, {#} frames)": "姿势 {0}（{1} 个通道，{2} 帧）",
    "pose {} ({#} channels, {#} frames) on {}": "姿势 {0}（{3}，{1} 个通道，{2} 帧）",
    "displacement map on {}": "{0} 的置换贴图",
    "displacement map on {} on {}": "{0} 的置换贴图（{1}）",
    "clothing {} on {}": "服装 {0}（{1}）",
    "clothing {} (saved)": "服装 {0}（已保存）",
    "clothing {} (saved) on {}": "服装 {0}（{1}，已保存）",
    "clothing {} in place of the older one": "服装 {0}（换掉了旧的）",
    "clothing {} in place of the older one on {}": "服装 {0}（{1}，换掉了旧的）",
    "clothing {} (saved) in place of the older one": "服装 {0}（已保存，换掉了旧的）",
    "clothing {} (saved) in place of the older one on {}": "服装 {0}（{1}，已保存，换掉了旧的）",
    "camera {} (new)": "相机 {0}（新建）",
    "camera {} ({#} frames)": "相机 {0}（{1} 帧）",
    "camera {} (new) ({#} frames)": "相机 {0}（新建，{1} 帧）",
    "Daz Studio could not load it: {*}": "DAZ Studio 载入不了：{0}",
    "Daz Studio could not load the package: {*}. The scene was put back.": "DAZ Studio 载入不了交换包：{0}。场景已还原。",
    "Daz Studio could not load the package: {*}. The scene was put back, except {*}.":
        "DAZ Studio 载入不了交换包：{0}。场景已还原，只有这些没能还原：{1}。",
    "Daz Studio could not load the package: {*}. The scene was put back. The clothing files it saved stay: {}.":
        "DAZ Studio 载入不了交换包：{0}。场景已还原。它存下的服装文件还在：{1}。",
    "Daz Studio could not load the package: {*}. The scene was put back, except {*}. The clothing files it saved stay: {}.":
        "DAZ Studio 载入不了交换包：{0}。场景已还原，只有这些没能还原：{1}。它存下的服装文件还在：{2}。",
    "and {#} more": "还有 {0} 条",
    "the request is gone": "请求已经不在了",
    "the request's id {} is not its file's": "请求的编号 {0} 和它的文件名不一致",
    "unknown action {}": "不认识的操作 {0}",
    "{} is not a mailbox message": "{0} 不是 Ropeway 的信箱消息",
    "{} has mailbox version {}; this script reads {} (close both programs, run ropeway.exe of the newer package and choose "
    "1)":
        "{0} 的信箱版本是 {1}，DAZ 脚本读的是 {2}（请关掉两个程序，双击较新的发布包里的 ropeway.exe，选 1）",
    "there is nothing in it to load": "包里没有可载入的内容",
    "new objects ({})": "新加的物体（{0}）",
    "new morphs ({})": "新加的形变（{0}）",
    "the shape of morphs loaded before ({})": "以前载入的形变的形状（{0}）",
    "the timeline ({})": "时间线（{0}）",
    "the viewport camera ({})": "视口的相机（{0}）",
    "the render size ({})": "渲染尺寸（{0}）",
    "the selection ({})": "选中的物体（{0}）",
    "cannot read {}": "读不了 {0}",
    "{} is compressed; this loader reads the uncompressed files the Blender add-on writes":
        "{0} 是压缩过的；这里只读 Blender 扩展写出的未压缩文件",
    "{} is not a Ropeway exchange package": "{0} 不是 Ropeway 的交换包",
    "{} has format {}; this script reads {} (close both programs, run ropeway.exe of the newer package and choose "
    "1)":
        "{0} 的格式是 {1}，DAZ 脚本读的是 {2}（请关掉两个程序，双击较新的发布包里的 ropeway.exe，选 1）",
    "{} was written for Blender (direction {}), not for Daz": "{0} 是写给 Blender 的（方向 {1}），不是给 DAZ 的",
    "no figure in the scene matches {} (load it first)": "DAZ 场景里没有和 {0} 对应的人物（请先载入它）",
    "several figures match {}: select the one to use": "DAZ 场景里有几个人物都符合 {0}：请选中要用的那个",
    "{} holds no morph": "{0} 里没有形变",
    "made for {#} vertices, {} has {#}: select the figure it came from; if its mesh has changed, send it to Blender again":
        "它是给 {0} 个顶点做的，而 {1} 有 {2} 个：请选中它原来的那个人物；人物的网格改过的话，重新发到 Blender",
    "already a morph of {} ({}); rename the shape key in Blender": "{0} 已经有同名的形变（{1}）；请在 Blender 里给形态键改名",
    "Daz did not load {} (see Help > Troubleshooting > View Log File)":
        "DAZ 没有载入 {0}（见 DAZ 的 Help > Troubleshooting > View Log File）",
    "{}: {} is not a Daz content directory, so Daz will not load this morph with the figure next time; add it in Edit > "
    "Preferences > Content > Content Directory Manager":
        "{0}：{1} 不是 DAZ 的内容目录，下次载入人物时不会带上这个形变；请在 DAZ 的 Edit > Preferences > Content > "
        "Content Directory Manager 里加上它",
    "{}: Daz Studio finds an older file of it first, {}, and will load that one with the figure next time; delete it if you do "
    "not need it": "{0}：DAZ 会先找到一份旧的文件（{1}），下次载入人物时用的是那一份；不需要的话把它删掉",
    "{}: {} is not a Daz content directory, so Daz will not find the saved clothing's files; add it in Edit > Preferences > "
    "Content > Content Directory Manager":
        "{0}：{1} 不是 DAZ 的内容目录，DAZ 会找不到存下的服装文件；请在 DAZ 的 Edit > Preferences > Content > Content "
        "Directory Manager 里加上它",
    "{}: {#} channels not found on {}, e.g. {}": "{0}：{2} 上没有 {1} 个通道，例如 {3}",
    "{}: {} is {#} instead of {#}": "{0}：{1} 是 {2}，应为 {3}",
    "{}: it shows {#} instead of {#}": "{0}：显示的是 {1}，应为 {2}",
    "{}: it shows {#} instead of {#} (outside its limits {#} to {#}; turn limits off to reach it)":
        "{0}：显示的是 {1}，应为 {2}（超出限位 {3} 到 {4}；在 DAZ 里关掉限位才能达到）",
    "{}: {} is {#} instead of {#} (outside its limits {#} to {#}; turn limits off to reach it)":
        "{0}：{1} 是 {2}，应为 {3}（超出了 {4} 到 {5} 的限位；关掉限位才能到）",
    "{}: {} is {#} instead of {#} at frame {#}": "{0}：第 {4} 帧的 {1} 是 {2}，应为 {3}",
    "{}: {} is {#} instead of {#} at frame {#} (and {#} more frames)": "{0}：第 {4} 帧的 {1} 是 {2}，应为 {3}（还有 {5} 帧）",
    "{}: {} is {#} instead of {#} at frame {#} (outside its limits {#} to {#}; turn limits off to reach it)":
        "{0}：第 {4} 帧的 {1} 是 {2}，应为 {3}（超出了 {5} 到 {6} 的限位；关掉限位才能到）",
    "{}: {} is {#} instead of {#} at frame {#} (and {#} more frames) (outside its limits {#} to {#}; turn limits off to "
    "reach it)": "{0}：第 {4} 帧的 {1} 是 {2}，应为 {3}（还有 {5} 帧；超出了 {6} 到 {7} 的限位；关掉限位才能到）",
    "{}: {#} shape sliders of {} are animated; only frame 0 was set, e.g. {}":
        "{0}：{2} 有 {1} 个体形滑块带动画；只设了第 0 帧，例如 {3}",
    "Daz Studio's frame rate is 4800 over a whole number: {#} fps became {#} fps":
        "DAZ Studio 的帧率只能是 4800 除以整数：{0} 帧/秒改成了 {1} 帧/秒",
    "{} has no key at frame {#}": "{0} 在第 {1} 帧没有关键帧",
    "{} has no material {}: send the figure to Blender again": "{0} 没有材质 {1}：请把人物重新发到 Blender",
    "{} ({}) has no {} property: displacement maps need an Iray Uber material, so give it one":
        "{0}（{1}）没有属性 {2}：置换贴图需要 Iray Uber 材质，请给它换成这种",
    "the map {} is missing: send it from Blender again": "找不到贴图 {0}：请从 Blender 重新发送",
    "{} / {}: displacement map {} replaced": "{0} / {1}：原来的置换贴图 {2} 已换掉",
    "Daz could not load {}: look at the picture, then send it from Blender again":
        "DAZ 载入不了 {0}：请看看这张图片能不能打开，再从 Blender 重新发送",
    "the mesh smoothing modifier has no {}": "网格平滑修改器没有属性 {0}",
    "{}: Daz did not take the smoothing settings ({})": "{0}：DAZ 没有接受平滑设置（{1}）",
    "{}: Daz kept the content type {}, not {}": "{0}：DAZ 保留了内容类型 {1}，没有改成 {2}",
    "Daz could not save {} (error {})": "DAZ 存不了 {0}（错误 {1}）",
    "the clothing file {} is missing: send it from Blender again": "找不到服装文件 {0}：请从 Blender 重新发送",
    "the prop file {} is missing: send it from Blender again": "找不到道具文件 {0}：请从 Blender 重新发送",
    "Daz did not load {} from {}": "DAZ 没能从 {1} 载入 {0}",
    "{}: {} has no {} projection template; weights come from the figure itself":
        "{0}：{1} 没有 {2} 投影模板；权重取自人物本身",
    "{}: {} is parented to {}; the clothing was placed for the figure at the origin":
        "{0}：{1} 的父级是 {2}；服装是按人物在原点时摆放的",
    "{}: {} is in {}, which Blender does not have: its own movement is off by where that stands (send both to Blender, "
    "then it fits)":
        "{0}：{1} 在 {2} 里，Blender 里没有它：人物自己的移动会偏，差的就是它所在的位置（把两样都送到 Blender 就对得上了）",
    "the Transfer Utility did not fit {} to {}: send it as a prop, then fit it with Edit > Object > Transfer Utility":
        "Transfer Utility 没能把 {0} 穿到 {1} 身上：请把它作为道具发送，再用 DAZ 的 Edit > Object > Transfer Utility 穿上",
    "{}: up to {#} cm from where it was modelled; the Transfer Utility carries the figure's morphs that are on through its "
    "projection, which is not exact":
        "{0}：和建模时的位置最多差 {1} 厘米；Transfer Utility 投影时会带上人物当前开着的形变，不完全精确",
    "{} hung on {} of the older {}, which the new one does not have: it hangs on the garment itself now":
        "{0} 原来挂在旧的那件 {2} 的 {1} 上，新的没有这根骨骼：现在直接挂在新衣服上",
    "{}, which hung on the older {}, is {#} cm from where it was (locked or limited channels?)":
        "{0} 原来挂在旧的那件 {1} 上，换过来后偏了 {2} 厘米（有通道锁着或限了位？）",
    "the camera has no property {}": "相机没有属性 {0}",
    "{}: the package has no timeline: only its first frame was loaded": "{0}：交换包里没有时间线：只载入了第一帧",
    "not read back": "读不回来，没有核对",
    "placed {#} cm and {#} (rotation) off (Point At, limits or a parent scaled unevenly?)":
        "位置差 {0} 厘米、旋转差 {1}（Point At、限位，或者上级缩放不均匀？）",
    "placed {#} cm and {#} (rotation) off at frame {#} (Point At, limits or a parent scaled unevenly?)":
        "第 {2} 帧位置差 {0} 厘米、旋转差 {1}（Point At、限位，或者上级缩放不均匀？）",
    "{} is {}, not {} (outside its limits?)": "{0} 是 {1}，不是 {2}（超出限位？）",
    "{} is {}, not {} at frame {#} (outside its limits?)": "第 {3} 帧的 {0} 是 {1}，不是 {2}（超出限位？）",
    "the viewport camera was not set: {}": "没能设置视口的相机：{0}",
    "the render size is {}, not {}": "渲染尺寸是 {0}，不是 {1}",
}
