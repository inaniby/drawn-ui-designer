#!/usr/bin/env python3
"""aster-t 参考适配器（L3）：中立模型 drawlib/1|1.1|1.2|1.3 -> aster-t 绳包。

用法: adapter_aster.py <模型目录> <输出绳包目录> [--glyphs 额外字形字符]
      adapter_aster.py <模型目录> <工程根> --project
生成物: 源代码/{内核,字形,组件,初始代码}.t、lib.json、组件元数据.json、
绳包.json、README.md（制作绳包工程结构；初始代码.t 只作测试入口，
制作绳包打包排除，见 tie_lib MakeTieLibPackage）。
--project（用户 2026-12-28 纠正）：UI设计工程本身即绳包工程，
输出目录即工程根，生成物直写工程根/源代码，内核.t 并入
源代码一起打包（单 .tlb 自含，用户同日选定），不新建
导出/ 目录、不再落 绳包/绘制内核 依赖绳包（旧目录不自动删）。
只重写生成物；已有同名文件非上次生成物（.t 无生成头/头哈希
不符、元数据无生成标记）具名警告并备份到
<输出目录>/.生成备份/<相对路径>.handedit.bak。
纯标准库；原生文字优先系统字体光栅（内核 绘制系统字体，
对照 HUI 纯 .t TrueType 实现移植），生成字形点阵作回退，
主机有 PIL+CJK 字体时生成，否则缺字方框+具名警告。
"""
import hashlib, json, math, os, sys, unicodedata

RESAMPLE = 64
HEADER = "// drawlib-generated: adapter=aster-t schema={schema} sha256={h}\n// 生成物，勿手改；真相在中立模型。重新生成只重写本文件。\n"
SCHEMA = "drawlib/1.1"

def sha(b): return hashlib.sha256(b).hexdigest()

def _is_previous_generated(path, old):
    """已有文件是否上次生成物（与 .t 导出器同口径）：.t 须生成头
    sha256 与正文一致（无头=用户自有文件）；元数据须带生成标记。"""
    rel = os.path.basename(path)
    if path.endswith(".t"):
        head, _, _ = old.partition(b"\n")
        marker = b"sha256="
        if marker not in head:
            return False
        recorded = head.split(marker, 1)[1].strip().decode()
        lines = old.split(b"\n", 2)
        actual = sha(lines[2]) if len(lines) > 2 else ""
        return recorded == actual
    text = old.decode("utf-8", "replace")
    if rel == "lib.json":
        return "绘制." in text and "dependencies" in text
    if rel == "绳包.json":
        return "schemaVersion" in text and (
            "sourceModel" in text or "capabilities" in text)
    if rel == "组件元数据.json":
        return "组件注册表" in text
    if rel == "README.md":
        return "绘制绳包" in text and "勿手改生成物" in text
    return False


def write_generated(path, text, out_dir=None, rel=None):
    body = text.encode("utf-8")
    if path.endswith(".t"):
        out = (HEADER.format(h=sha(body), schema=SCHEMA) + text).encode("utf-8")
    else:
        out = body
    if os.path.exists(path):
        old = open(path, "rb").read()
        if old == out:
            print(f"unchanged {path}"); return
        if not _is_previous_generated(path, old):
            if out_dir is not None and rel is not None:
                bak = os.path.join(out_dir, ".生成备份",
                                   rel + ".handedit.bak")
            else:
                bak = path + ".handedit.bak"
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            open(bak, "wb").write(old)
            print(f"警告: 生成物被手改或已有同名文件，已备份差异到 {bak}，"
                  f"现按中立模型重新生成 {path}", file=sys.stderr)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(out)
    print(f"generated {path} ({len(out)} B)")

# ---------- 几何：展平 + 弧长重采样 ----------
def cubic(p0, c1, c2, p1, n=24):
    pts = []
    for i in range(n):
        t = i / n; u = 1 - t
        pts.append((u**3*p0[0] + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*p1[0],
                    u**3*p0[1] + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*p1[1]))
    return pts

_FLAT_CACHE = {}

def _shape_key(shape):
    if shape["type"] in ("ellipse", "roundRect"):
        return (shape["type"], tuple(shape["rect"]),
                shape.get("radius", 0))
    handles = shape.get("handles")
    return (shape["type"], tuple(tuple(a) for a in shape["anchors"]),
            None if not handles else tuple(
                None if h is None else (tuple(h[0]), tuple(h[1]))
                for h in handles),
            bool(shape.get("closed")))

def flatten(shape):
    # 生成期同一形状被展开/预览/元数据反复展平：按内容缓存，
    # 返回副本防调用方改动污染。产物逐字节不变。
    key = _shape_key(shape)
    hit = _FLAT_CACHE.get(key)
    if hit is None:
        if len(_FLAT_CACHE) >= 4096:
            _FLAT_CACHE.clear()
        hit = _flatten(shape)
        _FLAT_CACHE[key] = hit
    return list(hit)

def _flatten(shape):
    if shape["type"] == "ellipse":
        x, y, w, h = shape["rect"]
        return [(x + w / 2 + w / 2 * math.cos(math.radians(a)),
                 y + h / 2 + h / 2 * math.sin(math.radians(a)))
                for a in range(0, 360, 10)]
    if shape["type"] == "roundRect":
        x, y, w, h = shape["rect"]; r = min(shape.get("radius", 0), w/2, h/2)
        pts = []
        for cx, cy, a0 in [(x+w-r, y+r, -90), (x+w-r, y+h-r, 0),
                           (x+r, y+h-r, 90), (x+r, y+r, 180)]:
            for i in range(12):
                a = math.radians(a0 + i * 90 / 12)
                pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
        return pts
    anchors = [tuple(a) for a in shape["anchors"]]
    handles = shape.get("handles")
    pts = []
    n = len(anchors)
    segs = n if shape.get("closed") else n - 1
    for i in range(segs):
        j = (i + 1) % n
        if handles and handles[i] and handles[j]:
            pts += cubic(anchors[i], tuple(handles[i][1]),
                         tuple(handles[j][0]), anchors[j])
        else:
            pts.append(anchors[i])
    if not shape.get("closed") and anchors:
        # 开放路径末锚点：逐段只追加段首会丢末点（2 点
        # thumbPath 退化单点，滑杆旋钮/拖动全失效根因）。
        pts.append(anchors[-1])
    return pts

_RESAMPLE_CACHE = {}

def resample_shape(shape, count=RESAMPLE):
    key = (_shape_key(shape), count)
    hit = _RESAMPLE_CACHE.get(key)
    if hit is None:
        if len(_RESAMPLE_CACHE) >= 4096:
            _RESAMPLE_CACHE.clear()
        hit = resample(_flatten(shape), count)
        _RESAMPLE_CACHE[key] = hit
    return list(hit)

def resample(pts, count=RESAMPLE):
    # 闭合弧长重采样，起点为展平首点
    ring = pts + [pts[0]]
    lengths = [math.hypot(ring[i+1][0]-ring[i][0], ring[i+1][1]-ring[i][1])
               for i in range(len(ring)-1)]
    total = sum(lengths)
    out, acc, seg = [], 0.0, 0
    for k in range(count):
        target = total * k / count
        while seg < len(lengths)-1 and acc + lengths[seg] < target:
            acc += lengths[seg]; seg += 1
        seglen = lengths[seg] or 1.0
        t = (target - acc) / seglen
        out.append((ring[seg][0] + (ring[seg+1][0]-ring[seg][0])*t,
                    ring[seg][1] + (ring[seg+1][1]-ring[seg][1])*t))
    return out

def parse_color(s):
    s = s.lstrip("#")
    if len(s) == 6: s += "FF"
    r, g, b, a = (int(s[i:i+2], 16) for i in (0, 2, 4, 6))
    v = (a << 24) | (r << 16) | (g << 8) | b  # ARGB
    return v - 2**32 if v >= 2**31 else v

_FNUM_CACHE = {}

def fnum(x):
    hit = _FNUM_CACHE.get(x)
    if hit is None:
        hit = f"{x:.4f}".rstrip("0").rstrip(".") + \
            (".0" if float(x) == int(x) else "")
        if len(_FNUM_CACHE) < 65536:
            _FNUM_CACHE[x] = hit
    return hit

def tstr(s):
    assert "]]" not in s
    return f"[[{s}]]"

KERNEL = r'''
包名 __PKG__

// 绘制内核（纯 .t，适配器生成）：场景求值共享层。
// 双载体分工：安卓窗口走基本库画板 Canvas/Path/Paint；
// 安卓原生窗口走 @原生表面 像素缓冲 + 本文件扫描线光栅
// 与系统字体光栅（生成字形点阵回退），不进 Java 绘制
// 通道。坐标一律 dp。
// 分支写 如果 原生表面是否启用()，lowering 只降被选分支。

@全局类
类 绘制平台
	// 平台 Java 面（最小桥，照 HUI 平台桥已趟路径）：
	// 安卓窗口宿主 View 自有子类接绘制/触摸/按键/真
	// InputConnection（基本库画板 View 非文本编辑器，
	// IMM 只给 dummy 连接吞 commitText，中文候选不上
	// 屏——HUI device34-37/2026-12-22 亲测根因）；
	// 安卓原生窗口挂 1x1 透明最小 IME view 只接输入法
	// 连接，绘制/触摸/布局仍全走原生表面。编辑器镜像
	// （文本/选区 UTF-16）焦点切换时由 .t 同步，IME
	// 发起的变更靠 super.* 跟随、不回同步（防清组字区）。
	@code
	public static android.view.View drawnHostView;
	public static boolean drawnInvalidatePending = false;
	public static android.view.View drawnImeView;
	public static String drawnEditorText = "";
	public static int drawnSelStart = 0;
	public static int drawnSelEnd = 0;
	public static int drawnInputType = android.text.InputType.TYPE_CLASS_TEXT;
	public static int drawnImeOptions =
		android.view.inputmethod.EditorInfo.IME_ACTION_DONE
		| android.view.inputmethod.EditorInfo.IME_FLAG_NO_EXTRACT_UI;
	public static int drawnImeGeneration = 0;
	public static int drawnImeInsetPx = 0;
	public static int drawnImePendingPx = 0;
	public static int drawnImeInsetGeneration = 0;
	public static int[] drawnInsetLast = new int[12];
	public static float drawnDensity(android.view.View v) {
		android.view.Display d = v.getDisplay();
		if (d != null) {
			android.util.DisplayMetrics m =
				new android.util.DisplayMetrics();
			d.getRealMetrics(m);
			if (m.density > 0.0f) return m.density;
		}
		return v.getResources().getDisplayMetrics().density;
	}
	public static void drawnPublishInsets(android.view.View v,
			android.view.WindowInsets insets) {
		int[] quad = new int[12];
		if (android.os.Build.VERSION.SDK_INT >= 30) {
			android.graphics.Insets s = insets.getInsets(
				android.view.WindowInsets.Type.statusBars());
			android.graphics.Insets n = insets.getInsets(
				android.view.WindowInsets.Type.navigationBars());
			android.graphics.Insets c = insets.getInsets(
				android.view.WindowInsets.Type.displayCutout());
			quad[0] = s.left; quad[1] = s.top;
			quad[2] = s.right; quad[3] = s.bottom;
			quad[4] = n.left; quad[5] = n.top;
			quad[6] = n.right; quad[7] = n.bottom;
			quad[8] = c.left; quad[9] = c.top;
			quad[10] = c.right; quad[11] = c.bottom;
		} else {
			quad[1] = insets.getSystemWindowInsetTop();
			quad[7] = insets.getSystemWindowInsetBottom();
		}
		if (android.os.Build.VERSION.SDK_INT >= 30) {
			int ignoring = insets.getInsetsIgnoringVisibility(
				android.view.WindowInsets.Type.statusBars()).top;
			if (ignoring > quad[1]) quad[1] = ignoring;
		}
		if (quad[1] <= 0) {
			int resId = v.getResources().getIdentifier(
				"status_bar_height", "dimen", "android");
			if (resId > 0) quad[1] = v.getResources()
				.getDimensionPixelSize(resId);
		}
		int[] loc = new int[2];
		v.getLocationOnScreen(loc);
		quad[1] = quad[1] - loc[1];
		if (quad[1] < 0) quad[1] = 0;
		boolean changed = false;
		for (int i = 0; i < 12; i++)
			if (quad[i] != drawnInsetLast[i]) changed = true;
		if (!changed) return;
		drawnInsetLast = quad;
		float density = drawnDensity(v);
		for (int kind = 1; kind <= 3; kind++) {
			int o = (kind - 1) * 4;
			#mem<绘制窗口.静态边距>(kind, quad[o], quad[o + 1],
				quad[o + 2], quad[o + 3], density);
		}
	}
	public static android.view.inputmethod.InputConnection drawnConnection(
			final android.view.View view,
			android.view.inputmethod.EditorInfo outAttrs) {
		outAttrs.inputType = drawnInputType;
		outAttrs.imeOptions = drawnImeOptions;
		outAttrs.initialSelStart = Math.max(0,
			Math.min(drawnSelStart, drawnEditorText.length()));
		outAttrs.initialSelEnd = Math.max(0,
			Math.min(drawnSelEnd, drawnEditorText.length()));
		// 真编辑器连接（非 dummy）：Editable 镜像供 IME
		// 查上下文/选区决定组词或直提交；变更转发 .t
		// 文本状态机（码点口径，UTF-16 转换在 .t 桥）。
		android.view.inputmethod.BaseInputConnection conn =
			new android.view.inputmethod.BaseInputConnection(view, true) {
			@Override public boolean commitText(CharSequence text,
					int newCursorPosition) {
				super.commitText(text, newCursorPosition);
				#mem<绘制窗口.静态上屏>(text.toString(), false);
				return true;
			}
			@Override public boolean setComposingText(CharSequence text,
					int newCursorPosition) {
				super.setComposingText(text, newCursorPosition);
				#mem<绘制窗口.静态上屏>(text.toString(), true);
				return true;
			}
			@Override public boolean finishComposingText() {
				super.finishComposingText();
				#mem<绘制窗口.静态结束组字>();
				return true;
			}
			@Override public boolean deleteSurroundingText(
					int beforeLength, int afterLength) {
				super.deleteSurroundingText(beforeLength, afterLength);
				for (int i = 0; i < beforeLength; i++)
					#mem<绘制窗口.静态按键>(67, 0, 0);
				for (int i = 0; i < afterLength; i++)
					#mem<绘制窗口.静态按键>(112, 0, 0);
				return true;
			}
			@Override public boolean deleteSurroundingTextInCodePoints(
					int beforeLength, int afterLength) {
				super.deleteSurroundingTextInCodePoints(
					beforeLength, afterLength);
				for (int i = 0; i < beforeLength; i++)
					#mem<绘制窗口.静态按键>(67, 0, 0);
				for (int i = 0; i < afterLength; i++)
					#mem<绘制窗口.静态按键>(112, 0, 0);
				return true;
			}
			@Override public boolean setSelection(int start, int end) {
				super.setSelection(start, end);
				#mem<绘制窗口.静态选区>(start, end);
				return true;
			}
			@Override public boolean performEditorAction(int actionCode) {
				if (actionCode
						!= android.view.inputmethod.EditorInfo.IME_ACTION_NONE)
					#mem<绘制窗口.静态按键>(66, 0, 0);
				return true;
			}
			@Override public boolean sendKeyEvent(android.view.KeyEvent e) {
				if (e.getAction() == android.view.KeyEvent.ACTION_DOWN) {
					int mod = ((e.getMetaState() & 193) != 0) ? 1 : 0;
					return #mem<绘制窗口.静态按键>(
						e.getKeyCode(), e.getUnicodeChar(), mod);
				}
				return true;
			}
			@Override public boolean performContextMenuAction(int id) {
				int cmd = id == android.R.id.copy ? 1
					: id == android.R.id.cut ? 2
					: id == android.R.id.paste ? 3
					: id == android.R.id.selectAll ? 4 : 0;
				if (cmd != 0) {
					#mem<绘制窗口.静态编辑命令>(cmd);
					return true;
				}
				return super.performContextMenuAction(id);
			}
		};
		android.text.Editable editable = conn.getEditable();
		if (editable != null) {
			editable.replace(0, editable.length(), drawnEditorText);
			int start = Math.max(0,
				Math.min(drawnSelStart, editable.length()));
			int end = Math.max(0,
				Math.min(drawnSelEnd, editable.length()));
			android.text.Selection.setSelection(editable, start, end);
		}
		return conn;
	}
	public static class DrawnHostView extends android.view.View {
		public DrawnHostView(android.content.Context c) {
			super(c);
			setFocusable(true);
			setFocusableInTouchMode(true);
			setImportantForAccessibility(
				IMPORTANT_FOR_ACCESSIBILITY_YES);
		}
		@Override protected void onDraw(android.graphics.Canvas canvas) {
			super.onDraw(canvas);
			drawnInvalidatePending = false;
			#mem<绘制窗口.静态绘制>(canvas);
		}
		@Override public void onConfigurationChanged(
				android.content.res.Configuration newConfig) {
			super.onConfigurationChanged(newConfig);
			requestApplyInsets();
			#mem<绘制窗口.静态配置变化>();
		}
		@Override public boolean onTouchEvent(android.view.MotionEvent e) {
			int a = e.getActionMasked();
			int act = -1;
			if (a == android.view.MotionEvent.ACTION_DOWN) act = 0;
			else if (a == android.view.MotionEvent.ACTION_MOVE) act = 1;
			else if (a == android.view.MotionEvent.ACTION_UP) act = 2;
			else if (a == android.view.MotionEvent.ACTION_CANCEL) act = 3;
			if (act >= 0)
				#mem<绘制窗口.静态触摸>(act, e.getX(), e.getY());
			return true;
		}
		@Override public boolean onKeyDown(int keyCode,
				android.view.KeyEvent e) {
			int mod = ((e.getMetaState() & 193) != 0) ? 1 : 0;
			if (#mem<绘制窗口.静态按键>(
					keyCode, e.getUnicodeChar(), mod)) return true;
			return super.onKeyDown(keyCode, e);
		}
		@Override public boolean onKeyMultiple(int keyCode,
				int repeatCount, android.view.KeyEvent e) {
			String chars = e.getCharacters();
			if (chars != null && chars.length() > 0) {
				#mem<绘制窗口.静态上屏>(chars, false);
				return true;
			}
			return super.onKeyMultiple(keyCode, repeatCount, e);
		}
		@Override public boolean onCheckIsTextEditor() { return true; }
		@Override public android.view.inputmethod.InputConnection
				onCreateInputConnection(
				android.view.inputmethod.EditorInfo outAttrs) {
			return drawnConnection(this, outAttrs);
		}
	}
	public static class DrawnImeView extends android.view.View {
		public DrawnImeView(android.content.Context c) {
			super(c);
			setFocusable(true);
			setFocusableInTouchMode(true);
			setVisibility(android.view.View.VISIBLE);
			setImportantForAccessibility(
				android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
			setAlpha(0f);
		}
		@Override public void onConfigurationChanged(
				android.content.res.Configuration newConfig) {
			super.onConfigurationChanged(newConfig);
			requestApplyInsets();
			#mem<绘制窗口.静态配置变化>();
		}
		@Override public boolean onKeyDown(int keyCode,
				android.view.KeyEvent e) {
			int mod = ((e.getMetaState() & 193) != 0) ? 1 : 0;
			if (#mem<绘制窗口.静态按键>(
					keyCode, e.getUnicodeChar(), mod)) return true;
			return super.onKeyDown(keyCode, e);
		}
		@Override public boolean onCheckIsTextEditor() { return true; }
		@Override public android.view.inputmethod.InputConnection
				onCreateInputConnection(
				android.view.inputmethod.EditorInfo outAttrs) {
			return drawnConnection(this, outAttrs);
		}
	}
	@end

	@静态
	方法 取密度(组件 : 可视化组件) : 小数
		@code
		android.view.View v = #组件.getView();
		return drawnDensity(v);
		@end
	结束 方法

	@静态
	方法 取深色(组件 : 可视化组件) : 逻辑型
		@code
		android.view.View v = #组件.getView();
		int mode = v.getResources().getConfiguration().uiMode & 48;
		return mode == 32;
		@end
	结束 方法

	@静态
	方法 取毫秒() : 整数
		@code
		return (int) android.os.SystemClock.uptimeMillis();
		@end
	结束 方法

	@静态
	方法 延迟帧(组件 : 可视化组件)
		@code
		android.view.View v = drawnHostView != null
			? drawnHostView : #组件.getView();
		v.postDelayed(new Runnable() {
			@Override public void run() {
				#mem<绘制窗口.静态动画帧>();
			}
		}, 16);
		@end
	结束 方法

	@静态
	// 合并刷新：同一帧内多次请求只 postInvalidate 一次
	// （onDraw 入口清待刷新标志；系统本身亦合并，此处
	// 省多 setter 事件的重复 JNI 调用）。
	方法 刷新宿主()
		@code
		if (drawnHostView != null && !drawnInvalidatePending) {
			drawnInvalidatePending = true;
			drawnHostView.postInvalidate();
		}
		@end
	结束 方法

	@静态
	方法 清除待刷新()
		@code
		drawnInvalidatePending = false;
		@end
	结束 方法

	// 把自有宿主 View 装到真载体 Activity 作 content
	// view（经画板 peer 的 view.getContext() 回真载体，
	// P0 实证路径；窗口.置窗口布局 调在脱离 peer 上
	// mWindow 为空整帧空白，不得用）。宿主 View 接
	// 绘制/触摸/按键/真 InputConnection/insets，全部
	// 转发 .t 分发。必须静态纯 @code。
	@静态
	方法 安装宿主(组件 : 可视化组件)
		@code
		android.view.View v = #组件.getView();
		android.app.Activity act = (android.app.Activity) v.getContext();
		// adjustResize 作旧系统兜底；targetSdk 35
		// edge-to-edge 下键盘高经 IME inset 喂根避让，
		// 不双扣（API<30 inset 恒 0）。
		act.getWindow().setSoftInputMode(
			android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN
			| android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
		drawnHostView = new DrawnHostView(act);
		act.setContentView(drawnHostView);
		// insets 监听形照 HUI/TieDirect 先例（具名变量
		// +setter；构造器匿名类/重写 onApplyWindowInsets
		// 两形被前端静默丢弃）。键盘高稳定值去抖 80ms
		// 应用，收起回 0 立即恢复；返回 insets 不消费。
		android.view.View.OnApplyWindowInsetsListener insetsListener =
			new android.view.View.OnApplyWindowInsetsListener() {
			public android.view.WindowInsets onApplyWindowInsets(
					android.view.View view,
					android.view.WindowInsets insets) {
				int bottom = 0;
				if (android.os.Build.VERSION.SDK_INT >= 30)
					bottom = insets.getInsets(
						android.view.WindowInsets.Type.ime()).bottom;
				drawnPublishInsets(view, insets);
				drawnImePendingPx = bottom;
				drawnImeInsetGeneration = drawnImeInsetGeneration + 1;
				if (bottom == 0) {
					if (drawnImeInsetPx != 0) {
						drawnImeInsetPx = 0;
						#mem<绘制窗口.静态键盘高>(0, drawnDensity(view));
					}
				} else {
					#mem<绘制平台.延迟应用键盘高>(
						drawnImeInsetGeneration);
				}
				return insets;
			}
		};
		drawnHostView.setOnApplyWindowInsetsListener(insetsListener);
		drawnHostView.requestApplyInsets();
		drawnHostView.requestFocus();
		@end
	结束 方法

__EDIT_PLATFORM__

	// 焦点变化无障碍播报（安卓窗口载体）：宿主 View
	// announceForAccessibility；原生载体无 TalkBack
	// 通道，只记录 绘制窗口.最近焦点播报（具名残差）。
	// 图层混合模式（安卓窗口）：基本库 画笔对象 无混合/
	// PorterDuff API（载荷基本库 安卓_画板.t 实查），走
	// @code 给 Paint 设 PorterDuffXfermode；模式码
	// 0 normal（清除）1 multiply 2 screen 3 overlay。
	@静态
	方法 设置画笔混合(画笔 : 画笔对象, 模式 : 整数)
		@code
		if (#模式 == 1) {
			#画笔.setXfermode(new android.graphics.PorterDuffXfermode(
				android.graphics.PorterDuff.Mode.MULTIPLY));
		} else if (#模式 == 2) {
			#画笔.setXfermode(new android.graphics.PorterDuffXfermode(
				android.graphics.PorterDuff.Mode.SCREEN));
		} else if (#模式 == 3) {
			#画笔.setXfermode(new android.graphics.PorterDuffXfermode(
				android.graphics.PorterDuff.Mode.OVERLAY));
		} else {
			#画笔.setXfermode(null);
		}
		@end
	结束 方法

	// C4 描边样式（安卓窗口）：基本库 画笔对象 无端点/
	// 连接/虚线 API，走 @code 设 Paint cap/join/DashPathEffect；
	// 每次描边都设（画笔缓存复用，缺省清虚线）。端点码
	// 0平 1圆 2方，连接码 0尖 1圆 2斜。
	@静态
	方法 设置画笔描边(画笔 : 画笔对象, 端点 : 整数, 连接 : 整数, 段px : 小数, 隙px : 小数, 偏px : 小数)
		@code
		if (#端点 == 1) {
			#画笔.setStrokeCap(android.graphics.Paint.Cap.ROUND);
		} else if (#端点 == 2) {
			#画笔.setStrokeCap(android.graphics.Paint.Cap.SQUARE);
		} else {
			#画笔.setStrokeCap(android.graphics.Paint.Cap.BUTT);
		}
		if (#连接 == 1) {
			#画笔.setStrokeJoin(android.graphics.Paint.Join.ROUND);
		} else if (#连接 == 2) {
			#画笔.setStrokeJoin(android.graphics.Paint.Join.BEVEL);
		} else {
			#画笔.setStrokeJoin(android.graphics.Paint.Join.MITER);
		}
		if (#段px > 0.0 && #隙px > 0.0) {
			#画笔.setPathEffect(new android.graphics.DashPathEffect(
				new float[]{(float)#段px, (float)#隙px},
				(float)#偏px));
		} else {
			#画笔.setPathEffect(null);
		}
		@end
	结束 方法

	// C4 描边对齐（安卓窗口）：内=clipPath 后双倍线宽居中
	// 描边（内半边恰为线宽），外=clipOutPath（API 26+，
	// minSdk 26）同理。对齐码 1内 2外。
	@静态
	方法 裁剪描边对齐(画布 : 画布对象, 路径 : 绘图路径, 对齐 : 整数)
		@code
		if (#对齐 == 1) {
			#画布.clipPath(#路径);
		} else if (#对齐 == 2) {
			#画布.clipOutPath(#路径);
		}
		@end
	结束 方法

	@静态
	方法 无障碍播报(组件 : 可视化组件, 文本内容 : 文本)
		@code
		if (drawnHostView != null) {
			drawnHostView.announceForAccessibility(#文本内容);
			return;
		}
		android.view.View v = #组件.getView();
		v.announceForAccessibility(#文本内容);
		@end
	结束 方法
结束 类

// 画布抽象：填充/描边多边形（顶点 dp 表，点数个点）、
// 文字（矩形内单行，居中或左对齐）、背景填充。
// 颜色为 ARGB 整数，不透明度 0..1 另乘。
类 绘制画布
	// 渐变分带期间置真：安卓载体关 AA 免相邻带边缘
	// 双重覆盖出条纹（真机 seam mono 0.65），描边盖外缘。
	变量 渐变带模式 : 逻辑型 = 假
	// 图层混合模式状态：0 normal 1 multiply 2 screen
	// 3 overlay。描述绘制路径/文本/画笔在绘制前设置、
	// 绘后复位 0；阴影/backdrop/编辑 chrome 恒 0。
	// 安卓载体在 取画笔 时把状态同步到 Paint xfermode，
	// 原生光栅在 混合像素 按公式与底色混合。
	变量 混合模式 : 整数 = 0
	// 视口裁剪（性能）：窗口每帧设置视口矩形（dp，绝对
	// 坐标，含根滚动偏移后的排布坐标）；组件 bounds 与
	// 视口不交跳过本体绘制（子组件仍逐个判定，溢出子
	// 组件不误杀），填充/描边/文字按包围盒+当前平移
	// 裁剪。视口未设置（预览/离线调用）恒不裁剪。
	变量 视口左 : 小数 = 0.0
	变量 视口上 : 小数 = 0.0
	变量 视口右 : 小数 = 0.0
	变量 视口下 : 小数 = 0.0
	变量 视口有效 : 逻辑型 = 假
	变量 变换横 : 小数 = 0.0
	变量 变换纵 : 小数 = 0.0
	变量 变换栈横 : 小数[8]
	变量 变换栈纵 : 小数[8]
	变量 变换栈深 : 整数 = 0
	// 曲线平滑：64 点重采样顶点直连成折线段感（手绘线条
	// 一段一段根因），绘制时以顶点为控制点、中点为端点
	// 走二次贝塞尔一笔画；锐角（转角>55°）保留顶点不圆
	// 掉星角/勾尖。渐变带模式抑制（裁剪带多边形不平滑）。
	变量 平滑中 : 逻辑型 = 假
	方法 计算平滑顶点(顶点 : 小数[], 点数 : 整数, 平滑表 : 小数[]) : 整数
		变量 出数 : 整数 = 0
		变量 i : 整数 = 0
		循环(i < 点数 且 出数 < 2040)
			变量 前 : 整数 = i - 1
			如果 前 < 0 则
				前 = 点数 - 1
			结束 如果
			变量 后 : 整数 = i + 1
			如果 后 >= 点数 则
				后 = 0
			结束 如果
			变量 横 : 小数 = 顶点[i * 2]
			变量 纵 : 小数 = 顶点[i * 2 + 1]
			变量 起横 : 小数 = (顶点[前 * 2] + 横) / 2.0
			变量 起纵 : 小数 = (顶点[前 * 2 + 1] + 纵) / 2.0
			变量 止横 : 小数 = (横 + 顶点[后 * 2]) / 2.0
			变量 止纵 : 小数 = (纵 + 顶点[后 * 2 + 1]) / 2.0
			变量 入横 : 小数 = 横 - 顶点[前 * 2]
			变量 入纵 : 小数 = 纵 - 顶点[前 * 2 + 1]
			变量 出横 : 小数 = 顶点[后 * 2] - 横
			变量 出纵 : 小数 = 顶点[后 * 2 + 1] - 纵
			变量 入长 : 小数 = 入横 * 入横 + 入纵 * 入纵
			变量 出长 : 小数 = 出横 * 出横 + 出纵 * 出纵
			变量 余弦 : 小数 = 1.0
			如果 入长 > 0.0001 且 出长 > 0.0001 则
				变量 分母 : 小数 = 入长 * 出长
				变量 根 : 小数 = 分母
				变量 猜 : 小数 = 分母 / 2.0 + 0.5
				变量 迭代 : 整数 = 0
				循环(迭代 < 12)
					猜 = (猜 + 分母 / 猜) / 2.0
					迭代 = 迭代 + 1
				结束 循环
				根 = 猜
				余弦 = (入横 * 出横 + 入纵 * 出纵) / 根
			结束 如果
			如果 余弦 < 0.57 则
				平滑表[出数 * 2] = 横
				平滑表[出数 * 2 + 1] = 纵
				出数 = 出数 + 1
				平滑表[出数 * 2] = 止横
				平滑表[出数 * 2 + 1] = 止纵
				出数 = 出数 + 1
			否则
				变量 分段 : 整数 = 4
				如果 余弦 > 0.99 则
					分段 = 2
				否则 余弦 > 0.94
					分段 = 3
				结束 如果
				变量 j : 整数 = 1
				循环(j <= 分段)
					变量 t : 小数 = (j : 小数) / (分段 : 小数)
					变量 u : 小数 = 1.0 - t
					平滑表[出数 * 2] = u * u * 起横 + 2.0 * u * t * 横 + t * t * 止横
					平滑表[出数 * 2 + 1] = u * u * 起纵 + 2.0 * u * t * 纵 + t * t * 止纵
					出数 = 出数 + 1
					j = j + 1
				结束 循环
			结束 如果
			i = i + 1
		结束 循环
		返回 出数
	结束 方法

	方法 设置混合模式(模式 : 整数)
		混合模式 = 模式
	结束 方法
	方法 设置视口(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数)
		视口左 = 左
		视口上 = 上
		视口右 = 右
		视口下 = 下
		视口有效 = 真
	结束 方法
	方法 复位视口变换()
		视口有效 = 假
		变换横 = 0.0
		变换纵 = 0.0
		变换栈深 = 0
	结束 方法
	方法 记录平移(横移 : 小数, 纵移 : 小数)
		变换横 = 变换横 + 横移
		变换纵 = 变换纵 + 纵移
	结束 方法
	方法 记录保存()
		如果 变换栈深 < 8 则
			变换栈横[变换栈深] = 变换横
			变换栈纵[变换栈深] = 变换纵
			变换栈深 = 变换栈深 + 1
		结束 如果
	结束 方法
	方法 记录恢复()
		如果 变换栈深 > 0 则
			变换栈深 = 变换栈深 - 1
			变换横 = 变换栈横[变换栈深]
			变换纵 = 变换栈纵[变换栈深]
		结束 如果
	结束 方法
	// 矩形（绘制坐标）加当前平移后与视口相交判定；
	// 扩边容阴影/描边/浮层溢出。
	方法 视口相交(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数,
			扩边 : 小数) : 逻辑型
		如果 视口有效 == 假 则
			返回 真
		结束 如果
		返回 右 + 变换横 + 扩边 > 视口左
			且 左 + 变换横 - 扩边 < 视口右
			且 下 + 变换纵 + 扩边 > 视口上
			且 上 + 变换纵 - 扩边 < 视口下
	结束 方法
	方法 顶点在视口外(顶点 : 小数[], 点数 : 整数,
			扩边 : 小数) : 逻辑型
		如果 视口有效 == 假 或 点数 < 1 则
			返回 假
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		返回 本对象.视口相交(最小横, 最小纵, 最大横, 最大纵,
			扩边) == 假
	结束 方法
	@虚拟方法
	方法 填充背景(颜色 : 整数)
	结束 方法
	@虚拟方法
	方法 填充多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数)
	结束 方法
	@虚拟方法
	方法 描边多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数, 线宽 : 小数)
	结束 方法
	@虚拟方法
	方法 画文字(左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 内容 : 文本, 字号 : 小数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型, 居中 : 逻辑型, 字距 : 小数)
	结束 方法
	@虚拟方法
	方法 保存状态()
	结束 方法
	@虚拟方法
	方法 恢复状态()
	结束 方法
	@虚拟方法
	方法 平移画布(横移 : 小数, 纵移 : 小数)
	结束 方法
	@虚拟方法
	方法 裁剪矩形(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数)
	结束 方法
	@虚拟方法
	方法 毛玻璃多边形(顶点 : 小数[], 点数 : 整数, 模糊 : 小数, 色调 : 整数, 不透明度 : 小数)
	结束 方法

	方法 填充矩形(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数, 颜色 : 整数, 不透明度 : 小数)
		变量 表 : 小数[8]
		表[0] = 左
		表[1] = 上
		表[2] = 右
		表[3] = 上
		表[4] = 右
		表[5] = 下
		表[6] = 左
		表[7] = 下
		本对象.填充多边形(表, 4, 颜色, 不透明度)
	结束 方法

	// 线性渐变填充（双载体同算法）：沿渐变轴把多边形
	// 切 72 带（Sutherland 半平面裁剪；24 带真机条纹可见，
	// device 判定 seam jump 27.6），每带中心色由
	// 停靠点插值，再走各载体 填充多边形。轴为单位向量
	// （生成期由角度算好），停靠位置 0..1、停靠色 ARGB。
	方法 填充渐变多边形(顶点 : 小数[], 点数 : 整数, 轴横 : 小数, 轴纵 : 小数, 停靠位 : 小数[], 停靠色 : 整数[], 停靠数 : 整数, 不透明度 : 小数)
		如果 点数 < 3 或 停靠数 < 1 或 不透明度 <= 0.0 则
			返回()
		结束 如果
		变量 最小投影 : 小数 = 顶点[0] * 轴横 + 顶点[1] * 轴纵
		变量 最大投影 : 小数 = 最小投影
		变量 i : 整数 = 1
		循环(i < 点数)
			变量 投影 : 小数 = 顶点[i * 2] * 轴横 + 顶点[i * 2 + 1] * 轴纵
			如果 投影 < 最小投影 则
				最小投影 = 投影
			结束 如果
			如果 投影 > 最大投影 则
				最大投影 = 投影
			结束 如果
			i = i + 1
		结束 循环
		变量 跨度 : 小数 = 最大投影 - 最小投影
		如果 跨度 <= 0.001 则
			本对象.填充多边形(顶点, 点数, 停靠色[0], 不透明度)
			返回()
		结束 如果
		变量 带数 : 整数 = 72
		变量 裁剪表 : 小数[512]
		变量 中转表 : 小数[512]
		变量 带 : 整数 = 0
		渐变带模式 = 真
		循环(带 < 带数)
			变量 带起 : 小数 = 最小投影 + 跨度 * (带 : 小数) / (带数 : 小数)
			变量 带止 : 小数 = 最小投影 + 跨度 * ((带 + 1) : 小数) / (带数 : 小数)
			变量 裁剪数 : 整数 = 0
			变量 源表 : 小数[] = 顶点
			变量 源数 : 整数 = 点数
			变量 遍 : 整数 = 0
			循环(遍 < 2)
				变量 界 : 小数 = 带起
				变量 保大 : 逻辑型 = 真
				如果 遍 == 1 则
					界 = 带止
					保大 = 假
				结束 如果
				裁剪数 = 0
				变量 e : 整数 = 0
				循环(e < 源数)
					变量 下一 : 整数 = e + 1
					如果 下一 >= 源数 则
						下一 = 0
					结束 如果
					变量 横1 : 小数 = 源表[e * 2]
					变量 纵1 : 小数 = 源表[e * 2 + 1]
					变量 横2 : 小数 = 源表[下一 * 2]
					变量 纵2 : 小数 = 源表[下一 * 2 + 1]
					变量 投1 : 小数 = 横1 * 轴横 + 纵1 * 轴纵
					变量 投2 : 小数 = 横2 * 轴横 + 纵2 * 轴纵
					变量 内1 : 逻辑型 = 投1 >= 界
					变量 内2 : 逻辑型 = 投2 >= 界
					如果 保大 == 假 则
						内1 = 投1 <= 界
						内2 = 投2 <= 界
					结束 如果
					如果 内1 则
						裁剪表[裁剪数 * 2] = 横1
						裁剪表[裁剪数 * 2 + 1] = 纵1
						裁剪数 = 裁剪数 + 1
					结束 如果
					如果 内1 != 内2 则
						变量 比例 : 小数 = (界 - 投1) / (投2 - 投1)
						裁剪表[裁剪数 * 2] = 横1 + (横2 - 横1) * 比例
						裁剪表[裁剪数 * 2 + 1] = 纵1 + (纵2 - 纵1) * 比例
						裁剪数 = 裁剪数 + 1
					结束 如果
					e = e + 1
				结束 循环
				源表 = 裁剪表
				源数 = 裁剪数
				遍 = 遍 + 1
				如果 遍 == 1 则
					变量 k : 整数 = 0
					循环(k < 裁剪数 * 2)
						中转表[k] = 裁剪表[k]
						k = k + 1
					结束 循环
					源表 = 中转表
				结束 如果
			结束 循环
			如果 裁剪数 >= 3 则
				变量 中心比 : 小数 = ((带 : 小数) + 0.5) / (带数 : 小数)
				变量 带色 : 整数 = 绘制颜色工具.停靠求色(停靠位, 停靠色, 停靠数, 中心比)
				本对象.填充多边形(裁剪表, 裁剪数, 带色, 不透明度)
			结束 如果
			带 = 带 + 1
		结束 循环
		渐变带模式 = 假
	结束 方法

	// C4 描边样式状态（描述绘制设置、绘后复位；缺省
	// 平端/尖连接/居中/实线与旧渲染逐字节一致）。
	// 端点 0平 1圆 2方；连接 0尖 1圆 2斜；
	// 对齐 0中 1内 2外；虚线段<=0 或间隙<=0 为实线。
	变量 描边虚线段 : 小数 = 0.0
	变量 描边虚线隙 : 小数 = 0.0
	变量 描边虚线偏 : 小数 = 0.0
	变量 描边端点 : 整数 = 0
	变量 描边连接 : 整数 = 0
	变量 描边对齐 : 整数 = 0

	方法 设置描边样式(段 : 小数, 隙 : 小数, 偏 : 小数, 端点 : 整数, 连接 : 整数, 对齐 : 整数)
		描边虚线段 = 段
		描边虚线隙 = 隙
		描边虚线偏 = 偏
		描边端点 = 端点
		描边连接 = 连接
		描边对齐 = 对齐
	结束 方法

	方法 复位描边样式()
		本对象.设置描边样式(0.0, 0.0, 0.0, 0, 0, 0)
	结束 方法

	// 牛顿开方（内核无 sqrt 原语；8 轮足够 dp 精度）。
	方法 开方近似(值 : 小数) : 小数
		如果 值 <= 0.0 则
			返回 0.0
		结束 如果
		变量 猜 : 小数 = 值 / 2.0
		如果 猜 < 1.0 则
			猜 = 1.0
		结束 如果
		变量 i : 整数 = 0
		循环(i < 10)
			猜 = (猜 + 值 / 猜) / 2.0
			i = i + 1
		结束 循环
		返回 猜
	结束 方法

	// 虚线相位归一：弧长 s 处是否落在实段。
	方法 虚线实段(弧长 : 小数) : 逻辑型
		如果 描边虚线段 <= 0.0 或 描边虚线隙 <= 0.0 则
			返回 真
		结束 如果
		变量 周期 : 小数 = 描边虚线段 + 描边虚线隙
		变量 相位 : 小数 = 弧长 + 描边虚线偏
		变量 商 : 整数 = (相位 / 周期 : 整数)
		相位 = 相位 - (商 : 小数) * 周期
		如果 相位 < 0.0 则
			相位 = 相位 + 周期
		结束 如果
		返回 相位 < 描边虚线段
	结束 方法

	// 径向渐变填充（双载体同算法）：中心/半径为顶点包围盒
	// 相对值（半径为长边比例）；先以末停靠色填全形（半径外
	// 区域），再 28 层同心带由外向内叠（多边形与 40 边圆
	// Sutherland 裁剪）。不透明停靠色精确；半透明停靠色内层
	// 叠加加深（具名残差，同线性分带口径外）。
	方法 填充径向渐变多边形(顶点 : 小数[], 点数 : 整数, 中心横比 : 小数, 中心纵比 : 小数, 半径比 : 小数, 停靠位 : 小数[], 停靠色 : 整数[], 停靠数 : 整数, 不透明度 : 小数)
		如果 点数 < 3 或 停靠数 < 1 或 不透明度 <= 0.0 则
			返回()
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		变量 宽 : 小数 = 最大横 - 最小横
		变量 高 : 小数 = 最大纵 - 最小纵
		变量 长边 : 小数 = 宽
		如果 高 > 长边 则
			长边 = 高
		结束 如果
		变量 中心横 : 小数 = 最小横 + 中心横比 * 宽
		变量 中心纵 : 小数 = 最小纵 + 中心纵比 * 高
		变量 半径 : 小数 = 半径比 * 长边
		如果 半径 <= 0.001 则
			本对象.填充多边形(顶点, 点数, 停靠色[0], 不透明度)
			返回()
		结束 如果
		渐变带模式 = 真
		本对象.填充多边形(顶点, 点数,
			绘制颜色工具.停靠求色(停靠位, 停靠色, 停靠数, 1.0),
			不透明度)
		变量 带数 : 整数 = 28
		变量 带 : 整数 = 0
		循环(带 < 带数)
			变量 带半径 : 小数 = 半径 * ((带数 - 带) : 小数) / (带数 : 小数)
			// 40 边圆（旋转递推，步角 9 度）
			变量 圆表 : 小数[80]
			变量 圆横 : 小数 = 带半径
			变量 圆纵 : 小数 = 0.0
			变量 c : 整数 = 0
			循环(c < 40)
				圆表[c * 2] = 中心横 + 圆横
				圆表[c * 2 + 1] = 中心纵 + 圆纵
				变量 新横 : 小数 = 圆横 * 0.98768834 - 圆纵 * 0.15643447
				圆纵 = 圆横 * 0.15643447 + 圆纵 * 0.98768834
				圆横 = 新横
				c = c + 1
			结束 循环
			// Sutherland：多边形逐边裁入凸圆
			变量 源表 : 小数[1024]
			变量 出表 : 小数[1024]
			变量 源数 : 整数 = 点数
			变量 k : 整数 = 0
			循环(k < 点数 * 2)
				源表[k] = 顶点[k]
				k = k + 1
			结束 循环
			变量 边 : 整数 = 0
			循环(边 < 40 且 源数 > 0)
				变量 下边 : 整数 = 边 + 1
				如果 下边 >= 40 则
					下边 = 0
				结束 如果
				变量 边横1 : 小数 = 圆表[边 * 2]
				变量 边纵1 : 小数 = 圆表[边 * 2 + 1]
				变量 边差横 : 小数 = 圆表[下边 * 2] - 边横1
				变量 边差纵 : 小数 = 圆表[下边 * 2 + 1] - 边纵1
				变量 出数 : 整数 = 0
				变量 e : 整数 = 0
				循环(e < 源数)
					变量 下一 : 整数 = e + 1
					如果 下一 >= 源数 则
						下一 = 0
					结束 如果
					变量 横1 : 小数 = 源表[e * 2]
					变量 纵1 : 小数 = 源表[e * 2 + 1]
					变量 横2 : 小数 = 源表[下一 * 2]
					变量 纵2 : 小数 = 源表[下一 * 2 + 1]
					变量 叉1 : 小数 = 边差横 * (纵1 - 边纵1) - 边差纵 * (横1 - 边横1)
					变量 叉2 : 小数 = 边差横 * (纵2 - 边纵1) - 边差纵 * (横2 - 边横1)
					变量 内1 : 逻辑型 = 叉1 >= 0.0
					变量 内2 : 逻辑型 = 叉2 >= 0.0
					如果 内1 则
						出表[出数 * 2] = 横1
						出表[出数 * 2 + 1] = 纵1
						出数 = 出数 + 1
					结束 如果
					如果 内1 != 内2 则
						变量 比例 : 小数 = 叉1 / (叉1 - 叉2)
						出表[出数 * 2] = 横1 + (横2 - 横1) * 比例
						出表[出数 * 2 + 1] = 纵1 + (纵2 - 纵1) * 比例
						出数 = 出数 + 1
					结束 如果
					e = e + 1
				结束 循环
				源数 = 出数
				变量 m : 整数 = 0
				循环(m < 源数 * 2)
					源表[m] = 出表[m]
					m = m + 1
				结束 循环
				边 = 边 + 1
			结束 循环
			如果 源数 >= 3 则
				变量 带比 : 小数 = ((带数 - 带) : 小数 - 0.5) / (带数 : 小数)
				本对象.填充多边形(源表, 源数,
					绘制颜色工具.停靠求色(停靠位, 停靠色, 停靠数, 带比),
					不透明度)
			结束 如果
			带 = 带 + 1
		结束 循环
		渐变带模式 = 假
	结束 方法

	// 渐变描边（双载体同算法）：沿闭合轮廓弧长采样盖八边
	// 圆盘（步距线宽/3），色由线性投影比/径向距离比停靠
	// 求色；虚线按弧长门控、方端点扩实段、圆端点圆盘天然、
	// 平端点近圆与尖/斜连接近圆为具名残差；对齐移圆心。
	// 种类 2 线性（轴横/轴纵为单位轴）3 径向（中心比/半径比）。
	方法 描边渐变多边形(顶点 : 小数[], 点数 : 整数, 种类 : 整数, 轴横 : 小数, 轴纵 : 小数, 半径比 : 小数, 停靠位 : 小数[], 停靠色 : 整数[], 停靠数 : 整数, 不透明度 : 小数, 线宽 : 小数)
		如果 点数 < 2 或 停靠数 < 1 或 不透明度 <= 0.0 或 线宽 <= 0.0 则
			返回()
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 最小投影 : 小数 = 顶点[0] * 轴横 + 顶点[1] * 轴纵
		变量 最大投影 : 小数 = 最小投影
		变量 面积2 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i < 点数)
			变量 下一 : 整数 = i + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			面积2 = 面积2 + 顶点[i * 2] * 顶点[下一 * 2 + 1]
				- 顶点[下一 * 2] * 顶点[i * 2 + 1]
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			变量 投影 : 小数 = 顶点[i * 2] * 轴横 + 顶点[i * 2 + 1] * 轴纵
			如果 投影 < 最小投影 则
				最小投影 = 投影
			结束 如果
			如果 投影 > 最大投影 则
				最大投影 = 投影
			结束 如果
			i = i + 1
		结束 循环
		变量 宽 : 小数 = 最大横 - 最小横
		变量 高 : 小数 = 最大纵 - 最小纵
		变量 长边 : 小数 = 宽
		如果 高 > 长边 则
			长边 = 高
		结束 如果
		变量 中心横 : 小数 = 最小横 + 轴横 * 宽
		变量 中心纵 : 小数 = 最小纵 + 轴纵 * 高
		变量 半径 : 小数 = 半径比 * 长边
		变量 移距 : 小数 = 0.0
		如果 描边对齐 == 1 则
			移距 = 线宽 / 2.0
			如果 面积2 < 0.0 则
				移距 = 0.0 - 移距
			结束 如果
		结束 如果
		如果 描边对齐 == 2 则
			移距 = 0.0 - 线宽 / 2.0
			如果 面积2 < 0.0 则
				移距 = 线宽 / 2.0
			结束 如果
		结束 如果
		变量 步距 : 小数 = 线宽 / 3.0
		如果 步距 < 0.75 则
			步距 = 0.75
		结束 如果
		变量 弧长 : 小数 = 0.0
		变量 e : 整数 = 0
		循环(e < 点数)
			变量 下一 : 整数 = e + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			变量 横1 : 小数 = 顶点[e * 2]
			变量 纵1 : 小数 = 顶点[e * 2 + 1]
			变量 差横 : 小数 = 顶点[下一 * 2] - 横1
			变量 差纵 : 小数 = 顶点[下一 * 2 + 1] - 纵1
			变量 段长 : 小数 = 本对象.开方近似(差横 * 差横 + 差纵 * 差纵)
			如果 段长 > 0.001 则
				变量 法横 : 小数 = (0.0 - 差纵) / 段长
				变量 法纵 : 小数 = 差横 / 段长
				变量 步数 : 整数 = (段长 / 步距 : 整数) + 1
				变量 s : 整数 = 0
				循环(s < 步数)
					变量 段内 : 小数 = 段长 * ((s : 小数) + 0.5) / (步数 : 小数)
					变量 实段 : 逻辑型 = 本对象.虚线实段(弧长 + 段内)
					如果 实段 == 假 且 描边端点 == 2 则
						// 方端点：实段两端各扩线宽/2
						实段 = 本对象.虚线实段(弧长 + 段内 + 线宽 / 2.0)
							或 本对象.虚线实段(弧长 + 段内 - 线宽 / 2.0)
					结束 如果
					如果 实段 则
						变量 圆横 : 小数 = 横1 + 差横 * 段内 / 段长 + 法横 * 移距
						变量 圆纵 : 小数 = 纵1 + 差纵 * 段内 / 段长 + 法纵 * 移距
						变量 比例 : 小数 = 0.0
						如果 种类 == 3 则
							如果 半径 > 0.001 则
								变量 距横 : 小数 = 圆横 - 中心横
								变量 距纵 : 小数 = 圆纵 - 中心纵
								比例 = 本对象.开方近似(距横 * 距横 + 距纵 * 距纵) / 半径
							结束 如果
						否则
							如果 最大投影 - 最小投影 > 0.001 则
								比例 = (圆横 * 轴横 + 圆纵 * 轴纵 - 最小投影)
									/ (最大投影 - 最小投影)
							结束 如果
						结束 如果
						变量 盘色 : 整数 = 绘制颜色工具.停靠求色(
							停靠位, 停靠色, 停靠数, 比例)
						变量 盘半径 : 小数 = 线宽 / 2.0
						变量 盘表 : 小数[16]
						变量 盘横 : 小数 = 盘半径
						变量 盘纵 : 小数 = 0.0
						变量 c : 整数 = 0
						循环(c < 8)
							盘表[c * 2] = 圆横 + 盘横
							盘表[c * 2 + 1] = 圆纵 + 盘纵
							变量 新横 : 小数 = 盘横 * 0.70710678 - 盘纵 * 0.70710678
							盘纵 = 盘横 * 0.70710678 + 盘纵 * 0.70710678
							盘横 = 新横
							c = c + 1
						结束 循环
						本对象.填充多边形(盘表, 8, 盘色, 不透明度)
					结束 如果
					s = s + 1
				结束 循环
				弧长 = 弧长 + 段长
			结束 如果
			e = e + 1
		结束 循环
	结束 方法

	// 阴影（双载体同算法）：本体多边形偏移 (dx,dy) 后
	// 在模糊半径内 3x3 多遍低 alpha 填充，中心叠深、
	// 边缘渐淡。blur<=0 时单遍。
	方法 阴影多边形(顶点 : 小数[], 点数 : 整数, 偏移横 : 小数, 偏移纵 : 小数, 模糊 : 小数, 颜色 : 整数, 不透明度 : 小数)
		如果 点数 < 3 或 不透明度 <= 0.0 则
			返回()
		结束 如果
		变量 临时表 : 小数[512]
		变量 步 : 小数 = 模糊 / 2.0
		变量 每遍 : 小数 = 不透明度
		变量 格 : 整数 = 1
		如果 模糊 > 0.5 则
			每遍 = 不透明度 * 0.22
			格 = 3
		结束 如果
		变量 gx : 整数 = 0
		循环(gx < 格)
			变量 gy : 整数 = 0
			循环(gy < 格)
				变量 额外横 : 小数 = 0.0
				变量 额外纵 : 小数 = 0.0
				如果 格 == 3 则
					额外横 = ((gx - 1) : 小数) * 步
					额外纵 = ((gy - 1) : 小数) * 步
				结束 如果
				变量 i : 整数 = 0
				循环(i < 点数)
					临时表[i * 2] = 顶点[i * 2] + 偏移横 + 额外横
					临时表[i * 2 + 1] = 顶点[i * 2 + 1] + 偏移纵 + 额外纵
					i = i + 1
				结束 循环
				本对象.填充多边形(临时表, 点数, 颜色, 每遍)
				gy = gy + 1
			结束 循环
			gx = gx + 1
		结束 循环
	结束 方法
__BRUSH_CANVAS__结束 类

@全局类
类 绘制颜色工具
	@静态
	方法 合成透明度(颜色 : 整数, 不透明度 : 小数) : 整数
		变量 源透明 : 整数 = ((颜色 & -16777216) / 16777216) & 255
		变量 有效 : 整数 = (((源透明 : 小数) * 不透明度 + 0.5) : 整数)
		如果 有效 < 0 则
			有效 = 0
		结束 如果
		如果 有效 > 255 则
			有效 = 255
		结束 如果
		返回 (颜色 & 16777215) | (有效 * 16777216)
	结束 方法

	@静态
	方法 插值色(色一 : 整数, 色二 : 整数, 比例 : 小数) : 整数
		变量 透明 : 整数 = (((((色一 & -16777216) / 16777216) & 255) : 小数) + (((((色二 & -16777216) / 16777216) & 255) - (((色一 & -16777216) / 16777216) & 255)) : 小数) * 比例 + 0.5) : 整数
		变量 红 : 整数 = ((((色一 & 16711680) / 65536) : 小数) + ((((色二 & 16711680) / 65536) - ((色一 & 16711680) / 65536)) : 小数) * 比例 + 0.5) : 整数
		变量 绿 : 整数 = ((((色一 & 65280) / 256) : 小数) + ((((色二 & 65280) / 256) - ((色一 & 65280) / 256)) : 小数) * 比例 + 0.5) : 整数
		变量 蓝 : 整数 = (((色一 & 255) : 小数) + (((色二 & 255) - (色一 & 255)) : 小数) * 比例 + 0.5) : 整数
		返回 (透明 * 16777216) | (红 * 65536) | (绿 * 256) | 蓝
	结束 方法

__GLASS_COLOR__

	@静态
	方法 停靠求色(停靠位 : 小数[], 停靠色 : 整数[], 停靠数 : 整数, 比例 : 小数) : 整数
		如果 比例 <= 停靠位[0] 则
			返回 停靠色[0]
		结束 如果
		如果 比例 >= 停靠位[停靠数 - 1] 则
			返回 停靠色[停靠数 - 1]
		结束 如果
		变量 i : 整数 = 1
		循环(i < 停靠数)
			如果 比例 <= 停靠位[i] 则
				变量 段比 : 小数 = (比例 - 停靠位[i - 1]) / (停靠位[i] - 停靠位[i - 1])
				返回 绘制颜色工具.插值色(停靠色[i - 1], 停靠色[i], 段比)
			结束 如果
			i = i + 1
		结束 循环
		返回 停靠色[停靠数 - 1]
	结束 方法
结束 类

// 安卓窗口画布：基本库 画布对象/绘图路径/画笔对象。
类 绘制安卓画布 : 绘制画布
	变量 目标画布 : 画布对象?
	变量 真画布 : 画布对象?
	变量 密度 : 小数 = 1.0
	变量 画笔缓存 : 画笔对象?
	变量 已应用混合模式 : 整数 = -1
	// 整帧离屏（毛玻璃真 backdrop）：硬件画布读不到已绘像素，
	// 含毛玻璃的帧先绘入复用 Bitmap（尺寸变才重建），毛玻璃
	// 读其像素盒式模糊贴回，帧末整图贴到真画布。不假装。
	变量 离屏位图 : 位图对象?
	变量 离屏画布 : 画布对象?
	变量 离屏宽px : 整数 = 0
	变量 离屏高px : 整数 = 0
	变量 毛玻璃位图 : 位图对象?
	变量 毛玻璃宽px : 整数 = 0
	变量 毛玻璃高px : 整数 = 0
	变量 离屏帧有效 : 逻辑型 = 假
	// Path 复用（性能）：单个 Path 对象 rewind 重建，
	// 填充与描边同顶点（同帧连续调用）直接命中缓存，
	// 不再各新建 Path 重建同路径；顶点副本逐值比对
	// 判定命中（滚动帧首点即不同、早退重建）。
	变量 路径缓存 : 绘图路径?
	变量 路径缓存表 : 小数[8192]
	变量 路径缓存点数 : 整数 = -1
	变量 路径缓存密度 : 小数 = 0.0

	// 位图配置.ARGB_8888 是基本库 @静态常量（无初值、靠
	// @code static 块赋值），其值无 Java 半、降低为 null，
	// Bitmap.createBitmap(w,h,null) 抛 NPE 被叶子胶水吞掉，
	// 整帧不绘不贴、全帧空白（2026-12-26 真机 P2 安卓样本
	// 根因；旧包 DEX/.so 无 ARGB_8888 字样实证）。改走
	// 位图配置.到配置 静态方法（Config.valueOf）取真值。
	方法 取位图配置() : 位图配置
		返回 位图配置.到配置([[ARGB_8888]])
	结束 方法

	方法 设置(画布 : 画布对象, 密度值 : 小数)
		目标画布 = 画布
		真画布 = 画布
		密度 = 密度值
		离屏帧有效 = 假
		混合模式 = 0
		本对象.复位视口变换()
	结束 方法

	方法 开始离屏帧(画布 : 画布对象, 密度值 : 小数)
		真画布 = 画布
		密度 = 密度值
		混合模式 = 0
		本对象.复位视口变换()
		变量 宽px : 整数 = 画布.宽度()
		变量 高px : 整数 = 画布.高度()
		如果 宽px <= 0 或 高px <= 0 则
			// 尺寸未就绪：本帧直绘真画布（毛玻璃降级色调
			// 填充），不拿 0 尺寸建 Bitmap 抛异常吞整帧。
			离屏帧有效 = 假
			目标画布 = 画布
			返回()
		结束 如果
		如果 离屏位图 == 空 或 宽px != 离屏宽px 或 高px != 离屏高px 则
			离屏位图 = 位图对象.创建空位图(宽px, 高px, 取位图配置())
			离屏画布 = 画布对象.创建画布(离屏位图)
			离屏宽px = 宽px
			离屏高px = 高px
		结束 如果
		离屏帧有效 = 离屏位图 != 空 且 离屏画布 != 空
		如果 离屏帧有效 则
			目标画布 = 离屏画布
		否则
			目标画布 = 画布
		结束 如果
	结束 方法

	方法 结束离屏帧()
		混合模式 = 0
		如果 离屏帧有效 且 真画布 != 空 且 离屏位图 != 空 则
			变量 画笔 : 画笔对象 = 取画笔()
			画笔.类型 = 画笔对象.画笔类型_填充
			画笔.抗锯齿 = 假
			画笔.颜色值 = -16777216
			// 区域贴图（照 HUI 平台桥 画图片）：画位图(x,y)
			// 按位图/画布密度比缩放，离屏位图密度与真画布
			// 不一致时整帧错位缩放；源→目标矩形 1:1 贴回。
			变量 源区域 : 矩形 = (0, 0, 离屏宽px, 离屏高px)
			变量 目标区域 : 浮点矩形 = ((0.0 : 单精度小数), (0.0 : 单精度小数), ((离屏宽px : 小数) : 单精度小数), ((离屏高px : 小数) : 单精度小数))
			真画布.画区域位图(离屏位图, 源区域, 目标区域, 画笔)
		结束 如果
		离屏帧有效 = 假
		目标画布 = 真画布
	结束 方法

	方法 保存状态()
		本对象.记录保存()
		如果 目标画布 != 空 则
			变量 已保存 : 整数 = 目标画布.保存()
		结束 如果
	结束 方法

	方法 恢复状态()
		本对象.记录恢复()
		如果 目标画布 != 空 则
			目标画布.恢复()
		结束 如果
	结束 方法

	方法 平移画布(横移 : 小数, 纵移 : 小数)
		本对象.记录平移(横移, 纵移)
		如果 目标画布 != 空 则
			目标画布.平移(((横移 * 密度) : 单精度小数), ((纵移 * 密度) : 单精度小数))
		结束 如果
	结束 方法

	方法 裁剪矩形(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数)
		如果 目标画布 != 空 则
			目标画布.矩形裁剪(((左 * 密度) : 单精度小数), ((上 * 密度) : 单精度小数), ((右 * 密度) : 单精度小数), ((下 * 密度) : 单精度小数))
		结束 如果
	结束 方法

__GLASS_ANDROID__

	方法 取画笔() : 画笔对象
		如果 画笔缓存 == 空 则
			画笔缓存 = 画笔对象.创建画笔()
			画笔缓存.抗锯齿 = 真
			已应用混合模式 = -1
		结束 如果
		如果 已应用混合模式 != 混合模式 则
			绘制平台.设置画笔混合(画笔缓存, 混合模式)
			已应用混合模式 = 混合模式
		结束 如果
		绘制平台.设置画笔描边(画笔缓存, 描边端点, 描边连接,
			描边虚线段 * 密度, 描边虚线隙 * 密度,
			描边虚线偏 * 密度)
		返回 画笔缓存
	结束 方法

	方法 建路径(顶点 : 小数[], 点数 : 整数) : 绘图路径
		如果 路径缓存 != 空 且 路径缓存点数 == 点数
				且 路径缓存密度 == 密度 且 点数 * 2 <= 8192 则
			变量 相同 : 逻辑型 = 真
			变量 k : 整数 = 0
			循环(相同 且 k < 点数 * 2)
				如果 路径缓存表[k] != 顶点[k] 则
					相同 = 假
				结束 如果
				k = k + 1
			结束 循环
			如果 相同 则
				变量 命中路径 : 绘图路径 = 路径缓存
				返回 命中路径
			结束 如果
		结束 如果
		如果 路径缓存 == 空 则
			路径缓存 = 绘图路径.创建路径()
		否则
			路径缓存.重置()
		结束 如果
		变量 路径 : 绘图路径 = 路径缓存
		如果 渐变带模式 == 假 且 点数 >= 12 则
			// 中点二次贝塞尔一笔画（锐角保留顶点）
			变量 末横 : 单精度小数 = (((顶点[(点数 - 1) * 2] + 顶点[0]) / 2.0 * 密度) : 单精度小数)
			变量 末纵 : 单精度小数 = (((顶点[(点数 - 1) * 2 + 1] + 顶点[1]) / 2.0 * 密度) : 单精度小数)
			路径.移动到(末横, 末纵)
			变量 i : 整数 = 0
			循环(i < 点数)
				变量 后 : 整数 = i + 1
				如果 后 >= 点数 则
					后 = 0
				结束 如果
				变量 前 : 整数 = i - 1
				如果 前 < 0 则
					前 = 点数 - 1
				结束 如果
				变量 入横 : 小数 = 顶点[i * 2] - 顶点[前 * 2]
				变量 入纵 : 小数 = 顶点[i * 2 + 1] - 顶点[前 * 2 + 1]
				变量 出横 : 小数 = 顶点[后 * 2] - 顶点[i * 2]
				变量 出纵 : 小数 = 顶点[后 * 2 + 1] - 顶点[i * 2 + 1]
				变量 入长 : 小数 = 入横 * 入横 + 入纵 * 入纵
				变量 出长 : 小数 = 出横 * 出横 + 出纵 * 出纵
				变量 余弦 : 小数 = 1.0
				如果 入长 > 0.0001 且 出长 > 0.0001 则
					变量 分母 : 小数 = 入长 * 出长
					变量 猜 : 小数 = 分母 / 2.0 + 0.5
					变量 迭代 : 整数 = 0
					循环(迭代 < 12)
						猜 = (猜 + 分母 / 猜) / 2.0
						迭代 = 迭代 + 1
					结束 循环
					余弦 = (入横 * 出横 + 入纵 * 出纵) / 猜
				结束 如果
				变量 止横 : 单精度小数 = (((顶点[i * 2] + 顶点[后 * 2]) / 2.0 * 密度) : 单精度小数)
				变量 止纵 : 单精度小数 = (((顶点[i * 2 + 1] + 顶点[后 * 2 + 1]) / 2.0 * 密度) : 单精度小数)
				如果 余弦 < 0.57 则
					路径.直线到(((顶点[i * 2] * 密度) : 单精度小数), ((顶点[i * 2 + 1] * 密度) : 单精度小数))
					路径.直线到(止横, 止纵)
				否则
					路径.二阶曲线到(((顶点[i * 2] * 密度) : 单精度小数), ((顶点[i * 2 + 1] * 密度) : 单精度小数), 止横, 止纵)
				结束 如果
				i = i + 1
			结束 循环
			路径.闭合()
		否则
			变量 i : 整数 = 0
			循环(i < 点数)
				变量 横 : 单精度小数 = ((顶点[i * 2] * 密度) : 单精度小数)
				变量 纵 : 单精度小数 = ((顶点[i * 2 + 1] * 密度) : 单精度小数)
				如果 i == 0 则
					路径.移动到(横, 纵)
				否则
					路径.直线到(横, 纵)
				结束 如果
				i = i + 1
			结束 循环
			路径.闭合()
		结束 如果
		如果 点数 * 2 <= 8192 则
			变量 m : 整数 = 0
			循环(m < 点数 * 2)
				路径缓存表[m] = 顶点[m]
				m = m + 1
			结束 循环
			路径缓存点数 = 点数
		否则
			路径缓存点数 = -1
		结束 如果
		路径缓存密度 = 密度
		返回 路径
	结束 方法

	方法 填充背景(颜色 : 整数)
		如果 目标画布 != 空 则
			目标画布.填充(颜色)
		结束 如果
	结束 方法

	方法 填充多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数)
		如果 目标画布 == 空 或 点数 < 3
				或 本对象.顶点在视口外(顶点, 点数, 1.0) 则
			返回()
		结束 如果
		变量 画笔 : 画笔对象 = 取画笔()
		绘制平台.设置画笔描边(画笔, 0, 0, 0.0, 0.0, 0.0)
		画笔.类型 = 画笔对象.画笔类型_填充
		画笔.抗锯齿 = 渐变带模式 == 假
		画笔.颜色值 = 绘制颜色工具.合成透明度(颜色, 不透明度)
		变量 填充路径 : 绘图路径 = 建路径(顶点, 点数)
		// 对齐码 0 为无操作；此调用使裁剪描边对齐 peer
		// 方法不被 dex-gc 剪掉（仅描边重写调用时实测被剪，
		// 2026-12-27 synth/minilib activity dex 无 clipOutPath）。
		绘制平台.裁剪描边对齐(目标画布, 填充路径, 0)
		目标画布.画路径2(填充路径, 画笔)
	结束 方法

	方法 描边多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数, 线宽 : 小数)
		如果 目标画布 == 空 或 点数 < 2
				或 本对象.顶点在视口外(顶点, 点数, 线宽 + 1.0) 则
			返回()
		结束 如果
		变量 画笔 : 画笔对象 = 取画笔()
		画笔.类型 = 画笔对象.画笔类型_描边
		变量 有效线宽 : 小数 = 线宽
		如果 描边对齐 != 0 则
			有效线宽 = 线宽 * 2.0
		结束 如果
		画笔.宽度 = ((有效线宽 * 密度) : 单精度小数)
		画笔.颜色值 = 绘制颜色工具.合成透明度(颜色, 不透明度)
		绘制平台.设置画笔描边(画笔, 描边端点, 描边连接,
			描边虚线段 * 密度, 描边虚线隙 * 密度,
			描边虚线偏 * 密度)
		变量 路径 : 绘图路径 = 建路径(顶点, 点数)
		如果 描边对齐 != 0 则
			本对象.保存状态()
			绘制平台.裁剪描边对齐(目标画布, 路径, 描边对齐)
		结束 如果
		目标画布.画路径2(路径, 画笔)
		如果 描边对齐 != 0 则
			本对象.恢复状态()
		结束 如果
	结束 方法

	方法 画文字(左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 内容 : 文本, 字号 : 小数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型, 居中 : 逻辑型, 字距 : 小数)
		如果 目标画布 == 空
				或 本对象.视口相交(左, 上, 左 + 宽, 上 + 高,
					宽 + 字号) == 假 则
			返回()
		结束 如果
		变量 画笔 : 画笔对象 = 取画笔()
		绘制平台.设置画笔描边(画笔, 0, 0, 0.0, 0.0, 0.0)
		画笔.类型 = 画笔对象.画笔类型_填充
		画笔.文字大小 = ((字号 * 密度) : 单精度小数)
		画笔.粗体文本 = 粗体
		画笔.颜色值 = 绘制颜色工具.合成透明度(颜色, 不透明度)
		变量 文字宽px : 小数 = 画笔.测量文字宽度(内容)
		变量 横px : 小数 = 左 * 密度
		如果 居中 则
			横px = 左 * 密度 + (宽 * 密度 - 文字宽px) / 2.0
		结束 如果
		变量 基线px : 小数 = 上 * 密度 + 高 * 密度 / 2.0 - ((画笔.文字上升 + 画笔.文字下降) : 小数) / 2.0
		目标画布.画文字基线((横px : 单精度小数), (基线px : 单精度小数), 内容, 画笔)
	结束 方法
结束 类

// 绘制系统字体（原生光栅用，纯 .t；对照 HUI 绳包
// stdlib-t-hui/字形.t 系统字体实现移植，类名改绘制前缀）：直接读安卓系统字体
// 文件（运行时原语 系统字体打开/系统字体取字节 只把文件
// 读进内存，不经 Java、不链接字体库），.t 内解析 TrueType
// （sfnt/TTC、cmap format 4/12、glyf 简单/复合轮廓、
// hmtx 步进），二次贝塞尔展开后扫描线非零环绕填充 +
// 4 子行覆盖率抗锯齿，位图按码点/像素字号/粗体缓存。
// 候选顺序：中文 glyf 系统字体优先（HYZhengYuan），其次
// NotoSansCJK TTC（仅当面带 glyf；CFF 面跳过）、Roboto。
// 字体不可用/缺字时调用方回退点阵字形（可见不静默）。
// 粗体优先 Bold 文件，无 Bold 时常规字形横向膨胀一像素。
类 绘制字形位图
	变量 数据 : 整数[]?
	变量 宽 : 整数 = 0
	变量 高 : 整数 = 0
	变量 左 : 整数 = 0
	变量 上 : 整数 = 0
	变量 码点 : 整数 = -1
	变量 像素字号四倍 : 整数 = 0
	变量 粗体 : 逻辑型 = 假
	// 阶段 D: 二路组相联 LRU 最近使用时刻。
	变量 最近使用 : 整数 = 0
结束 类

@全局类
类 绘制系统字体
	@静态
	变量 单例 : 绘制系统字体?

	@静态
	方法 取单例() : 绘制系统字体
		如果 单例 == 空 则
			单例 = 创建 绘制系统字体
			变量 新单例 : 绘制系统字体 = 单例
			新单例.初始化数组()
		结束 如果
		返回 单例
	结束 方法

	@静态
	方法 步进(码点 : 整数, 字号 : 小数, 粗体 : 逻辑型) : 小数
		变量 实例 : 绘制系统字体 = 取单例()
		返回 实例.内部步进(码点, 字号, 粗体)
	结束 方法

	@静态
	方法 测量宽度(文本内容 : 文本, 字号 : 小数, 粗体 : 逻辑型) : 小数
		变量 实例 : 绘制系统字体 = 取单例()
		返回 实例.内部测量宽度(文本内容, 字号, 粗体)
	结束 方法

	@静态
	方法 取位图(码点 : 整数, 像素字号 : 小数, 粗体 : 逻辑型) : 逻辑型
		变量 实例 : 绘制系统字体 = 取单例()
		返回 实例.内部取位图(码点, 像素字号, 粗体)
	结束 方法

	@静态
	方法 取当前位图() : 绘制字形位图
		变量 实例 : 绘制系统字体 = 取单例()
		返回 实例.位图
	结束 方法

	// 阶段 D 字形缓存计数 (探针/状态回显): 命中/未命中/
	// 淘汰 (组内两路皆满换 LRU 旧路计一次)。
	@静态
	属性读 字形缓存命中() : 整数
		返回 取单例().缓存命中数
	结束 属性
	@静态
	属性读 字形缓存未命中() : 整数
		返回 取单例().缓存未命中数
	结束 属性
	@静态
	属性读 字形缓存淘汰() : 整数
		返回 取单例().缓存淘汰数
	结束 属性
	变量 已尝试加载 : 逻辑型 = 假
	变量 槽可用 : 整数[]
	变量 槽字节数 : 整数[]
	变量 槽单位 : 整数[]
	变量 槽字形数 : 整数[]
	变量 槽步进数 : 整数[]
	变量 槽位置格式 : 整数[]
	变量 槽映射偏移 : 整数[]
	变量 槽映射格式 : 整数[]
	变量 槽字形偏移 : 整数[]
	变量 槽位置偏移 : 整数[]
	变量 槽步进偏移 : 整数[]
	变量 位图 : 绘制字形位图?
	变量 缓存表 : 绘制字形位图[]
	变量 缓存数 : 整数 = 0
	变量 缓存轮换 : 整数 = 0
	变量 缓存命中数 : 整数 = 0
	变量 缓存未命中数 : 整数 = 0
	变量 缓存淘汰数 : 整数 = 0
	变量 缓存时钟 : 整数 = 0
	// 轮廓展开暂存（字体单位坐标，已应用复合变换）。
	变量 点横表 : 小数[]
	变量 点纵表 : 小数[]
	变量 轮廓起点表 : 整数[]
	变量 轮廓点数表 : 整数[]
	变量 总点数 : 整数 = 0
	变量 轮廓数 : 整数 = 0
	变量 展开失败 : 逻辑型 = 假

	方法 取槽可用(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽可用
		返回 表[槽]
	结束 方法

	方法 置槽可用(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽可用
		表[槽] = 值
	结束 方法

	方法 取槽字节数(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽字节数
		返回 表[槽]
	结束 方法

	方法 置槽字节数(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽字节数
		表[槽] = 值
	结束 方法

	方法 取槽单位(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽单位
		返回 表[槽]
	结束 方法

	方法 置槽单位(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽单位
		表[槽] = 值
	结束 方法

	方法 取槽字形数(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽字形数
		返回 表[槽]
	结束 方法

	方法 置槽字形数(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽字形数
		表[槽] = 值
	结束 方法

	方法 取槽步进数(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽步进数
		返回 表[槽]
	结束 方法

	方法 置槽步进数(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽步进数
		表[槽] = 值
	结束 方法

	方法 取槽位置格式(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽位置格式
		返回 表[槽]
	结束 方法

	方法 置槽位置格式(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽位置格式
		表[槽] = 值
	结束 方法

	方法 取槽映射偏移(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽映射偏移
		返回 表[槽]
	结束 方法

	方法 置槽映射偏移(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽映射偏移
		表[槽] = 值
	结束 方法

	方法 取槽映射格式(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽映射格式
		返回 表[槽]
	结束 方法

	方法 置槽映射格式(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽映射格式
		表[槽] = 值
	结束 方法

	方法 取槽字形偏移(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽字形偏移
		返回 表[槽]
	结束 方法

	方法 置槽字形偏移(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽字形偏移
		表[槽] = 值
	结束 方法

	方法 取槽位置偏移(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽位置偏移
		返回 表[槽]
	结束 方法

	方法 置槽位置偏移(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽位置偏移
		表[槽] = 值
	结束 方法

	方法 取槽步进偏移(槽 : 整数) : 整数
		变量 表 : 整数[] = 槽步进偏移
		返回 表[槽]
	结束 方法

	方法 置槽步进偏移(槽 : 整数, 值 : 整数)
		变量 表 : 整数[] = 槽步进偏移
		表[槽] = 值
	结束 方法

	方法 初始化数组()
		变量 甲 : 整数[2]
		槽可用 = 甲
		变量 乙 : 整数[2]
		槽字节数 = 乙
		变量 丙 : 整数[2]
		槽单位 = 丙
		变量 丁 : 整数[2]
		槽字形数 = 丁
		变量 戊 : 整数[2]
		槽步进数 = 戊
		变量 己 : 整数[2]
		槽位置格式 = 己
		变量 庚 : 整数[2]
		槽映射偏移 = 庚
		变量 辛 : 整数[2]
		槽映射格式 = 辛
		变量 壬 : 整数[2]
		槽字形偏移 = 壬
		变量 癸 : 整数[2]
		槽位置偏移 = 癸
		变量 子 : 整数[2]
		槽步进偏移 = 子
		变量 缓存 : 绘制字形位图[2048]
		缓存表 = 缓存
		变量 横表 : 小数[8192]
		点横表 = 横表
		变量 纵表 : 小数[8192]
		点纵表 = 纵表
		变量 起点表 : 整数[128]
		轮廓起点表 = 起点表
		变量 点数表 : 整数[128]
		轮廓点数表 = 点数表
	结束 方法

	方法 取字节(槽 : 整数, 索引 : 整数) : 整数
		如果 索引 < 0 或 索引 >= 取槽字节数(槽) 则
			返回 -1
		结束 如果
		返回 系统字体取字节(槽, 索引)
	结束 方法

	方法 取无符号16(槽 : 整数, 索引 : 整数) : 整数
		变量 高字节 : 整数 = 取字节(槽, 索引)
		变量 低字节 : 整数 = 取字节(槽, 索引 + 1)
		如果 高字节 < 0 或 低字节 < 0 则
			返回 -1
		结束 如果
		返回 高字节 * 256 + 低字节
	结束 方法

	方法 取有符号16(槽 : 整数, 索引 : 整数) : 整数
		变量 值 : 整数 = 取无符号16(槽, 索引)
		如果 值 >= 32768 则
			值 = 值 - 65536
		结束 如果
		返回 值
	结束 方法

	方法 取无符号32(槽 : 整数, 索引 : 整数) : 整数
		变量 高 : 整数 = 取无符号16(槽, 索引)
		变量 低 : 整数 = 取无符号16(槽, 索引 + 2)
		如果 高 < 0 或 低 < 0 则
			返回 -1
		结束 如果
		返回 高 * 65536 + 低
	结束 方法

	方法 标签等于(槽 : 整数, 索引 : 整数, 甲 : 整数, 乙 : 整数, 丙 : 整数, 丁 : 整数) : 逻辑型
		返回 取字节(槽, 索引) == 甲 且 取字节(槽, 索引 + 1) == 乙 且 取字节(槽, 索引 + 2) == 丙 且 取字节(槽, 索引 + 3) == 丁
	结束 方法

	// 解析一个 sfnt 面；只接受 glyf 轮廓（CFF/CFF2 面拒绝，
	// 调用方换候选或回退点阵）。成功填槽表并返回真。
	方法 解析面(槽 : 整数, 面偏移 : 整数) : 逻辑型
		变量 版本高 : 整数 = 取无符号16(槽, 面偏移)
		如果 版本高 != 1 且 版本高 != 19539 则
			返回 假
		结束 如果
		变量 表数 : 整数 = 取无符号16(槽, 面偏移 + 4)
		如果 表数 <= 0 或 表数 > 64 则
			返回 假
		结束 如果
		变量 映射表 : 整数 = -1
		变量 字形表 : 整数 = -1
		变量 位置表 : 整数 = -1
		变量 步进表 : 整数 = -1
		变量 头表 : 整数 = -1
		变量 横头表 : 整数 = -1
		变量 最大表 : 整数 = -1
		变量 i : 整数 = 0
		循环(i < 表数)
			变量 条目 : 整数 = 面偏移 + 12 + i * 16
			变量 表偏移 : 整数 = 取无符号32(槽, 条目 + 8)
			如果 标签等于(槽, 条目, 99, 109, 97, 112) 则
				映射表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 103, 108, 121, 102) 则
				字形表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 108, 111, 99, 97) 则
				位置表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 104, 109, 116, 120) 则
				步进表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 104, 101, 97, 100) 则
				头表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 104, 104, 101, 97) 则
				横头表 = 表偏移
			结束 如果
			如果 标签等于(槽, 条目, 109, 97, 120, 112) 则
				最大表 = 表偏移
			结束 如果
			i = i + 1
		结束 循环
		如果 映射表 < 0 或 字形表 < 0 或 位置表 < 0 或 步进表 < 0 或 头表 < 0 或 横头表 < 0 或 最大表 < 0 则
			返回 假
		结束 如果
		变量 单位 : 整数 = 取无符号16(槽, 头表 + 18)
		变量 字形数 : 整数 = 取无符号16(槽, 最大表 + 4)
		变量 步进数 : 整数 = 取无符号16(槽, 横头表 + 34)
		变量 位置格式 : 整数 = 取有符号16(槽, 头表 + 50)
		如果 单位 <= 0 或 字形数 <= 0 或 步进数 <= 0 则
			返回 假
		结束 如果
		// cmap 子表：优先 format 12，其次 format 4。
		变量 子表数 : 整数 = 取无符号16(槽, 映射表 + 2)
		变量 映射偏移 : 整数 = -1
		变量 映射格式 : 整数 = 0
		i = 0
		循环(i < 子表数)
			变量 记录 : 整数 = 映射表 + 4 + i * 8
			变量 子偏移 : 整数 = 取无符号32(槽, 记录 + 4)
			如果 子偏移 > 0 则
				变量 格式 : 整数 = 取无符号16(槽, 映射表 + 子偏移)
				如果 格式 == 12 则
					映射偏移 = 映射表 + 子偏移
					映射格式 = 12
				结束 如果
				如果 格式 == 4 且 映射格式 != 12 则
					映射偏移 = 映射表 + 子偏移
					映射格式 = 4
				结束 如果
			结束 如果
			i = i + 1
		结束 循环
		如果 映射偏移 < 0 则
			返回 假
		结束 如果
		置槽单位(槽, 单位)
		置槽字形数(槽, 字形数)
		置槽步进数(槽, 步进数)
		置槽位置格式(槽, 位置格式)
		置槽映射偏移(槽, 映射偏移)
		置槽映射格式(槽, 映射格式)
		置槽字形偏移(槽, 字形表)
		置槽位置偏移(槽, 位置表)
		置槽步进偏移(槽, 步进表)
		置槽可用(槽, 1)
		返回 真
	结束 方法

	方法 打开候选(槽 : 整数, 路径 : 文本) : 逻辑型
		变量 文件字节数 : 整数 = 系统字体打开(槽, 路径)
		如果 文件字节数 <= 0 则
			返回 假
		结束 如果
		置槽字节数(槽, 文件字节数)
		置槽可用(槽, 0)
		如果 标签等于(槽, 0, 116, 116, 99, 102) 则
			变量 面数 : 整数 = 取无符号32(槽, 8)
			如果 面数 <= 0 或 面数 > 32 则
				返回 假
			结束 如果
			变量 i : 整数 = 0
			循环(i < 面数)
				变量 面偏移 : 整数 = 取无符号32(槽, 12 + i * 4)
				如果 面偏移 > 0 且 解析面(槽, 面偏移) 则
					返回 真
				结束 如果
				i = i + 1
			结束 循环
			返回 假
		结束 如果
		返回 解析面(槽, 0)
	结束 方法

	方法 确保加载()
		如果 已尝试加载 则
			返回()
		结束 如果
		已尝试加载 = 真
		变量 已打开 : 逻辑型 = 打开候选(0, [[/system/fonts/HYZhengYuan-Regular.ttf]])
		如果 已打开 == 假 则
			已打开 = 打开候选(0, [[/system/fonts/NotoSansCJK-Regular.ttc]])
		结束 如果
		如果 已打开 == 假 则
			已打开 = 打开候选(0, [[/system/fonts/Roboto-Regular.ttf]])
		结束 如果
		如果 已打开 == 假 则
			已打开 = 打开候选(0, [[/system/fonts/DroidSansFallback.ttf]])
		结束 如果
		已打开 = 打开候选(1, [[/system/fonts/HYZhengYuan-Bold.ttf]])
		如果 已打开 == 假 则
			已打开 = 打开候选(1, [[/system/fonts/NotoSansCJK-Bold.ttc]])
		结束 如果
		如果 已打开 == 假 则
			已打开 = 打开候选(1, [[/system/fonts/Roboto-Bold.ttf]])
		结束 如果
	结束 方法

	方法 选择槽(粗体 : 逻辑型) : 整数
		确保加载()
		如果 粗体 且 取槽可用(1) == 1 则
			返回 1
		结束 如果
		如果 取槽可用(0) == 1 则
			返回 0
		结束 如果
		如果 取槽可用(1) == 1 则
			返回 1
		结束 如果
		返回 -1
	结束 方法

	方法 字形编号(槽 : 整数, 码点 : 整数) : 整数
		变量 映射 : 整数 = 取槽映射偏移(槽)
		如果 取槽映射格式(槽) == 12 则
			变量 组数 : 整数 = 取无符号32(槽, 映射 + 12)
			变量 低 : 整数 = 0
			变量 高 : 整数 = 组数 - 1
			循环(低 <= 高)
				变量 中 : 整数 = (低 + 高) / 2
				变量 组 : 整数 = 映射 + 16 + 中 * 12
				变量 起 : 整数 = 取无符号32(槽, 组)
				变量 止 : 整数 = 取无符号32(槽, 组 + 4)
				如果 码点 >= 起 且 码点 <= 止 则
					返回 取无符号32(槽, 组 + 8) + 码点 - 起
				结束 如果
				如果 码点 < 起 则
					高 = 中 - 1
				否则
					低 = 中 + 1
				结束 如果
			结束 循环
			返回 0
		结束 如果
		如果 码点 > 65535 则
			返回 0
		结束 如果
		变量 段数 : 整数 = 取无符号16(槽, 映射 + 6) / 2
		// endCode 表升序，二分查找首个结束码 >= 码点 的段
		// （旧线性扫，逐字测量/绘制都付全段扫描）。
		变量 段 : 整数 = -1
		变量 低 : 整数 = 0
		变量 高 : 整数 = 段数 - 1
		循环(低 <= 高)
			变量 中 : 整数 = (低 + 高) / 2
			变量 结束码 : 整数 = 取无符号16(槽, 映射 + 14 + 中 * 2)
			如果 码点 <= 结束码 则
				段 = 中
				高 = 中 - 1
			否则
				低 = 中 + 1
			结束 如果
		结束 循环
		如果 段 < 0 则
			返回 0
		结束 如果
		变量 起始码 : 整数 = 取无符号16(槽, 映射 + 16 + 段数 * 2 + 段 * 2)
		如果 码点 < 起始码 则
			返回 0
		结束 如果
		变量 差值 : 整数 = 取有符号16(槽, 映射 + 16 + 段数 * 4 + 段 * 2)
		变量 范围偏移位置 : 整数 = 映射 + 16 + 段数 * 6 + 段 * 2
		变量 范围偏移 : 整数 = 取无符号16(槽, 范围偏移位置)
		如果 范围偏移 == 0 则
			返回 (码点 + 差值) & 65535
		结束 如果
		变量 编号 : 整数 = 取无符号16(槽, 范围偏移位置 + 范围偏移 + (码点 - 起始码) * 2)
		如果 编号 == 0 则
			返回 0
		结束 如果
		返回 (编号 + 差值) & 65535
	结束 方法

	// 步进（dp）；字体不可用/缺字返回 -1，调用方回退点阵。
	方法 内部步进(码点 : 整数, 字号 : 小数, 粗体 : 逻辑型) : 小数
		变量 槽 : 整数 = 选择槽(粗体)
		如果 槽 < 0 则
			返回 -1.0
		结束 如果
		变量 编号 : 整数 = 字形编号(槽, 码点)
		如果 编号 <= 0 或 编号 >= 取槽字形数(槽) 则
			返回 -1.0
		结束 如果
		变量 步进索引 : 整数 = 编号
		如果 步进索引 >= 取槽步进数(槽) 则
			步进索引 = 取槽步进数(槽) - 1
		结束 如果
		变量 原始步进 : 整数 = 取无符号16(槽, 取槽步进偏移(槽) + 步进索引 * 4)
		如果 原始步进 < 0 则
			返回 -1.0
		结束 如果
		变量 结果 : 小数 = 原始步进 * 字号 / 取槽单位(槽)
		如果 粗体 且 槽 == 0 则
			结果 = 结果 + 字号 * 0.03
		结束 如果
		返回 结果
	结束 方法

	方法 内部测量宽度(文本内容 : 文本, 字号 : 小数, 粗体 : 逻辑型) : 小数
		变量 宽度 : 小数 = 0.0
		变量 索引 : 整数 = 0
		循环(真)
			绘制字形.解码(文本内容, 索引)
			如果 绘制字形.解码字节数 == 0 则
				返回 宽度
			结束 如果
			变量 单步 : 小数 = 内部步进(绘制字形.解码码点, 字号, 粗体)
			如果 单步 < 0.0 则
				单步 = 字号 * 0.55
				如果 绘制字形.是否宽字(绘制字形.解码码点) 则
					单步 = 字号
				结束 如果
				如果 粗体 且 绘制字形.解码码点 != 32 则
					单步 = 单步 + 字号 * 0.03
				结束 如果
			结束 如果
			宽度 = 宽度 + 单步
			索引 = 索引 + 绘制字形.解码字节数
		结束 循环
		返回 宽度
	结束 方法

	方法 字形数据偏移(槽 : 整数, 编号 : 整数) : 整数
		变量 起 : 整数 = 0
		变量 止 : 整数 = 0
		如果 取槽位置格式(槽) == 0 则
			起 = 取无符号16(槽, 取槽位置偏移(槽) + 编号 * 2) * 2
			止 = 取无符号16(槽, 取槽位置偏移(槽) + 编号 * 2 + 2) * 2
		否则
			起 = 取无符号32(槽, 取槽位置偏移(槽) + 编号 * 4)
			止 = 取无符号32(槽, 取槽位置偏移(槽) + 编号 * 4 + 4)
		结束 如果
		如果 起 < 0 或 止 <= 起 则
			返回 -1
		结束 如果
		返回 取槽字形偏移(槽) + 起
	结束 方法

	方法 添加点(横 : 小数, 纵 : 小数)
		如果 总点数 >= 8192 则
			展开失败 = 真
			返回()
		结束 如果
		变量 横表 : 小数[] = 点横表
		变量 纵表 : 小数[] = 点纵表
		横表[总点数] = 横
		纵表[总点数] = 纵
		总点数 = 总点数 + 1
	结束 方法

	// 二次曲线展开：控制点偏离越大分段越多（字体单位估算，
	// 上限 24 段），端点由调用方保证已添加起点。
	方法 添加曲线(起横 : 小数, 起纵 : 小数, 控横 : 小数, 控纵 : 小数, 止横 : 小数, 止纵 : 小数, 缩放 : 小数)
		变量 偏横 : 小数 = 控横 - (起横 + 止横) / 2.0
		变量 偏纵 : 小数 = 控纵 - (起纵 + 止纵) / 2.0
		变量 偏离 : 小数 = 偏横
		如果 偏离 < 0.0 则
			偏离 = -偏离
		结束 如果
		变量 偏纵绝对 : 小数 = 偏纵
		如果 偏纵绝对 < 0.0 则
			偏纵绝对 = -偏纵绝对
		结束 如果
		如果 偏纵绝对 > 偏离 则
			偏离 = 偏纵绝对
		结束 如果
		变量 段数 : 整数 = 2
		循环(段数 < 24 且 偏离 * 缩放 / (段数 * 段数) > 0.25)
			段数 = 段数 + 1
		结束 循环
		变量 i : 整数 = 1
		循环(i <= 段数)
			变量 比例 : 小数 = i / (段数 : 小数)
			变量 剩余 : 小数 = 1.0 - 比例
			添加点(剩余 * 剩余 * 起横 + 2.0 * 剩余 * 比例 * 控横 + 比例 * 比例 * 止横, 剩余 * 剩余 * 起纵 + 2.0 * 剩余 * 比例 * 控纵 + 比例 * 比例 * 止纵)
			i = i + 1
		结束 循环
	结束 方法

	// 展开单个轮廓：TrueType 轮廓是环，首点可以是曲线外
	// 点。旧走点从末点起步却从第二点开始遍历，漏掉
	// 「末点 -> 首个曲线外点 -> 次点」这段二次曲线，圆弧
	// 被弦切出缺口（数字 2/3/6/8/9 真机截图）。这里按环
	// 循环走点：起点取首个曲线上点（首外末上取末点，
	// 首末皆外取两者隐含中点），每个点恰处理一次，跨
	// 首尾的曲线段与其它段同路展开。
	方法 展开轮廓(原横表 : 小数[], 原纵表 : 小数[], 标志表 : 整数[], 起点索引 : 整数, 点数 : 整数, 甲 : 小数, 乙 : 小数, 丙 : 小数, 丁 : 小数, 移横 : 小数, 移纵 : 小数, 缩放 : 小数)
		如果 点数 < 2 或 轮廓数 >= 128 则
			返回()
		结束 如果
		变量 起点引用 : 整数[] = 轮廓起点表
		起点引用[轮廓数] = 总点数
		变量 止点索引 : 整数 = 起点索引 + 点数 - 1
		变量 首横 : 小数 = 甲 * 原横表[起点索引] + 乙 * 原纵表[起点索引] + 移横
		变量 首纵 : 小数 = 丙 * 原横表[起点索引] + 丁 * 原纵表[起点索引] + 移纵
		变量 末横 : 小数 = 甲 * 原横表[止点索引] + 乙 * 原纵表[止点索引] + 移横
		变量 末纵 : 小数 = 丙 * 原横表[止点索引] + 丁 * 原纵表[止点索引] + 移纵
		变量 首在曲线 : 逻辑型 = (标志表[起点索引] & 1) != 0
		变量 末在曲线 : 逻辑型 = (标志表[止点索引] & 1) != 0
		变量 当前横 : 小数 = 首横
		变量 当前纵 : 小数 = 首纵
		变量 索引 : 整数 = 1
		变量 待处理 : 整数 = 点数 - 1
		如果 首在曲线 == 假 且 末在曲线 则
			当前横 = 末横
			当前纵 = 末纵
			索引 = 0
		结束 如果
		如果 首在曲线 == 假 且 末在曲线 == 假 则
			当前横 = (首横 + 末横) / 2.0
			当前纵 = (首纵 + 末纵) / 2.0
			索引 = 0
			待处理 = 点数
		结束 如果
		添加点(当前横, 当前纵)
		变量 已处理 : 整数 = 0
		循环(已处理 < 待处理)
			变量 点索引 : 整数 = 起点索引 + 索引
			变量 点横 : 小数 = 甲 * 原横表[点索引] + 乙 * 原纵表[点索引] + 移横
			变量 点纵 : 小数 = 丙 * 原横表[点索引] + 丁 * 原纵表[点索引] + 移纵
			如果 (标志表[点索引] & 1) != 0 则
				添加点(点横, 点纵)
				当前横 = 点横
				当前纵 = 点纵
				索引 = 索引 + 1
				如果 索引 >= 点数 则
					索引 = 0
				结束 如果
				已处理 = 已处理 + 1
			否则
				变量 下相对 : 整数 = 索引 + 1
				如果 下相对 >= 点数 则
					下相对 = 0
				结束 如果
				变量 下索引 : 整数 = 起点索引 + 下相对
				变量 下横 : 小数 = 甲 * 原横表[下索引] + 乙 * 原纵表[下索引] + 移横
				变量 下纵 : 小数 = 丙 * 原横表[下索引] + 丁 * 原纵表[下索引] + 移纵
				变量 止横 : 小数 = 下横
				变量 止纵 : 小数 = 下纵
				如果 (标志表[下索引] & 1) == 0 则
					止横 = (点横 + 下横) / 2.0
					止纵 = (点纵 + 下纵) / 2.0
				结束 如果
				添加曲线(当前横, 当前纵, 点横, 点纵, 止横, 止纵, 缩放)
				当前横 = 止横
				当前纵 = 止纵
				如果 (标志表[下索引] & 1) != 0 则
					索引 = 下相对 + 1
					如果 索引 >= 点数 则
						索引 = 0
					结束 如果
					已处理 = 已处理 + 2
				否则
					索引 = 下相对
					已处理 = 已处理 + 1
				结束 如果
			结束 如果
		结束 循环
		变量 点数引用 : 整数[] = 轮廓点数表
		变量 起点引用二 : 整数[] = 轮廓起点表
		点数引用[轮廓数] = 总点数 - 起点引用二[轮廓数]
		轮廓数 = 轮廓数 + 1
	结束 方法

	// 展开一个字形轮廓到点表（变换：横'=甲*横+乙*纵+移横，
	// 纵'=丙*横+丁*纵+移纵，均为字体单位）。
	方法 展开字形(槽 : 整数, 编号 : 整数, 甲 : 小数, 乙 : 小数, 丙 : 小数, 丁 : 小数, 移横 : 小数, 移纵 : 小数, 缩放 : 小数, 深度 : 整数)
		如果 展开失败 或 深度 > 4 或 编号 < 0 或 编号 >= 取槽字形数(槽) 则
			展开失败 = 真
			返回()
		结束 如果
		变量 偏移 : 整数 = 字形数据偏移(槽, 编号)
		如果 偏移 < 0 则
			返回()
		结束 如果
		变量 轮廓总数 : 整数 = 取有符号16(槽, 偏移)
		如果 轮廓总数 < 0 则
			// 复合字形：逐组件递归（仅 XY 偏移形，点匹配形
			// 展开失败回退点阵）。
			变量 位置 : 整数 = 偏移 + 10
			变量 继续 : 逻辑型 = 真
			循环(继续 且 展开失败 == 假)
				变量 标志 : 整数 = 取无符号16(槽, 位置)
				变量 组件编号 : 整数 = 取无符号16(槽, 位置 + 2)
				位置 = 位置 + 4
				变量 组件移横 : 小数 = 0.0
				变量 组件移纵 : 小数 = 0.0
				如果 (标志 & 1) != 0 则
					变量 参数甲 : 整数 = 取有符号16(槽, 位置)
					变量 参数乙 : 整数 = 取有符号16(槽, 位置 + 2)
					位置 = 位置 + 4
					如果 (标志 & 2) != 0 则
						组件移横 = 参数甲
						组件移纵 = 参数乙
					否则
						展开失败 = 真
					结束 如果
				否则
					变量 参数甲 : 整数 = 取字节(槽, 位置)
					变量 参数乙 : 整数 = 取字节(槽, 位置 + 1)
					位置 = 位置 + 2
					如果 (标志 & 2) != 0 则
						如果 参数甲 >= 128 则
							参数甲 = 参数甲 - 256
						结束 如果
						如果 参数乙 >= 128 则
							参数乙 = 参数乙 - 256
						结束 如果
						组件移横 = 参数甲
						组件移纵 = 参数乙
					否则
						展开失败 = 真
					结束 如果
				结束 如果
				变量 组甲 : 小数 = 1.0
				变量 组乙 : 小数 = 0.0
				变量 组丙 : 小数 = 0.0
				变量 组丁 : 小数 = 1.0
				如果 (标志 & 8) != 0 则
					变量 比例 : 小数 = 取有符号16(槽, 位置) / 16384.0
					位置 = 位置 + 2
					组甲 = 比例
					组丁 = 比例
				结束 如果
				如果 (标志 & 8) == 0 且 (标志 & 64) != 0 则
					组甲 = 取有符号16(槽, 位置) / 16384.0
					组丁 = 取有符号16(槽, 位置 + 2) / 16384.0
					位置 = 位置 + 4
				结束 如果
				如果 (标志 & 8) == 0 且 (标志 & 64) == 0 且 (标志 & 128) != 0 则
					组甲 = 取有符号16(槽, 位置) / 16384.0
					组乙 = 取有符号16(槽, 位置 + 2) / 16384.0
					组丙 = 取有符号16(槽, 位置 + 4) / 16384.0
					组丁 = 取有符号16(槽, 位置 + 6) / 16384.0
					位置 = 位置 + 8
				结束 如果
				展开字形(槽, 组件编号, 甲 * 组甲 + 乙 * 组丙, 甲 * 组乙 + 乙 * 组丁, 丙 * 组甲 + 丁 * 组丙, 丙 * 组乙 + 丁 * 组丁, 甲 * 组件移横 + 乙 * 组件移纵 + 移横, 丙 * 组件移横 + 丁 * 组件移纵 + 移纵, 缩放, 深度 + 1)
				继续 = (标志 & 32) != 0
			结束 循环
			返回()
		结束 如果
		如果 轮廓总数 == 0 则
			返回()
		结束 如果
		变量 末点表 : 整数[128]
		如果 轮廓总数 > 128 则
			展开失败 = 真
			返回()
		结束 如果
		变量 i : 整数 = 0
		循环(i < 轮廓总数)
			末点表[i] = 取无符号16(槽, 偏移 + 10 + i * 2)
			i = i + 1
		结束 循环
		变量 点总数 : 整数 = 末点表[轮廓总数 - 1] + 1
		如果 点总数 <= 0 或 点总数 > 2048 则
			展开失败 = 真
			返回()
		结束 如果
		变量 位置 : 整数 = 偏移 + 10 + 轮廓总数 * 2
		变量 指令长 : 整数 = 取无符号16(槽, 位置)
		位置 = 位置 + 2 + 指令长
		变量 标志表 : 整数[2048]
		i = 0
		循环(i < 点总数)
			变量 标志 : 整数 = 取字节(槽, 位置)
			位置 = 位置 + 1
			标志表[i] = 标志
			i = i + 1
			如果 (标志 & 8) != 0 则
				变量 重复 : 整数 = 取字节(槽, 位置)
				位置 = 位置 + 1
				变量 j : 整数 = 0
				循环(j < 重复 且 i < 点总数)
					标志表[i] = 标志
					i = i + 1
					j = j + 1
				结束 循环
			结束 如果
		结束 循环
		变量 原横表 : 小数[2048]
		变量 原纵表 : 小数[2048]
		变量 累横 : 整数 = 0
		i = 0
		循环(i < 点总数)
			变量 标志 : 整数 = 标志表[i]
			如果 (标志 & 2) != 0 则
				变量 差 : 整数 = 取字节(槽, 位置)
				位置 = 位置 + 1
				如果 (标志 & 16) != 0 则
					累横 = 累横 + 差
				否则
					累横 = 累横 - 差
				结束 如果
			结束 如果
			如果 (标志 & 2) == 0 且 (标志 & 16) == 0 则
				累横 = 累横 + 取有符号16(槽, 位置)
				位置 = 位置 + 2
			结束 如果
			原横表[i] = 累横
			i = i + 1
		结束 循环
		变量 累纵 : 整数 = 0
		i = 0
		循环(i < 点总数)
			变量 标志 : 整数 = 标志表[i]
			如果 (标志 & 4) != 0 则
				变量 差 : 整数 = 取字节(槽, 位置)
				位置 = 位置 + 1
				如果 (标志 & 32) != 0 则
					累纵 = 累纵 + 差
				否则
					累纵 = 累纵 - 差
				结束 如果
			结束 如果
			如果 (标志 & 4) == 0 且 (标志 & 32) == 0 则
				累纵 = 累纵 + 取有符号16(槽, 位置)
				位置 = 位置 + 2
			结束 如果
			原纵表[i] = 累纵
			i = i + 1
		结束 循环
		// 逐轮廓走点：曲线外点之间隐含中点在曲线上。
		变量 轮廓 : 整数 = 0
		变量 起点索引 : 整数 = 0
		循环(轮廓 < 轮廓总数 且 展开失败 == 假)
			变量 止点索引 : 整数 = 末点表[轮廓]
			变量 点数 : 整数 = 止点索引 - 起点索引 + 1
			展开轮廓(原横表, 原纵表, 标志表, 起点索引, 点数, 甲, 乙, 丙, 丁, 移横, 移纵, 缩放)
			起点索引 = 止点索引 + 1
			轮廓 = 轮廓 + 1
		结束 循环
	结束 方法

	方法 向下取整(值 : 小数) : 整数
		变量 结果 : 整数 = (值 : 整数)
		如果 值 < 0.0 且 结果 > 值 则
			结果 = 结果 - 1
		结束 如果
		返回 结果
	结束 方法

	方法 向上取整(值 : 小数) : 整数
		变量 结果 : 整数 = (值 : 整数)
		如果 值 > 0.0 且 结果 < 值 则
			结果 = 结果 + 1
		结束 如果
		返回 结果
	结束 方法

	// 取字形 alpha 位图（相对基线原点，像素单位）；成功
	// 结果读 位图 字段，失败返回假（调用方回退点阵）。
	方法 内部取位图(码点 : 整数, 像素字号 : 小数, 粗体 : 逻辑型) : 逻辑型
		变量 槽 : 整数 = 选择槽(粗体)
		如果 槽 < 0 或 像素字号 <= 0.0 则
			返回 假
		结束 如果
		变量 编号 : 整数 = 字形编号(槽, 码点)
		如果 编号 <= 0 或 编号 >= 取槽字形数(槽) 则
			返回 假
		结束 如果
		变量 字号四倍 : 整数 = 向下取整(像素字号 * 4.0 + 0.5)
		// 阶段 D: 2048 条目二路组相联 (1024 组; 旧 1024
		// 槽直映射同组碰撞互踢, 设置页 188 不同字 × 多
		// 字号/粗体仍逐帧重光栅)。键=码点+像素字号四倍
		// (含密度与字体缩放折算)+粗体: 密度/字体缩放变化
		// 像素字号变即新键, 旧条目留待 LRU 淘汰不误删;
		// 主题家族不进键 (同字体文件同像素字号位图等价)。
		缓存时钟 = 缓存时钟 + 1
		变量 缓存引用 : 绘制字形位图[] = 缓存表
		变量 组基 : 整数 = 缓存槽(码点, 字号四倍, 粗体) * 2
		变量 路 : 整数 = 0
		循环(路 < 2)
			变量 条目 : 绘制字形位图 = 缓存引用[组基 + 路]
			如果 条目 != 空 且 条目.码点 == 码点 且 条目.像素字号四倍 == 字号四倍 且 条目.粗体 == 粗体 则
				条目.最近使用 = 缓存时钟
				缓存命中数 = 缓存命中数 + 1
				位图 = 条目
				返回 真
			结束 如果
			路 = 路 + 1
		结束 循环
		缓存未命中数 = 缓存未命中数 + 1
		变量 i : 整数 = 0
		变量 偏移 : 整数 = 字形数据偏移(槽, 编号)
		变量 结果 : 绘制字形位图 = 创建 绘制字形位图
		结果.码点 = 码点
		结果.像素字号四倍 = 字号四倍
		结果.粗体 = 粗体
		如果 偏移 < 0 则
			// 空字形（空格等）：零尺寸位图即成功。
			变量 空数据 : 整数[1]
			结果.数据 = 空数据
			位图 = 结果
			存入缓存(结果)
			返回 真
		结束 如果
		变量 缩放 : 小数 = 像素字号 / 取槽单位(槽)
		变量 左界 : 小数 = 取有符号16(槽, 偏移 + 2) * 缩放
		变量 下界 : 小数 = 取有符号16(槽, 偏移 + 4) * 缩放
		变量 右界 : 小数 = 取有符号16(槽, 偏移 + 6) * 缩放
		变量 上界 : 小数 = 取有符号16(槽, 偏移 + 8) * 缩放
		总点数 = 0
		轮廓数 = 0
		展开失败 = 假
		展开字形(槽, 编号, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 缩放, 0)
		如果 展开失败 或 总点数 == 0 则
			返回 假
		结束 如果
		变量 左 : 整数 = 向下取整(左界)
		变量 右 : 整数 = 向上取整(右界)
		变量 上 : 整数 = 向下取整(-上界)
		变量 下 : 整数 = 向上取整(-下界)
		变量 宽 : 整数 = 右 - 左
		变量 高 : 整数 = 下 - 上
		如果 宽 <= 0 或 高 <= 0 或 宽 > 512 或 高 > 512 则
			返回 假
		结束 如果
		变量 覆盖表 : 小数[宽 * 高]
		i = 0
		循环(i < 宽 * 高)
			覆盖表[i] = 0.0
			i = i + 1
		结束 循环
		变量 点横引用 : 小数[] = 点横表
		变量 点纵引用 : 小数[] = 点纵表
		变量 轮廓起点引用 : 整数[] = 轮廓起点表
		变量 轮廓点数引用 : 整数[] = 轮廓点数表
		// 扫描线：每像素行 4 子行，边交点按横坐标排序后
		// 非零环绕跨度按横向重叠长度累覆盖率。
		变量 交横表 : 小数[512]
		变量 交向表 : 整数[512]
		变量 行 : 整数 = 0
		循环(行 < 高)
			变量 子行 : 整数 = 0
			循环(子行 < 4)
				变量 扫描纵 : 小数 = 上 + 行 + (子行 + 0.5) / 4.0
				变量 交数 : 整数 = 0
				变量 轮廓 : 整数 = 0
				循环(轮廓 < 轮廓数)
					变量 起点 : 整数 = 轮廓起点引用[轮廓]
					变量 点数 : 整数 = 轮廓点数引用[轮廓]
					变量 步 : 整数 = 0
					循环(步 < 点数)
						变量 下步 : 整数 = 步 + 1
						如果 下步 >= 点数 则
							下步 = 0
						结束 如果
						变量 横甲 : 小数 = 点横引用[起点 + 步] * 缩放
						变量 纵甲 : 小数 = -点纵引用[起点 + 步] * 缩放
						变量 横乙 : 小数 = 点横引用[起点 + 下步] * 缩放
						变量 纵乙 : 小数 = -点纵引用[起点 + 下步] * 缩放
						如果 (纵甲 <= 扫描纵 且 纵乙 > 扫描纵) 或 (纵乙 <= 扫描纵 且 纵甲 > 扫描纵) 则
							如果 交数 < 512 则
								交横表[交数] = 横甲 + (扫描纵 - 纵甲) / (纵乙 - 纵甲) * (横乙 - 横甲)
								如果 纵乙 > 纵甲 则
									交向表[交数] = 1
								否则
									交向表[交数] = -1
								结束 如果
								交数 = 交数 + 1
							结束 如果
						结束 如果
						步 = 步 + 1
					结束 循环
					轮廓 = 轮廓 + 1
				结束 循环
				// 插入排序（交点数小）。
				i = 1
				循环(i < 交数)
					变量 键横 : 小数 = 交横表[i]
					变量 键向 : 整数 = 交向表[i]
					变量 j : 整数 = i - 1
					循环(j >= 0 且 交横表[j] > 键横)
						交横表[j + 1] = 交横表[j]
						交向表[j + 1] = 交向表[j]
						j = j - 1
					结束 循环
					交横表[j + 1] = 键横
					交向表[j + 1] = 键向
					i = i + 1
				结束 循环
				变量 环绕 : 整数 = 0
				i = 0
				循环(i + 1 < 交数)
					环绕 = 环绕 + 交向表[i]
					如果 环绕 != 0 则
						变量 跨左 : 小数 = 交横表[i]
						变量 跨右 : 小数 = 交横表[i + 1]
						变量 列 : 整数 = 向下取整(跨左) - 左
						变量 末列 : 整数 = 向上取整(跨右) - 左
						如果 列 < 0 则
							列 = 0
						结束 如果
						如果 末列 > 宽 则
							末列 = 宽
						结束 如果
						循环(列 < 末列)
							变量 像素左 : 小数 = 左 + 列
							变量 重叠左 : 小数 = 跨左
							如果 重叠左 < 像素左 则
								重叠左 = 像素左
							结束 如果
							变量 重叠右 : 小数 = 跨右
							如果 重叠右 > 像素左 + 1.0 则
								重叠右 = 像素左 + 1.0
							结束 如果
							如果 重叠右 > 重叠左 则
								覆盖表[行 * 宽 + 列] = 覆盖表[行 * 宽 + 列] + (重叠右 - 重叠左) / 4.0
							结束 如果
							列 = 列 + 1
						结束 循环
					结束 如果
					i = i + 1
				结束 循环
				子行 = 子行 + 1
			结束 循环
			行 = 行 + 1
		结束 循环
		变量 数据 : 整数[宽 * 高]
		i = 0
		循环(i < 宽 * 高)
			变量 覆盖 : 小数 = 覆盖表[i]
			如果 覆盖 > 1.0 则
				覆盖 = 1.0
			结束 如果
			数据[i] = 向下取整(覆盖 * 255.0 + 0.5)
			i = i + 1
		结束 循环
		如果 粗体 且 槽 == 0 则
			// 无 Bold 文件：横向膨胀一像素合成粗体。
			变量 膨胀 : 整数[宽 * 高]
			i = 0
			循环(i < 宽 * 高)
				变量 值 : 整数 = 数据[i]
				如果 i - i / 宽 * 宽 > 0 且 数据[i - 1] > 值 则
					值 = 数据[i - 1]
				结束 如果
				膨胀[i] = 值
				i = i + 1
			结束 循环
			数据 = 膨胀
		结束 如果
		结果.数据 = 数据
		结果.宽 = 宽
		结果.高 = 高
		结果.左 = 左
		结果.上 = 上
		位图 = 结果
		存入缓存(结果)
		返回 真
	结束 方法

	方法 缓存槽(码点 : 整数, 字号四倍 : 整数, 粗体 : 逻辑型) : 整数
		变量 哈希 : 整数 = 码点 * 131 + 字号四倍 * 17
		如果 粗体 则
			哈希 = 哈希 + 7
		结束 如果
		返回 哈希 & 1023
	结束 方法

	方法 存入缓存(条目 : 绘制字形位图)
		变量 缓存引用 : 绘制字形位图[] = 缓存表
		变量 组基 : 整数 = 缓存槽(条目.码点, 条目.像素字号四倍, 条目.粗体) * 2
		条目.最近使用 = 缓存时钟
		变量 选路 : 整数 = -1
		变量 路 : 整数 = 0
		循环(路 < 2 且 选路 < 0)
			如果 缓存引用[组基 + 路] == 空 则
				选路 = 路
			结束 如果
			路 = 路 + 1
		结束 循环
		如果 选路 < 0 则
			变量 甲条目 : 绘制字形位图 = 缓存引用[组基]
			变量 乙条目 : 绘制字形位图 = 缓存引用[组基 + 1]
			如果 甲条目.最近使用 <= 乙条目.最近使用 则
				选路 = 0
			否则
				选路 = 1
			结束 如果
			缓存淘汰数 = 缓存淘汰数 + 1
		结束 如果
		缓存引用[组基 + 选路] = 条目
		缓存数 = 缓存数 + 1
	结束 方法
结束 类

// 原生光栅画布：整数[] 像素（ABGR 整数序），扫描线
// 偶奇填充、描边方刷盖章、系统字体文字（点阵回退），
// src-over 混合。
类 绘制光栅画布 : 绘制画布
	变量 像素表 : 整数[]?
	变量 表面宽px : 整数 = 0
	变量 表面高px : 整数 = 0
	变量 密度 : 小数 = 1.0
	变量 偏移左px : 整数 = 0
	变量 偏移上px : 整数 = 0
	变量 平移横 : 小数 = 0.0
	变量 平移纵 : 小数 = 0.0
	变量 裁剪左px : 整数 = 0
	变量 裁剪上px : 整数 = 0
	变量 裁剪右px : 整数 = 0
	变量 裁剪下px : 整数 = 0
	变量 栈平移横 : 小数[8]
	变量 栈平移纵 : 小数[8]
	变量 栈裁剪左 : 整数[8]
	变量 栈裁剪上 : 整数[8]
	变量 栈裁剪右 : 整数[8]
	变量 栈裁剪下 : 整数[8]
	变量 状态栈深 : 整数 = 0
	变量 毛玻璃模式 : 逻辑型 = 假
	变量 毛玻璃像素 : 整数[]?
	变量 毛玻璃宽px : 整数 = 0
	变量 毛玻璃高px : 整数 = 0
	变量 毛玻璃左px : 整数 = 0
	变量 毛玻璃上px : 整数 = 0

	方法 设置表面(宽 : 整数, 高 : 整数, 密度值 : 小数, 内容左 : 整数, 内容上 : 整数)
		密度 = 密度值
		混合模式 = 0
		本对象.复位视口变换()
		偏移左px = 内容左
		偏移上px = 内容上
		平移横 = 0.0
		平移纵 = 0.0
		状态栈深 = 0
		裁剪左px = 0
		裁剪上px = 0
		裁剪右px = 宽
		裁剪下px = 高
		如果 像素表 == 空 或 宽 != 表面宽px 或 高 != 表面高px 则
			变量 新表 : 整数[宽 * 高]
			像素表 = 新表
			表面宽px = 宽
			表面高px = 高
		结束 如果
	结束 方法

	方法 取像素() : 整数[]
		返回 像素表
	结束 方法

	方法 转存储色(颜色 : 整数) : 整数
		返回 (颜色 & -16711936) | ((颜色 & 16711680) / 65536) | ((颜色 & 255) * 65536)
	结束 方法

	方法 保存状态()
		本对象.记录保存()
		如果 状态栈深 < 8 则
			栈平移横[状态栈深] = 平移横
			栈平移纵[状态栈深] = 平移纵
			栈裁剪左[状态栈深] = 裁剪左px
			栈裁剪上[状态栈深] = 裁剪上px
			栈裁剪右[状态栈深] = 裁剪右px
			栈裁剪下[状态栈深] = 裁剪下px
			状态栈深 = 状态栈深 + 1
		结束 如果
	结束 方法

	方法 恢复状态()
		本对象.记录恢复()
		如果 状态栈深 > 0 则
			状态栈深 = 状态栈深 - 1
			平移横 = 栈平移横[状态栈深]
			平移纵 = 栈平移纵[状态栈深]
			裁剪左px = 栈裁剪左[状态栈深]
			裁剪上px = 栈裁剪上[状态栈深]
			裁剪右px = 栈裁剪右[状态栈深]
			裁剪下px = 栈裁剪下[状态栈深]
		结束 如果
	结束 方法

	方法 平移画布(横移 : 小数, 纵移 : 小数)
		本对象.记录平移(横移, 纵移)
		平移横 = 平移横 + 横移
		平移纵 = 平移纵 + 纵移
	结束 方法

	方法 裁剪矩形(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数)
		变量 新左 : 整数 = (((左 + 平移横) * 密度) : 整数) + 偏移左px
		变量 新上 : 整数 = (((上 + 平移纵) * 密度) : 整数) + 偏移上px
		变量 新右 : 整数 = (((右 + 平移横) * 密度 + 0.999) : 整数) + 偏移左px
		变量 新下 : 整数 = (((下 + 平移纵) * 密度 + 0.999) : 整数) + 偏移上px
		如果 新左 > 裁剪左px 则
			裁剪左px = 新左
		结束 如果
		如果 新上 > 裁剪上px 则
			裁剪上px = 新上
		结束 如果
		如果 新右 < 裁剪右px 则
			裁剪右px = 新右
		结束 如果
		如果 新下 < 裁剪下px 则
			裁剪下px = 新下
		结束 如果
	结束 方法

__GLASS_RASTER__

	方法 混合像素(索引 : 整数, 颜色 : 整数, 不透明度 : 小数)
		变量 数据 : 整数[] = 像素表
		变量 像素行 : 整数 = 索引 / 表面宽px
		变量 像素列 : 整数 = 索引 - 像素行 * 表面宽px
		如果 像素列 < 裁剪左px 或 像素列 >= 裁剪右px 或 像素行 < 裁剪上px 或 像素行 >= 裁剪下px 则
			返回()
		结束 如果
		如果 毛玻璃模式 且 毛玻璃像素 != 空 则
			变量 模糊列 : 整数 = 像素列 - 毛玻璃左px
			变量 模糊行 : 整数 = 像素行 - 毛玻璃上px
			如果 模糊列 >= 0 且 模糊列 < 毛玻璃宽px 且 模糊行 >= 0 且 模糊行 < 毛玻璃高px 则
				变量 模糊别名 : 整数[] = 毛玻璃像素
				数据[索引] = 转存储色(模糊别名[模糊行 * 毛玻璃宽px + 模糊列])
			结束 如果
			返回()
		结束 如果
		变量 源透明 : 整数 = (((颜色 & -16777216) / 16777216) & 255)
		变量 有效 : 整数 = (((源透明 : 小数) * 不透明度 + 0.5) : 整数)
		如果 有效 <= 0 则
			返回()
		结束 如果
		如果 有效 >= 255 且 混合模式 == 0 则
			数据[索引] = 转存储色(颜色)
			返回()
		结束 如果
		变量 底 : 整数 = 数据[索引]
		变量 剩余 : 整数 = 255 - 有效
		变量 源红 : 整数 = (颜色 & 16711680) / 65536
		变量 源绿 : 整数 = (颜色 & 65280) / 256
		变量 源蓝 : 整数 = 颜色 & 255
		变量 底红 : 整数 = 底 & 255
		变量 底绿 : 整数 = (底 & 65280) / 256
		变量 底蓝 : 整数 = (底 & 16711680) / 65536
		// 混合公式（逐通道）：先源色与底色混合，再按
		// 有效 alpha（源 alpha 乘不透明度）与底色合成。
		如果 混合模式 == 1 则
			源红 = 源红 * 底红 / 255
			源绿 = 源绿 * 底绿 / 255
			源蓝 = 源蓝 * 底蓝 / 255
		否则 混合模式 == 2
			源红 = 255 - (255 - 源红) * (255 - 底红) / 255
			源绿 = 255 - (255 - 源绿) * (255 - 底绿) / 255
			源蓝 = 255 - (255 - 源蓝) * (255 - 底蓝) / 255
		否则 混合模式 == 3
			如果 底红 < 128 则
				源红 = 2 * 源红 * 底红 / 255
			否则
				源红 = 255 - 2 * (255 - 源红) * (255 - 底红) / 255
			结束 如果
			如果 底绿 < 128 则
				源绿 = 2 * 源绿 * 底绿 / 255
			否则
				源绿 = 255 - 2 * (255 - 源绿) * (255 - 底绿) / 255
			结束 如果
			如果 底蓝 < 128 则
				源蓝 = 2 * 源蓝 * 底蓝 / 255
			否则
				源蓝 = 255 - 2 * (255 - 源蓝) * (255 - 底蓝) / 255
			结束 如果
		结束 如果
		变量 红 : 整数 = (源红 * 有效 + 底红 * 剩余) / 255
		变量 绿 : 整数 = (源绿 * 有效 + 底绿 * 剩余) / 255
		变量 蓝 : 整数 = (源蓝 * 有效 + 底蓝 * 剩余) / 255
		数据[索引] = (-16777216) | (蓝 * 65536) | (绿 * 256) | 红
	结束 方法

	方法 填充背景(颜色 : 整数)
		变量 数据 : 整数[] = 像素表
		如果 数据 == 空 则
			返回()
		结束 如果
		变量 存储 : 整数 = 转存储色(颜色)
		变量 i : 整数 = 0
		变量 总数 : 整数 = 表面宽px * 表面高px
		循环(i < 总数)
			数据[i] = 存储
			i = i + 1
		结束 循环
	结束 方法

	方法 填充多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数)
		如果 渐变带模式 == 假 且 平滑中 == 假 且 点数 >= 12 且 点数 <= 512 则
			变量 平滑表 : 小数[4096]
			变量 新点数 : 整数 = 本对象.计算平滑顶点(顶点, 点数, 平滑表)
			平滑中 = 真
			本对象.填充多边形(平滑表, 新点数, 颜色, 不透明度)
			平滑中 = 假
			返回()
		结束 如果
		如果 像素表 == 空 或 点数 < 3 或 不透明度 <= 0.0
				或 本对象.顶点在视口外(顶点, 点数, 1.0) 则
			返回()
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		// 包围盒与裁剪矩形不交整图层跳过（屏外/滚动裁剪
		// 外不进扫描线）；行范围钳到裁剪矩形，裁剪外像素
		// 本就被混合像素逐个拒绝，钳制不改结果。
		变量 左界px : 整数 = (((最小横 + 平移横) * 密度) : 整数) + 偏移左px
		变量 右界px : 整数 = (((最大横 + 平移横) * 密度 + 0.999) : 整数) + 偏移左px
		如果 右界px <= 裁剪左px 或 左界px >= 裁剪右px 则
			返回()
		结束 如果
		变量 起行 : 整数 = (((最小纵 + 平移纵) * 密度) : 整数) + 偏移上px
		变量 止行 : 整数 = (((最大纵 + 平移纵) * 密度 + 0.999) : 整数) + 偏移上px
		如果 起行 < 裁剪上px 则
			起行 = 裁剪上px
		结束 如果
		如果 止行 > 裁剪下px - 1 则
			止行 = 裁剪下px - 1
		结束 如果
		如果 起行 > 止行 则
			返回()
		结束 如果
		变量 交点 : 小数[128]
		// 覆盖率先累积后单次混合：旧版 4 子行逐次 alpha/4
		// 混合，累积 alpha=1-(1-a/4)^4 远低于 a（0.85→0.62），
		// 原生半透明填充整体洗白、斜纹 hatch 浮出（手绘真机
		// 根因）；累积覆盖后单次混合与安卓 Canvas 同口径。
		变量 覆盖表 : 小数[4096]
		变量 行 : 整数 = 起行
		循环(行 <= 止行)
			变量 触左 : 整数 = 表面宽px
			变量 触右 : 整数 = -1
			// 4 子行覆盖率抗锯齿（与字形同口径），横向边缘按覆盖率缩放 alpha。
			变量 子行 : 整数 = 0
			循环(子行 < 4)
				变量 纵dp : 小数 = ((行 - 偏移上px) : 小数) / 密度 + ((子行 : 小数) + 0.5) * 0.25 / 密度 - 平移纵
				变量 交数 : 整数 = 0
				变量 e : 整数 = 0
				循环(e < 点数)
					变量 下一 : 整数 = e + 1
					如果 下一 >= 点数 则
						下一 = 0
					结束 如果
					变量 纵1 : 小数 = 顶点[e * 2 + 1]
					变量 纵2 : 小数 = 顶点[下一 * 2 + 1]
					如果 (纵1 <= 纵dp 且 纵2 > 纵dp) 或 (纵2 <= 纵dp 且 纵1 > 纵dp) 则
						变量 横1 : 小数 = 顶点[e * 2]
						变量 横2 : 小数 = 顶点[下一 * 2]
						交点[交数] = 横1 + (纵dp - 纵1) * (横2 - 横1) / (纵2 - 纵1)
						交数 = 交数 + 1
					结束 如果
					e = e + 1
				结束 循环
				变量 a : 整数 = 1
				循环(a < 交数)
					变量 值 : 小数 = 交点[a]
					变量 b : 整数 = a - 1
					循环(b >= 0 且 交点[b] > 值)
						交点[b + 1] = 交点[b]
						b = b - 1
					结束 循环
					交点[b + 1] = 值
					a = a + 1
				结束 循环
				变量 p : 整数 = 0
				循环(p + 1 < 交数)
					变量 左f : 小数 = (交点[p] + 平移横) * 密度 + (偏移左px : 小数)
					变量 右f : 小数 = (交点[p + 1] + 平移横) * 密度 + (偏移左px : 小数)
					如果 左f < 0.0 则
						左f = 0.0
					结束 如果
					如果 右f > (表面宽px : 小数) 则
						右f = (表面宽px : 小数)
					结束 如果
					变量 列 : 整数 = (左f : 整数)
					循环((列 : 小数) < 右f)
						变量 覆盖 : 小数 = 右f - (列 : 小数)
						如果 覆盖 > 1.0 则
							覆盖 = 1.0
						结束 如果
						如果 左f > (列 : 小数) 则
							覆盖 = 覆盖 - (左f - (列 : 小数))
						结束 如果
						如果 覆盖 > 0.0 且 列 < 4096 则
							覆盖表[列] = 覆盖表[列] + 覆盖 * 0.25
							如果 列 < 触左 则
								触左 = 列
							结束 如果
							如果 列 > 触右 则
								触右 = 列
							结束 如果
						结束 如果
						列 = 列 + 1
					结束 循环
					p = p + 2
				结束 循环
				子行 = 子行 + 1
			结束 循环
			变量 混列 : 整数 = 触左
			循环(混列 <= 触右)
				如果 覆盖表[混列] > 0.0 则
					变量 总覆盖 : 小数 = 覆盖表[混列]
					如果 总覆盖 > 1.0 则
						总覆盖 = 1.0
					结束 如果
					混合像素(行 * 表面宽px + 混列, 颜色, 不透明度 * 总覆盖)
					覆盖表[混列] = 0.0
				结束 如果
				混列 = 混列 + 1
			结束 循环
			行 = 行 + 1
		结束 循环
	结束 方法

	方法 盖章(横px : 小数, 纵px : 小数, 半径px : 小数, 颜色 : 整数, 不透明度 : 小数)
		横px = 横px + 平移横 * 密度
		纵px = 纵px + 平移纵 * 密度
		变量 左 : 整数 = ((横px - 半径px) : 整数)
		变量 右 : 整数 = ((横px + 半径px + 0.999) : 整数)
		变量 上 : 整数 = ((纵px - 半径px) : 整数)
		变量 下 : 整数 = ((纵px + 半径px + 0.999) : 整数)
		如果 左 < 裁剪左px 则
			左 = 裁剪左px
		结束 如果
		如果 右 > 裁剪右px - 1 则
			右 = 裁剪右px - 1
		结束 如果
		如果 上 < 裁剪上px 则
			上 = 裁剪上px
		结束 如果
		如果 下 > 裁剪下px - 1 则
			下 = 裁剪下px - 1
		结束 如果
		变量 行 : 整数 = 上
		循环(行 <= 下)
			如果 行 >= 0 且 行 < 表面高px 则
				变量 列 : 整数 = 左
				循环(列 <= 右)
					如果 列 >= 0 且 列 < 表面宽px 则
						变量 差横 : 小数 = (列 : 小数) + 0.5 - 横px
						变量 差纵 : 小数 = (行 : 小数) + 0.5 - 纵px
						// 边缘 1px 覆盖率衰减（无 sqrt：按 d² 线性近似），去硬边锯齿。
						变量 距方 : 小数 = 差横 * 差横 + 差纵 * 差纵
						变量 外半径 : 小数 = 半径px + 0.5
						如果 距方 < 外半径 * 外半径 则
							变量 覆盖 : 小数 = (外半径 * 外半径 - 距方) / (2.0 * 半径px + 1.0)
							如果 覆盖 > 1.0 则
								覆盖 = 1.0
							结束 如果
							混合像素(行 * 表面宽px + 列, 颜色, 不透明度 * 覆盖)
						结束 如果
					结束 如果
					列 = 列 + 1
				结束 循环
			结束 如果
			行 = 行 + 1
		结束 循环
	结束 方法

	方法 描边多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数, 线宽 : 小数)
		如果 渐变带模式 == 假 且 平滑中 == 假 且 点数 >= 12 且 点数 <= 512 则
			变量 平滑表 : 小数[4096]
			变量 新点数 : 整数 = 本对象.计算平滑顶点(顶点, 点数, 平滑表)
			平滑中 = 真
			本对象.描边多边形(平滑表, 新点数, 颜色, 不透明度, 线宽)
			平滑中 = 假
			返回()
		结束 如果
		如果 像素表 == 空 或 点数 < 2 或 不透明度 <= 0.0
				或 本对象.顶点在视口外(顶点, 点数, 线宽 + 1.0) 则
			返回()
		结束 如果
		// C4 非缺省描边样式走四边形带路；缺省旧盖章路不变
		如果 (描边虚线段 > 0.0 且 描边虚线隙 > 0.0)
				或 描边端点 != 0 或 描边连接 != 0 或 描边对齐 != 0 则
			本对象.描边样式多边形(顶点, 点数, 颜色, 不透明度, 线宽)
			返回()
		结束 如果
		变量 半径px : 小数 = 线宽 * 密度 / 2.0
		如果 半径px < 0.5 则
			半径px = 0.5
		结束 如果
		变量 e : 整数 = 0
		循环(e < 点数)
			变量 下一 : 整数 = e + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			变量 横1 : 小数 = 顶点[e * 2] * 密度 + (偏移左px : 小数)
			变量 纵1 : 小数 = 顶点[e * 2 + 1] * 密度 + (偏移上px : 小数)
			变量 横2 : 小数 = 顶点[下一 * 2] * 密度 + (偏移左px : 小数)
			变量 纵2 : 小数 = 顶点[下一 * 2 + 1] * 密度 + (偏移上px : 小数)
			变量 差横 : 小数 = 横2 - 横1
			变量 差纵 : 小数 = 纵2 - 纵1
			变量 长 : 小数 = 差横
			如果 长 < 0.0 则
				长 = 0.0 - 长
			结束 如果
			变量 纵长 : 小数 = 差纵
			如果 纵长 < 0.0 则
				纵长 = 0.0 - 纵长
			结束 如果
			如果 纵长 > 长 则
				长 = 纵长
			结束 如果
			变量 步数 : 整数 = ((长 * 2.0) : 整数) + 1
			// 段包围盒（含半径与平移）与裁剪不交跳过盖章串
			变量 段左 : 小数 = 横1
			变量 段右 : 小数 = 横2
			如果 横2 < 横1 则
				段左 = 横2
				段右 = 横1
			结束 如果
			变量 段上 : 小数 = 纵1
			变量 段下 : 小数 = 纵2
			如果 纵2 < 纵1 则
				段上 = 纵2
				段下 = 纵1
			结束 如果
			如果 段右 + 平移横 * 密度 + 半径px < (裁剪左px : 小数)
					或 段左 + 平移横 * 密度 - 半径px >= (裁剪右px : 小数)
					或 段下 + 平移纵 * 密度 + 半径px < (裁剪上px : 小数)
					或 段上 + 平移纵 * 密度 - 半径px >= (裁剪下px : 小数) 则
				步数 = -1
			结束 如果
			变量 s : 整数 = 0
			循环(s <= 步数)
				变量 t : 小数 = (s : 小数) / (步数 : 小数)
				盖章(横1 + 差横 * t, 纵1 + 差纵 * t, 半径px, 颜色, 不透明度)
				s = s + 1
			结束 循环
			e = e + 1
		结束 循环
	结束 方法


	// C4 样式描边（原生光栅）：逐段四边形带 + 连接形 +
	// 虚线弧长分段 + 端点形 + 对齐偏移。缺省样式不走此路
	// （旧盖章路不变）。四边形/连接形经扫描线填充，半透明
	// 重叠处与盖章路同为叠加口径。
	方法 描边样式四边形(横1 : 小数, 纵1 : 小数, 横2 : 小数, 纵2 : 小数, 法横 : 小数, 法纵 : 小数, 偏一 : 小数, 偏二 : 小数, 颜色 : 整数, 不透明度 : 小数)
		变量 表 : 小数[8]
		表[0] = 横1 + 法横 * 偏一
		表[1] = 纵1 + 法纵 * 偏一
		表[2] = 横2 + 法横 * 偏一
		表[3] = 纵2 + 法纵 * 偏一
		表[4] = 横2 + 法横 * 偏二
		表[5] = 纵2 + 法纵 * 偏二
		表[6] = 横1 + 法横 * 偏二
		表[7] = 纵1 + 法纵 * 偏二
		本对象.填充多边形(表, 4, 颜色, 不透明度)
	结束 方法

	方法 描边样式圆盘(圆横 : 小数, 圆纵 : 小数, 半径 : 小数, 颜色 : 整数, 不透明度 : 小数)
		变量 表 : 小数[16]
		变量 盘横 : 小数 = 半径
		变量 盘纵 : 小数 = 0.0
		变量 c : 整数 = 0
		循环(c < 8)
			表[c * 2] = 圆横 + 盘横
			表[c * 2 + 1] = 圆纵 + 盘纵
			变量 新横 : 小数 = 盘横 * 0.70710678 - 盘纵 * 0.70710678
			盘纵 = 盘横 * 0.70710678 + 盘纵 * 0.70710678
			盘横 = 新横
			c = c + 1
		结束 循环
		本对象.填充多边形(表, 8, 颜色, 不透明度)
	结束 方法

	方法 描边样式多边形(顶点 : 小数[], 点数 : 整数, 颜色 : 整数, 不透明度 : 小数, 线宽 : 小数)
		如果 点数 < 2 或 不透明度 <= 0.0 则
			返回()
		结束 如果
		变量 面积2 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i < 点数)
			变量 下一 : 整数 = i + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			面积2 = 面积2 + 顶点[i * 2] * 顶点[下一 * 2 + 1]
				- 顶点[下一 * 2] * 顶点[i * 2 + 1]
			i = i + 1
		结束 循环
		// 法向 n=(-dy,dx)/len；面积2>0 时内侧为 +n。
		变量 偏一 : 小数 = 线宽 / 2.0
		变量 偏二 : 小数 = 0.0 - 线宽 / 2.0
		如果 描边对齐 == 1 则
			如果 面积2 >= 0.0 则
				偏一 = 线宽
				偏二 = 0.0
			否则
				偏一 = 0.0
				偏二 = 0.0 - 线宽
			结束 如果
		结束 如果
		如果 描边对齐 == 2 则
			如果 面积2 >= 0.0 则
				偏一 = 0.0
				偏二 = 0.0 - 线宽
			否则
				偏一 = 线宽
				偏二 = 0.0
			结束 如果
		结束 如果
		变量 移距 : 小数 = (偏一 + 偏二) / 2.0
		变量 有虚线 : 逻辑型 = 描边虚线段 > 0.0 且 描边虚线隙 > 0.0
		变量 周期 : 小数 = 描边虚线段 + 描边虚线隙
		变量 弧长 : 小数 = 0.0
		变量 e : 整数 = 0
		循环(e < 点数)
			变量 下一 : 整数 = e + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			变量 横1 : 小数 = 顶点[e * 2]
			变量 纵1 : 小数 = 顶点[e * 2 + 1]
			变量 差横 : 小数 = 顶点[下一 * 2] - 横1
			变量 差纵 : 小数 = 顶点[下一 * 2 + 1] - 纵1
			变量 段长 : 小数 = 本对象.开方近似(差横 * 差横 + 差纵 * 差纵)
			如果 段长 > 0.001 则
				变量 向横 : 小数 = 差横 / 段长
				变量 向纵 : 小数 = 差纵 / 段长
				变量 法横 : 小数 = 0.0 - 向纵
				变量 法纵 : 小数 = 向横
				变量 段内 : 小数 = 0.0
				循环(段内 < 段长 - 0.0001)
					变量 实段 : 逻辑型 = 真
					变量 余 : 小数 = 段长 - 段内
					变量 相位 : 小数 = 0.0
					如果 有虚线 则
						相位 = 弧长 + 段内 + 描边虚线偏
						变量 商 : 整数 = (相位 / 周期 : 整数)
						相位 = 相位 - (商 : 小数) * 周期
						如果 相位 < 0.0 则
							相位 = 相位 + 周期
						结束 如果
						实段 = 相位 < 描边虚线段
						如果 实段 则
							余 = 描边虚线段 - 相位
						否则
							余 = 周期 - 相位
						结束 如果
						如果 余 > 段长 - 段内 则
							余 = 段长 - 段内
						结束 如果
						如果 余 < 0.0001 则
							余 = 0.0001
						结束 如果
					结束 如果
					如果 实段 则
						变量 起横 : 小数 = 横1 + 向横 * 段内
						变量 起纵 : 小数 = 纵1 + 向纵 * 段内
						变量 止横 : 小数 = 横1 + 向横 * (段内 + 余)
						变量 止纵 : 小数 = 纵1 + 向纵 * (段内 + 余)
						// 虚线实段起止端点形（段界续行不加）
						变量 起为端 : 逻辑型 = 有虚线 且 相位 < 0.001
						变量 止为端 : 逻辑型 = 有虚线
							且 段内 + 余 < 段长 - 0.0001
						如果 起为端 且 描边端点 == 2 则
							起横 = 起横 - 向横 * 线宽 / 2.0
							起纵 = 起纵 - 向纵 * 线宽 / 2.0
						结束 如果
						如果 止为端 且 描边端点 == 2 则
							止横 = 止横 + 向横 * 线宽 / 2.0
							止纵 = 止纵 + 向纵 * 线宽 / 2.0
						结束 如果
						本对象.描边样式四边形(起横, 起纵, 止横, 止纵,
							法横, 法纵, 偏一, 偏二, 颜色, 不透明度)
						如果 描边端点 == 1 则
							如果 起为端 则
								本对象.描边样式圆盘(
									横1 + 向横 * 段内 + 法横 * 移距,
									纵1 + 向纵 * 段内 + 法纵 * 移距,
									线宽 / 2.0, 颜色, 不透明度)
							结束 如果
							如果 止为端 则
								本对象.描边样式圆盘(
									横1 + 向横 * (段内 + 余) + 法横 * 移距,
									纵1 + 向纵 * (段内 + 余) + 法纵 * 移距,
									线宽 / 2.0, 颜色, 不透明度)
							结束 如果
						结束 如果
					结束 如果
					段内 = 段内 + 余
				结束 循环
				弧长 = 弧长 + 段长
			结束 如果
			e = e + 1
		结束 循环
		// 连接形：虚线在顶点两侧皆实段（或实线）时补。
		变量 顶点弧 : 小数 = 0.0
		变量 v : 整数 = 0
		循环(v < 点数)
			变量 前 : 整数 = v - 1
			如果 前 < 0 则
				前 = 点数 - 1
			结束 如果
			变量 后 : 整数 = v + 1
			如果 后 >= 点数 则
				后 = 0
			结束 如果
			变量 前差横 : 小数 = 顶点[v * 2] - 顶点[前 * 2]
			变量 前差纵 : 小数 = 顶点[v * 2 + 1] - 顶点[前 * 2 + 1]
			变量 前长 : 小数 = 本对象.开方近似(前差横 * 前差横 + 前差纵 * 前差纵)
			变量 后差横 : 小数 = 顶点[后 * 2] - 顶点[v * 2]
			变量 后差纵 : 小数 = 顶点[后 * 2 + 1] - 顶点[v * 2 + 1]
			变量 后长 : 小数 = 本对象.开方近似(后差横 * 后差横 + 后差纵 * 后差纵)
			变量 两侧实 : 逻辑型 = 本对象.虚线实段(顶点弧 - 0.01)
				且 本对象.虚线实段(顶点弧 + 0.01)
			如果 前长 > 0.001 且 后长 > 0.001 且 两侧实 则
				变量 前向横 : 小数 = 前差横 / 前长
				变量 前向纵 : 小数 = 前差纵 / 前长
				变量 后向横 : 小数 = 后差横 / 后长
				变量 后向纵 : 小数 = 后差纵 / 后长
				如果 描边连接 == 1 则
					变量 均法横 : 小数 = ((0.0 - 前向纵) + (0.0 - 后向纵)) / 2.0
					变量 均法纵 : 小数 = (前向横 + 后向横) / 2.0
					本对象.描边样式圆盘(
						顶点[v * 2] + 均法横 * 移距,
						顶点[v * 2 + 1] + 均法纵 * 移距,
						线宽 / 2.0, 颜色, 不透明度)
				否则
					变量 侧 : 整数 = 0
					循环(侧 < 2)
						变量 偏 : 小数 = 偏一
						如果 侧 == 1 则
							偏 = 偏二
						结束 如果
						变量 角前横 : 小数 = 顶点[v * 2] + (0.0 - 前向纵) * 偏
						变量 角前纵 : 小数 = 顶点[v * 2 + 1] + 前向横 * 偏
						变量 角后横 : 小数 = 顶点[v * 2] + (0.0 - 后向纵) * 偏
						变量 角后纵 : 小数 = 顶点[v * 2 + 1] + 后向横 * 偏
						变量 表 : 小数[8]
						变量 表数 : 整数 = 3
						表[0] = 角前横
						表[1] = 角前纵
						表[4] = 角后横
						表[5] = 角后纵
						表[6] = 顶点[v * 2]
						表[7] = 顶点[v * 2 + 1]
						如果 描边连接 == 0 则
							// 尖连接：两偏移线交点，超 4 倍线宽退斜
							变量 叉 : 小数 = 前向横 * 后向纵 - 前向纵 * 后向横
							如果 叉 > 0.001 或 叉 < -0.001 则
								变量 t : 小数 = ((角后横 - 角前横) * 后向纵
									- (角后纵 - 角前纵) * 后向横) / 叉
								变量 尖横 : 小数 = 角前横 + 前向横 * t
								变量 尖纵 : 小数 = 角前纵 + 前向纵 * t
								变量 尖距横 : 小数 = 尖横 - 顶点[v * 2]
								变量 尖距纵 : 小数 = 尖纵 - 顶点[v * 2 + 1]
								如果 尖距横 * 尖距横 + 尖距纵 * 尖距纵
										<= 16.0 * 线宽 * 线宽 则
									表[2] = 尖横
									表[3] = 尖纵
									表数 = 4
								结束 如果
							结束 如果
						结束 如果
						如果 表数 == 3 则
							表[2] = 角后横
							表[3] = 角后纵
							表[4] = 顶点[v * 2]
							表[5] = 顶点[v * 2 + 1]
						结束 如果
						本对象.填充多边形(表, 表数, 颜色, 不透明度)
						侧 = 侧 + 1
					结束 循环
				结束 如果
			结束 如果
			顶点弧 = 顶点弧 + 后长
			v = v + 1
		结束 循环
	结束 方法

	// 系统字体字形：基线在 em 盒顶下 0.94em（同 HUI 光栅
	// 口径），位图 alpha 预裁剪后批量混合，批量路不可用
	// 走逐像素回退。失败返回假，调用方回退生成点阵/方框。
	方法 绘制系统字形(横px : 小数, 起纵px : 小数, 格高px : 小数, 码点 : 整数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型) : 逻辑型
		如果 绘制系统字体.取位图(码点, 格高px, 粗体) == 假 则
			返回 假
		结束 如果
		变量 图 : 绘制字形位图 = 绘制系统字体.取当前位图()
		如果 图 == 空 或 图.宽 <= 0 或 图.高 <= 0 则
			返回 真
		结束 如果
		变量 源透明 : 整数 = (((颜色 & -16777216) / 16777216) & 255)
		变量 有效透明 : 整数 = (((源透明 : 小数) * 不透明度 + 0.5) : 整数)
		如果 有效透明 <= 0 则
			返回 真
		结束 如果
		如果 有效透明 > 255 则
			有效透明 = 255
		结束 如果
		变量 混合色 : 整数 = (颜色 & 16777215) | (有效透明 * 16777216)
		如果 有效透明 >= 128 则
			混合色 = (颜色 & 16777215) | ((有效透明 - 256) * 16777216)
		结束 如果
		变量 原点横 : 整数 = ((横px + 0.5) : 整数)
		变量 基线纵 : 整数 = ((起纵px + 格高px * 0.94 + 0.5) : 整数)
		变量 顶 : 整数 = 基线纵 + 图.上
		变量 左缘 : 整数 = 原点横 + 图.左
		变量 行起 : 整数 = 0
		变量 行止 : 整数 = 图.高
		变量 列起 : 整数 = 0
		变量 列止 : 整数 = 图.宽
		如果 顶 < 裁剪上px 则
			行起 = 裁剪上px - 顶
		结束 如果
		如果 顶 + 行止 > 裁剪下px 则
			行止 = 裁剪下px - 顶
		结束 如果
		如果 左缘 < 裁剪左px 则
			列起 = 裁剪左px - 左缘
		结束 如果
		如果 左缘 + 列止 > 裁剪右px 则
			列止 = 裁剪右px - 左缘
		结束 如果
		如果 行起 >= 行止 或 列起 >= 列止 则
			返回 真
		结束 如果
		变量 数据 : 整数[] = 像素表
		变量 数据表 : 整数[] = 图.数据
		// 批量字形混合是 normal 合成，混合模式下走逐像素
		// 混合像素公式路，不绕过混合。
		如果 混合模式 == 0 且 原生字形混合(数据, 表面宽px, 顶, 左缘, 数据表, 图.宽, 行起, 行止, 列起, 列止, 混合色) 则
			返回 真
		结束 如果
		变量 行 : 整数 = 行起
		循环(行 < 行止)
			变量 列 : 整数 = 列起
			循环(列 < 列止)
				变量 覆盖 : 整数 = 数据表[行 * 图.宽 + 列]
				如果 覆盖 > 0 则
					混合像素((顶 + 行) * 表面宽px + 左缘 + 列, 颜色, 不透明度 * (覆盖 : 小数) / 255.0)
				结束 如果
				列 = 列 + 1
			结束 循环
			行 = 行 + 1
		结束 循环
		返回 真
	结束 方法

	方法 画文字(左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 内容 : 文本, 字号 : 小数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型, 居中 : 逻辑型, 字距 : 小数)
		如果 像素表 == 空 或 不透明度 <= 0.0
				或 本对象.视口相交(左, 上, 左 + 宽, 上 + 高,
					宽 + 字号) == 假 则
			返回()
		结束 如果
		变量 格高px : 小数 = 字号 * 密度
		变量 总宽px : 小数 = 0.0
		变量 索引 : 整数 = 0
		循环(文本取字节(内容, 索引) != 0)
			绘制字形.解码(内容, 索引)
			如果 绘制字形.是否宽字(绘制字形.解码码点) 则
				总宽px = 总宽px + 格高px
			否则
				总宽px = 总宽px + 格高px * 0.55
			结束 如果
			总宽px = 总宽px + 字距 * 密度
			索引 = 索引 + 绘制字形.解码字节数
		结束 循环
		变量 起横px : 小数 = (左 + 平移横) * 密度 + (偏移左px : 小数)
		如果 居中 则
			起横px = (左 + 平移横) * 密度 + (偏移左px : 小数) + (宽 * 密度 - 总宽px) / 2.0
		结束 如果
		变量 起纵px : 小数 = (上 + 平移纵) * 密度 + (偏移上px : 小数) + (高 * 密度 - 格高px) / 2.0
		变量 横px : 小数 = 起横px
		索引 = 0
		循环(文本取字节(内容, 索引) != 0)
			绘制字形.解码(内容, 索引)
			变量 码点 : 整数 = 绘制字形.解码码点
			变量 格宽px : 小数 = 格高px * 0.55
			如果 绘制字形.是否宽字(码点) 则
				格宽px = 格高px
			结束 如果
			变量 系统已绘 : 逻辑型 = 假
			如果 码点 > 32 且 原生表面是否启用() 则
				系统已绘 = 本对象.绘制系统字形(横px, 起纵px, 格高px, 码点, 颜色, 不透明度, 粗体)
			结束 如果
			变量 字形索引 : 整数 = -1
			如果 系统已绘 == 假 且 码点 > 32 则
				字形索引 = 绘制字形.查找(码点)
			结束 如果
			变量 行 : 整数 = 0
			如果 系统已绘 或 码点 <= 32 则
				行 = 32
			结束 如果
			循环(行 < 32)
				变量 位行 : 整数 = 0
				如果 字形索引 >= 0 则
					位行 = 绘制字形.取行(字形索引, 行)
				否则 行 == 2 或 行 == 29
					位行 = 2147483647
				否则 行 > 2 且 行 < 29
					位行 = (-2147483647 - 1) | 1
				结束 如果
				变量 列 : 整数 = 0
				循环(列 < 32)
					变量 位 : 整数 = 1
					变量 k : 整数 = 0
					循环(k < 31 - 列)
						位 = 位 * 2
						k = k + 1
					结束 循环
					如果 (位行 & 位) != 0 则
						变量 块左 : 整数 = ((横px + (列 : 小数) * 格宽px / 32.0) : 整数)
						变量 块右 : 整数 = ((横px + ((列 + 1) : 小数) * 格宽px / 32.0 + 0.999) : 整数)
						变量 块上 : 整数 = ((起纵px + (行 : 小数) * 格高px / 32.0) : 整数)
						变量 块下 : 整数 = ((起纵px + ((行 + 1) : 小数) * 格高px / 32.0 + 0.999) : 整数)
						变量 块行 : 整数 = 块上
						循环(块行 < 块下)
							如果 块行 >= 0 且 块行 < 表面高px 则
								变量 块列 : 整数 = 块左
								循环(块列 < 块右)
									如果 块列 >= 0 且 块列 < 表面宽px 则
										混合像素(块行 * 表面宽px + 块列, 颜色, 不透明度)
									结束 如果
									块列 = 块列 + 1
								结束 循环
							结束 如果
							块行 = 块行 + 1
						结束 循环
					结束 如果
					列 = 列 + 1
				结束 循环
				行 = 行 + 1
			结束 循环
			横px = 横px + 格宽px + 字距 * 密度
			索引 = 索引 + 绘制字形.解码字节数
		结束 循环
	结束 方法
结束 类


// 文本工具（纯 .t 双载体同口径）：UTF-8 字节面走
// 编译器原语 文本取字节/文本截取/码点到文本，不走
// Java String 通道；编辑状态机索引为 Unicode 码点，
// IME 桥负责 UTF-16 转换（本类提供双向换算）。
@全局类
类 绘制文本工具
	@静态
	方法 字节长度(文本内容 : 文本) : 整数
		变量 长度 : 整数 = 0
		循环(文本取字节(文本内容, 长度) != 0)
			长度 = 长度 + 1
		结束 循环
		返回 长度
	结束 方法

	@静态
	方法 码点个数(文本内容 : 文本) : 整数
		变量 数量 : 整数 = 0
		变量 i : 整数 = 0
		循环(文本取字节(文本内容, i) != 0)
			如果 (文本取字节(文本内容, i) & 192) != 128 则
				数量 = 数量 + 1
			结束 如果
			i = i + 1
		结束 循环
		返回 数量
	结束 方法

	@静态
	方法 取码点(文本内容 : 文本, 字节下标 : 整数) : 整数
		变量 首 : 整数 = 文本取字节(文本内容, 字节下标)
		如果 首 < 128 则
			返回 首
		结束 如果
		如果 (首 & 224) == 192 则
			返回 ((首 & 31) * 64) + (文本取字节(文本内容, 字节下标 + 1) & 63)
		结束 如果
		如果 (首 & 240) == 224 则
			返回 ((首 & 15) * 4096) + ((文本取字节(文本内容, 字节下标 + 1) & 63) * 64) + (文本取字节(文本内容, 字节下标 + 2) & 63)
		结束 如果
		如果 (首 & 248) == 240 则
			返回 ((首 & 7) * 262144) + ((文本取字节(文本内容, 字节下标 + 1) & 63) * 4096) + ((文本取字节(文本内容, 字节下标 + 2) & 63) * 64) + (文本取字节(文本内容, 字节下标 + 3) & 63)
		结束 如果
		返回 0
	结束 方法

	@静态
	方法 码点字节宽(文本内容 : 文本, 字节下标 : 整数) : 整数
		变量 首 : 整数 = 文本取字节(文本内容, 字节下标)
		如果 首 == 0 则
			返回 0
		结束 如果
		如果 首 < 128 则
			返回 1
		结束 如果
		如果 (首 & 224) == 192 则
			返回 2
		结束 如果
		如果 (首 & 240) == 224 则
			返回 3
		结束 如果
		返回 4
	结束 方法

	// 码点下标 -> 字节下标（越界钳到末尾）。
	@静态
	方法 码点转字节(文本内容 : 文本, 码点下标 : 整数) : 整数
		变量 字节 : 整数 = 0
		变量 计数 : 整数 = 0
		循环(计数 < 码点下标 且 文本取字节(文本内容, 字节) != 0)
			字节 = 字节 + 绘制文本工具.码点字节宽(文本内容, 字节)
			计数 = 计数 + 1
		结束 循环
		返回 字节
	结束 方法

	// 截取码点区间 [起, 止) 为新文本。
	@静态
	方法 截取码点(文本内容 : 文本, 起 : 整数, 止 : 整数) : 文本
		变量 起字节 : 整数 = 绘制文本工具.码点转字节(文本内容, 起)
		变量 止字节 : 整数 = 绘制文本工具.码点转字节(文本内容, 止)
		如果 止字节 <= 起字节 则
			返回 [[]]
		结束 如果
		返回 文本截取(文本内容, 起字节, 止字节 - 起字节)
	结束 方法

	// 码点下标 -> UTF-16 下标（IME 桥）。
	@静态
	方法 码点转UTF16(文本内容 : 文本, 码点下标 : 整数) : 整数
		变量 字节 : 整数 = 0
		变量 计数 : 整数 = 0
		变量 长度16 : 整数 = 0
		循环(计数 < 码点下标 且 文本取字节(文本内容, 字节) != 0)
			如果 绘制文本工具.取码点(文本内容, 字节) >= 65536 则
				长度16 = 长度16 + 2
			否则
				长度16 = 长度16 + 1
			结束 如果
			字节 = 字节 + 绘制文本工具.码点字节宽(文本内容, 字节)
			计数 = 计数 + 1
		结束 循环
		返回 长度16
	结束 方法

	// UTF-16 下标 -> 码点下标（落在代理对中间钳到该码点）。
	@静态
	方法 UTF16转码点(文本内容 : 文本, 下标16 : 整数) : 整数
		变量 字节 : 整数 = 0
		变量 计数 : 整数 = 0
		变量 已走16 : 整数 = 0
		循环(文本取字节(文本内容, 字节) != 0 且 已走16 < 下标16)
			变量 宽16 : 整数 = 1
			如果 绘制文本工具.取码点(文本内容, 字节) >= 65536 则
				宽16 = 2
			结束 如果
			如果 已走16 + 宽16 > 下标16 则
				返回 计数
			结束 如果
			已走16 = 已走16 + 宽16
			字节 = 字节 + 绘制文本工具.码点字节宽(文本内容, 字节)
			计数 = 计数 + 1
		结束 循环
		返回 计数
	结束 方法

	// 密码掩码：每码点一个 •，换行保留。
	@静态
	方法 掩码(文本内容 : 文本) : 文本
		变量 结果 : 文本 = [[]]
		变量 字节 : 整数 = 0
		循环(文本取字节(文本内容, 字节) != 0)
			如果 绘制文本工具.取码点(文本内容, 字节) == 10 则
				结果 = 结果 + 码点到文本(10)
			否则
				结果 = 结果 + [[•]]
			结束 如果
			字节 = 字节 + 绘制文本工具.码点字节宽(文本内容, 字节)
		结束 循环
		返回 结果
	结束 方法

	// 等宽估算字符宽（dp）：宽字符（CJK 等）全角、
	// 其余 0.55 字号。双载体同口径，caret/选区/组词
	// 下划线几何据此（真文字度量差异具名残差）。
	@静态
	方法 字符宽(码点 : 整数, 字号 : 小数) : 小数
		如果 码点 >= 4352 则
			返回 字号
		结束 如果
		返回 字号 * 0.55
	结束 方法
结束 类


// 数据驱动描述（2026-12-26 优化②）：组件.t 每图层只剩
// 一行描述（顶点打包串/刷新参数/样式块），填表/刷新/绘制
// 解释收进内核一份，不再逐图层复制方法体。描述语法：
// 块以 | 分隔，块内 条件:赋值;赋值，赋值键 f填充 s描边
// h阴影 o不透明 v可见 z字号 t文字色 b画笔参数；颜色
// t:令牌名 / c:ARGB整数 / n无。条件码 h悬停 f聚焦
// p按下 s选中 e展开 d禁用 v<轴>=<值> 变体，空=基础。
类 描述图层状态
	变量 顶点表 : 小数[]
	变量 当前表 : 小数[]
	变量 停靠位 : 小数[]
	变量 停靠色 : 整数[]
	变量 描边停靠位 : 小数[]
	变量 描边停靠色 : 整数[]
	变量 点数 : 整数 = 0
	变量 已填 : 逻辑型 = 假
	变量 印中心表 : 小数[]
	变量 当前中心表 : 小数[]
	变量 印宽表 : 小数[]
	变量 印数 : 整数 = 0
	变量 路径表 : 小数[]
	变量 路径已填 : 逻辑型 = 假
	变量 停靠表已备 : 逻辑型 = 假
	变量 缓存表已备 : 逻辑型 = 假
	// 静态缓存（性能）：描述串解析结果按（描述串,状态
	// 掩码,变体值）缓存，状态不变不重解析（原每图层
	// 每帧分段解析+令牌整串查色）。掩码含悬停/聚焦/
	// 按下/选中/展开/禁用/深色；动画不透明单独缓存
	// 参数、每帧只按进度求值。刷新参数同理缓存，
	// 排布与进度不变且当前表未被位置绑定改写时整表
	// 跳过重算。
	变量 样式缓存串 : 文本 = [[]]
	变量 样式缓存掩码 : 整数 = -1
	变量 样式缓存有效 : 逻辑型 = 假
	变量 缓存填充种类 : 整数 = 0
	变量 缓存填充色 : 整数 = 0
	变量 缓存轴横 : 小数 = 1.0
	变量 缓存轴纵 : 小数 = 0.0
	变量 缓存停靠数 : 整数 = 0
	变量 缓存有描边 : 逻辑型 = 假
	变量 缓存描边色 : 整数 = 0
	变量 缓存描边宽 : 小数 = 1.0
	变量 缓存径向中心横 : 小数 = 0.5
	变量 缓存径向中心纵 : 小数 = 0.5
	变量 缓存径向半径比 : 小数 = 0.5
	变量 缓存描边种类 : 整数 = 0
	变量 缓存描边轴横 : 小数 = 1.0
	变量 缓存描边轴纵 : 小数 = 0.0
	变量 缓存描边停靠数 : 整数 = 0
	变量 缓存描边半径比 : 小数 = 0.5
	变量 缓存虚线段 : 小数 = 0.0
	变量 缓存虚线隙 : 小数 = 0.0
	变量 缓存虚线偏 : 小数 = 0.0
	变量 缓存端点 : 整数 = 0
	变量 缓存连接 : 整数 = 0
	变量 缓存对齐 : 整数 = 0
	变量 缓存有阴影 : 逻辑型 = 假
	变量 缓存影横 : 小数 = 0.0
	变量 缓存影纵 : 小数 = 0.0
	变量 缓存影模糊 : 小数 = 0.0
	变量 缓存影色 : 整数 = 0
	变量 缓存影不透明 : 小数 = 0.35
	变量 缓存毛玻璃模糊 : 小数 = 12.0
	变量 缓存毛玻璃色 : 整数 = 0
	变量 缓存毛玻璃不透明 : 小数 = 0.45
	变量 缓存不透明 : 小数 = 1.0
	变量 缓存混合模式 : 整数 = 0
	变量 缓存图层可见 : 逻辑型 = 真
	变量 缓存文字色 : 整数 = -16777216
	变量 缓存字号 : 小数 = 16.0
	变量 缓存停靠位 : 小数[]
	变量 缓存停靠色 : 整数[]
	变量 缓存描边停靠位 : 小数[]
	变量 缓存描边停靠色 : 整数[]
	变量 缓存画笔参数 : 小数[]
	变量 变体轴表 : 文本[]
	变量 变体值表 : 文本[]
	变量 变体数 : 整数 = 0
	变量 缓存动画串 : 文本 = [[]]
	变量 缓存子形数 : 整数 = 0
	变量 缓存印数 : 整数 = 0
	变量 缓存文矩形 : 小数[]
	变量 缓存横约束 : 小数[]
	变量 缓存纵约束 : 小数[]
	变量 缓存粗体 : 逻辑型 = 假
	变量 缓存居中 : 逻辑型 = 假
	变量 缓存字距 : 小数 = 0.0
	变量 缓存编辑标志 : 整数 = 0
	变量 动画缓存串 : 文本 = [[]]
	变量 动画缓存有效 : 逻辑型 = 假
	变量 动画缓存种类 : 整数 = 0
	变量 动画缓存始 : 小数 = 0.0
	变量 动画缓存终 : 小数 = 0.0
	变量 动画缓存缓动 : 小数[]
	变量 刷新缓存串 : 文本 = [[]]
	变量 刷新缓存有效 : 逻辑型 = 假
	变量 刷新种子种类 : 整数 = 0
	变量 刷新种子横 : 小数 = 0.0
	变量 刷新种子纵 : 小数 = 0.0
	变量 刷新缓动 : 小数[]
	变量 刷新横约束 : 小数[]
	变量 刷新纵约束 : 小数[]
	变量 刷新已算 : 逻辑型 = 假
	变量 刷新左 : 小数 = 0.0
	变量 刷新上 : 小数 = 0.0
	变量 刷新宽 : 小数 = 0.0
	变量 刷新高 : 小数 = 0.0
	变量 刷新进度 : 小数 = 0.0
	变量 刷新首横 : 小数 = 0.0
	变量 刷新首纵 : 小数 = 0.0
	变量 刷新末横 : 小数 = 0.0
	变量 刷新末纵 : 小数 = 0.0
	变量 刷新首中心横 : 小数 = 0.0
	变量 刷新首中心纵 : 小数 = 0.0
结束 类

@全局类
类 描述工具
	// 令牌色缓存（性能）：令牌表串整串分段查色每图层
	// 每帧重复；按（表串,名,深色）缓存解析结果，表串
	// 变化整表失效。名数上限 64，超出不入缓存仍查原路。
	@静态
	变量 缓存单例 : 描述工具?
	变量 令牌缓存表串 : 文本 = [[]]
	变量 令牌缓存名 : 文本[]
	变量 令牌缓存色 : 整数[]
	变量 令牌缓存深 : 整数[]
	变量 令牌缓存数 : 整数 = 0

	@静态
	方法 取缓存单例() : 描述工具
		如果 缓存单例 == 空 则
			缓存单例 = 创建 描述工具
			变量 新单例 : 描述工具 = 缓存单例
			变量 新名表 : 文本[64]
			新单例.令牌缓存名 = 新名表
			变量 新色表 : 整数[64]
			新单例.令牌缓存色 = 新色表
			变量 新深表 : 整数[64]
			新单例.令牌缓存深 = 新深表
		结束 如果
		返回 缓存单例
	结束 方法

	@静态
	方法 分段(串 : 文本, 分隔 : 整数, 段表 : 文本[], 最大 : 整数) : 整数
		变量 数 : 整数 = 0
		变量 起 : 整数 = 0
		变量 i : 整数 = 0
		循环(真)
			变量 字节 : 整数 = 文本取字节(串, i)
			如果 字节 == 分隔 或 字节 == 0 则
				如果 数 < 最大 则
					段表[数] = 文本截取(串, 起, i - 起)
					数 = 数 + 1
				结束 如果
				起 = i + 1
				如果 字节 == 0 则
					返回 数
				结束 如果
			结束 如果
			i = i + 1
		结束 循环
		返回 数
	结束 方法

	@静态
	方法 解析数(串 : 文本) : 小数
		变量 i : 整数 = 0
		变量 负 : 逻辑型 = 假
		如果 文本取字节(串, 0) == 45 则
			负 = 真
			i = 1
		结束 如果
		变量 值 : 小数 = 0.0
		循环(文本取字节(串, i) >= 48 且 文本取字节(串, i) <= 57)
			值 = 值 * 10.0 + ((文本取字节(串, i) - 48) : 小数)
			i = i + 1
		结束 循环
		如果 文本取字节(串, i) == 46 则
			i = i + 1
			变量 位 : 小数 = 0.1
			循环(文本取字节(串, i) >= 48 且 文本取字节(串, i) <= 57)
				值 = 值 + ((文本取字节(串, i) - 48) : 小数) * 位
				位 = 位 / 10.0
				i = i + 1
			结束 循环
		结束 如果
		如果 负 则
			返回 0.0 - 值
		结束 如果
		返回 值
	结束 方法

	@静态
	方法 解析整数(串 : 文本) : 整数
		变量 i : 整数 = 0
		变量 负 : 逻辑型 = 假
		如果 文本取字节(串, 0) == 45 则
			负 = 真
			i = 1
		结束 如果
		变量 值 : 整数 = 0
		循环(文本取字节(串, i) >= 48 且 文本取字节(串, i) <= 57)
			如果 负 则
				值 = 值 * 10 - (文本取字节(串, i) - 48)
			否则
				值 = 值 * 10 + (文本取字节(串, i) - 48)
			结束 如果
			i = i + 1
		结束 循环
		返回 值
	结束 方法

	@静态
	方法 数串个数(串 : 文本) : 整数
		如果 文本取字节(串, 0) == 0 则
			返回 0
		结束 如果
		变量 数 : 整数 = 1
		变量 i : 整数 = 0
		循环(文本取字节(串, i) != 0)
			如果 文本取字节(串, i) == 44 则
				数 = 数 + 1
			结束 如果
			i = i + 1
		结束 循环
		返回 数
	结束 方法

	@静态
	方法 解析数串(串 : 文本, 表 : 小数[])
		变量 段表 : 文本[8192]
		变量 数 : 整数 = 描述工具.分段(串, 44, 段表, 8192)
		变量 i : 整数 = 0
		循环(i < 数)
			表[i] = 描述工具.解析数(段表[i])
			i = i + 1
		结束 循环
	结束 方法

	// %XX 反转义（分隔符 ;|=,%: 与 ] 被导出器转义）。
	@静态
	方法 反转义(串 : 文本) : 文本
		变量 有 : 逻辑型 = 假
		变量 i : 整数 = 0
		循环(文本取字节(串, i) != 0)
			如果 文本取字节(串, i) == 37 则
				有 = 真
			结束 如果
			i = i + 1
		结束 循环
		如果 有 == 假 则
			返回 串
		结束 如果
		变量 结果 : 文本 = [[]]
		变量 起 : 整数 = 0
		i = 0
		循环(文本取字节(串, i) != 0)
			如果 文本取字节(串, i) == 37 则
				结果 = 结果 + 文本截取(串, 起, i - 起)
				变量 高 : 整数 = 描述工具.十六进制位(文本取字节(串, i + 1))
				变量 低 : 整数 = 描述工具.十六进制位(文本取字节(串, i + 2))
				结果 = 结果 + 码点到文本(高 * 16 + 低)
				i = i + 3
				起 = i
			否则
				i = i + 1
			结束 如果
		结束 循环
		结果 = 结果 + 文本截取(串, 起, i - 起)
		返回 结果
	结束 方法

	@静态
	方法 十六进制位(字节 : 整数) : 整数
		如果 字节 >= 48 且 字节 <= 57 则
			返回 字节 - 48
		结束 如果
		如果 字节 >= 65 且 字节 <= 70 则
			返回 字节 - 55
		结束 如果
		返回 字节 - 87
	结束 方法

	// 令牌表串：名=亮值,暗值;名=亮值,暗值（名已转义）。
	@静态
	方法 令牌表查询(表串 : 文本, 名 : 文本, 深色 : 逻辑型) : 整数
		变量 缓存 : 描述工具 = 描述工具.取缓存单例()
		如果 表串 != 缓存.令牌缓存表串 则
			缓存.令牌缓存表串 = 表串
			缓存.令牌缓存数 = 0
		结束 如果
		变量 名别名 : 文本[] = 缓存.令牌缓存名
		变量 色别名 : 整数[] = 缓存.令牌缓存色
		变量 深别名 : 整数[] = 缓存.令牌缓存深
		变量 深码 : 整数 = 0
		如果 深色 则
			深码 = 1
		结束 如果
		变量 c : 整数 = 0
		循环(c < 缓存.令牌缓存数)
			如果 名别名[c] == 名 且 深别名[c] == 深码 则
				返回 色别名[c]
			结束 如果
			c = c + 1
		结束 循环
		变量 结果色 : 整数 = 描述工具.令牌表查询原(表串, 名, 深色)
		如果 缓存.令牌缓存数 < 64 则
			名别名[缓存.令牌缓存数] = 名
			色别名[缓存.令牌缓存数] = 结果色
			深别名[缓存.令牌缓存数] = 深码
			缓存.令牌缓存数 = 缓存.令牌缓存数 + 1
		结束 如果
		返回 结果色
	结束 方法

	@静态
	方法 令牌表查询原(表串 : 文本, 名 : 文本, 深色 : 逻辑型) : 整数
		变量 段表 : 文本[512]
		变量 数 : 整数 = 描述工具.分段(表串, 59, 段表, 512)
		变量 i : 整数 = 0
		循环(i < 数)
			变量 项 : 文本 = 段表[i]
			变量 等位 : 整数 = 0
			循环(文本取字节(项, 等位) != 61 且 文本取字节(项, 等位) != 0)
				等位 = 等位 + 1
			结束 循环
			如果 描述工具.反转义(文本截取(项, 0, 等位)) == 名 则
				变量 值表 : 文本[4]
				变量 值数 : 整数 = 描述工具.分段(
					文本截取(项, 等位 + 1, 绘制文本工具.字节长度(项) - 等位 - 1), 44, 值表, 4)
				如果 深色 且 值数 > 1 则
					返回 描述工具.解析整数(值表[1])
				结束 如果
				返回 描述工具.解析整数(值表[0])
			结束 如果
			i = i + 1
		结束 循环
		返回 -16777216
	结束 方法
结束 类

// 组件基类：声明式接线面（@组件配置 字段声明、
// 父布局= 添加组件、根布局= 设置根布局）。
@声明式组件
@设计器元数据(分组=[[绘制]], 说明=[[绘制组件基类]], 抽象=真, 容器=真)
类 绘制组件基类
	变量 内部左 : 小数 = 0.0
	变量 内部上 : 小数 = 0.0
	变量 内部实际宽度 : 小数 = 0.0
	变量 内部实际高度 : 小数 = 0.0
	变量 内部宽度 : 小数 = -2.0
	变量 内部高度 : 小数 = -2.0
	变量 内部可见 : 逻辑型 = 真
	变量 内部可用 : 逻辑型 = 真
	变量 内部按下 : 逻辑型 = 假
	变量 内部悬停 : 逻辑型 = 假
	变量 内部聚焦 : 逻辑型 = 假
	变量 内部选中 : 逻辑型 = 假
	变量 内部展开 : 逻辑型 = 假
	变量 内部出现进度 : 小数 = 1.0
	变量 内部绑定进度 : 小数 = 0.0
	变量 已配置行为 : 逻辑型 = 假
	// 布局原语（生成期由 layout behavior 写入；缺省=旧纵向居中 gap16）
	变量 布局方向 : 整数 = 0
	变量 布局间隔值 : 小数 = 16.0
	变量 布局内边距上 : 小数 = 0.0
	变量 布局内边距右 : 小数 = 0.0
	变量 布局内边距下 : 小数 = 0.0
	变量 布局内边距左 : 小数 = 0.0
	变量 布局对齐 : 整数 = 1
	变量 布局主轴对齐 : 整数 = 1
	变量 布局列数 : 整数 = 2
	// 滚动原语（偏移为设计单位，生成绘制裁剪+平移+虚拟窗口）
	变量 滚动启用 : 逻辑型 = 假
	变量 滚动轴 : 整数 = 0
	变量 滚动偏移横 : 小数 = 0.0
	变量 滚动偏移纵 : 小数 = 0.0
	变量 滚动视口左 : 小数 = 0.0
	变量 滚动视口上 : 小数 = 0.0
	变量 滚动视口宽 : 小数 = 0.0
	变量 滚动视口高 : 小数 = 0.0
	变量 滚动内容宽 : 小数 = 0.0
	变量 滚动内容高 : 小数 = 0.0
	变量 滚动项尺寸 : 小数 = 0.0
	变量 滚动项数 : 整数 = 0
	变量 滚动预取 : 小数 = 0.0
	// 焦点/选择/值拖动/手势/浮层/状态机/语义值
	变量 可聚焦 : 逻辑型 = 假
	变量 焦点已锁定 : 逻辑型 = 假
	变量 焦点序号 : 整数 = 999
	变量 焦点组 : 文本 = [[]]
	变量 点击启用 : 逻辑型 = 假
	变量 焦点环已设计 : 逻辑型 = 假
	变量 选择模式 : 整数 = 0
	变量 选择组 : 文本 = [[]]
	变量 选择值 : 文本 = [[]]
	变量 值拖动启用 : 逻辑型 = 假
	变量 值最小 : 小数 = 0.0
	变量 值最大 : 小数 = 1.0
	变量 值步进 : 小数 = 0.0
	变量 当前值 : 小数 = 0.0
	变量 值轴 : 整数 = 0
	变量 值轨道左 : 小数 = 0.0
	变量 值轨道上 : 小数 = 0.0
	变量 值轨道宽 : 小数 = 0.0
	变量 值轨道高 : 小数 = 0.0
	变量 手势长按启用 : 逻辑型 = 假
	变量 手势拖动启用 : 逻辑型 = 假
	变量 手势滑动启用 : 逻辑型 = 假
	变量 长按毫秒 : 整数 = 450
	变量 滑动阈值 : 小数 = 48.0
	变量 最近手势 : 文本 = [[]]
	变量 浮层启用 : 逻辑型 = 假
	变量 浮层打开 : 逻辑型 = 假
	变量 浮层模态 : 逻辑型 = 假
	变量 浮层外点关闭 : 逻辑型 = 真
	变量 浮层返回关闭 : 逻辑型 = 真
	变量 浮层种类 : 文本 = [[]]
	变量 浮层焦点陷阱 : 逻辑型 = 假
	变量 状态机当前 : 文本 = [[]]
	// 文本编辑原语（textEdit，生成期写入参数；状态机
	// 纯 .t 双载体同口径，索引为 Unicode 码点）
	变量 编辑启用 : 逻辑型 = 假
	变量 编辑多行 : 逻辑型 = 假
	变量 编辑只读 : 逻辑型 = 假
	变量 编辑占位文本 : 文本 = [[]]
	变量 编辑最大长度 : 整数 = 0
	变量 编辑输入类型 : 整数 = 0
	变量 编辑动作 : 整数 = 0
	变量 编辑必填 : 逻辑型 = 假
	变量 编辑最小长度 : 整数 = 0
	变量 编辑区左 : 小数 = 0.0
	变量 编辑区上 : 小数 = 0.0
	变量 编辑区宽 : 小数 = 0.0
	变量 编辑区高 : 小数 = 0.0
	变量 编辑字号 : 小数 = 16.0
	变量 编辑光标色 : 整数 = -13619152
	变量 编辑选区色 : 整数 = -4730373
	变量 编辑错误色 : 整数 = -3827452
	变量 编辑文本 : 文本 = [[]]
	变量 编辑光标 : 整数 = 0
	变量 编辑选起 : 整数 = 0
	变量 编辑选止 : 整数 = 0
	变量 编辑组词起 : 整数 = -1
	变量 编辑组词止 : 整数 = -1
	变量 编辑组词前文本 : 文本 = [[]]
	变量 编辑组词前光标 : 整数 = 0
	变量 编辑有效 : 逻辑型 = 真
	变量 编辑错误 : 文本 = [[]]
	变量 编辑已触碰 : 逻辑型 = 假
	变量 最近编辑事件 : 文本 = [[]]
	变量 撤销栈 : 文本[64]
	变量 撤销光标栈 : 整数[64]
	变量 撤销数 : 整数 = 0
	变量 重做栈 : 文本[64]
	变量 重做光标栈 : 整数[64]
	变量 重做数 : 整数 = 0
	变量 语义值文本 : 文本 = [[]]
	变量 路径点横 : 小数 = 0.0
	变量 路径点纵 : 小数 = 0.0
	变量 触摸中 : 逻辑型 = 假
	变量 触摸起横 : 小数 = 0.0
	变量 触摸起纵 : 小数 = 0.0
	变量 触摸上横 : 小数 = 0.0
	变量 触摸上纵 : 小数 = 0.0
	变量 按下时钟 : 整数 = 0
	变量 已拖动 : 逻辑型 = 假
	变量 长按已触发 : 逻辑型 = 假
	变量 已报拖动 : 逻辑型 = 假
	变量 滚动起偏移横 : 小数 = 0.0
	变量 滚动起偏移纵 : 小数 = 0.0
	变量 已自动出现 : 逻辑型 = 假
	变量 子表 : 绘制组件基类[32]
	变量 子数 : 整数 = 0
	变量 父组件 : 绘制组件基类?
	// 数据驱动描述状态（优化②）：图层序 -> 状态，999 文本
	// 刮擦、1000 值拖动路径；样式刮擦字段逐图层复用。
	变量 描述状态表 : 描述图层状态[1024]
	// 文本图层样式缓存槽（文本描述无图层序，按描述串
	// 找槽；原共用 999 序状态，多文本图层互冲停靠表）
	变量 文本缓存表 : 描述图层状态[16]
	变量 描述填充种类 : 整数 = 0
	变量 描述填充色 : 整数 = 0
	变量 描述轴横 : 小数 = 1.0
	变量 描述轴纵 : 小数 = 0.0
	变量 描述停靠数 : 整数 = 0
	变量 描述有描边 : 逻辑型 = 假
	变量 描述描边色 : 整数 = 0
	变量 描述描边宽 : 小数 = 1.0
	// C4：填充径向（种类 4）中心比/半径比；描边种类
	// 1实色 2线性渐变 3径向渐变 + 样式后缀字段。
	变量 描述径向中心横 : 小数 = 0.5
	变量 描述径向中心纵 : 小数 = 0.5
	变量 描述径向半径比 : 小数 = 0.5
	变量 描述描边种类 : 整数 = 0
	变量 描述描边轴横 : 小数 = 1.0
	变量 描述描边轴纵 : 小数 = 0.0
	变量 描述描边停靠数 : 整数 = 0
	变量 描述描边半径比 : 小数 = 0.5
	变量 描述虚线段 : 小数 = 0.0
	变量 描述虚线隙 : 小数 = 0.0
	变量 描述虚线偏 : 小数 = 0.0
	变量 描述端点 : 整数 = 0
	变量 描述连接 : 整数 = 0
	变量 描述对齐 : 整数 = 0
	变量 描述有阴影 : 逻辑型 = 假
	变量 描述影横 : 小数 = 0.0
	变量 描述影纵 : 小数 = 0.0
	变量 描述影模糊 : 小数 = 0.0
	变量 描述影色 : 整数 = 0
	变量 描述影不透明 : 小数 = 0.35
	变量 描述毛玻璃模糊 : 小数 = 12.0
	变量 描述毛玻璃色 : 整数 = 0
	变量 描述毛玻璃不透明 : 小数 = 0.45
	变量 描述不透明 : 小数 = 1.0
	变量 描述混合模式 : 整数 = 0
	变量 描述图层可见 : 逻辑型 = 真
	变量 描述文字色 : 整数 = -16777216
	变量 描述字号 : 小数 = 16.0
	变量 描述画笔参数 : 小数[5]

	属性读 左() : 小数
		返回 内部左
	结束 属性
	属性读 上() : 小数
		返回 内部上
	结束 属性
	属性读 实际宽度() : 小数
		返回 内部实际宽度
	结束 属性
	属性读 实际高度() : 小数
		返回 内部实际高度
	结束 属性
	属性读 宽度() : 小数
		返回 内部宽度
	结束 属性
	属性写 宽度(值 : 小数)
		内部宽度 = 值
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 高度() : 小数
		返回 内部高度
	结束 属性
	属性写 高度(值 : 小数)
		内部高度 = 值
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 可见() : 逻辑型
		返回 内部可见
	结束 属性
	属性写 可见(值 : 逻辑型)
		内部可见 = 值
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 可用() : 逻辑型
		返回 内部可用
	结束 属性
	属性写 可用(值 : 逻辑型)
		内部可用 = 值
		如果 值 == 假 则
			内部按下 = 假
		结束 如果
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 按下态() : 逻辑型
		返回 内部按下
	结束 属性
	属性读 悬停() : 逻辑型
		返回 内部悬停
	结束 属性
	属性写 悬停(值 : 逻辑型)
		内部悬停 = 值
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 聚焦() : 逻辑型
		返回 内部聚焦
	结束 属性
	属性写 聚焦(值 : 逻辑型)
		如果 内部聚焦 != 值 则
			内部聚焦 = 值
			本对象.焦点变化钩子(值)
		结束 如果
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 选中() : 逻辑型
		返回 内部选中
	结束 属性
	属性写 选中(值 : 逻辑型)
		如果 内部选中 != 值 则
			内部选中 = 值
			本对象.选择变化钩子(值)
		结束 如果
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 展开() : 逻辑型
		返回 内部展开
	结束 属性
	属性写 展开(值 : 逻辑型)
		如果 内部展开 != 值 则
			内部展开 = 值
			本对象.展开变化钩子(值)
		结束 如果
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 绑定进度() : 小数
		返回 内部绑定进度
	结束 属性
	属性写 绑定进度(值 : 小数)
		内部绑定进度 = 值
		如果 内部绑定进度 < 0.0 则
			内部绑定进度 = 0.0
		结束 如果
		如果 内部绑定进度 > 1.0 则
			内部绑定进度 = 1.0
		结束 如果
		本对象.同步绑定进度钩子()
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 布局间隔() : 小数
		返回 布局间隔值
	结束 属性
	属性写 布局间隔(值 : 小数)
		布局间隔值 = 值
		绘制窗口.请求刷新静态()
	结束 属性
	属性读 浮层是否打开() : 逻辑型
		返回 浮层打开
	结束 属性
	属性读 当前状态机状态() : 文本
		返回 状态机当前
	结束 属性
	属性读 最近手势名() : 文本
		返回 最近手势
	结束 属性
	属性读 编辑字数() : 整数
		返回 绘制文本工具.码点个数(编辑文本)
	结束 属性
	属性读 文本是否有效() : 逻辑型
		返回 编辑有效
	结束 属性
	属性读 文本错误信息() : 文本
		返回 编辑错误
	结束 属性
	属性读 编辑事件名() : 文本
		返回 最近编辑事件
	结束 属性
	属性读 状态名() : 文本
		如果 内部可用 == 假 则
			返回 [[disabled]]
		结束 如果
		如果 内部展开 则
			返回 [[expanded]]
		结束 如果
		如果 内部选中 则
			返回 [[selected]]
		结束 如果
		如果 内部按下 则
			返回 [[pressed]]
		结束 如果
		如果 内部聚焦 则
			返回 [[focused]]
		结束 如果
		如果 内部悬停 则
			返回 [[hover]]
		结束 如果
		返回 [[normal]]
	结束 属性
	属性读 出现进度() : 小数
		返回 内部出现进度
	结束 属性
	属性写 出现进度(值 : 小数)
		内部出现进度 = 值
		如果 内部出现进度 < 0.0 则
			内部出现进度 = 0.0
		结束 如果
		如果 内部出现进度 > 1.0 则
			内部出现进度 = 1.0
		结束 如果
		绘制窗口.请求刷新静态()
	结束 属性

	方法 添加组件(组件 : 绘制组件基类)
		如果 组件 == 空 或 子数 >= 32 则
			返回()
		结束 如果
		组件.父组件 = 本对象
		子表[子数] = 组件
		子数 = 子数 + 1
	结束 方法

	方法 取子组件数量() : 整数
		返回 子数
	结束 方法

	方法 取子组件(索引 : 整数) : 绘制组件基类
		返回 子表[索引]
	结束 方法

	@虚拟方法
	方法 设计宽度() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 设计高度() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 出现时长毫秒() : 整数
		返回 0
	结束 方法
	@虚拟方法
	方法 是否自动出现() : 逻辑型
		返回 假
	结束 方法
	@虚拟方法
	方法 语义角色() : 文本
		返回 [[]]
	结束 方法
	@虚拟方法
	方法 语义标签() : 文本
		返回 [[]]
	结束 方法
	@虚拟方法
	方法 语义值() : 文本
		返回 语义值文本
	结束 方法
	@虚拟方法
	方法 配置行为()
	结束 方法
	@虚拟方法
	方法 值变化钩子(新值 : 小数)
	结束 方法
	@虚拟方法
	方法 选择变化钩子(已选 : 逻辑型)
	结束 方法
	@虚拟方法
	方法 展开变化钩子(已展开 : 逻辑型)
	结束 方法
	@虚拟方法
	方法 滚动变化钩子(偏移 : 小数)
	结束 方法
	@虚拟方法
	方法 手势钩子(种类 : 文本)
	结束 方法
	@虚拟方法
	方法 焦点变化钩子(已聚焦 : 逻辑型)
	结束 方法
	@虚拟方法
	方法 同步绑定进度钩子()
	结束 方法
	@虚拟方法
	方法 文字变化钩子(新文本 : 文本)
	结束 方法
	@虚拟方法
	方法 提交钩子()
	结束 方法
	@虚拟方法
	方法 命中区域序号(横 : 小数, 纵 : 小数) : 整数
		返回 -1
	结束 方法
	@虚拟方法
	方法 触发区域事件(序号 : 整数)
	结束 方法
	@虚拟方法
	方法 状态转移(触发 : 文本) : 逻辑型
		返回 假
	结束 方法
	@虚拟方法
	方法 路径拖动比例(横 : 小数, 纵 : 小数) : 小数
		返回 -1.0
	结束 方法
	@虚拟方法
	方法 需要毛玻璃() : 逻辑型
		返回 假
	结束 方法
	@虚拟方法
	方法 声明边距上() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 声明边距下() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 声明边距左() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 声明边距右() : 小数
		返回 0.0
	结束 方法
	@虚拟方法
	方法 避让模式() : 整数
		返回 0
	结束 方法
	@虚拟方法
	方法 深色模式() : 整数
		返回 0
	结束 方法

	方法 确保行为配置()
		如果 已配置行为 == 假 则
			已配置行为 = 真
			本对象.配置行为()
		结束 如果
	结束 方法

	方法 语义播报() : 文本
		返回 本对象.语义角色() + [[|]] + 本对象.语义标签() + [[|]] + 本对象.语义值() + [[|]] + 状态名
	结束 方法

	方法 逻辑文本(值 : 逻辑型) : 文本
		如果 值 则
			返回 [[true]]
		结束 如果
		返回 [[false]]
	结束 方法

	方法 逻辑比例(值 : 逻辑型) : 小数
		如果 值 则
			返回 1.0
		结束 如果
		返回 0.0
	结束 方法

	方法 格式化数值(值 : 小数) : 文本
		变量 整 : 整数 = (值 : 整数)
		如果 (整 : 小数) == 值 则
			返回 整.到文本()
		结束 如果
		变量 余 : 整数 = (((值 - (整 : 小数)) * 100.0 + 0.5) : 整数)
		如果 余 < 10 则
			返回 整.到文本() + [[.0]] + 余.到文本()
		结束 如果
		返回 整.到文本() + [[.]] + 余.到文本()
	结束 方法

	方法 归一化比例(值 : 小数, 最小 : 小数, 最大 : 小数) : 小数
		如果 最大 <= 最小 则
			返回 0.0
		结束 如果
		变量 比例 : 小数 = (值 - 最小) / (最大 - 最小)
		如果 比例 < 0.0 则
			比例 = 0.0
		结束 如果
		如果 比例 > 1.0 则
			比例 = 1.0
		结束 如果
		返回 比例
	结束 方法

	// 路径弧长取点（设计坐标表）：结果落 路径点横/纵。
	方法 路径取点(顶点表 : 小数[], 点数 : 整数, 比例 : 小数)
		如果 点数 < 1 则
			返回()
		结束 如果
		变量 总长 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i + 1 < 点数)
			变量 差横 : 小数 = 顶点表[(i + 1) * 2] - 顶点表[i * 2]
			变量 差纵 : 小数 = 顶点表[(i + 1) * 2 + 1] - 顶点表[i * 2 + 1]
			总长 = 总长 + 本对象.斜边长(差横, 差纵)
			i = i + 1
		结束 循环
		变量 目标 : 小数 = 总长 * 本对象.归一化比例(比例, 0.0, 1.0)
		变量 已走 : 小数 = 0.0
		i = 0
		循环(i + 1 < 点数)
			变量 段横 : 小数 = 顶点表[(i + 1) * 2] - 顶点表[i * 2]
			变量 段纵 : 小数 = 顶点表[(i + 1) * 2 + 1] - 顶点表[i * 2 + 1]
			变量 段长 : 小数 = 本对象.斜边长(段横, 段纵)
			如果 已走 + 段长 >= 目标 或 i + 2 >= 点数 则
				变量 段比 : 小数 = 0.0
				如果 段长 > 0.001 则
					段比 = (目标 - 已走) / 段长
				结束 如果
				路径点横 = 顶点表[i * 2] + 段横 * 段比
				路径点纵 = 顶点表[i * 2 + 1] + 段纵 * 段比
				返回()
			结束 如果
			已走 = 已走 + 段长
			i = i + 1
		结束 循环
		路径点横 = 顶点表[(点数 - 1) * 2]
		路径点纵 = 顶点表[(点数 - 1) * 2 + 1]
	结束 方法

	// 点到路径最近点弧长比例（沿路径 scrub，设计坐标）。
	方法 最近路径比例(顶点表 : 小数[], 点数 : 整数, 横 : 小数, 纵 : 小数) : 小数
		如果 点数 < 2 则
			返回 0.0
		结束 如果
		变量 总长 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i + 1 < 点数)
			总长 = 总长 + 本对象.斜边长(顶点表[(i + 1) * 2] - 顶点表[i * 2], 顶点表[(i + 1) * 2 + 1] - 顶点表[i * 2 + 1])
			i = i + 1
		结束 循环
		如果 总长 <= 0.001 则
			返回 0.0
		结束 如果
		变量 最佳距 : 小数 = -1.0
		变量 最佳弧 : 小数 = 0.0
		变量 已走 : 小数 = 0.0
		i = 0
		循环(i + 1 < 点数)
			变量 起横 : 小数 = 顶点表[i * 2]
			变量 起纵 : 小数 = 顶点表[i * 2 + 1]
			变量 段横 : 小数 = 顶点表[(i + 1) * 2] - 起横
			变量 段纵 : 小数 = 顶点表[(i + 1) * 2 + 1] - 起纵
			变量 段长 : 小数 = 本对象.斜边长(段横, 段纵)
			变量 投影比 : 小数 = 0.0
			如果 段长 > 0.001 则
				投影比 = ((横 - 起横) * 段横 + (纵 - 起纵) * 段纵) / (段长 * 段长)
			结束 如果
			如果 投影比 < 0.0 则
				投影比 = 0.0
			结束 如果
			如果 投影比 > 1.0 则
				投影比 = 1.0
			结束 如果
			变量 近横 : 小数 = 起横 + 段横 * 投影比
			变量 近纵 : 小数 = 起纵 + 段纵 * 投影比
			变量 距 : 小数 = (横 - 近横) * (横 - 近横) + (纵 - 近纵) * (纵 - 近纵)
			如果 最佳距 < 0.0 或 距 < 最佳距 则
				最佳距 = 距
				最佳弧 = 已走 + 段长 * 投影比
			结束 如果
			已走 = 已走 + 段长
			i = i + 1
		结束 循环
		返回 最佳弧 / 总长
	结束 方法

	方法 斜边长(横 : 小数, 纵 : 小数) : 小数
		变量 平方 : 小数 = 横 * 横 + 纵 * 纵
		如果 平方 <= 0.0 则
			返回 0.0
		结束 如果
		变量 猜 : 小数 = 平方 / 2.0
		如果 猜 < 1.0 则
			猜 = 1.0
		结束 如果
		变量 i : 整数 = 0
		循环(i < 24)
			猜 = (猜 + 平方 / 猜) / 2.0
			i = i + 1
		结束 循环
		返回 猜
	结束 方法

	方法 设置可聚焦(值 : 逻辑型)
		可聚焦 = 值
		焦点已锁定 = 真
	结束 方法

	方法 设置选中静默(值 : 逻辑型)
		内部选中 = 值
		绘制窗口.请求刷新静态()
	结束 方法


__EDIT_BASE__

	方法 打开浮层()
		如果 浮层打开 == 假 则
			浮层打开 = 真
			绘制窗口.登记浮层静态(本对象)
			如果 浮层模态 且 浮层焦点陷阱 且 可聚焦 则
				绘制窗口.设置焦点静态(本对象)
			结束 如果
		结束 如果
		绘制窗口.请求刷新静态()
	结束 方法

	方法 强制关闭浮层()
		如果 浮层打开 则
			浮层打开 = 假
			绘制窗口.注销浮层静态(本对象)
		结束 如果
		绘制窗口.请求刷新静态()
	结束 方法

	方法 关闭浮层()
		如果 内部展开 则
			展开 = 假
		否则
			本对象.强制关闭浮层()
		结束 如果
	结束 方法

	方法 滚动最大偏移横() : 小数
		变量 最大 : 小数 = 滚动内容宽 - 滚动视口宽
		如果 最大 < 0.0 则
			返回 0.0
		结束 如果
		返回 最大
	结束 方法

	方法 滚动最大偏移纵() : 小数
		变量 最大 : 小数 = 滚动内容高 - 滚动视口高
		如果 最大 < 0.0 则
			返回 0.0
		结束 如果
		返回 最大
	结束 方法

	// 虚拟窗口：设计坐标包围盒与视口+预取（计偏移）相交才绘制。
	方法 滚动项可见(左 : 小数, 上 : 小数, 右 : 小数, 下 : 小数) : 逻辑型
		返回 右 >= 滚动视口左 + 滚动偏移横 - 滚动预取 且 左 <= 滚动视口左 + 滚动视口宽 + 滚动偏移横 + 滚动预取 且 下 >= 滚动视口上 + 滚动偏移纵 - 滚动预取 且 上 <= 滚动视口上 + 滚动视口高 + 滚动偏移纵 + 滚动预取
	结束 方法

	方法 设置滚动偏移(横移 : 小数, 纵移 : 小数)
		变量 新横 : 小数 = 横移
		变量 新纵 : 小数 = 纵移
		如果 滚动轴 == 0 则
			新横 = 0.0
		结束 如果
		如果 滚动轴 == 1 则
			新纵 = 0.0
		结束 如果
		如果 新横 < 0.0 则
			新横 = 0.0
		结束 如果
		如果 新横 > 本对象.滚动最大偏移横() 则
			新横 = 本对象.滚动最大偏移横()
		结束 如果
		如果 新纵 < 0.0 则
			新纵 = 0.0
		结束 如果
		如果 新纵 > 本对象.滚动最大偏移纵() 则
			新纵 = 本对象.滚动最大偏移纵()
		结束 如果
		如果 新横 != 滚动偏移横 或 新纵 != 滚动偏移纵 则
			滚动偏移横 = 新横
			滚动偏移纵 = 新纵
			如果 滚动轴 == 1 则
				本对象.滚动变化钩子(新横)
			否则
				本对象.滚动变化钩子(新纵)
			结束 如果
			绘制窗口.请求刷新静态()
		结束 如果
	结束 方法

	方法 设置当前值(新值 : 小数)
		变量 值 : 小数 = 新值
		如果 值 < 值最小 则
			值 = 值最小
		结束 如果
		如果 值 > 值最大 则
			值 = 值最大
		结束 如果
		如果 值步进 > 0.0 则
			变量 格 : 整数 = (((值 - 值最小) / 值步进 + 0.5) : 整数)
			值 = 值最小 + (格 : 小数) * 值步进
			如果 值 > 值最大 则
				值 = 值最大
			结束 如果
		结束 如果
		如果 值 != 当前值 则
			当前值 = 值
			语义值文本 = 本对象.格式化数值(值)
			本对象.值变化钩子(值)
			绘制窗口.请求刷新静态()
		结束 如果
	结束 方法

	方法 横比值() : 小数
		变量 设计 : 小数 = 本对象.设计宽度()
		如果 设计 <= 0.0 或 内部实际宽度 <= 0.0 则
			返回 1.0
		结束 如果
		返回 内部实际宽度 / 设计
	结束 方法

	方法 纵比值() : 小数
		变量 设计 : 小数 = 本对象.设计高度()
		如果 设计 <= 0.0 或 内部实际高度 <= 0.0 则
			返回 1.0
		结束 如果
		返回 内部实际高度 / 设计
	结束 方法

	方法 值从点(横 : 小数, 纵 : 小数)
		变量 比例 : 小数 = -1.0
		如果 值轴 == 2 则
			比例 = 本对象.路径拖动比例(横, 纵)
		否则 值轴 == 1
			如果 值轨道高 > 0.0 则
				比例 = (纵 - (内部上 + 值轨道上 * 本对象.纵比值())) / (值轨道高 * 本对象.纵比值())
			结束 如果
		否则
			如果 值轨道宽 > 0.0 则
				比例 = (横 - (内部左 + 值轨道左 * 本对象.横比值())) / (值轨道宽 * 本对象.横比值())
			结束 如果
		结束 如果
		如果 比例 >= 0.0 则
			本对象.设置当前值(值最小 + 本对象.归一化比例(比例, 0.0, 1.0) * (值最大 - 值最小))
		结束 如果
	结束 方法

	方法 长按到期()
		如果 触摸中 且 已拖动 == 假 且 长按已触发 == 假 且 手势长按启用 则
			长按已触发 = 真
			最近手势 = [[longPress]]
			本对象.手势钩子([[longPress]])
			绘制窗口.请求刷新静态()
		结束 如果
	结束 方法

	方法 测量宽度() : 小数
		如果 内部宽度 >= 0.0 则
			返回 内部宽度
		结束 如果
		变量 设计 : 小数 = 本对象.设计宽度()
		如果 设计 > 0.0 则
			返回 设计
		结束 如果
		本对象.确保行为配置()
		变量 最大 : 小数 = 0.0
		变量 总 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i < 子数)
			变量 子宽 : 小数 = 子表[i].测量宽度()
			如果 子宽 > 最大 则
				最大 = 子宽
			结束 如果
			如果 i > 0 则
				总 = 总 + 布局间隔值
			结束 如果
			总 = 总 + 子宽
			i = i + 1
		结束 循环
		如果 布局方向 == 1 则
			返回 总 + 布局内边距左 + 布局内边距右
		结束 如果
		如果 布局方向 == 3 则
			返回 最大 * (布局列数 : 小数) + 布局间隔值 * ((布局列数 - 1) : 小数) + 布局内边距左 + 布局内边距右
		结束 如果
		返回 最大 + 布局内边距左 + 布局内边距右
	结束 方法

	方法 测量高度() : 小数
		如果 内部高度 >= 0.0 则
			返回 内部高度
		结束 如果
		变量 设计 : 小数 = 本对象.设计高度()
		如果 设计 > 0.0 则
			返回 设计
		结束 如果
		本对象.确保行为配置()
		变量 最大 : 小数 = 0.0
		变量 总 : 小数 = 0.0
		变量 i : 整数 = 0
		循环(i < 子数)
			变量 子高 : 小数 = 子表[i].测量高度()
			如果 子高 > 最大 则
				最大 = 子高
			结束 如果
			如果 i > 0 则
				总 = 总 + 布局间隔值
			结束 如果
			总 = 总 + 子高
			i = i + 1
		结束 循环
		如果 布局方向 == 0 则
			返回 总 + 布局内边距上 + 布局内边距下
		结束 如果
		如果 布局方向 == 3 且 布局列数 > 0 则
			变量 行数 : 整数 = (子数 + 布局列数 - 1) / 布局列数
			返回 最大 * (行数 : 小数) + 布局间隔值 * ((行数 - 1) : 小数) + 布局内边距上 + 布局内边距下
		结束 如果
		返回 最大 + 布局内边距上 + 布局内边距下
	结束 方法

	// 纵向布局内容总高（根滚动范围；非纵向返回实际高）。
	方法 内容总高() : 小数
		本对象.确保行为配置()
		如果 布局方向 != 0 或 子数 == 0 则
			返回 内部实际高度
		结束 如果
		变量 总 : 小数 = 布局内边距上 + 布局内边距下
		变量 i : 整数 = 0
		循环(i < 子数)
			如果 i > 0 则
				总 = 总 + 布局间隔值
			结束 如果
			总 = 总 + 子表[i].测量高度()
			i = i + 1
		结束 循环
		返回 总
	结束 方法

	方法 排布(左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数)
		本对象.确保行为配置()
		内部左 = 左
		内部上 = 上
		内部实际宽度 = 宽
		内部实际高度 = 高
		如果 已自动出现 == 假 且 本对象.是否自动出现() 则
			已自动出现 = 真
			本对象.播放出现()
		结束 如果
		本对象.排布子组件()
	结束 方法

	// 参数化布局：方向 column/row/stack/grid、gap、padding、
	// align（交叉轴 start/center/end/stretch）、justify（主轴
	// start/center/end/spaceBetween）。缺省与旧纵向居中一致。
	@虚拟方法
	方法 排布子组件()
		如果 子数 == 0 则
			返回()
		结束 如果
		变量 内容左 : 小数 = 内部左 + 布局内边距左
		变量 内容上 : 小数 = 内部上 + 布局内边距上
		变量 内容宽 : 小数 = 内部实际宽度 - 布局内边距左 - 布局内边距右
		变量 内容高 : 小数 = 内部实际高度 - 布局内边距上 - 布局内边距下
		变量 i : 整数 = 0
		如果 布局方向 == 2 则
			循环(i < 子数)
				变量 子 : 绘制组件基类 = 子表[i]
				变量 子宽 : 小数 = 子.测量宽度()
				变量 子高 : 小数 = 子.测量高度()
				如果 布局对齐 == 3 则
					子宽 = 内容宽
					子高 = 内容高
				结束 如果
				子.排布(内容左, 内容上, 子宽, 子高)
				i = i + 1
			结束 循环
			返回()
		结束 如果
		如果 布局方向 == 3 则
			变量 列数 : 整数 = 布局列数
			如果 列数 < 1 则
				列数 = 1
			结束 如果
			变量 格宽 : 小数 = (内容宽 - 布局间隔值 * ((列数 - 1) : 小数)) / (列数 : 小数)
			变量 纵 : 小数 = 内容上
			变量 行起 : 整数 = 0
			循环(行起 < 子数)
				变量 行高 : 小数 = 0.0
				变量 c : 整数 = 0
				循环(c < 列数 且 行起 + c < 子数)
					变量 高1 : 小数 = 子表[行起 + c].测量高度()
					如果 高1 > 行高 则
						行高 = 高1
					结束 如果
					c = c + 1
				结束 循环
				c = 0
				循环(c < 列数 且 行起 + c < 子数)
					变量 子2 : 绘制组件基类 = 子表[行起 + c]
					变量 子宽2 : 小数 = 子2.测量宽度()
					变量 子高2 : 小数 = 子2.测量高度()
					如果 布局对齐 == 3 则
						子宽2 = 格宽
						子高2 = 行高
					结束 如果
					子2.排布(内容左 + (c : 小数) * (格宽 + 布局间隔值), 纵, 子宽2, 子高2)
					c = c + 1
				结束 循环
				纵 = 纵 + 行高 + 布局间隔值
				行起 = 行起 + 列数
			结束 循环
			返回()
		结束 如果
		变量 总主 : 小数 = 0.0
		i = 0
		循环(i < 子数)
			如果 i > 0 则
				总主 = 总主 + 布局间隔值
			结束 如果
			如果 布局方向 == 1 则
				总主 = 总主 + 子表[i].测量宽度()
			否则
				总主 = 总主 + 子表[i].测量高度()
			结束 如果
			i = i + 1
		结束 循环
		变量 主可用 : 小数 = 内容高
		如果 布局方向 == 1 则
			主可用 = 内容宽
		结束 如果
		变量 主起 : 小数 = 0.0
		变量 实际间隔 : 小数 = 布局间隔值
		如果 布局主轴对齐 == 1 则
			主起 = (主可用 - 总主) / 2.0
		否则 布局主轴对齐 == 2
			主起 = 主可用 - 总主
		否则 布局主轴对齐 == 3
			如果 子数 > 1 则
				实际间隔 = 布局间隔值 + (主可用 - 总主) / ((子数 - 1) : 小数)
			结束 如果
		结束 如果
		// center/end 溢出钳制：内容高于可用区时主起不为负，
		// 顶部锚定（键盘 resize 扣高后焦点框不被推出屏外，
		// P3 真机轮1 实证姓名框全出屏；底部裁切）。
		如果 主起 < 0.0 则
			主起 = 0.0
		结束 如果
		变量 主位 : 小数 = 主起
		i = 0
		循环(i < 子数)
			变量 子3 : 绘制组件基类 = 子表[i]
			变量 子宽3 : 小数 = 子3.测量宽度()
			变量 子高3 : 小数 = 子3.测量高度()
			如果 布局方向 == 1 则
				如果 布局对齐 == 3 则
					子高3 = 内容高
				结束 如果
				变量 纵3 : 小数 = 内容上
				如果 布局对齐 == 1 则
					纵3 = 内容上 + (内容高 - 子高3) / 2.0
				否则 布局对齐 == 2
					纵3 = 内容上 + 内容高 - 子高3
				结束 如果
				子3.排布(内容左 + 主位, 纵3, 子宽3, 子高3)
				主位 = 主位 + 子宽3 + 实际间隔
			否则
				如果 布局对齐 == 3 则
					子宽3 = 内容宽
				结束 如果
				变量 横3 : 小数 = 内容左
				如果 布局对齐 == 1 则
					横3 = 内容左 + (内容宽 - 子宽3) / 2.0
				否则 布局对齐 == 2
					横3 = 内容左 + 内容宽 - 子宽3
				结束 如果
				子3.排布(横3, 内容上 + 主位, 子宽3, 子高3)
				主位 = 主位 + 子高3 + 实际间隔
			结束 如果
			i = i + 1
		结束 循环
	结束 方法

	@虚拟方法
	方法 取背景色() : 整数
		返回 0
	结束 方法
	@虚拟方法
	方法 绘制内容(画布 : 绘制画布)
	结束 方法

	方法 绘制(画布 : 绘制画布)
		本对象.确保行为配置()
		如果 内部可见 == 假 则
			返回()
		结束 如果
		// 视口裁剪：bounds（含根滚动偏移后的排布坐标）
		// 扩边 64dp（阴影/描边溢出）与视口不交跳过本体
		// 图层；浮层打开/展开中不裁（浮层可溢出 bounds），
		// 子组件仍逐个判定（溢出子组件不误杀）。
		变量 本体可见 : 逻辑型 = 真
		如果 内部实际宽度 > 0.0 且 内部实际高度 > 0.0
				且 (浮层启用 == 假
					或 (浮层打开 == 假 且 绑定进度 <= 0.01)) 则
			本体可见 = 画布.视口相交(内部左, 内部上,
				内部左 + 内部实际宽度,
				内部上 + 内部实际高度, 64.0)
		结束 如果
		如果 本体可见 则
			本对象.绘制内容(画布)
		结束 如果
		变量 i : 整数 = 0
		循环(i < 子数)
			子表[i].绘制(画布)
			i = i + 1
		结束 循环
		// 焦点可见兜底：作者未设计 focused 状态覆盖时
		// 内核画焦点环（琥珀描边），有覆盖走作者设计。
		如果 本体可见 且 内部聚焦 且 焦点环已设计 == 假 且 内部实际宽度 > 4.0 且 内部实际高度 > 4.0 则
			变量 环表 : 小数[8]
			环表[0] = 内部左 + 1.5
			环表[1] = 内部上 + 1.5
			环表[2] = 内部左 + 内部实际宽度 - 1.5
			环表[3] = 内部上 + 1.5
			环表[4] = 内部左 + 内部实际宽度 - 1.5
			环表[5] = 内部上 + 内部实际高度 - 1.5
			环表[6] = 内部左 + 1.5
			环表[7] = 内部上 + 内部实际高度 - 1.5
			画布.描边多边形(环表, 4, -1109493, 1.0, 2.5)
		结束 如果
	结束 方法

	@虚拟方法
	方法 命中形状(横坐标 : 小数, 纵坐标 : 小数) : 逻辑型
		返回 横坐标 >= 内部左 且 横坐标 < 内部左 + 内部实际宽度 且 纵坐标 >= 内部上 且 纵坐标 < 内部上 + 内部实际高度
	结束 方法

	方法 命中组件(横 : 小数, 纵 : 小数) : 绘制组件基类
		如果 内部可见 == 假 则
			返回 空
		结束 如果
		变量 i : 整数 = 子数 - 1
		循环(i >= 0)
			变量 命中 : 绘制组件基类 = 子表[i].命中组件(横, 纵)
			如果 命中 != 空 则
				返回 命中
			结束 如果
			i = i - 1
		结束 循环
		如果 本对象.命中形状(横, 纵) 则
			返回 本对象
		结束 如果
		// follow 点击区只定义触发形状（如对话框 header）：
		// 浮层打开后内容区（输入框/确认取消 rect 区）仍须
		// 命中本组件，否则点按落根容器、确认取消无反应且
		// 键盘被收（2026-12-26 亲测对话框根因）。
		如果 横 >= 内部左 且 横 < 内部左 + 内部实际宽度 且 纵 >= 内部上 且 纵 < 内部上 + 内部实际高度 且 (浮层打开 或 本对象.命中区域序号(横, 纵) >= 0) 则
			返回 本对象
		结束 如果
		返回 空
	结束 方法

	@虚拟方法
	方法 触发点击()
	结束 方法

	// 激活原语组合（点按抬起与 Enter/Space 同口径）：
	// 浮层展开切换 / 选择 toggle·single 组互斥·multiple /
	// tap 点击。返回是否消费。
	方法 激活组件() : 逻辑型
		本对象.确保行为配置()
		如果 内部可用 == 假 则
			返回 假
		结束 如果
		变量 已消费 : 逻辑型 = 假
		如果 编辑启用 且 浮层启用 == 假 则
			如果 点击启用 则
				最近手势 = [[tap]]
				本对象.触发点击()
			结束 如果
			返回 真
		结束 如果
		如果 浮层启用 则
			展开 = 内部展开 == 假
			已消费 = 真
		否则 选择模式 == 1 或 选择模式 == 3
			选中 = 内部选中 == 假
			已消费 = 真
		否则 选择模式 == 2
			如果 内部选中 == 假 则
				绘制窗口.选择组互斥静态(选择组, 本对象)
				选中 = 真
			结束 如果
			已消费 = 真
		结束 如果
		如果 点击启用 则
			最近手势 = [[tap]]
			本对象.触发点击()
			已消费 = 真
		结束 如果
		返回 已消费
	结束 方法

	// 焦点组件按键：方向键按原语语义（值拖动调值优先，
	// 其次滚动偏移），Enter/Space 激活。键码为 Android
	// KeyEvent 口径（DPAD 上19/下20/左21/右22、空格62、
	// 回车66、小键盘回车160）。未消费返回假，窗口再作
	// 焦点遍历/平台默认。
	方法 处理按键(键码 : 整数, 码点 : 整数, 修饰 : 整数) : 逻辑型
		本对象.确保行为配置()
		如果 内部可用 == 假 则
			返回 假
		结束 如果
		如果 编辑启用 则
			如果 本对象.处理编辑按键(键码, 码点, 修饰) 则
				返回 真
			结束 如果
			如果 键码 == 62 则
				本对象.插入编辑文本([[ ]])
				返回 真
			结束 如果
		结束 如果
		如果 键码 == 66 或 键码 == 62 或 键码 == 160 或 键码 == 23 则
			返回 本对象.激活组件()
		结束 如果
		变量 方向 : 整数 = 0
		如果 键码 == 22 或 键码 == 20 则
			方向 = 1
		否则 键码 == 21 或 键码 == 19
			方向 = -1
		结束 如果
		如果 方向 == 0 则
			返回 假
		结束 如果
		如果 值拖动启用 则
			变量 步进 : 小数 = 值步进
			如果 步进 <= 0.0 则
				步进 = (值最大 - 值最小) / 20.0
			结束 如果
			本对象.设置当前值(当前值 + (方向 : 小数) * 步进)
			返回 真
		结束 如果
		如果 滚动启用 则
			变量 步距 : 小数 = 滚动项尺寸
			如果 滚动轴 == 1 则
				如果 键码 != 21 且 键码 != 22 则
					返回 假
				结束 如果
				如果 步距 <= 0.0 则
					步距 = 滚动视口宽 / 2.0
				结束 如果
				本对象.设置滚动偏移(滚动偏移横 + (方向 : 小数) * 步距, 滚动偏移纵)
				返回 真
			结束 如果
			如果 键码 != 19 且 键码 != 20 则
				返回 假
			结束 如果
			如果 步距 <= 0.0 则
				步距 = 滚动视口高 / 2.0
			结束 如果
			本对象.设置滚动偏移(滚动偏移横, 滚动偏移纵 + (方向 : 小数) * 步距)
			返回 真
		结束 如果
		返回 假
	结束 方法

	// 触摸原语组合：tap/长按时钟/拖动/滑动手势、选择
	// （toggle/single 组互斥/multiple）、值拖动（含沿路径）、
	// 滚动偏移、浮层展开切换、焦点获取。move 由窗口分发。
	方法 处理触摸(动作 : 整数, 横 : 小数, 纵 : 小数)
		本对象.确保行为配置()
		如果 动作 == 0 则
			如果 内部可用 == 假 则
				返回()
			结束 如果
			触摸中 = 真
			内部按下 = 真
			触摸起横 = 横
			触摸起纵 = 纵
			触摸上横 = 横
			触摸上纵 = 纵
			按下时钟 = 绘制窗口.当前时钟静态()
			已拖动 = 假
			长按已触发 = 假
			已报拖动 = 假
			滚动起偏移横 = 滚动偏移横
			滚动起偏移纵 = 滚动偏移纵
			变量 编辑区内 : 逻辑型 = 编辑启用 == 假 或 浮层启用 == 假 或 本对象.编辑区命中(横, 纵)
			如果 可聚焦 且 编辑区内 则
				绘制窗口.设置焦点静态(本对象)
			结束 如果
			如果 编辑启用 且 编辑区内 则
				本对象.编辑点定位(横, 纵)
			结束 如果
			如果 值拖动启用 则
				本对象.值从点(横, 纵)
			结束 如果
			如果 手势长按启用 则
				绘制窗口.登记长按静态(本对象)
			结束 如果
			绘制窗口.请求刷新静态()
		否则 动作 == 1
			如果 触摸中 == 假 或 内部可用 == 假 则
				返回()
			结束 如果
			变量 位移横 : 小数 = 横 - 触摸起横
			变量 位移纵 : 小数 = 纵 - 触摸起纵
			如果 位移横 > 6.0 或 位移横 < -6.0 或 位移纵 > 6.0 或 位移纵 < -6.0 则
				已拖动 = 真
			结束 如果
			如果 值拖动启用 则
				本对象.值从点(横, 纵)
			否则 滚动启用 且 已拖动
				本对象.设置滚动偏移(滚动起偏移横 - 位移横 / 本对象.横比值(), 滚动起偏移纵 - 位移纵 / 本对象.纵比值())
			结束 如果
			如果 手势拖动启用 且 已拖动 且 已报拖动 == 假 且 值拖动启用 == 假 且 滚动启用 == 假 则
				已报拖动 = 真
				最近手势 = [[drag]]
				本对象.手势钩子([[drag]])
			结束 如果
			触摸上横 = 横
			触摸上纵 = 纵
		否则 动作 == 2
			变量 曾按下 : 逻辑型 = 触摸中
			触摸中 = 假
			内部按下 = 假
			绘制窗口.请求刷新静态()
			如果 曾按下 == 假 或 内部可用 == 假 则
				返回()
			结束 如果
			如果 长按已触发 则
				返回()
			结束 如果
			变量 抬移横 : 小数 = 横 - 触摸起横
			变量 抬移纵 : 小数 = 纵 - 触摸起纵
			变量 抬移 : 小数 = 本对象.斜边长(抬移横, 抬移纵)
			如果 手势滑动启用 且 抬移 >= 滑动阈值 且 值拖动启用 == 假 且 滚动启用 == 假 则
				变量 横绝对 : 小数 = 抬移横
				如果 横绝对 < 0.0 则
					横绝对 = 0.0 - 横绝对
				结束 如果
				变量 纵绝对 : 小数 = 抬移纵
				如果 纵绝对 < 0.0 则
					纵绝对 = 0.0 - 纵绝对
				结束 如果
				如果 横绝对 >= 纵绝对 且 抬移横 > 0.0 则
					最近手势 = [[swipeRight]]
				否则 横绝对 >= 纵绝对
					最近手势 = [[swipeLeft]]
				否则 抬移纵 > 0.0
					最近手势 = [[swipeDown]]
				否则
					最近手势 = [[swipeUp]]
				结束 如果
				本对象.手势钩子([[swipe]])
				返回()
			结束 如果
			如果 已拖动 且 (滚动启用 或 值拖动启用) 则
				返回()
			结束 如果
			变量 区域 : 整数 = 本对象.命中区域序号(横, 纵)
			// follow 命中形状只覆盖触发形（对话框 header）：
			// 浮层打开后内容区（输入框/确认/取消 rect 区）
			// 抬起不得被形状门挡掉，否则确认/取消永不触发。
			如果 本对象.命中形状(横, 纵) == 假 且 区域 < 0 且 (浮层启用 == 假 或 浮层打开 == 假) 则
				返回()
			结束 如果
			如果 区域 >= 0 且 (浮层启用 == 假 或 浮层打开) 则
				本对象.触发区域事件(区域)
				返回()
			结束 如果
			// 浮层打开后内容区点按不切换展开：只有 follow
			// 触发形状（命中形状）点按才开关，输入框点按只
			// 聚焦定位（否则打字后点框即关框/清组词）。
			如果 浮层启用 且 浮层打开 且 本对象.命中形状(横, 纵) == 假 则
				返回()
			结束 如果
			变量 已激活 : 逻辑型 = 本对象.激活组件()
		否则 动作 == 3
			触摸中 = 假
			内部按下 = 假
			绘制窗口.请求刷新静态()
		结束 如果
	结束 方法

	方法 播放出现()
		变量 时长 : 整数 = 本对象.出现时长毫秒()
		如果 时长 <= 0 则
			内部出现进度 = 1.0
			返回()
		结束 如果
		内部出现进度 = 0.0
		绘制窗口.登记动画静态(本对象, 时长)
	结束 方法

	// 三次贝塞尔缓动 y(x)：二分求解，控制点由生成物传入。
	方法 贝塞尔缓动(进度 : 小数, 横1 : 小数, 纵1 : 小数, 横2 : 小数, 纵2 : 小数) : 小数
		如果 进度 <= 0.0 则
			返回 0.0
		结束 如果
		如果 进度 >= 1.0 则
			返回 1.0
		结束 如果
		变量 低 : 小数 = 0.0
		变量 高 : 小数 = 1.0
		变量 t : 小数 = 进度
		变量 i : 整数 = 0
		循环(i < 24)
			t = (低 + 高) / 2.0
			变量 u : 小数 = 1.0 - t
			变量 横值 : 小数 = 3.0 * u * u * t * 横1 + 3.0 * u * t * t * 横2 + t * t * t
			如果 横值 < 进度 则
				低 = t
			否则
				高 = t
			结束 如果
			i = i + 1
		结束 循环
		变量 u2 : 小数 = 1.0 - t
		返回 3.0 * u2 * u2 * t * 纵1 + 3.0 * u2 * t * t * 纵2 + t * t * t
	结束 方法

	方法 点在多边形(顶点 : 小数[], 点数 : 整数, 横 : 小数, 纵 : 小数) : 逻辑型
		变量 内 : 逻辑型 = 假
		变量 e : 整数 = 0
		循环(e < 点数)
			变量 下一 : 整数 = e + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			变量 纵1 : 小数 = 顶点[e * 2 + 1]
			变量 纵2 : 小数 = 顶点[下一 * 2 + 1]
			如果 (纵1 <= 纵 且 纵2 > 纵) 或 (纵2 <= 纵 且 纵1 > 纵) 则
				变量 横1 : 小数 = 顶点[e * 2]
				变量 横2 : 小数 = 顶点[下一 * 2]
				变量 交横 : 小数 = 横1 + (纵 - 纵1) * (横2 - 横1) / (纵2 - 纵1)
				如果 横 < 交横 则
					内 = 内 == 假
				结束 如果
			结束 如果
			e = e + 1
		结束 循环
		返回 内
	结束 方法

	// ---- 数据驱动描述解释（优化②，语法见描述图层状态）----
	@虚拟方法
	方法 令牌色(名 : 文本) : 整数
		返回 -16777216
	结束 方法

	@虚拟方法
	方法 变体值(轴名 : 文本) : 文本
		返回 [[]]
	结束 方法

	方法 取描述状态(序 : 整数) : 描述图层状态
		如果 描述状态表[序] == 空 则
			描述状态表[序] = 创建 描述图层状态
		结束 如果
		返回 描述状态表[序]
	结束 方法

	方法 描述当前表(序 : 整数) : 小数[]
		返回 本对象.取描述状态(序).当前表
	结束 方法

	方法 描述路径表(序 : 整数) : 小数[]
		返回 本对象.取描述状态(序).路径表
	结束 方法

	方法 描述点数(序 : 整数) : 整数
		返回 本对象.取描述状态(序).点数
	结束 方法

	方法 描述分配表(状态 : 描述图层状态, 数 : 整数)
		变量 新顶点表 : 小数[数]
		状态.顶点表 = 新顶点表
		变量 新当前表 : 小数[数]
		状态.当前表 = 新当前表
		变量 新停靠位 : 小数[8]
		状态.停靠位 = 新停靠位
		变量 新停靠色 : 整数[8]
		状态.停靠色 = 新停靠色
		变量 新描边停靠位 : 小数[8]
		状态.描边停靠位 = 新描边停靠位
		变量 新描边停靠色 : 整数[8]
		状态.描边停靠色 = 新描边停靠色
		状态.停靠表已备 = 真
		状态.点数 = 数 / 2
	结束 方法

	// 顶点打包串首次解析（1 位小数，判定容差内）。
	方法 描述填顶点(序 : 整数, 顶点串 : 文本)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 状态.已填 则
			返回()
		结束 如果
		状态.已填 = 真
		变量 数 : 整数 = 描述工具.数串个数(顶点串)
		本对象.描述分配表(状态, 数)
		描述工具.解析数串(顶点串, 状态.顶点表)
	结束 方法

	// 行模板复用：平移拷贝已填模板图层顶点（滚动列表
	// 虚拟行不逐行展开，模板一份+实例偏移参数）。
	方法 描述填顶点模板(序 : 整数, 模板序 : 整数, 横移 : 小数, 纵移 : 小数)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 状态.已填 则
			返回()
		结束 如果
		状态.已填 = 真
		变量 模板 : 描述图层状态 = 本对象.取描述状态(模板序)
		变量 数 : 整数 = 模板.点数 * 2
		本对象.描述分配表(状态, 数)
		变量 顶点别名 : 小数[] = 状态.顶点表
		变量 模板别名 : 小数[] = 模板.顶点表
		变量 i : 整数 = 0
		循环(i < 模板.点数)
			顶点别名[i * 2] = 模板别名[i * 2] + 横移
			顶点别名[i * 2 + 1] = 模板别名[i * 2 + 1] + 纵移
			i = i + 1
		结束 循环
	结束 方法

	方法 描述填画笔(序 : 整数, 顶点串 : 文本, 中心串 : 文本,
			印宽串 : 文本, 印数 : 整数)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 状态.已填 则
			返回()
		结束 如果
		状态.已填 = 真
		状态.印数 = 印数
		变量 数 : 整数 = 描述工具.数串个数(顶点串)
		本对象.描述分配表(状态, 数)
		描述工具.解析数串(顶点串, 状态.顶点表)
		变量 新中心表 : 小数[印数 * 2]
		状态.印中心表 = 新中心表
		变量 新当前中心表 : 小数[印数 * 2]
		状态.当前中心表 = 新当前中心表
		变量 新印宽表 : 小数[印数]
		状态.印宽表 = 新印宽表
		描述工具.解析数串(中心串, 状态.印中心表)
		描述工具.解析数串(印宽串, 状态.印宽表)
	结束 方法

	方法 描述填路径(序 : 整数, 路径串 : 文本)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 状态.路径已填 则
			返回()
		结束 如果
		状态.路径已填 = 真
		变量 数 : 整数 = 描述工具.数串个数(路径串)
		如果 数 < 4 则
			数 = 4
		结束 如果
		变量 新路径表 : 小数[数]
		状态.路径表 = 新路径表
		描述工具.解析数串(路径串, 状态.路径表)
	结束 方法

	// 轴映射：0整体缩放 1锚低边 2锚高边 3居中 4拉伸段。
	方法 描述映射(值 : 小数, 模式 : 整数, 段起 : 小数, 段止 : 小数,
			设计 : 小数, 实际 : 小数) : 小数
		变量 差 : 小数 = 实际 - 设计
		如果 模式 == 1 则
			返回 值
		结束 如果
		如果 模式 == 2 则
			返回 值 + 差
		结束 如果
		如果 模式 == 3 则
			返回 值 + 差 / 2.0
		结束 如果
		如果 模式 == 4 则
			如果 值 < 段起 则
				返回 值
			结束 如果
			如果 值 > 段止 则
				返回 值 + 差
			结束 如果
			返回 段起 + (值 - 段起) * (段止 - 段起 + 差) / (段止 - 段起)
		结束 如果
		返回 值 * 实际 / 设计
	结束 方法

	方法 描述解析约束(串 : 文本, 出表 : 小数[])
		变量 段表 : 文本[4]
		变量 数 : 整数 = 描述工具.分段(串, 44, 段表, 4)
		出表[0] = 描述工具.解析数(段表[0])
		出表[1] = 0.0
		出表[2] = 0.0
		如果 数 > 2 则
			出表[1] = 描述工具.解析数(段表[1])
			出表[2] = 描述工具.解析数(段表[2])
		结束 如果
	结束 方法

	// 刷新当前表：种子插值（出现动画）+ 约束映射，画笔
	// 印中心同口径。描述：有种子,种子横,种子纵,缓动4点;
	// 横约束;纵约束。
	方法 描述刷新(序 : 整数, 描述 : 文本)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 状态.刷新缓存有效 == 假 或 状态.刷新缓存串 != 描述 则
			变量 段表 : 文本[4]
			变量 段数 : 整数 = 描述工具.分段(描述, 59, 段表, 4)
			变量 头表 : 文本[8]
			变量 头数 : 整数 = 描述工具.分段(段表[0], 44, 头表, 8)
			状态.刷新种子种类 = 描述工具.解析整数(头表[0])
			状态.刷新种子横 = 描述工具.解析数(头表[1])
			状态.刷新种子纵 = 描述工具.解析数(头表[2])
			如果 状态.刷新缓存有效 == 假 则
				变量 新缓动 : 小数[4]
				状态.刷新缓动 = 新缓动
				变量 新横约束 : 小数[3]
				状态.刷新横约束 = 新横约束
				变量 新纵约束 : 小数[3]
				状态.刷新纵约束 = 新纵约束
			结束 如果
			变量 缓动别名 : 小数[] = 状态.刷新缓动
			缓动别名[0] = 描述工具.解析数(头表[3])
			缓动别名[1] = 描述工具.解析数(头表[4])
			缓动别名[2] = 描述工具.解析数(头表[5])
			缓动别名[3] = 描述工具.解析数(头表[6])
			本对象.描述解析约束(段表[1], 状态.刷新横约束)
			本对象.描述解析约束(段表[2], 状态.刷新纵约束)
			状态.刷新缓存串 = 描述
			状态.刷新缓存有效 = 真
			状态.刷新已算 = 假
		结束 如果
		变量 种子种类 : 整数 = 状态.刷新种子种类
		变量 有种子 : 逻辑型 = 种子种类 > 0
		变量 种子横 : 小数 = 状态.刷新种子横
		变量 种子纵 : 小数 = 状态.刷新种子纵
		// 种类 1=出现进度 2=绑定进度（progressBinding 填充）
		变量 进度 : 小数 = 1.0
		如果 有种子 则
			变量 进度源 : 小数 = 出现进度
			如果 种子种类 == 2 则
				进度源 = 绑定进度
			结束 如果
			变量 缓动读 : 小数[] = 状态.刷新缓动
			进度 = 本对象.贝塞尔缓动(进度源,
				缓动读[0], 缓动读[1], 缓动读[2], 缓动读[3])
		结束 如果
		// 静态跳过：排布/进度与上次相同且当前表首末顶点
		// 未被位置绑定改写（绑定偏移非零时首顶点必偏离
		// 期望值、强制重算，绑定再叠加不累积）。
		如果 状态.刷新已算 且 状态.刷新左 == 左
				且 状态.刷新上 == 上
				且 状态.刷新宽 == 实际宽度
				且 状态.刷新高 == 实际高度
				且 (有种子 == 假 或 状态.刷新进度 == 进度) 则
			变量 未改写 : 逻辑型 = 真
			如果 状态.点数 > 0 则
				变量 当前检查 : 小数[] = 状态.当前表
				如果 当前检查[0] != 状态.刷新首横
						或 当前检查[1] != 状态.刷新首纵
						或 当前检查[(状态.点数 - 1) * 2]
							!= 状态.刷新末横
						或 当前检查[(状态.点数 - 1) * 2 + 1]
							!= 状态.刷新末纵 则
					未改写 = 假
				结束 如果
			结束 如果
			如果 状态.印数 > 0 则
				变量 中心检查 : 小数[] = 状态.当前中心表
				如果 中心检查[0] != 状态.刷新首中心横
						或 中心检查[1] != 状态.刷新首中心纵 则
					未改写 = 假
				结束 如果
			结束 如果
			如果 未改写 则
				返回()
			结束 如果
		结束 如果
		变量 横约束 : 小数[] = 状态.刷新横约束
		变量 纵约束 : 小数[] = 状态.刷新纵约束
		变量 设计宽 : 小数 = 本对象.设计宽度()
		变量 设计高 : 小数 = 本对象.设计高度()
		变量 顶点别名 : 小数[] = 状态.顶点表
		变量 当前别名 : 小数[] = 状态.当前表
		变量 i : 整数 = 0
		循环(i < 状态.点数)
			变量 设计横 : 小数 = 顶点别名[i * 2]
			变量 设计纵 : 小数 = 顶点别名[i * 2 + 1]
			如果 有种子 则
				设计横 = 种子横 + (设计横 - 种子横) * 进度
				设计纵 = 种子纵 + (设计纵 - 种子纵) * 进度
			结束 如果
			当前别名[i * 2] = 左 + 本对象.描述映射(设计横,
				(横约束[0] : 整数), 横约束[1], 横约束[2],
				设计宽, 实际宽度)
			当前别名[i * 2 + 1] = 上 + 本对象.描述映射(设计纵,
				(纵约束[0] : 整数), 纵约束[1], 纵约束[2],
				设计高, 实际高度)
			i = i + 1
		结束 循环
		变量 中心别名 : 小数[] = 状态.印中心表
		变量 当前中心别名 : 小数[] = 状态.当前中心表
		变量 m : 整数 = 0
		循环(m < 状态.印数)
			变量 中心横 : 小数 = 中心别名[m * 2]
			变量 中心纵 : 小数 = 中心别名[m * 2 + 1]
			如果 有种子 则
				中心横 = 种子横 + (中心横 - 种子横) * 进度
				中心纵 = 种子纵 + (中心纵 - 种子纵) * 进度
			结束 如果
			当前中心别名[m * 2] = 左 + 本对象.描述映射(中心横,
				(横约束[0] : 整数), 横约束[1], 横约束[2],
				设计宽, 实际宽度)
			当前中心别名[m * 2 + 1] = 上 + 本对象.描述映射(中心纵,
				(纵约束[0] : 整数), 纵约束[1], 纵约束[2],
				设计高, 实际高度)
			m = m + 1
		结束 循环
		状态.刷新左 = 左
		状态.刷新上 = 上
		状态.刷新宽 = 实际宽度
		状态.刷新高 = 实际高度
		状态.刷新进度 = 进度
		如果 状态.点数 > 0 则
			状态.刷新首横 = 当前别名[0]
			状态.刷新首纵 = 当前别名[1]
			状态.刷新末横 = 当前别名[(状态.点数 - 1) * 2]
			状态.刷新末纵 = 当前别名[(状态.点数 - 1) * 2 + 1]
		结束 如果
		如果 状态.印数 > 0 则
			状态.刷新首中心横 = 当前中心别名[0]
			状态.刷新首中心纵 = 当前中心别名[1]
		结束 如果
		状态.刷新已算 = 真
	结束 方法

	方法 描述条件成立(码 : 文本) : 逻辑型
		变量 首 : 整数 = 文本取字节(码, 0)
		如果 首 == 0 则
			返回 真
		结束 如果
		如果 首 == 104 则
			返回 内部悬停
		结束 如果
		如果 首 == 102 则
			返回 内部聚焦
		结束 如果
		如果 首 == 112 则
			返回 内部按下
		结束 如果
		如果 首 == 115 则
			返回 内部选中
		结束 如果
		如果 首 == 101 则
			返回 内部展开
		结束 如果
		如果 首 == 100 则
			返回 内部可用 == 假
		结束 如果
		如果 首 == 118 则
			变量 等位 : 整数 = 1
			循环(文本取字节(码, 等位) != 61 且 文本取字节(码, 等位) != 0)
				等位 = 等位 + 1
			结束 循环
			变量 轴名 : 文本 = 描述工具.反转义(
				文本截取(码, 1, 等位 - 1))
			变量 值 : 文本 = 描述工具.反转义(文本截取(码,
				等位 + 1, 绘制文本工具.字节长度(码) - 等位 - 1))
			返回 本对象.变体值(轴名) == 值
		结束 如果
		返回 假
	结束 方法

	方法 描述色值(串 : 文本) : 整数
		变量 首 : 整数 = 文本取字节(串, 0)
		如果 首 == 116 则
			返回 本对象.令牌色(描述工具.反转义(
				文本截取(串, 2, 绘制文本工具.字节长度(串) - 2)))
		结束 如果
		如果 首 == 99 则
			返回 描述工具.解析整数(
				文本截取(串, 2, 绘制文本工具.字节长度(串) - 2))
		结束 如果
		返回 0
	结束 方法

	方法 描述样式重置()
		描述填充种类 = 0
		描述填充色 = 0
		描述轴横 = 1.0
		描述轴纵 = 0.0
		描述停靠数 = 0
		描述有描边 = 假
		描述描边色 = 0
		描述描边宽 = 1.0
		描述径向中心横 = 0.5
		描述径向中心纵 = 0.5
		描述径向半径比 = 0.5
		描述描边种类 = 0
		描述描边轴横 = 1.0
		描述描边轴纵 = 0.0
		描述描边停靠数 = 0
		描述描边半径比 = 0.5
		描述虚线段 = 0.0
		描述虚线隙 = 0.0
		描述虚线偏 = 0.0
		描述端点 = 0
		描述连接 = 0
		描述对齐 = 0
		描述有阴影 = 假
		描述影横 = 0.0
		描述影纵 = 0.0
		描述影模糊 = 0.0
		描述影色 = 0
		描述影不透明 = 0.35
		描述毛玻璃模糊 = 12.0
		描述毛玻璃色 = 0
		描述毛玻璃不透明 = 0.45
		描述不透明 = 1.0
		描述混合模式 = 0
		描述图层可见 = 真
		描述文字色 = -16777216
		描述字号 = 16.0
	结束 方法

	// 应用一个样式块（条件成立才应用）；停靠表写图层状态。
	方法 描述应用块(块 : 文本, 状态 : 描述图层状态)
		变量 冒位 : 整数 = 0
		循环(文本取字节(块, 冒位) != 58 且 文本取字节(块, 冒位) != 0)
			冒位 = 冒位 + 1
		结束 循环
		如果 本对象.描述条件成立(文本截取(块, 0, 冒位)) == 假 则
			返回()
		结束 如果
		变量 赋值表 : 文本[16]
		变量 赋值数 : 整数 = 描述工具.分段(
			文本截取(块, 冒位 + 1,
				绘制文本工具.字节长度(块) - 冒位 - 1),
			59, 赋值表, 16)
		变量 a : 整数 = 0
		循环(a < 赋值数)
			变量 赋值 : 文本 = 赋值表[a]
			变量 键 : 整数 = 文本取字节(赋值, 0)
			变量 值串 : 文本 = 文本截取(赋值, 2,
				绘制文本工具.字节长度(赋值) - 2)
			变量 值表 : 文本[40]
			变量 值数 : 整数 = 描述工具.分段(值串, 44, 值表, 40)
			如果 键 == 102 则
				描述填充种类 = 描述工具.解析整数(值表[0])
				如果 描述填充种类 == 1 则
					描述填充色 = 本对象.描述色值(值表[1])
				结束 如果
				如果 描述填充种类 == 2 则
					描述轴横 = 描述工具.解析数(值表[1])
					描述轴纵 = 描述工具.解析数(值表[2])
					描述停靠数 = 描述工具.解析整数(值表[3])
					变量 停靠位别名 : 小数[] = 状态.停靠位
					变量 停靠色别名 : 整数[] = 状态.停靠色
					变量 k : 整数 = 0
					循环(k < 描述停靠数)
						停靠位别名[k] =
							描述工具.解析数(值表[4 + k * 2])
						停靠色别名[k] =
							本对象.描述色值(值表[5 + k * 2])
						k = k + 1
					结束 循环
				结束 如果
				如果 描述填充种类 == 3 则
					描述毛玻璃模糊 = 描述工具.解析数(值表[1])
					描述毛玻璃色 = 本对象.描述色值(值表[2])
					描述毛玻璃不透明 = 描述工具.解析数(值表[3])
				结束 如果
				如果 描述填充种类 == 4 则
					描述径向中心横 = 描述工具.解析数(值表[1])
					描述径向中心纵 = 描述工具.解析数(值表[2])
					描述径向半径比 = 描述工具.解析数(值表[3])
					描述停靠数 = 描述工具.解析整数(值表[4])
					变量 径向位别名 : 小数[] = 状态.停靠位
					变量 径向色别名 : 整数[] = 状态.停靠色
					变量 rk : 整数 = 0
					循环(rk < 描述停靠数)
						径向位别名[rk] =
							描述工具.解析数(值表[5 + rk * 2])
						径向色别名[rk] =
							本对象.描述色值(值表[6 + rk * 2])
						rk = rk + 1
					结束 循环
				结束 如果
			结束 如果
			如果 键 == 115 则
				// s= 1,色,宽[样式] / 2,轴横,轴纵,停靠数,停靠...,宽[样式]
				// / 3,中心横,中心纵,半径比,停靠数,停靠...,宽[样式] / 0
				// 样式后缀：虚线段,虚线隙,虚线偏,端点,连接,对齐
				描述描边种类 = 描述工具.解析整数(值表[0])
				描述虚线段 = 0.0
				描述虚线隙 = 0.0
				描述虚线偏 = 0.0
				描述端点 = 0
				描述连接 = 0
				描述对齐 = 0
				如果 描述描边种类 == 0 则
					描述有描边 = 假
				否则
					描述有描边 = 真
					变量 宽位 : 整数 = 2
					如果 描述描边种类 == 1 则
						描述描边色 = 本对象.描述色值(值表[1])
					结束 如果
					如果 描述描边种类 == 2 或 描述描边种类 == 3 则
						描述描边轴横 = 描述工具.解析数(值表[1])
						描述描边轴纵 = 描述工具.解析数(值表[2])
						变量 停靠位0 : 整数 = 4
						如果 描述描边种类 == 3 则
							描述描边半径比 = 描述工具.解析数(值表[3])
							描述描边停靠数 = 描述工具.解析整数(值表[4])
							停靠位0 = 5
						否则
							描述描边停靠数 = 描述工具.解析整数(值表[3])
						结束 如果
						变量 描边位别名 : 小数[] = 状态.描边停靠位
						变量 描边色别名 : 整数[] = 状态.描边停靠色
						变量 sk : 整数 = 0
						循环(sk < 描述描边停靠数)
							描边位别名[sk] = 描述工具.解析数(
								值表[停靠位0 + sk * 2])
							描边色别名[sk] = 本对象.描述色值(
								值表[停靠位0 + 1 + sk * 2])
							sk = sk + 1
						结束 循环
						宽位 = 停靠位0 + 描述描边停靠数 * 2
					结束 如果
					描述描边宽 = 描述工具.解析数(值表[宽位])
					如果 值数 > 宽位 + 6 则
						描述虚线段 = 描述工具.解析数(值表[宽位 + 1])
						描述虚线隙 = 描述工具.解析数(值表[宽位 + 2])
						描述虚线偏 = 描述工具.解析数(值表[宽位 + 3])
						描述端点 = 描述工具.解析整数(值表[宽位 + 4])
						描述连接 = 描述工具.解析整数(值表[宽位 + 5])
						描述对齐 = 描述工具.解析整数(值表[宽位 + 6])
					结束 如果
				结束 如果
			结束 如果
			如果 键 == 104 则
				如果 描述工具.解析整数(值表[0]) == 1 则
					描述有阴影 = 真
					描述影横 = 描述工具.解析数(值表[1])
					描述影纵 = 描述工具.解析数(值表[2])
					描述影模糊 = 描述工具.解析数(值表[3])
					描述影色 = 本对象.描述色值(值表[4])
					描述影不透明 = 描述工具.解析数(值表[5])
				否则
					描述有阴影 = 假
				结束 如果
			结束 如果
			如果 键 == 111 则
				描述不透明 = 描述工具.解析数(值表[0])
			结束 如果
			如果 键 == 118 则
				描述图层可见 = 描述工具.解析整数(值表[0]) == 1
			结束 如果
			如果 键 == 109 则
				描述混合模式 = 描述工具.解析整数(值表[0])
			结束 如果
			如果 键 == 122 则
				描述字号 = 描述工具.解析数(值表[0])
			结束 如果
			如果 键 == 116 则
				描述文字色 = 本对象.描述色值(值表[0])
			结束 如果
			如果 键 == 98 则
				变量 b : 整数 = 0
				循环(b < 5 且 b < 值数)
					描述画笔参数[b] = 描述工具.解析数(值表[b])
					b = b + 1
				结束 循环
			结束 如果
			a = a + 1
		结束 循环
	结束 方法

	// 样式缓存键：状态位掩码（条件块输入）+ 深色（令牌
	// 色输入）；变体轴值在存入时提取、命中时逐个比对。
	方法 描述状态掩码() : 整数
		变量 掩码 : 整数 = 0
		如果 内部悬停 则
			掩码 = 掩码 + 1
		结束 如果
		如果 内部聚焦 则
			掩码 = 掩码 + 2
		结束 如果
		如果 内部按下 则
			掩码 = 掩码 + 4
		结束 如果
		如果 内部选中 则
			掩码 = 掩码 + 8
		结束 如果
		如果 内部展开 则
			掩码 = 掩码 + 16
		结束 如果
		如果 内部可用 == 假 则
			掩码 = 掩码 + 32
		结束 如果
		如果 绘制窗口.当前深色() 则
			掩码 = 掩码 + 64
		结束 如果
		返回 掩码
	结束 方法

	方法 描述停靠表确保(状态 : 描述图层状态)
		如果 状态.停靠表已备 == 假 则
			状态.停靠表已备 = 真
			变量 新停靠位 : 小数[8]
			状态.停靠位 = 新停靠位
			变量 新停靠色 : 整数[8]
			状态.停靠色 = 新停靠色
			变量 新描边停靠位 : 小数[8]
			状态.描边停靠位 = 新描边停靠位
			变量 新描边停靠色 : 整数[8]
			状态.描边停靠色 = 新描边停靠色
		结束 如果
		如果 状态.缓存表已备 == 假 则
			状态.缓存表已备 = 真
			变量 新缓存位 : 小数[8]
			状态.缓存停靠位 = 新缓存位
			变量 新缓存色 : 整数[8]
			状态.缓存停靠色 = 新缓存色
			变量 新缓存描边位 : 小数[8]
			状态.缓存描边停靠位 = 新缓存描边位
			变量 新缓存描边色 : 整数[8]
			状态.缓存描边停靠色 = 新缓存描边色
			变量 新缓存画笔 : 小数[5]
			状态.缓存画笔参数 = 新缓存画笔
			变量 新变体轴 : 文本[4]
			状态.变体轴表 = 新变体轴
			变量 新变体值 : 文本[4]
			状态.变体值表 = 新变体值
		结束 如果
	结束 方法

	// 命中则把缓存样式恢复到组件刮擦字段（含停靠表与
	// 画笔参数），调用方跳过整串分段解析。
	方法 描述样式命中(状态 : 描述图层状态, 描述 : 文本) : 逻辑型
		如果 状态.样式缓存有效 == 假 或 状态.样式缓存串 != 描述
				或 状态.样式缓存掩码 != 本对象.描述状态掩码() 则
			返回 假
		结束 如果
		变量 变体轴别名 : 文本[] = 状态.变体轴表
		变量 变体值别名 : 文本[] = 状态.变体值表
		变量 v : 整数 = 0
		循环(v < 状态.变体数)
			如果 本对象.变体值(变体轴别名[v]) != 变体值别名[v] 则
				返回 假
			结束 如果
			v = v + 1
		结束 循环
		描述填充种类 = 状态.缓存填充种类
		描述填充色 = 状态.缓存填充色
		描述轴横 = 状态.缓存轴横
		描述轴纵 = 状态.缓存轴纵
		描述停靠数 = 状态.缓存停靠数
		描述有描边 = 状态.缓存有描边
		描述描边色 = 状态.缓存描边色
		描述描边宽 = 状态.缓存描边宽
		描述径向中心横 = 状态.缓存径向中心横
		描述径向中心纵 = 状态.缓存径向中心纵
		描述径向半径比 = 状态.缓存径向半径比
		描述描边种类 = 状态.缓存描边种类
		描述描边轴横 = 状态.缓存描边轴横
		描述描边轴纵 = 状态.缓存描边轴纵
		描述描边停靠数 = 状态.缓存描边停靠数
		描述描边半径比 = 状态.缓存描边半径比
		描述虚线段 = 状态.缓存虚线段
		描述虚线隙 = 状态.缓存虚线隙
		描述虚线偏 = 状态.缓存虚线偏
		描述端点 = 状态.缓存端点
		描述连接 = 状态.缓存连接
		描述对齐 = 状态.缓存对齐
		描述有阴影 = 状态.缓存有阴影
		描述影横 = 状态.缓存影横
		描述影纵 = 状态.缓存影纵
		描述影模糊 = 状态.缓存影模糊
		描述影色 = 状态.缓存影色
		描述影不透明 = 状态.缓存影不透明
		描述毛玻璃模糊 = 状态.缓存毛玻璃模糊
		描述毛玻璃色 = 状态.缓存毛玻璃色
		描述毛玻璃不透明 = 状态.缓存毛玻璃不透明
		描述不透明 = 状态.缓存不透明
		描述混合模式 = 状态.缓存混合模式
		描述图层可见 = 状态.缓存图层可见
		描述文字色 = 状态.缓存文字色
		描述字号 = 状态.缓存字号
		本对象.描述停靠表确保(状态)
		变量 停靠位别名 : 小数[] = 状态.停靠位
		变量 停靠色别名 : 整数[] = 状态.停靠色
		变量 描边位别名 : 小数[] = 状态.描边停靠位
		变量 描边色别名 : 整数[] = 状态.描边停靠色
		变量 缓存位别名 : 小数[] = 状态.缓存停靠位
		变量 缓存色别名 : 整数[] = 状态.缓存停靠色
		变量 缓存描边位别名 : 小数[] = 状态.缓存描边停靠位
		变量 缓存描边色别名 : 整数[] = 状态.缓存描边停靠色
		变量 k : 整数 = 0
		循环(k < 8)
			停靠位别名[k] = 缓存位别名[k]
			停靠色别名[k] = 缓存色别名[k]
			描边位别名[k] = 缓存描边位别名[k]
			描边色别名[k] = 缓存描边色别名[k]
			k = k + 1
		结束 循环
		变量 缓存画笔别名 : 小数[] = 状态.缓存画笔参数
		变量 b : 整数 = 0
		循环(b < 5)
			描述画笔参数[b] = 缓存画笔别名[b]
			b = b + 1
		结束 循环
		返回 真
	结束 方法

	方法 描述样式存入(状态 : 描述图层状态, 描述 : 文本)
		状态.样式缓存串 = 描述
		状态.样式缓存掩码 = 本对象.描述状态掩码()
		状态.样式缓存有效 = 真
		状态.缓存填充种类 = 描述填充种类
		状态.缓存填充色 = 描述填充色
		状态.缓存轴横 = 描述轴横
		状态.缓存轴纵 = 描述轴纵
		状态.缓存停靠数 = 描述停靠数
		状态.缓存有描边 = 描述有描边
		状态.缓存描边色 = 描述描边色
		状态.缓存描边宽 = 描述描边宽
		状态.缓存径向中心横 = 描述径向中心横
		状态.缓存径向中心纵 = 描述径向中心纵
		状态.缓存径向半径比 = 描述径向半径比
		状态.缓存描边种类 = 描述描边种类
		状态.缓存描边轴横 = 描述描边轴横
		状态.缓存描边轴纵 = 描述描边轴纵
		状态.缓存描边停靠数 = 描述描边停靠数
		状态.缓存描边半径比 = 描述描边半径比
		状态.缓存虚线段 = 描述虚线段
		状态.缓存虚线隙 = 描述虚线隙
		状态.缓存虚线偏 = 描述虚线偏
		状态.缓存端点 = 描述端点
		状态.缓存连接 = 描述连接
		状态.缓存对齐 = 描述对齐
		状态.缓存有阴影 = 描述有阴影
		状态.缓存影横 = 描述影横
		状态.缓存影纵 = 描述影纵
		状态.缓存影模糊 = 描述影模糊
		状态.缓存影色 = 描述影色
		状态.缓存影不透明 = 描述影不透明
		状态.缓存毛玻璃模糊 = 描述毛玻璃模糊
		状态.缓存毛玻璃色 = 描述毛玻璃色
		状态.缓存毛玻璃不透明 = 描述毛玻璃不透明
		状态.缓存不透明 = 描述不透明
		状态.缓存混合模式 = 描述混合模式
		状态.缓存图层可见 = 描述图层可见
		状态.缓存文字色 = 描述文字色
		状态.缓存字号 = 描述字号
		本对象.描述停靠表确保(状态)
		变量 停靠位别名2 : 小数[] = 状态.停靠位
		变量 停靠色别名2 : 整数[] = 状态.停靠色
		变量 描边位别名2 : 小数[] = 状态.描边停靠位
		变量 描边色别名2 : 整数[] = 状态.描边停靠色
		变量 缓存位别名2 : 小数[] = 状态.缓存停靠位
		变量 缓存色别名2 : 整数[] = 状态.缓存停靠色
		变量 缓存描边位别名2 : 小数[] = 状态.缓存描边停靠位
		变量 缓存描边色别名2 : 整数[] = 状态.缓存描边停靠色
		变量 k : 整数 = 0
		循环(k < 8)
			缓存位别名2[k] = 停靠位别名2[k]
			缓存色别名2[k] = 停靠色别名2[k]
			缓存描边位别名2[k] = 描边位别名2[k]
			缓存描边色别名2[k] = 描边色别名2[k]
			k = k + 1
		结束 循环
		变量 缓存画笔别名2 : 小数[] = 状态.缓存画笔参数
		变量 b : 整数 = 0
		循环(b < 5)
			缓存画笔别名2[b] = 描述画笔参数[b]
			b = b + 1
		结束 循环
		// 提取变体条件轴（块首 v<轴>=<值>:），命中比对用
		状态.变体数 = 0
		变量 变体轴别名2 : 文本[] = 状态.变体轴表
		变量 变体值别名2 : 文本[] = 状态.变体值表
		变量 块表 : 文本[32]
		变量 块数 : 整数 = 描述工具.分段(描述, 124, 块表, 32)
		变量 i : 整数 = 1
		循环(i < 块数 且 状态.变体数 < 4)
			变量 块 : 文本 = 块表[i]
			如果 文本取字节(块, 0) == 118 则
				变量 等位 : 整数 = 1
				循环(文本取字节(块, 等位) != 61
						且 文本取字节(块, 等位) != 0)
					等位 = 等位 + 1
				结束 循环
				变量 轴名 : 文本 = 描述工具.反转义(
					文本截取(块, 1, 等位 - 1))
				变体轴别名2[状态.变体数] = 轴名
				变体值别名2[状态.变体数] = 本对象.变体值(轴名)
				状态.变体数 = 状态.变体数 + 1
			结束 如果
			i = i + 1
		结束 循环
	结束 方法

	方法 取文本缓存状态(描述 : 文本) : 描述图层状态
		变量 空槽 : 整数 = -1
		变量 i : 整数 = 0
		循环(i < 16)
			如果 文本缓存表[i] == 空 则
				如果 空槽 < 0 则
					空槽 = i
				结束 如果
			否则 文本缓存表[i].样式缓存有效
					且 文本缓存表[i].样式缓存串 == 描述
				返回 文本缓存表[i]
			结束 如果
			i = i + 1
		结束 循环
		如果 空槽 < 0 则
			空槽 = 0
		结束 如果
		如果 文本缓存表[空槽] == 空 则
			文本缓存表[空槽] = 创建 描述图层状态
		结束 如果
		返回 文本缓存表[空槽]
	结束 方法

	// 动画不透明度（覆盖序最后）：种类,始,终,缓动4点。
	// 参数按串缓存，每帧只按进度求值。
	方法 描述动画不透明(状态 : 描述图层状态, 串 : 文本)
		如果 状态.动画缓存有效 == 假 或 状态.动画缓存串 != 串 则
			变量 值表 : 文本[8]
			变量 值数 : 整数 = 描述工具.分段(串, 44, 值表, 8)
			状态.动画缓存种类 = 描述工具.解析整数(值表[0])
			如果 状态.动画缓存种类 != 0 则
				如果 状态.动画缓存有效 == 假 则
					变量 新动画缓动 : 小数[4]
					状态.动画缓存缓动 = 新动画缓动
				结束 如果
				状态.动画缓存始 = 描述工具.解析数(值表[1])
				状态.动画缓存终 = 描述工具.解析数(值表[2])
				变量 动画缓动别名 : 小数[] = 状态.动画缓存缓动
				动画缓动别名[0] = 描述工具.解析数(值表[3])
				动画缓动别名[1] = 描述工具.解析数(值表[4])
				动画缓动别名[2] = 描述工具.解析数(值表[5])
				动画缓动别名[3] = 描述工具.解析数(值表[6])
			结束 如果
			状态.动画缓存串 = 串
			状态.动画缓存有效 = 真
		结束 如果
		如果 状态.动画缓存种类 == 0 则
			返回()
		结束 如果
		变量 进度源 : 小数 = 出现进度
		如果 状态.动画缓存种类 == 2 则
			进度源 = 绑定进度
		结束 如果
		变量 动画缓动读 : 小数[] = 状态.动画缓存缓动
		变量 进度 : 小数 = 本对象.贝塞尔缓动(进度源,
			动画缓动读[0], 动画缓动读[1],
			动画缓动读[2], 动画缓动读[3])
		描述不透明 = 描述不透明 * (状态.动画缓存始
			+ (状态.动画缓存终 - 状态.动画缓存始) * 进度)
	结束 方法

	方法 描述应用全部块(块表 : 文本[], 起 : 整数, 数 : 整数,
			状态 : 描述图层状态)
		变量 i : 整数 = 起
		循环(i < 数)
			本对象.描述应用块(块表[i], 状态)
			i = i + 1
		结束 循环
	结束 方法

	// 路径图层绘制：描述 P;动画|块|块（刷新由生成物先行）。
	方法 描述绘制路径(画布 : 绘制画布, 序 : 整数, 描述 : 文本)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 本对象.描述样式命中(状态, 描述) == 假 则
			变量 块表 : 文本[32]
			变量 块数 : 整数 = 描述工具.分段(描述, 124, 块表, 32)
			变量 头表 : 文本[4]
			变量 头数 : 整数 = 描述工具.分段(块表[0], 59, 头表, 4)
			本对象.描述样式重置()
			本对象.描述应用全部块(块表, 1, 块数, 状态)
			状态.缓存动画串 = 头表[1]
			本对象.描述样式存入(状态, 描述)
		结束 如果
		本对象.描述动画不透明(状态, 状态.缓存动画串)
		如果 描述图层可见 == 假 则
			返回()
		结束 如果
		变量 横比 : 小数 = 实际宽度 / 本对象.设计宽度()
		变量 纵比 : 小数 = 实际高度 / 本对象.设计高度()
		如果 描述有阴影 则
			画布.阴影多边形(状态.当前表, 状态.点数,
				描述影横 * 横比, 描述影纵 * 纵比,
				描述影模糊 * 横比, 描述影色,
				描述影不透明 * 描述不透明)
		结束 如果
		// 阴影已在 normal 下绘制；毛玻璃 backdrop 不混合，
		// 其余填充与描边在图层混合模式下绘制，绘后复位。
		如果 描述填充种类 != 3 则
			画布.设置混合模式(描述混合模式)
		结束 如果
		如果 描述填充种类 == 3 则
			画布.毛玻璃多边形(状态.当前表, 状态.点数,
				描述毛玻璃模糊 * 横比, 描述毛玻璃色,
				描述毛玻璃不透明 * 描述不透明)
		否则 描述填充种类 == 4
			画布.填充径向渐变多边形(状态.当前表, 状态.点数,
				描述径向中心横, 描述径向中心纵, 描述径向半径比,
				状态.停靠位, 状态.停靠色, 描述停靠数, 描述不透明)
		否则 描述填充种类 == 2
			画布.填充渐变多边形(状态.当前表, 状态.点数,
				描述轴横, 描述轴纵, 状态.停靠位, 状态.停靠色,
				描述停靠数, 描述不透明)
		否则 描述填充种类 == 1
			画布.填充多边形(状态.当前表, 状态.点数,
				描述填充色, 描述不透明)
		结束 如果
		如果 描述填充种类 == 3 且 描述有描边 则
			画布.设置混合模式(描述混合模式)
		结束 如果
		如果 描述有描边 则
			画布.设置描边样式(描述虚线段, 描述虚线隙, 描述虚线偏,
				描述端点, 描述连接, 描述对齐)
			如果 描述描边种类 == 2 则
				画布.描边渐变多边形(状态.当前表, 状态.点数, 2,
					描述描边轴横, 描述描边轴纵, 0.5,
					状态.描边停靠位, 状态.描边停靠色,
					描述描边停靠数, 描述不透明, 描述描边宽)
			否则 描述描边种类 == 3
				画布.描边渐变多边形(状态.当前表, 状态.点数, 3,
					描述描边轴横, 描述描边轴纵, 描述描边半径比,
					状态.描边停靠位, 状态.描边停靠色,
					描述描边停靠数, 描述不透明, 描述描边宽)
			否则
				画布.描边多边形(状态.当前表, 状态.点数,
					描述描边色, 描述不透明, 描述描边宽)
			结束 如果
			画布.复位描边样式()
		结束 如果
		画布.设置混合模式(0)
	结束 方法

	// 文本图层绘制：描述 T;矩形;横约束;纵约束;
	// 粗体,居中,字距,编辑标志;动画|块|块。绑移为位置
	// 绑定偏移（生成物按属性算好传入，无绑定为 0）。
	方法 描述绘制文本(画布 : 绘制画布, 内容 : 文本, 描述 : 文本,
			绑横移 : 小数, 绑纵移 : 小数)
		变量 状态 : 描述图层状态 = 本对象.取文本缓存状态(描述)
		如果 本对象.描述样式命中(状态, 描述) == 假 则
			变量 块表 : 文本[32]
			变量 块数 : 整数 = 描述工具.分段(描述, 124, 块表, 32)
			变量 头表 : 文本[8]
			变量 头数 : 整数 = 描述工具.分段(块表[0], 59, 头表, 8)
			本对象.描述样式重置()
			本对象.描述应用全部块(块表, 1, 块数, 状态)
			状态.缓存动画串 = 头表[5]
			变量 矩形表 : 文本[4]
			变量 矩形数 : 整数 = 描述工具.分段(头表[1], 44, 矩形表, 4)
			如果 状态.样式缓存有效 == 假 则
				变量 新文矩形 : 小数[4]
				状态.缓存文矩形 = 新文矩形
				变量 新缓存横约束 : 小数[3]
				状态.缓存横约束 = 新缓存横约束
				变量 新缓存纵约束 : 小数[3]
				状态.缓存纵约束 = 新缓存纵约束
			结束 如果
			变量 文矩形别名 : 小数[] = 状态.缓存文矩形
			文矩形别名[0] = 描述工具.解析数(矩形表[0])
			文矩形别名[1] = 描述工具.解析数(矩形表[1])
			文矩形别名[2] = 描述工具.解析数(矩形表[2])
			文矩形别名[3] = 描述工具.解析数(矩形表[3])
			本对象.描述解析约束(头表[2], 状态.缓存横约束)
			本对象.描述解析约束(头表[3], 状态.缓存纵约束)
			变量 标志表 : 文本[4]
			变量 标志数 : 整数 = 描述工具.分段(头表[4], 44, 标志表, 4)
			状态.缓存粗体 = 描述工具.解析整数(标志表[0]) == 1
			状态.缓存居中 = 描述工具.解析整数(标志表[1]) == 1
			状态.缓存字距 = 描述工具.解析数(标志表[2])
			状态.缓存编辑标志 = 描述工具.解析整数(标志表[3])
			本对象.描述样式存入(状态, 描述)
		结束 如果
		本对象.描述动画不透明(状态, 状态.缓存动画串)
		如果 描述图层可见 == 假 则
			返回()
		结束 如果
		变量 横约束 : 小数[] = 状态.缓存横约束
		变量 纵约束 : 小数[] = 状态.缓存纵约束
		变量 设计宽 : 小数 = 本对象.设计宽度()
		变量 设计高 : 小数 = 本对象.设计高度()
		变量 文矩形读 : 小数[] = 状态.缓存文矩形
		变量 入横 : 小数 = 文矩形读[0]
		变量 文左 : 小数 = 本对象.描述映射(入横,
			(横约束[0] : 整数), 横约束[1], 横约束[2],
			设计宽, 实际宽度) + 绑横移
		入横 = 入横 + 文矩形读[2]
		变量 文右 : 小数 = 本对象.描述映射(入横,
			(横约束[0] : 整数), 横约束[1], 横约束[2],
			设计宽, 实际宽度) + 绑横移
		变量 入纵 : 小数 = 文矩形读[1]
		变量 文上 : 小数 = 本对象.描述映射(入纵,
			(纵约束[0] : 整数), 纵约束[1], 纵约束[2],
			设计高, 实际高度) + 绑纵移
		入纵 = 入纵 + 文矩形读[3]
		变量 文下 : 小数 = 本对象.描述映射(入纵,
			(纵约束[0] : 整数), 纵约束[1], 纵约束[2],
			设计高, 实际高度) + 绑纵移
		画布.设置混合模式(描述混合模式)
		如果 状态.缓存编辑标志 > 0 则
			如果 状态.缓存编辑标志 == 2 且 本对象.编辑占位显示() 则
				描述文字色 = 本对象.令牌色([[placeholder]])
			结束 如果
			本对象.绘制编辑文本(画布, 左 + 文左, 上 + 文上,
				文右 - 文左, 文下 - 文上, 描述文字色,
				描述不透明, 状态.缓存粗体, 状态.缓存字距)
		否则
			画布.画文字(左 + 文左, 上 + 文上, 文右 - 文左,
				文下 - 文上, 内容, 描述字号, 描述文字色,
				描述不透明, 状态.缓存粗体, 状态.缓存居中,
				状态.缓存字距)
		结束 如果
		画布.设置混合模式(0)
	结束 方法
__BRUSH_HIT__结束 类

// 根容器：纵向堆叠居中（基类默认排布），背景令牌色
// 由生成子类覆写 取背景色。
@设计器元数据(分组=[[绘制]], 说明=[[绘制根容器]], 容器=真)
类 绘制根布局 : 绘制组件基类
	@虚拟方法
	方法 取背景色() : 整数
		返回 0
	结束 方法
	方法 绘制内容(画布 : 绘制画布)
		变量 背景 : 整数 = 本对象.取背景色()
		如果 背景 != 0 则
			画布.填充背景(背景)
		结束 如果
	结束 方法
结束 类

@附加清单([[<supports-screens android:anyDensity="true" android:smallScreens="true" android:normalScreens="true" android:largeScreens="true" android:xlargeScreens="true"/>]], 节点="manifest")
@原生表面
类 绘制窗口 : 窗口
	@静态
	变量 当前窗口 : 绘制窗口?
	变量 根组件 : 绘制组件基类?
	变量 宿主画板 : 画板?
	变量 安卓画布 : 绘制安卓画布?
	变量 光栅 : 绘制光栅画布?
	变量 密度 : 小数 = 1.0
	变量 深色 : 逻辑型 = 假
	变量 表面宽 : 整数 = 0
	变量 表面高 : 整数 = 0
	变量 内容左 : 整数 = 0
	变量 内容上 : 整数 = 0
	变量 内容右 : 整数 = 0
	变量 内容下 : 整数 = 0
	变量 表面有效 : 逻辑型 = 假
	变量 按下组件 : 绘制组件基类?
	变量 动画表 : 绘制组件基类[16]
	变量 动画已过 : 整数[16]
	变量 动画时长 : 整数[16]
	变量 动画种类 : 整数[16]
	变量 动画起值 : 小数[16]
	变量 动画止值 : 小数[16]
	变量 动画数 : 整数 = 0
	变量 上帧毫秒 : 整数 = 0
	变量 帧已排 : 逻辑型 = 假
	变量 原生脏 : 逻辑型 = 假
	变量 原生绘制中 : 逻辑型 = 假
	变量 时钟毫秒 : 整数 = 0
	变量 长按组件 : 绘制组件基类?
	变量 浮层表 : 绘制组件基类[8]
	变量 浮层数 : 整数 = 0
	变量 焦点组件 : 绘制组件基类?
	变量 焦点表 : 绘制组件基类[64]
	变量 焦点表数 : 整数 = 0
	变量 修饰键已按下 : 逻辑型 = 假
	变量 最近焦点播报 : 文本 = [[]]
	变量 键盘已请求 : 逻辑型 = 假
	变量 键盘高 : 小数 = 0.0
	变量 系统边距表 : 小数[12]
	变量 根平移量 : 小数 = 0.0
	变量 根滚动偏移 : 小数 = 0.0
	变量 根滚动最大 : 小数 = 0.0
	变量 根滚动接管 : 逻辑型 = 假
	变量 根滚动起横 : 小数 = 0.0
	变量 根滚动起纵 : 小数 = 0.0
	变量 根滚动起偏移 : 小数 = 0.0
	变量 排布左 : 小数 = 0.0
	变量 排布上 : 小数 = 0.0
	变量 排布宽 : 小数 = 0.0
	变量 排布高 : 小数 = 0.0

	@静态
	方法 当前深色() : 逻辑型
		如果 当前窗口 == 空 则
			返回 假
		结束 如果
		变量 窗口引用 : 绘制窗口 = 当前窗口
		返回 窗口引用.深色
	结束 方法

	@静态
	方法 请求刷新静态()
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.请求刷新显示()
		结束 如果
	结束 方法

	@静态
	方法 登记动画静态(组件 : 绘制组件基类, 时长 : 整数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.登记动画(组件, 时长)
		结束 如果
	结束 方法

	@静态
	方法 登记绑定动画静态(组件 : 绘制组件基类, 时长 : 整数, 起值 : 小数, 止值 : 小数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.登记绑定动画(组件, 时长, 起值, 止值)
		结束 如果
	结束 方法

	@静态
	方法 当前时钟静态() : 整数
		如果 当前窗口 == 空 则
			返回 0
		结束 如果
		变量 窗口引用 : 绘制窗口 = 当前窗口
		返回 窗口引用.时钟毫秒
	结束 方法

	@静态
	方法 登记长按静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.长按组件 = 组件
			窗口引用.踢动画帧()
		结束 如果
	结束 方法

	@静态
	方法 设置焦点静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.设置焦点(组件)
		结束 如果
	结束 方法

	@静态
	方法 焦点移动静态(方向 : 整数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.焦点移动(方向)
		结束 如果
	结束 方法

	// 宿主/IME view 按键转发入口：修饰 1=Shift 按下，
	// 码点为 unicode（Ctrl 组合 1/3/24/22/26/25 在内）。
	// 返回是否消费，未消费走平台默认（返回退出等默认
	// 事件不砍）。
	@静态
	方法 静态按键(键码 : 整数, 码点 : 整数, 修饰 : 整数) : 逻辑型
		如果 当前窗口 == 空 则
			返回 假
		结束 如果
		变量 窗口引用 : 绘制窗口 = 当前窗口
		返回 窗口引用.处理按键(键码, 码点, 修饰)
	结束 方法

__EDIT_WINDOW_A__

	// 边距种类 1状态栏/2导航栏/3挖孔，四边 px。
	@静态
	方法 静态边距(种类 : 整数, 左px : 整数, 上px : 整数, 右px : 整数, 下px : 整数, 密度值 : 小数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理边距(种类, 左px, 上px, 右px, 下px, 密度值)
		结束 如果
	结束 方法

	@静态
	方法 静态配置变化()
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理配置变化()
		结束 如果
	结束 方法

	@静态
	方法 静态绘制(画布 : 画布对象)
		绘制平台.清除待刷新()
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.安卓绘制(画布)
		结束 如果
	结束 方法

	@静态
	方法 静态触摸(动作 : 整数, 横px : 小数, 纵px : 小数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理宿主触摸(动作, 横px, 纵px)
		结束 如果
	结束 方法

__EDIT_WINDOW_B__

	@静态
	方法 选择组互斥静态(组 : 文本, 本组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.选择组互斥(组, 本组件)
		结束 如果
	结束 方法

	@静态
	方法 登记浮层静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.登记浮层(组件)
		结束 如果
	结束 方法

	@静态
	方法 注销浮层静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.注销浮层(组件)
		结束 如果
	结束 方法

	方法 设置焦点(组件 : 绘制组件基类)
		如果 焦点组件 == 组件 则
			如果 组件 != 空 且 组件.编辑启用 且 组件.编辑只读 == 假 且 (组件.浮层启用 == 假 或 组件.浮层打开) 则
				键盘已请求 = 真
				本对象.同步编辑器镜像(组件)
				绘制平台.显示输入法(真)
			结束 如果
			返回()
		结束 如果
		如果 焦点组件 != 空 则
			变量 旧 : 绘制组件基类 = 焦点组件
			旧.结束组词()
			旧.聚焦 = 假
		结束 如果
		焦点组件 = 组件
		如果 组件 != 空 则
			组件.聚焦 = 真
			最近焦点播报 = 组件.语义播报()
			如果 宿主画板 != 空 则
				绘制平台.无障碍播报(宿主画板, 最近焦点播报)
			结束 如果
		结束 如果
		如果 组件 != 空 且 组件.编辑启用 且 组件.编辑只读 == 假 且 (组件.浮层启用 == 假 或 组件.浮层打开) 则
			键盘已请求 = 真
			本对象.同步编辑器镜像(组件)
			绘制平台.显示输入法(真)
		否则 键盘已请求 == 真
			键盘已请求 = 假
			绘制平台.显示输入法(假)
		结束 如果
		请求刷新显示()
	结束 方法

__EDIT_WINDOW_C__

	方法 处理边距(种类 : 整数, 左px : 整数, 上px : 整数, 右px : 整数, 下px : 整数, 密度值 : 小数)
		如果 种类 < 1 或 种类 > 3 或 密度值 <= 0.0 则
			返回()
		结束 如果
		变量 基 : 整数 = (种类 - 1) * 4
		系统边距表[基] = (左px : 小数) / 密度值
		系统边距表[基 + 1] = (上px : 小数) / 密度值
		系统边距表[基 + 2] = (右px : 小数) / 密度值
		系统边距表[基 + 3] = (下px : 小数) / 密度值
		请求刷新显示()
	结束 方法

	方法 处理配置变化()
		如果 宿主画板 != 空 则
			深色 = 本对象.计算深色(绘制平台.取深色(宿主画板))
			密度 = 绘制平台.取密度(宿主画板)
		结束 如果
		请求刷新显示()
	结束 方法

	// darkMode follow/light/dark（根声明 0/1/2）。
	方法 计算深色(系统深色 : 逻辑型) : 逻辑型
		如果 根组件 != 空 则
			变量 根 : 绘制组件基类 = 根组件
			如果 根.深色模式() == 1 则
				返回 假
			结束 如果
			如果 根.深色模式() == 2 则
				返回 真
			结束 如果
		结束 如果
		返回 系统深色
	结束 方法

	// 根排布矩形：声明 insets 与系统边距取大（安卓
	// 载体；原生内容矩形已含系统边距，只用声明值），
	// 键盘避让 resize 扣根高 / pan 上移保焦点可见 /
	// none 不动。结果落 排布左/上/宽/高。
	方法 应用根排布(宽dp : 小数, 高dp : 小数)
		排布左 = 0.0
		排布上 = 0.0
		排布宽 = 宽dp
		排布高 = 高dp
		如果 根组件 == 空 则
			返回()
		结束 如果
		变量 根 : 绘制组件基类 = 根组件
		变量 边左 : 小数 = 根.声明边距左()
		变量 边上 : 小数 = 根.声明边距上()
		变量 边右 : 小数 = 根.声明边距右()
		变量 边下 : 小数 = 根.声明边距下()
		如果 原生表面是否启用() == 假 则
			变量 i : 整数 = 0
			循环(i < 3)
				如果 系统边距表[i * 4] > 边左 则
					边左 = 系统边距表[i * 4]
				结束 如果
				如果 系统边距表[i * 4 + 1] > 边上 则
					边上 = 系统边距表[i * 4 + 1]
				结束 如果
				如果 系统边距表[i * 4 + 2] > 边右 则
					边右 = 系统边距表[i * 4 + 2]
				结束 如果
				如果 系统边距表[i * 4 + 3] > 边下 则
					边下 = 系统边距表[i * 4 + 3]
				结束 如果
				i = i + 1
			结束 循环
		结束 如果
		排布左 = 边左
		排布上 = 边上
		排布宽 = 宽dp - 边左 - 边右
		排布高 = 高dp - 边上 - 边下
		// 根滚动：内容高于视口时纵向拖动滚动（样本 13 组件
		// 约 1702dp > 视口，下半不可达根因——根容器此前无
		// scroll 接线，只有键盘避让平移）。
		根滚动最大 = 根.内容总高() - 排布高
		如果 根滚动最大 < 0.0 则
			根滚动最大 = 0.0
		结束 如果
		如果 根滚动偏移 > 根滚动最大 则
			根滚动偏移 = 根滚动最大
		结束 如果
		如果 根滚动偏移 < 0.0 则
			根滚动偏移 = 0.0
		结束 如果
		排布上 = 排布上 - 根滚动偏移
		如果 键盘高 > 0.0 则
			如果 根.避让模式() == 0 则
				排布高 = 排布高 - 键盘高
			否则 根.避让模式() == 1
				排布上 = 排布上 - 根平移量
			结束 如果
		结束 如果
		如果 排布宽 < 0.0 则
			排布宽 = 0.0
		结束 如果
		如果 排布高 < 0.0 则
			排布高 = 0.0
		结束 如果
	结束 方法

	// pan 模式排布后校正：焦点底边被键盘遮挡则上移
	// （一帧滞后，变化才刷新防循环）。
	方法 校正根平移()
		如果 根组件 == 空 或 键盘高 <= 0.0 或 焦点组件 == 空 则
			返回()
		结束 如果
		变量 根 : 绘制组件基类 = 根组件
		如果 根.避让模式() != 1 则
			返回()
		结束 如果
		变量 当前焦点 : 绘制组件基类 = 焦点组件
		变量 可见底 : 小数 = 排布上 + 根平移量 + 排布高 - 键盘高
		变量 焦点底 : 小数 = 当前焦点.上 + 当前焦点.实际高度
		变量 新平移 : 小数 = 根平移量
		如果 焦点底 > 可见底 则
			新平移 = 根平移量 + (焦点底 - 可见底)
		结束 如果
		如果 新平移 > 键盘高 则
			新平移 = 键盘高
		结束 如果
		如果 新平移 < 0.0 则
			新平移 = 0.0
		结束 如果
		如果 新平移 != 根平移量 则
			根平移量 = 新平移
			请求刷新显示()
		结束 如果
	结束 方法

	方法 收集焦点(组件 : 绘制组件基类)
		组件.确保行为配置()
		如果 组件.可聚焦 且 组件.可见 且 组件.可用 且 焦点表数 < 64 则
			焦点表[焦点表数] = 组件
			焦点表数 = 焦点表数 + 1
		结束 如果
		变量 i : 整数 = 0
		循环(i < 组件.取子组件数量())
			本对象.收集焦点(组件.取子组件(i))
			i = i + 1
		结束 循环
	结束 方法

	// 焦点遍历：树序收集可聚焦，按生成焦点序号稳定排序，环绕移动。
	方法 焦点移动(方向 : 整数)
		如果 根组件 == 空 则
			返回()
		结束 如果
		焦点表数 = 0
		变量 陷阱组件 : 绘制组件基类?
		如果 浮层数 > 0 则
			变量 顶层 : 绘制组件基类 = 浮层表[浮层数 - 1]
			如果 顶层.浮层模态 且 顶层.浮层焦点陷阱 则
				陷阱组件 = 顶层
			结束 如果
		结束 如果
		如果 陷阱组件 != 空 则
			变量 陷阱引用 : 绘制组件基类 = 陷阱组件
			本对象.收集焦点(陷阱引用)
		否则
			本对象.收集焦点(根组件)
		结束 如果
		如果 焦点表数 == 0 则
			返回()
		结束 如果
		变量 a : 整数 = 1
		循环(a < 焦点表数)
			变量 待插 : 绘制组件基类 = 焦点表[a]
			变量 b : 整数 = a - 1
			循环(b >= 0 且 焦点表[b].焦点序号 > 待插.焦点序号)
				焦点表[b + 1] = 焦点表[b]
				b = b - 1
			结束 循环
			焦点表[b + 1] = 待插
			a = a + 1
		结束 循环
		变量 当前位 : 整数 = -1
		变量 i : 整数 = 0
		循环(i < 焦点表数)
			如果 焦点表[i] == 焦点组件 则
				当前位 = i
			结束 如果
			i = i + 1
		结束 循环
		变量 下一位 : 整数 = 当前位 + 方向
		如果 下一位 >= 焦点表数 则
			下一位 = 0
		结束 如果
		如果 下一位 < 0 则
			下一位 = 焦点表数 - 1
		结束 如果
		本对象.设置焦点(焦点表[下一位])
	结束 方法

	方法 选择组遍历(组件 : 绘制组件基类, 组 : 文本, 本组件 : 绘制组件基类)
		组件.确保行为配置()
		如果 组件 != 本组件 且 组件.选择模式 == 2 且 组件.选择组 == 组 则
			组件.设置选中静默(假)
		结束 如果
		变量 i : 整数 = 0
		循环(i < 组件.取子组件数量())
			本对象.选择组遍历(组件.取子组件(i), 组, 本组件)
			i = i + 1
		结束 循环
	结束 方法

	方法 选择组互斥(组 : 文本, 本组件 : 绘制组件基类)
		如果 根组件 != 空 且 组 != [[]] 则
			本对象.选择组遍历(根组件, 组, 本组件)
		结束 如果
	结束 方法

	方法 登记浮层(组件 : 绘制组件基类)
		变量 i : 整数 = 0
		循环(i < 浮层数)
			如果 浮层表[i] == 组件 则
				返回()
			结束 如果
			i = i + 1
		结束 循环
		如果 浮层数 < 8 则
			浮层表[浮层数] = 组件
			浮层数 = 浮层数 + 1
		结束 如果
	结束 方法

	方法 注销浮层(组件 : 绘制组件基类)
		如果 焦点组件 == 组件 且 组件.编辑启用 且 键盘已请求 则
			键盘已请求 = 假
			绘制平台.显示输入法(假)
		结束 如果
		变量 i : 整数 = 0
		循环(i < 浮层数)
			如果 浮层表[i] == 组件 则
				变量 j : 整数 = i
				循环(j < 浮层数 - 1)
					浮层表[j] = 浮层表[j + 1]
					j = j + 1
				结束 循环
				浮层数 = 浮层数 - 1
				返回()
			结束 如果
			i = i + 1
		结束 循环
	结束 方法

	方法 关闭顶层浮层() : 逻辑型
		如果 浮层数 <= 0 则
			返回 假
		结束 如果
		变量 顶层 : 绘制组件基类 = 浮层表[浮层数 - 1]
		如果 顶层.浮层返回关闭 == 假 则
			返回 假
		结束 如果
		顶层.关闭浮层()
		返回 真
	结束 方法

	// 窗口按键分发（双载体同口径，键码 Android KeyEvent）：
	// 返回(4)/Escape(111) 有浮层先关顶层（dismissOnBack
	// 关的浮层不消费）、无浮层未消费走平台默认退出；
	// Tab(61)/Shift-Tab 按焦点序号环绕；方向键先给焦点
	// 组件（滑杆调值/滚动），未消费再移焦点；Enter/Space
	// 给焦点组件激活。Shift(59/60) 只记修饰（原生载体
	// 无 meta 通道，靠 Shift 按下事件先行；安卓窗口另有
	// meta 修饰参数）。返回是否消费。
	方法 处理按键(键码 : 整数, 码点 : 整数, 修饰 : 整数) : 逻辑型
		如果 键码 == 59 或 键码 == 60 则
			修饰键已按下 = 真
			返回 真
		结束 如果
		如果 键码 == 4 或 键码 == 111 则
			修饰键已按下 = 假
			如果 键盘高 > 0.0 则
				键盘已请求 = 假
				绘制平台.显示输入法(假)
				请求刷新显示()
				返回 真
			结束 如果
			变量 已关 : 逻辑型 = 本对象.关闭顶层浮层()
			如果 已关 则
				请求刷新显示()
			结束 如果
			返回 已关
		结束 如果
		如果 键码 == 61 则
			变量 方向 : 整数 = 1
			如果 修饰 == 1 或 修饰键已按下 则
				方向 = -1
			结束 如果
			修饰键已按下 = 假
			本对象.焦点移动(方向)
			返回 焦点组件 != 空
		结束 如果
		修饰键已按下 = 假
		如果 焦点组件 != 空 则
			变量 当前焦点 : 绘制组件基类 = 焦点组件
			如果 当前焦点.处理按键(键码, 码点, 修饰) 则
				请求刷新显示()
				返回 真
			结束 如果
		结束 如果
		如果 键码 == 22 或 键码 == 20 则
			本对象.焦点移动(1)
			返回 焦点组件 != 空
		结束 如果
		如果 键码 == 21 或 键码 == 19 则
			本对象.焦点移动(-1)
			返回 焦点组件 != 空
		结束 如果
		返回 假
	结束 方法

	// 默认事件形态保留：编译器只派发入口窗口类上定义
	// 的处理器，中间基类 绘制窗口 的这两方法不被派发
	// （P2 真机 FAIL 根因之一），真接线走宿主 View
	// OnKeyListener（安卓窗口）与 原生按键（原生窗口）。
	// 若编译器将来派发继承处理器，dispatchKeyEvent 先行
	// 消费，宿主监听不再收到，不双发。
	方法 返回键被按下()
		如果 本对象.关闭顶层浮层() 则
			返回()
		结束 如果
		@code
		super.onBackPressed();
		@end
	结束 方法

	方法 按下某键(键代码 : 整数) : 逻辑型
		返回 本对象.处理按键(键代码, 0, 0)
	结束 方法

	方法 设置根布局(根 : 绘制组件基类)
		根组件 = 根
		当前窗口 = 本对象
		如果 原生表面是否启用() 则
			光栅 = 创建 绘制光栅画布
			原生表面登记()
			深色 = 本对象.计算深色(原生表面深色())
			密度 = 原生表面密度()
			如果 密度 <= 0.0 则
				密度 = 1.0
			结束 如果
		否则
			安卓画布 = 创建 绘制安卓画布
			宿主画板 = 创建 画板
			订阅事件 宿主画板
			宿主画板.支持触摸 = 真
			绘制平台.安装宿主(宿主画板)
			密度 = 绘制平台.取密度(宿主画板)
			如果 密度 <= 0.0 则
				密度 = 1.0
			结束 如果
			深色 = 本对象.计算深色(绘制平台.取深色(宿主画板))
		结束 如果
		请求刷新显示()
	结束 方法

	// 合并刷新：原生载体原每次请求同步整帧光栅（多
	// setter 事件/滚动 MOVE 逐次全量），改脏标记+帧
	// 回调合并，一帧最多光栅一次（同安卓 postInvalidate
	// 口径）；表面变化仍直绘首帧。
	方法 请求刷新显示()
		如果 原生表面是否启用() 则
			如果 表面有效 则
				原生脏 = 真
				踢动画帧()
			结束 如果
		否则 宿主画板 != 空
			绘制平台.刷新宿主()
		结束 如果
	结束 方法

	方法 登记动画(组件 : 绘制组件基类, 时长 : 整数)
		本对象.登记进度动画(组件, 时长, 0, 0.0, 1.0)
	结束 方法

	方法 登记绑定动画(组件 : 绘制组件基类, 时长 : 整数, 起值 : 小数, 止值 : 小数)
		本对象.登记进度动画(组件, 时长, 1, 起值, 止值)
	结束 方法

	方法 登记进度动画(组件 : 绘制组件基类, 时长 : 整数, 种类 : 整数, 起值 : 小数, 止值 : 小数)
		变量 i : 整数 = 0
		循环(i < 动画数)
			如果 动画表[i] == 组件 且 动画种类[i] == 种类 则
				动画已过[i] = 0
				动画时长[i] = 时长
				动画起值[i] = 起值
				动画止值[i] = 止值
				踢动画帧()
				返回()
			结束 如果
			i = i + 1
		结束 循环
		如果 动画数 < 16 则
			动画表[动画数] = 组件
			动画已过[动画数] = 0
			动画时长[动画数] = 时长
			动画种类[动画数] = 种类
			动画起值[动画数] = 起值
			动画止值[动画数] = 止值
			动画数 = 动画数 + 1
		结束 如果
		踢动画帧()
	结束 方法

	方法 踢动画帧()
		如果 帧已排 则
			返回()
		结束 如果
		帧已排 = 真
		如果 原生表面是否启用() 则
			上帧毫秒 = 绘制平台.取毫秒()
			原生请求帧()
		否则 宿主画板 != 空
			上帧毫秒 = 绘制平台.取毫秒()
			绘制平台.延迟帧(宿主画板)
		结束 如果
	结束 方法

	@静态
	方法 静态动画帧()
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.动画步进安卓()
		结束 如果
	结束 方法

	方法 动画步进安卓()
		帧已排 = 假
		变量 现在 : 整数 = 绘制平台.取毫秒()
		变量 间隔 : 整数 = 现在 - 上帧毫秒
		上帧毫秒 = 现在
		如果 间隔 < 0 则
			间隔 = 16
		结束 如果
		如果 间隔 > 1000 则
			间隔 = 1000
		结束 如果
		动画步进(间隔)
	结束 方法

	方法 动画步进(间隔 : 整数)
		时钟毫秒 = 时钟毫秒 + 间隔
		如果 长按组件 != 空 则
			变量 待检 : 绘制组件基类 = 长按组件
			如果 待检.触摸中 == 假 或 待检.已拖动 或 待检.长按已触发 则
				长按组件 = 空
			否则 时钟毫秒 - 待检.按下时钟 >= 待检.长按毫秒
				长按组件 = 空
				待检.长按到期()
			结束 如果
		结束 如果
		变量 i : 整数 = 0
		循环(i < 动画数)
			动画已过[i] = 动画已过[i] + 间隔
			变量 组件 : 绘制组件基类 = 动画表[i]
			变量 完成 : 逻辑型 = 动画已过[i] >= 动画时长[i]
			变量 比例 : 小数 = 1.0
			如果 完成 == 假 且 动画时长[i] > 0 则
				比例 = (动画已过[i] : 小数) / (动画时长[i] : 小数)
			结束 如果
			变量 值 : 小数 = 动画起值[i] + (动画止值[i] - 动画起值[i]) * 比例
			如果 动画种类[i] == 1 则
				组件.绑定进度 = 值
			否则
				组件.出现进度 = 值
			结束 如果
			如果 完成 则
				变量 j : 整数 = i
				循环(j < 动画数 - 1)
					动画表[j] = 动画表[j + 1]
					动画已过[j] = 动画已过[j + 1]
					动画时长[j] = 动画时长[j + 1]
					动画种类[j] = 动画种类[j + 1]
					动画起值[j] = 动画起值[j + 1]
					动画止值[j] = 动画止值[j + 1]
					j = j + 1
				结束 循环
				动画数 = 动画数 - 1
			否则
				i = i + 1
			结束 如果
		结束 循环
		请求刷新显示()
		如果 动画数 > 0 或 长按组件 != 空 则
			踢动画帧()
		结束 如果
	结束 方法

	方法 分发触摸(动作 : 整数, 横 : 小数, 纵 : 小数)
		如果 根组件 == 空 则
			返回()
		结束 如果
		如果 动作 == 0 则
			根滚动接管 = 假
			根滚动起横 = 横
			根滚动起纵 = 纵
			根滚动起偏移 = 根滚动偏移
			如果 浮层数 > 0 则
				变量 顶层 : 绘制组件基类 = 浮层表[浮层数 - 1]
				如果 横 < 顶层.左 或 横 >= 顶层.左 + 顶层.实际宽度 或 纵 < 顶层.上 或 纵 >= 顶层.上 + 顶层.实际高度 则
					如果 顶层.浮层外点关闭 则
						顶层.关闭浮层()
						返回()
					结束 如果
					如果 顶层.浮层模态 则
						返回()
					结束 如果
				结束 如果
			结束 如果
			按下组件 = 根组件.命中组件(横, 纵)
			如果 浮层数 > 0 则
				变量 顶层二 : 绘制组件基类 = 浮层表[浮层数 - 1]
				如果 顶层二.浮层模态 且 横 >= 顶层二.左 且 横 < 顶层二.左 + 顶层二.实际宽度 且 纵 >= 顶层二.上 且 纵 < 顶层二.上 + 顶层二.实际高度 则
					按下组件 = 顶层二
				结束 如果
			结束 如果
			如果 按下组件 != 空 则
				如果 按下组件.编辑启用 == 假 且 按下组件.可聚焦 == 假 且 键盘已请求 则
					键盘已请求 = 假
					绘制平台.显示输入法(假)
				结束 如果
				按下组件.处理触摸(0, 横, 纵)
			结束 如果
		否则 动作 == 1
			如果 根滚动接管 == 假 且 根滚动最大 > 0.0 且 浮层数 == 0 则
				变量 滚移横 : 小数 = 横 - 根滚动起横
				变量 滚移纵 : 小数 = 纵 - 根滚动起纵
				变量 滚横绝对 : 小数 = 滚移横
				如果 滚横绝对 < 0.0 则
					滚横绝对 = 0.0 - 滚横绝对
				结束 如果
				变量 滚纵绝对 : 小数 = 滚移纵
				如果 滚纵绝对 < 0.0 则
					滚纵绝对 = 0.0 - 滚纵绝对
				结束 如果
				变量 可接管 : 逻辑型 = 真
				如果 按下组件 != 空 则
					变量 按下引用 : 绘制组件基类 = 按下组件
					// 自带滚动/文本编辑的组件不抢拖动
					如果 按下引用.滚动启用 或 按下引用.编辑启用 则
						可接管 = 假
					结束 如果
				结束 如果
				如果 可接管 且 滚纵绝对 > 12.0 且 滚纵绝对 > 滚横绝对 则
					根滚动接管 = 真
					如果 按下组件 != 空 则
						按下组件.处理触摸(3, 横, 纵)
						按下组件 = 空
					结束 如果
				结束 如果
			结束 如果
			如果 根滚动接管 则
				根滚动偏移 = 根滚动起偏移 - (纵 - 根滚动起纵)
				如果 根滚动偏移 < 0.0 则
					根滚动偏移 = 0.0
				结束 如果
				如果 根滚动偏移 > 根滚动最大 则
					根滚动偏移 = 根滚动最大
				结束 如果
				请求刷新显示()
			否则 按下组件 != 空
				按下组件.处理触摸(1, 横, 纵)
			结束 如果
		否则 动作 == 2 或 动作 == 3
			如果 根滚动接管 则
				根滚动接管 = 假
				返回()
			结束 如果
			如果 按下组件 != 空 则
				按下组件.处理触摸(动作, 横, 纵)
				如果 长按组件 == 按下组件 则
					长按组件 = 空
				结束 如果
				按下组件 = 空
			结束 如果
		结束 如果
	结束 方法

	事件 宿主画板:绘制操作(画布 : 画布对象)
		绘制平台.清除待刷新()
		本对象.安卓绘制(画布)
	结束 事件

	方法 安卓绘制(画布 : 画布对象)
		如果 根组件 == 空 或 安卓画布 == 空 或 宿主画板 == 空 则
			返回()
		结束 如果
		密度 = 绘制平台.取密度(宿主画板)
		深色 = 本对象.计算深色(绘制平台.取深色(宿主画板))
		变量 宽dp : 小数 = (画布.宽度() : 小数) / 密度
		变量 高dp : 小数 = (画布.高度() : 小数) / 密度
		本对象.应用根排布(宽dp, 高dp)
		根组件.排布(排布左, 排布上, 排布宽, 排布高)
		本对象.校正根平移()
		如果 根组件.需要毛玻璃() 则
			安卓画布.开始离屏帧(画布, 密度)
			安卓画布.设置视口(0.0, 0.0, 宽dp, 高dp)
			根组件.绘制(安卓画布)
			安卓画布.结束离屏帧()
		否则
			安卓画布.设置(画布, 密度)
			安卓画布.设置视口(0.0, 0.0, 宽dp, 高dp)
			根组件.绘制(安卓画布)
		结束 如果
	结束 方法

	方法 处理宿主触摸(动作 : 整数, 横px : 小数, 纵px : 小数)
		如果 密度 <= 0.0 且 宿主画板 != 空 则
			密度 = 绘制平台.取密度(宿主画板)
		结束 如果
		如果 密度 > 0.0 则
			分发触摸(动作, 横px / 密度, 纵px / 密度)
		结束 如果
	结束 方法

	事件 宿主画板:被触摸(来源事件 : 触摸事件) : 逻辑型
		变量 动作 : 整数 = -1
		如果 来源事件.当前动作 == 触摸动作.按下 则
			动作 = 0
		否则 来源事件.当前动作 == 触摸动作.移动
			动作 = 1
		否则 来源事件.当前动作 == 触摸动作.抬起
			动作 = 2
		否则 来源事件.当前动作 == 触摸动作.取消
			动作 = 3
		结束 如果
		如果 动作 >= 0 且 密度 > 0.0 则
			分发触摸(动作, 来源事件.取横坐标() / 密度, 来源事件.取纵坐标() / 密度)
		结束 如果
		返回 真
	结束 事件

	// 原生表面回调（运行时经 原生表面登记 调用）。
	方法 原生表面变化(宽 : 整数, 高 : 整数, 左 : 整数, 上 : 整数, 右 : 整数, 下 : 整数)
		表面宽 = 宽
		表面高 = 高
		内容左 = 左
		内容上 = 上
		内容右 = 右
		内容下 = 下
		如果 宽 <= 0 或 高 <= 0 则
			表面有效 = 假
			返回()
		结束 如果
		表面有效 = 真
		密度 = 原生表面密度()
		如果 密度 <= 0.0 则
			密度 = 1.0
		结束 如果
		深色 = 本对象.计算深色(原生表面深色())
		绘制原生帧()
	结束 方法

	方法 有效内容左() : 整数
		如果 内容右 > 内容左 且 内容下 > 内容上 则
			返回 内容左
		结束 如果
		返回 0
	结束 方法

	方法 有效内容上() : 整数
		如果 内容右 > 内容左 且 内容下 > 内容上 则
			返回 内容上
		结束 如果
		返回 0
	结束 方法

	方法 有效内容右() : 整数
		如果 内容右 > 内容左 且 内容下 > 内容上 则
			返回 内容右
		结束 如果
		返回 表面宽
	结束 方法

	方法 有效内容下() : 整数
		如果 内容右 > 内容左 且 内容下 > 内容上 则
			返回 内容下
		结束 如果
		返回 表面高
	结束 方法

	方法 绘制原生帧()
		如果 表面有效 == 假 或 光栅 == 空 或 根组件 == 空 则
			返回()
		结束 如果
		// 重入守卫：表面变化直绘与帧回调/触摸同帧重入时
		// 两遍绘制交错写同一像素表，滚动即多层残影
		// （主屏真手指实证）；重入只标脏，本帧后补绘。
		如果 原生绘制中 则
			原生脏 = 真
			返回()
		结束 如果
		原生绘制中 = 真
		原生脏 = 假
		光栅.设置表面(表面宽, 表面高, 密度, 有效内容左(), 有效内容上())
		变量 宽dp : 小数 = ((有效内容右() - 有效内容左()) : 小数) / 密度
		变量 高dp : 小数 = ((有效内容下() - 有效内容上()) : 小数) / 密度
		光栅.设置视口(0.0, 0.0, 宽dp, 高dp)
		本对象.应用根排布(宽dp, 高dp)
		根组件.排布(排布左, 排布上, 排布宽, 排布高)
		本对象.校正根平移()
		// 无条件清底：保留像素表跨帧复用，背景填充永不
		// 跳过（不依赖根 bounds 视口裁剪判定）；根背景
		// 色为 0 时按深色清黑/清白，杜绝旧帧残影。
		变量 清底色 : 整数 = 根组件.取背景色()
		如果 清底色 == 0 则
			如果 深色 则
				清底色 = -16777216
			否则
				清底色 = -1
			结束 如果
		结束 如果
		光栅.填充背景(清底色)
		根组件.绘制(光栅)
		变量 已提交 : 逻辑型 = 原生表面提交(光栅.取像素(), 表面宽, 表面高)
		原生绘制中 = 假
		如果 原生脏 则
			踢动画帧()
		结束 如果
		如果 已提交 == 假 则
			返回()
		结束 如果
	结束 方法

	方法 原生触摸(动作 : 整数, 横 : 小数, 纵 : 小数)
		// 运行时动作口径：0按下/1移动/2抬起/3取消。
		如果 动作 >= 0 且 动作 <= 3 且 密度 > 0.0 则
			分发触摸(动作, (横 - (有效内容左() : 小数)) / 密度, (纵 - (有效内容上() : 小数)) / 密度)
		结束 如果
	结束 方法

	// 原生表面按键钩子（运行时经 原生表面登记 可选登记，
	// 缺此方法时返回/Tab 全走平台默认——P2 原生载体
	// FAIL 根因）。只收 ACTION_DOWN；码点为 IME 上屏
	// unicode，文本编辑 P3 前不消费。返回是否消费，
	// 未消费的返回键由运行时 finish（默认退出不砍）。
	方法 原生按键(键码 : 整数, 码点输入 : 整数) : 逻辑型
		返回 本对象.处理按键(键码, 码点输入, 0)
	结束 方法

	方法 原生配置变化()
		密度 = 原生表面密度()
		如果 密度 <= 0.0 则
			密度 = 1.0
		结束 如果
		深色 = 本对象.计算深色(原生表面深色())
		请求刷新显示()
	结束 方法

	方法 原生帧()
		帧已排 = 假
		如果 动画数 == 0 且 长按组件 == 空 且 原生脏 则
			绘制原生帧()
			返回()
		结束 如果
		如果 动画数 > 0 或 长按组件 != 空 则
			// 真实间隔而非 vsync 名义间隔：原生整帧光栅
			// 慢时名义 16ms/帧使 appear 动画真实数秒走不完，
			// 组件停在 seed 中途（字形重叠/卡片压缩/hatch
			// 浮出）且帧队列堵触摸（点按无响应根因）。
			变量 现在 : 整数 = 绘制平台.取毫秒()
			变量 间隔 : 整数 = 现在 - 上帧毫秒
			上帧毫秒 = 现在
			如果 间隔 < 0 则
				间隔 = 0
			结束 如果
			如果 间隔 > 1000 则
				间隔 = 1000
			结束 如果
			动画步进(间隔)
			如果 原生脏 则
				绘制原生帧()
			结束 如果
		结束 如果
	结束 方法
结束 类

'''

# 内核能力裁剪段（③ 2026-12-26）：EDIT_* 无 textEdit 类能力时
# 以同签名桩替代，GLASS_* 无 backdropBlur 时以桩/普通填充替代；
# 段文本自 KERNEL 原位抽出，含段生成与抽出前逐字节一致。
EDIT_PLATFORM_KERNEL = r'''	// 原生载体最小 IME view 懒安装（首次需要输入法
	// 时经画板 peer 回真载体 Activity，加 decor 首位
	// 1x1 透明；insets 分发按子序，内容先消费则收不
	// 到 IME inset。绘制/触摸仍原生表面）。纯 @code。
	@静态
	方法 安装输入法视图(组件 : 可视化组件)
		@code
		if (drawnImeView != null) return;
		android.view.View v = #组件.getView();
		if (v == null || !(v.getContext() instanceof android.app.Activity)) {
			android.util.Log.i("Drawn",
				"native ime install skipped: no activity context");
			return;
		}
		android.app.Activity act = (android.app.Activity) v.getContext();
		act.getWindow().setSoftInputMode(
			android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN
			| android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
		DrawnImeView imeView = new DrawnImeView(act);
		android.view.ViewGroup decor =
			(android.view.ViewGroup) act.getWindow().getDecorView();
		android.widget.FrameLayout.LayoutParams params =
			new android.widget.FrameLayout.LayoutParams(1, 1);
		params.gravity = android.view.Gravity.TOP
			| android.view.Gravity.START;
		decor.addView(imeView, 0, params);
		drawnImeView = imeView;
		android.view.View.OnApplyWindowInsetsListener insetsListener =
			new android.view.View.OnApplyWindowInsetsListener() {
			public android.view.WindowInsets onApplyWindowInsets(
					android.view.View view,
					android.view.WindowInsets insets) {
				int bottom = 0;
				if (android.os.Build.VERSION.SDK_INT >= 30)
					bottom = insets.getInsets(
						android.view.WindowInsets.Type.ime()).bottom;
				drawnPublishInsets(view, insets);
				drawnImePendingPx = bottom;
				drawnImeInsetGeneration = drawnImeInsetGeneration + 1;
				if (bottom == 0) {
					if (drawnImeInsetPx != 0) {
						drawnImeInsetPx = 0;
						#mem<绘制窗口.静态键盘高>(0, drawnDensity(view));
					}
				} else {
					#mem<绘制平台.延迟应用键盘高>(
						drawnImeInsetGeneration);
				}
				return insets;
			}
		};
		imeView.setOnApplyWindowInsetsListener(insetsListener);
		imeView.requestApplyInsets();
		android.util.Log.i("Drawn", "native ime view installed attached="
			+ imeView.isAttachedToWindow());
		@end
	结束 方法

	@静态
	方法 输入法视图已装() : 逻辑型
		@code
		return drawnImeView != null;
		@end
	结束 方法

	// IME inset 稳定值应用：延迟 80ms 一层匿名形，
	// 代次防旧任务。纯 @code。
	@静态
	方法 延迟应用键盘高(代次 : 整数)
		@code
		final android.view.View view = drawnImeView != null
			? drawnImeView : drawnHostView;
		if (view == null) return;
		final int generation = #代次;
		view.postDelayed(new Runnable() {
			@Override public void run() {
				if (generation != drawnImeInsetGeneration) return;
				if (drawnImePendingPx == drawnImeInsetPx) return;
				drawnImeInsetPx = drawnImePendingPx;
				#mem<绘制窗口.静态键盘高>(
					drawnImeInsetPx, drawnDensity(view));
			}
		}, 80);
		@end
	结束 方法

	// 同步编辑器镜像（焦点切换/.t 侧粘贴撤销后）：
	// 类型码 0text/1number/2password/3email/4phone/
	// 5search，动作码 0done/1next/2search/3send/4none，
	// 选区为 UTF-16 下标（.t 桥已转换）。
	@静态
	方法 同步编辑器(文本内容 : 文本, 选起 : 整数, 选止 : 整数, 类型码 : 整数, 动作码 : 整数, 多行 : 逻辑型)
		@code
		drawnEditorText = #文本内容 == null ? "" : #文本内容;
		drawnSelStart = #选起;
		drawnSelEnd = #选止;
		if (#类型码 == 1) {
			drawnInputType = android.text.InputType.TYPE_CLASS_NUMBER
				| android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
				| android.text.InputType.TYPE_NUMBER_FLAG_SIGNED;
		} else if (#类型码 == 2) {
			drawnInputType = android.text.InputType.TYPE_CLASS_TEXT
				| android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD;
		} else if (#类型码 == 3) {
			drawnInputType = android.text.InputType.TYPE_CLASS_TEXT
				| android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS;
		} else if (#类型码 == 4) {
			drawnInputType = android.text.InputType.TYPE_CLASS_PHONE;
		} else {
			drawnInputType = android.text.InputType.TYPE_CLASS_TEXT;
			if (#多行) drawnInputType |=
				android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE;
		}
		int action = #动作码 == 1
			? android.view.inputmethod.EditorInfo.IME_ACTION_NEXT
			: #动作码 == 2
			? android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH
			: #动作码 == 3
			? android.view.inputmethod.EditorInfo.IME_ACTION_SEND
			: #动作码 == 4
			? android.view.inputmethod.EditorInfo.IME_ACTION_NONE
			: android.view.inputmethod.EditorInfo.IME_ACTION_DONE;
		drawnImeOptions = action
			| android.view.inputmethod.EditorInfo.IME_FLAG_NO_EXTRACT_UI;
		@end
	结束 方法

	// 显示/隐藏必须拆纯 @code 静态方法：与 .t 懒安装
	// 序混写同一方法会静默占位、键盘从不被请求
	// （HUI device59 实证）。内部焦点变化系统看不见，
	// 单 SHOW_IMPLICIT 被抑制：先 restartInput 绑定
	// 新编辑状态，350ms 后无条件 SHOW_FORCED，代次
	// 防旧任务复活（HUI device29/52/53）。
	@静态
	方法 执行显示输入法(显示 : 逻辑型, 原生 : 逻辑型)
		@code
		final android.view.View view = #原生 ? drawnImeView : drawnHostView;
		if (view == null) {
			android.util.Log.i("Drawn", "ime show skipped: view null");
			return;
		}
		final android.view.inputmethod.InputMethodManager imm =
			(android.view.inputmethod.InputMethodManager) view.getContext()
				.getSystemService(android.content.Context.INPUT_METHOD_SERVICE);
		if (imm == null) return;
		final int generation = ++drawnImeGeneration;
		if (#显示) {
			boolean focused = view.requestFocus();
			imm.restartInput(view);
			boolean shown = imm.showSoftInput(view,
				android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
			android.util.Log.i("Drawn", "ime show focus=" + focused
				+ " shown=" + shown + " native=" + #原生
				+ " attached=" + view.isAttachedToWindow());
			view.postDelayed(new Runnable() {
				@Override public void run() {
					if (generation != drawnImeGeneration) return;
					view.requestFocus();
					imm.restartInput(view);
					imm.showSoftInput(view,
						android.view.inputmethod.InputMethodManager.SHOW_FORCED);
				}
			}, 350);
		} else {
			imm.hideSoftInputFromWindow(view.getWindowToken(), 0);
		}
		@end
	结束 方法

	@静态
	方法 重启输入法(原生 : 逻辑型)
		@code
		android.view.View view = #原生 ? drawnImeView : drawnHostView;
		if (view == null) return;
		android.view.inputmethod.InputMethodManager imm =
			(android.view.inputmethod.InputMethodManager) view.getContext()
				.getSystemService(android.content.Context.INPUT_METHOD_SERVICE);
		if (imm != null) imm.restartInput(view);
		@end
	结束 方法

	// 显隐包装（.t 序）：原生先懒安装最小 IME view，
	// 再调纯 @code 执行段。不得合并。
	@静态
	方法 显示输入法(显示 : 逻辑型)
		如果 原生表面是否启用() 则
			如果 显示 且 绘制平台.输入法视图已装() == 假 则
				变量 探针画板 : 画板 = 创建 画板
				绘制平台.安装输入法视图(探针画板)
			结束 如果
			绘制平台.执行显示输入法(显示, 真)
		否则
			绘制平台.执行显示输入法(显示, 假)
		结束 如果
	结束 方法

	// 系统剪贴板（双载体同口径）：上下文取宿主/IME
	// view，未装走 Application 兜底。
	@静态
	方法 写剪贴板(文本内容 : 文本)
		@code
		android.content.Context ctx = drawnImeView != null
			? drawnImeView.getContext()
			: drawnHostView != null ? drawnHostView.getContext()
			: #mem<安卓应用.取安卓应用>();
		if (ctx == null) return;
		android.content.ClipboardManager cm =
			(android.content.ClipboardManager) ctx.getSystemService(
				android.content.Context.CLIPBOARD_SERVICE);
		if (cm == null) return;
		cm.setPrimaryClip(android.content.ClipData.newPlainText(
			"drawn", #文本内容 == null ? "" : #文本内容));
		@end
	结束 方法

	@静态
	方法 读剪贴板() : 文本
		@code
		android.content.Context ctx = drawnImeView != null
			? drawnImeView.getContext()
			: drawnHostView != null ? drawnHostView.getContext()
			: #mem<安卓应用.取安卓应用>();
		if (ctx == null) return "";
		android.content.ClipboardManager cm =
			(android.content.ClipboardManager) ctx.getSystemService(
				android.content.Context.CLIPBOARD_SERVICE);
		if (cm == null || !cm.hasPrimaryClip()) return "";
		android.content.ClipData clip = cm.getPrimaryClip();
		if (clip == null || clip.getItemCount() == 0) return "";
		CharSequence text = clip.getItemAt(0).coerceToText(ctx);
		return text == null ? "" : text.toString();
		@end
	结束 方法
'''
EDIT_PLATFORM_STUB = r'''	// 能力裁剪：无 textEdit/imeComposition/clipboard/keyboardAvoidance，IME/剪贴板段以桩替代（签名保留，调用方不变）。
	@静态
	方法 安装输入法视图(组件 : 可视化组件)
	结束 方法
	@静态
	方法 输入法视图已装() : 逻辑型
		返回 假
	结束 方法
	@静态
	方法 延迟应用键盘高(代次 : 整数)
	结束 方法
	@静态
	方法 同步编辑器(文本内容 : 文本, 选起 : 整数, 选止 : 整数, 类型码 : 整数, 动作码 : 整数, 多行 : 逻辑型)
	结束 方法
	@静态
	方法 执行显示输入法(显示 : 逻辑型, 原生 : 逻辑型)
	结束 方法
	@静态
	方法 重启输入法(原生 : 逻辑型)
	结束 方法
	@静态
	方法 显示输入法(显示 : 逻辑型)
	结束 方法
	@静态
	方法 写剪贴板(文本内容 : 文本)
	结束 方法
	@静态
	方法 读剪贴板() : 文本
		返回 [[]]
	结束 方法
'''
GLASS_COLOR_KERNEL = r'''	// 盒式模糊：ARGB 整数表原地两遍（横/纵滑动窗，边缘钳制）。
	// 原生载体先把 ABGR 存储色转 ARGB 再调用，安卓位图像素本为 ARGB。
	@静态
	方法 盒式模糊(像素 : 整数[], 宽 : 整数, 高 : 整数, 半径 : 整数)
		如果 宽 <= 0 或 高 <= 0 或 半径 <= 0 则
			返回()
		结束 如果
		变量 临时 : 整数[宽 * 高]
		变量 窗宽 : 整数 = 半径 * 2 + 1
		变量 行 : 整数 = 0
		循环(行 < 高)
			变量 和透 : 整数 = 0
			变量 和红 : 整数 = 0
			变量 和绿 : 整数 = 0
			变量 和蓝 : 整数 = 0
			变量 k : 整数 = 0 - 半径
			循环(k <= 半径)
				变量 列0 : 整数 = k
				如果 列0 < 0 则
					列0 = 0
				结束 如果
				如果 列0 >= 宽 则
					列0 = 宽 - 1
				结束 如果
				变量 色0 : 整数 = 像素[行 * 宽 + 列0]
				和透 = 和透 + (((色0 & -16777216) / 16777216) & 255)
				和红 = 和红 + ((色0 & 16711680) / 65536)
				和绿 = 和绿 + ((色0 & 65280) / 256)
				和蓝 = 和蓝 + (色0 & 255)
				k = k + 1
			结束 循环
			变量 列 : 整数 = 0
			循环(列 < 宽)
				临时[行 * 宽 + 列] = ((和透 / 窗宽) * 16777216) | ((和红 / 窗宽) * 65536) | ((和绿 / 窗宽) * 256) | (和蓝 / 窗宽)
				变量 出列 : 整数 = 列 - 半径
				如果 出列 < 0 则
					出列 = 0
				结束 如果
				变量 入列 : 整数 = 列 + 半径 + 1
				如果 入列 >= 宽 则
					入列 = 宽 - 1
				结束 如果
				变量 出色 : 整数 = 像素[行 * 宽 + 出列]
				变量 入色 : 整数 = 像素[行 * 宽 + 入列]
				和透 = 和透 - (((出色 & -16777216) / 16777216) & 255) + (((入色 & -16777216) / 16777216) & 255)
				和红 = 和红 - ((出色 & 16711680) / 65536) + ((入色 & 16711680) / 65536)
				和绿 = 和绿 - ((出色 & 65280) / 256) + ((入色 & 65280) / 256)
				和蓝 = 和蓝 - (出色 & 255) + (入色 & 255)
				列 = 列 + 1
			结束 循环
			行 = 行 + 1
		结束 循环
		变量 列2 : 整数 = 0
		循环(列2 < 宽)
			变量 和透2 : 整数 = 0
			变量 和红2 : 整数 = 0
			变量 和绿2 : 整数 = 0
			变量 和蓝2 : 整数 = 0
			变量 k2 : 整数 = 0 - 半径
			循环(k2 <= 半径)
				变量 行0 : 整数 = k2
				如果 行0 < 0 则
					行0 = 0
				结束 如果
				如果 行0 >= 高 则
					行0 = 高 - 1
				结束 如果
				变量 色1 : 整数 = 临时[行0 * 宽 + 列2]
				和透2 = 和透2 + (((色1 & -16777216) / 16777216) & 255)
				和红2 = 和红2 + ((色1 & 16711680) / 65536)
				和绿2 = 和绿2 + ((色1 & 65280) / 256)
				和蓝2 = 和蓝2 + (色1 & 255)
				k2 = k2 + 1
			结束 循环
			变量 行2 : 整数 = 0
			循环(行2 < 高)
				像素[行2 * 宽 + 列2] = ((和透2 / 窗宽) * 16777216) | ((和红2 / 窗宽) * 65536) | ((和绿2 / 窗宽) * 256) | (和蓝2 / 窗宽)
				变量 出行 : 整数 = 行2 - 半径
				如果 出行 < 0 则
					出行 = 0
				结束 如果
				变量 入行 : 整数 = 行2 + 半径 + 1
				如果 入行 >= 高 则
					入行 = 高 - 1
				结束 如果
				变量 出色2 : 整数 = 临时[出行 * 宽 + 列2]
				变量 入色2 : 整数 = 临时[入行 * 宽 + 列2]
				和透2 = 和透2 - (((出色2 & -16777216) / 16777216) & 255) + (((入色2 & -16777216) / 16777216) & 255)
				和红2 = 和红2 - ((出色2 & 16711680) / 65536) + ((入色2 & 16711680) / 65536)
				和绿2 = 和绿2 - ((出色2 & 65280) / 256) + ((入色2 & 65280) / 256)
				和蓝2 = 和蓝2 - (出色2 & 255) + (入色2 & 255)
				行2 = 行2 + 1
			结束 循环
			列2 = 列2 + 1
		结束 循环
	结束 方法

	// 毛玻璃色调混合：模糊像素与色调色按色调 alpha*不透明度 混合，不透明输出。
	@静态
	方法 色调混合表(像素 : 整数[], 数量 : 整数, 色调 : 整数, 不透明度 : 小数)
		变量 因子 : 小数 = ((((色调 & -16777216) / 16777216) & 255) : 小数) / 255.0 * 不透明度
		如果 因子 < 0.0 则
			因子 = 0.0
		结束 如果
		如果 因子 > 1.0 则
			因子 = 1.0
		结束 如果
		变量 色红 : 小数 = ((色调 & 16711680) / 65536) : 小数
		变量 色绿 : 小数 = ((色调 & 65280) / 256) : 小数
		变量 色蓝 : 小数 = (色调 & 255) : 小数
		变量 i : 整数 = 0
		循环(i < 数量)
			变量 底 : 整数 = 像素[i]
			变量 红 : 整数 = ((((底 & 16711680) / 65536) : 小数) * (1.0 - 因子) + 色红 * 因子 + 0.5) : 整数
			变量 绿 : 整数 = ((((底 & 65280) / 256) : 小数) * (1.0 - 因子) + 色绿 * 因子 + 0.5) : 整数
			变量 蓝 : 整数 = (((底 & 255) : 小数) * (1.0 - 因子) + 色蓝 * 因子 + 0.5) : 整数
			像素[i] = (-16777216) | (红 * 65536) | (绿 * 256) | 蓝
			i = i + 1
		结束 循环
	结束 方法
'''
GLASS_COLOR_STUB = r'''	// 能力裁剪：无 backdropBlur，盒式模糊/色调混合以桩替代。
	@静态
	方法 盒式模糊(像素 : 整数[], 宽 : 整数, 高 : 整数, 半径 : 整数)
	结束 方法
	@静态
	方法 色调混合表(像素 : 整数[], 数量 : 整数, 色调 : 整数, 不透明度 : 小数)
	结束 方法
'''
GLASS_ANDROID_KERNEL = r'''	方法 毛玻璃多边形(顶点 : 小数[], 点数 : 整数, 模糊 : 小数, 色调 : 整数, 不透明度 : 小数)
		如果 目标画布 == 空 或 点数 < 3 或 不透明度 <= 0.0
				或 本对象.顶点在视口外(顶点, 点数, 模糊 + 1.0) 则
			返回()
		结束 如果
		如果 离屏位图 == 空 或 目标画布 != 离屏画布 则
			// 非离屏帧无已绘像素可读：具名降级为色调半透明填充，
			// 含毛玻璃组件的库由窗口走离屏帧，不应走到这里。
			本对象.填充多边形(顶点, 点数, 色调, 不透明度 * 0.45)
			返回()
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		变量 左px : 整数 = ((最小横 * 密度) : 整数)
		变量 上px : 整数 = ((最小纵 * 密度) : 整数)
		变量 右px : 整数 = ((最大横 * 密度 + 0.999) : 整数)
		变量 下px : 整数 = ((最大纵 * 密度 + 0.999) : 整数)
		如果 左px < 0 则
			左px = 0
		结束 如果
		如果 上px < 0 则
			上px = 0
		结束 如果
		如果 右px > 离屏宽px 则
			右px = 离屏宽px
		结束 如果
		如果 下px > 离屏高px 则
			下px = 离屏高px
		结束 如果
		变量 宽px : 整数 = 右px - 左px
		变量 高px : 整数 = 下px - 上px
		如果 宽px <= 0 或 高px <= 0 则
			返回()
		结束 如果
		变量 像素 : 整数[宽px * 高px]
		变量 位图别名 : 位图对象 = 离屏位图
		code #位图别名.getPixels(#像素, 0, #宽px, #左px, #上px, #宽px, #高px);
		变量 半径 : 整数 = ((模糊 * 密度) : 整数)
		如果 半径 < 1 则
			半径 = 1
		结束 如果
		如果 半径 > 24 则
			半径 = 24
		结束 如果
		绘制颜色工具.盒式模糊(像素, 宽px, 高px, 半径)
		绘制颜色工具.色调混合表(像素, 宽px * 高px, 色调, 不透明度)
		如果 毛玻璃位图 == 空 或 宽px != 毛玻璃宽px 或 高px != 毛玻璃高px 则
			毛玻璃位图 = 位图对象.创建空位图(宽px, 高px, 取位图配置())
			毛玻璃宽px = 宽px
			毛玻璃高px = 高px
		结束 如果
		如果 毛玻璃位图 == 空 则
			返回()
		结束 如果
		变量 毛玻璃别名 : 位图对象 = 毛玻璃位图
		code #毛玻璃别名.setPixels(#像素, 0, #宽px, 0, 0, #宽px, #高px);
		变量 已保存2 : 整数 = 目标画布.保存()
		变量 已裁剪2 : 逻辑型 = 目标画布.裁剪路径(建路径(顶点, 点数))
		变量 画笔2 : 画笔对象 = 取画笔()
		画笔2.类型 = 画笔对象.画笔类型_填充
		画笔2.抗锯齿 = 真
		画笔2.颜色值 = -16777216
		// 区域贴图 1:1（同 结束离屏帧，避密度比缩放）。
		变量 源区域2 : 矩形 = (0, 0, 宽px, 高px)
		变量 目标区域2 : 浮点矩形 = (((左px : 小数) : 单精度小数), ((上px : 小数) : 单精度小数), ((右px : 小数) : 单精度小数), ((下px : 小数) : 单精度小数))
		目标画布.画区域位图(毛玻璃位图, 源区域2, 目标区域2, 画笔2)
		目标画布.恢复()
	结束 方法
'''
GLASS_ANDROID_STUB = r'''	// 能力裁剪：无 backdropBlur，安卓毛玻璃以普通填充替代。
	方法 毛玻璃多边形(顶点 : 小数[], 点数 : 整数, 模糊 : 小数, 色调 : 整数, 不透明度 : 小数)
		本对象.填充多边形(顶点, 点数, 色调, 不透明度)
	结束 方法
'''
GLASS_RASTER_KERNEL = r'''	// 毛玻璃（原生像素表真 backdrop）：拷出多边形包围盒内
	// 已绘像素，转 ARGB 盒式模糊+色调混合，再按多边形
	// 扫描线贴回（混合像素毛玻璃模式逐像素取模糊表）。
	方法 毛玻璃多边形(顶点 : 小数[], 点数 : 整数, 模糊 : 小数, 色调 : 整数, 不透明度 : 小数)
		如果 像素表 == 空 或 点数 < 3 或 不透明度 <= 0.0
				或 本对象.顶点在视口外(顶点, 点数, 模糊 + 1.0) 则
			返回()
		结束 如果
		变量 最小横 : 小数 = 顶点[0]
		变量 最大横 : 小数 = 顶点[0]
		变量 最小纵 : 小数 = 顶点[1]
		变量 最大纵 : 小数 = 顶点[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 顶点[i * 2] < 最小横 则
				最小横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2] > 最大横 则
				最大横 = 顶点[i * 2]
			结束 如果
			如果 顶点[i * 2 + 1] < 最小纵 则
				最小纵 = 顶点[i * 2 + 1]
			结束 如果
			如果 顶点[i * 2 + 1] > 最大纵 则
				最大纵 = 顶点[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		变量 左px : 整数 = (((最小横 + 平移横) * 密度) : 整数) + 偏移左px
		变量 上px : 整数 = (((最小纵 + 平移纵) * 密度) : 整数) + 偏移上px
		变量 右px : 整数 = (((最大横 + 平移横) * 密度 + 0.999) : 整数) + 偏移左px
		变量 下px : 整数 = (((最大纵 + 平移纵) * 密度 + 0.999) : 整数) + 偏移上px
		如果 左px < 0 则
			左px = 0
		结束 如果
		如果 上px < 0 则
			上px = 0
		结束 如果
		如果 右px > 表面宽px 则
			右px = 表面宽px
		结束 如果
		如果 下px > 表面高px 则
			下px = 表面高px
		结束 如果
		变量 宽px : 整数 = 右px - 左px
		变量 高px : 整数 = 下px - 上px
		如果 宽px <= 0 或 高px <= 0 则
			返回()
		结束 如果
		变量 数据 : 整数[] = 像素表
		变量 模糊表 : 整数[宽px * 高px]
		变量 行 : 整数 = 0
		循环(行 < 高px)
			变量 列 : 整数 = 0
			循环(列 < 宽px)
				变量 存储 : 整数 = 数据[(上px + 行) * 表面宽px + 左px + 列]
				模糊表[行 * 宽px + 列] = (存储 & -16711936) | ((存储 & 255) * 65536) | ((存储 & 16711680) / 65536)
				列 = 列 + 1
			结束 循环
			行 = 行 + 1
		结束 循环
		变量 半径 : 整数 = ((模糊 * 密度) : 整数)
		如果 半径 < 1 则
			半径 = 1
		结束 如果
		如果 半径 > 24 则
			半径 = 24
		结束 如果
		绘制颜色工具.盒式模糊(模糊表, 宽px, 高px, 半径)
		绘制颜色工具.色调混合表(模糊表, 宽px * 高px, 色调, 不透明度)
		毛玻璃像素 = 模糊表
		毛玻璃宽px = 宽px
		毛玻璃高px = 高px
		毛玻璃左px = 左px
		毛玻璃上px = 上px
		毛玻璃模式 = 真
		本对象.填充多边形(顶点, 点数, -16777216, 1.0)
		毛玻璃模式 = 假
		毛玻璃像素 = 空
	结束 方法
'''
GLASS_RASTER_STUB = r'''	// 能力裁剪：无 backdropBlur，原生毛玻璃以普通填充替代。
	方法 毛玻璃多边形(顶点 : 小数[], 点数 : 整数, 模糊 : 小数, 色调 : 整数, 不透明度 : 小数)
		本对象.填充多边形(顶点, 点数, 色调, 不透明度)
	结束 方法
'''
EDIT_BASE_KERNEL = r'''	// ---- 文本编辑状态机（textEdit，纯 .t 双载体同
	// 口径；索引 Unicode 码点，组词区间含在编辑文本
	// 内显示、提交时替换，组词中不进 undo/不发变化
	// 事件，commit 进 undo。validate 只做 required/
	// minLength/maxLength，pattern 内核未实现具名残差）
	方法 编辑总字数() : 整数
		返回 绘制文本工具.码点个数(编辑文本)
	结束 方法

	方法 编辑钳选区()
		变量 总 : 整数 = 本对象.编辑总字数()
		如果 编辑选起 < 0 则
			编辑选起 = 0
		结束 如果
		如果 编辑选止 < 编辑选起 则
			编辑选止 = 编辑选起
		结束 如果
		如果 编辑选止 > 总 则
			编辑选止 = 总
		结束 如果
		如果 编辑光标 < 0 则
			编辑光标 = 0
		结束 如果
		如果 编辑光标 > 总 则
			编辑光标 = 总
		结束 如果
	结束 方法

	方法 编辑校验()
		变量 总 : 整数 = 本对象.编辑总字数()
		编辑有效 = 真
		编辑错误 = [[]]
		如果 编辑必填 且 总 == 0 则
			编辑有效 = 假
			编辑错误 = [[必填]]
		否则 编辑最小长度 > 0 且 总 < 编辑最小长度
			编辑有效 = 假
			编辑错误 = [[长度不足]]
		否则 编辑最大长度 > 0 且 总 > 编辑最大长度
			编辑有效 = 假
			编辑错误 = [[超过上限]]
		结束 如果
	结束 方法

	方法 编辑通知变化()
		本对象.编辑校验()
		本对象.文字变化钩子(编辑文本)
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑压撤销(旧文本 : 文本, 旧光标 : 整数)
		如果 撤销数 >= 64 则
			变量 i : 整数 = 0
			循环(i < 63)
				撤销栈[i] = 撤销栈[i + 1]
				撤销光标栈[i] = 撤销光标栈[i + 1]
				i = i + 1
			结束 循环
			撤销数 = 63
		结束 如果
		撤销栈[撤销数] = 旧文本
		撤销光标栈[撤销数] = 旧光标
		撤销数 = 撤销数 + 1
		重做数 = 0
	结束 方法

	方法 编辑压重做(旧文本 : 文本, 旧光标 : 整数)
		如果 重做数 >= 64 则
			变量 i : 整数 = 0
			循环(i < 63)
				重做栈[i] = 重做栈[i + 1]
				重做光标栈[i] = 重做光标栈[i + 1]
				i = i + 1
			结束 循环
			重做数 = 63
		结束 如果
		重做栈[重做数] = 旧文本
		重做光标栈[重做数] = 旧光标
		重做数 = 重做数 + 1
	结束 方法

	// 替换码点区间 [起,止) 为新文本：只读具名拒绝、
	// 单行滤换行、maxLength 截断具名。返回实际插入
	// 码点数（只读 -1）。通知=假 时只刷新（组词中）。
	方法 编辑替换区间(起 : 整数, 止 : 整数, 新文本 : 文本, 记录撤销 : 逻辑型, 通知 : 逻辑型) : 整数
		如果 编辑只读 则
			最近编辑事件 = [[readOnlyRejected]]
			返回 -1
		结束 如果
		变量 过滤 : 文本 = 新文本
		如果 编辑多行 == 假 则
			变量 拼 : 文本 = [[]]
			变量 字节 : 整数 = 0
			循环(文本取字节(新文本, 字节) != 0)
				变量 码点 : 整数 = 绘制文本工具.取码点(新文本, 字节)
				如果 码点 != 10 且 码点 != 13 则
					拼 = 拼 + 码点到文本(码点)
				结束 如果
				字节 = 字节 + 绘制文本工具.码点字节宽(新文本, 字节)
			结束 循环
			过滤 = 拼
		结束 如果
		变量 插入数 : 整数 = 绘制文本工具.码点个数(过滤)
		如果 编辑最大长度 > 0 则
			变量 余量 : 整数 = 编辑最大长度 - (本对象.编辑总字数() - (止 - 起))
			如果 余量 < 0 则
				余量 = 0
			结束 如果
			如果 插入数 > 余量 则
				过滤 = 绘制文本工具.截取码点(过滤, 0, 余量)
				插入数 = 余量
				最近编辑事件 = [[truncated]]
			结束 如果
		结束 如果
		如果 记录撤销 且 (插入数 > 0 或 止 > 起) 则
			本对象.编辑压撤销(编辑文本, 编辑光标)
		结束 如果
		编辑文本 = 绘制文本工具.截取码点(编辑文本, 0, 起) + 过滤 + 绘制文本工具.截取码点(编辑文本, 止, 本对象.编辑总字数())
		编辑光标 = 起 + 插入数
		编辑选起 = 编辑光标
		编辑选止 = 编辑光标
		编辑已触碰 = 真
		如果 通知 则
			本对象.编辑通知变化()
		否则
			绘制窗口.请求刷新静态()
		结束 如果
		返回 插入数
	结束 方法

	方法 插入编辑文本(新文本 : 文本)
		如果 编辑组词起 >= 0 则
			本对象.提交组词文本(新文本)
			返回()
		结束 如果
		最近编辑事件 = [[insert]]
		变量 已插入 : 整数 = 本对象.编辑替换区间(编辑选起, 编辑选止, 新文本, 真, 真)
	结束 方法

	// 组词更新：替换组词区间（首次以选区为起点并
	// 存组词前快照），不进 undo、不发变化事件。
	方法 设置组词文本(新文本 : 文本)
		如果 编辑只读 则
			最近编辑事件 = [[readOnlyRejected]]
			返回()
		结束 如果
		如果 编辑组词起 < 0 则
			编辑组词前文本 = 编辑文本
			编辑组词前光标 = 编辑光标
			编辑组词起 = 编辑选起
			编辑组词止 = 编辑选止
		结束 如果
		最近编辑事件 = [[compositionUpdate]]
		变量 起 : 整数 = 编辑组词起
		变量 已插入 : 整数 = 本对象.编辑替换区间(起, 编辑组词止, 新文本, 假, 假)
		如果 已插入 < 0 则
			返回()
		结束 如果
		编辑组词起 = 起
		编辑组词止 = 起 + 已插入
		编辑光标 = 编辑组词止
		编辑选起 = 编辑光标
		编辑选止 = 编辑光标
	结束 方法

	方法 提交组词文本(新文本 : 文本)
		如果 编辑组词起 >= 0 则
			变量 起 : 整数 = 编辑组词起
			变量 止 : 整数 = 编辑组词止
			编辑组词起 = -1
			编辑组词止 = -1
			最近编辑事件 = [[compositionCommit]]
			变量 已插入 : 整数 = 本对象.编辑替换区间(起, 止, 新文本, 假, 假)
			如果 已插入 >= 0 则
				本对象.编辑压撤销(编辑组词前文本, 编辑组词前光标)
				本对象.编辑通知变化()
			结束 如果
		否则
			最近编辑事件 = [[commit]]
			变量 已插入2 : 整数 = 本对象.编辑替换区间(编辑选起, 编辑选止, 新文本, 真, 真)
		结束 如果
	结束 方法

	方法 结束组词()
		如果 编辑组词起 >= 0 则
			编辑组词起 = -1
			编辑组词止 = -1
			最近编辑事件 = [[compositionFinish]]
			本对象.编辑压撤销(编辑组词前文本, 编辑组词前光标)
			本对象.编辑通知变化()
		结束 如果
	结束 方法

	方法 取消组词()
		如果 编辑组词起 >= 0 则
			变量 起 : 整数 = 编辑组词起
			变量 止 : 整数 = 编辑组词止
			编辑组词起 = -1
			编辑组词止 = -1
			最近编辑事件 = [[compositionCancel]]
			变量 已插入 : 整数 = 本对象.编辑替换区间(起, 止, [[]], 假, 假)
		结束 如果
	结束 方法

	// 删除：组词中先改组词串不删正文。
	方法 编辑删除(向前 : 逻辑型) : 逻辑型
		如果 编辑只读 则
			最近编辑事件 = [[readOnlyRejected]]
			返回 真
		结束 如果
		如果 编辑组词起 >= 0 则
			如果 编辑组词止 > 编辑组词起 且 向前 == 假 则
				变量 起 : 整数 = 编辑组词起
				变量 组词串 : 文本 = 绘制文本工具.截取码点(编辑文本, 起, 编辑组词止 - 1)
				变量 已插入 : 整数 = 本对象.编辑替换区间(起, 编辑组词止, 组词串, 假, 假)
				编辑组词起 = 起
				编辑组词止 = 起 + 已插入
				编辑光标 = 编辑组词止
				编辑选起 = 编辑光标
				编辑选止 = 编辑光标
				最近编辑事件 = [[compositionUpdate]]
			结束 如果
			返回 真
		结束 如果
		最近编辑事件 = [[delete]]
		如果 编辑选止 > 编辑选起 则
			变量 已删 : 整数 = 本对象.编辑替换区间(编辑选起, 编辑选止, [[]], 真, 真)
			返回 真
		结束 如果
		如果 向前 则
			如果 编辑光标 < 本对象.编辑总字数() 则
				变量 已删2 : 整数 = 本对象.编辑替换区间(编辑光标, 编辑光标 + 1, [[]], 真, 真)
			结束 如果
		否则
			如果 编辑光标 > 0 则
				变量 已删3 : 整数 = 本对象.编辑替换区间(编辑光标 - 1, 编辑光标, [[]], 真, 真)
			结束 如果
		结束 如果
		返回 真
	结束 方法

	方法 编辑设置选区(起 : 整数, 止 : 整数)
		编辑选起 = 起
		编辑选止 = 止
		编辑光标 = 止
		本对象.编辑钳选区()
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑移动光标(方向 : 整数, 扩展选区 : 逻辑型)
		如果 扩展选区 则
			变量 新光标 : 整数 = 编辑光标 + 方向
			如果 新光标 < 0 则
				新光标 = 0
			结束 如果
			如果 新光标 > 本对象.编辑总字数() 则
				新光标 = 本对象.编辑总字数()
			结束 如果
			如果 编辑光标 == 编辑选止 且 方向 < 0 且 编辑选止 > 编辑选起 则
				编辑选止 = 新光标
			否则 编辑光标 == 编辑选起 且 方向 > 0 且 编辑选止 > 编辑选起
				编辑选起 = 新光标
			否则 方向 < 0
				编辑选起 = 新光标
				编辑选止 = 编辑光标
			否则
				编辑选起 = 编辑光标
				编辑选止 = 新光标
			结束 如果
			编辑光标 = 新光标
			如果 编辑选起 > 编辑选止 则
				变量 临时 : 整数 = 编辑选起
				编辑选起 = 编辑选止
				编辑选止 = 临时
			结束 如果
		否则
			如果 编辑选止 > 编辑选起 则
				如果 方向 < 0 则
					编辑光标 = 编辑选起
				否则
					编辑光标 = 编辑选止
				结束 如果
			否则
				编辑光标 = 编辑光标 + 方向
			结束 如果
			编辑选起 = 编辑光标
			编辑选止 = 编辑光标
			本对象.编辑钳选区()
			编辑选起 = 编辑光标
			编辑选止 = 编辑光标
		结束 如果
		最近编辑事件 = [[caret]]
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑行首尾(到行首 : 逻辑型, 扩展选区 : 逻辑型)
		变量 目标 : 整数 = 编辑光标
		如果 到行首 则
			循环(目标 > 0 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 目标 - 1)) != 10)
				目标 = 目标 - 1
			结束 循环
		否则
			循环(目标 < 本对象.编辑总字数() 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 目标)) != 10)
				目标 = 目标 + 1
			结束 循环
		结束 如果
		如果 扩展选区 则
			如果 目标 < 编辑选起 则
				编辑选起 = 目标
			否则
				编辑选止 = 目标
			结束 如果
			编辑光标 = 目标
		否则
			编辑光标 = 目标
			编辑选起 = 目标
			编辑选止 = 目标
		结束 如果
		最近编辑事件 = [[caret]]
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑上下行(方向 : 整数) : 逻辑型
		如果 编辑多行 == 假 则
			返回 假
		结束 如果
		变量 行首 : 整数 = 编辑光标
		循环(行首 > 0 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 行首 - 1)) != 10)
			行首 = 行首 - 1
		结束 循环
		变量 列 : 整数 = 编辑光标 - 行首
		变量 目标首 : 整数 = -1
		如果 方向 < 0 则
			如果 行首 == 0 则
				返回 真
			结束 如果
			变量 上行尾 : 整数 = 行首 - 1
			目标首 = 上行尾
			循环(目标首 > 0 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 目标首 - 1)) != 10)
				目标首 = 目标首 - 1
			结束 循环
			变量 目标 : 整数 = 目标首 + 列
			如果 目标 > 上行尾 则
				目标 = 上行尾
			结束 如果
			编辑光标 = 目标
		否则
			变量 行尾 : 整数 = 编辑光标
			循环(行尾 < 本对象.编辑总字数() 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 行尾)) != 10)
				行尾 = 行尾 + 1
			结束 循环
			如果 行尾 >= 本对象.编辑总字数() 则
				返回 真
			结束 如果
			目标首 = 行尾 + 1
			变量 下行尾 : 整数 = 目标首
			循环(下行尾 < 本对象.编辑总字数() 且 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 下行尾)) != 10)
				下行尾 = 下行尾 + 1
			结束 循环
			变量 目标2 : 整数 = 目标首 + 列
			如果 目标2 > 下行尾 则
				目标2 = 下行尾
			结束 如果
			编辑光标 = 目标2
		结束 如果
		编辑选起 = 编辑光标
		编辑选止 = 编辑光标
		最近编辑事件 = [[caret]]
		绘制窗口.请求刷新静态()
		返回 真
	结束 方法

	方法 编辑全选()
		编辑选起 = 0
		编辑选止 = 本对象.编辑总字数()
		编辑光标 = 编辑选止
		最近编辑事件 = [[selectAll]]
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑选中文本() : 文本
		返回 绘制文本工具.截取码点(编辑文本, 编辑选起, 编辑选止)
	结束 方法

	方法 编辑复制()
		如果 编辑输入类型 == 2 则
			最近编辑事件 = [[copyRejected]]
			返回()
		结束 如果
		如果 编辑选止 > 编辑选起 则
			绘制平台.写剪贴板(本对象.编辑选中文本())
			最近编辑事件 = [[copy]]
		结束 如果
	结束 方法

	方法 编辑剪切()
		如果 编辑输入类型 == 2 则
			最近编辑事件 = [[copyRejected]]
			返回()
		结束 如果
		如果 编辑选止 > 编辑选起 且 编辑只读 == 假 则
			绘制平台.写剪贴板(本对象.编辑选中文本())
			最近编辑事件 = [[cut]]
			变量 已删 : 整数 = 本对象.编辑替换区间(编辑选起, 编辑选止, [[]], 真, 真)
		结束 如果
	结束 方法

	方法 编辑粘贴()
		变量 内容 : 文本 = 绘制平台.读剪贴板()
		如果 内容 != [[]] 则
			最近编辑事件 = [[paste]]
			本对象.插入编辑文本(内容)
			绘制窗口.编辑同步静态(本对象)
		结束 如果
	结束 方法

	方法 编辑撤销()
		如果 撤销数 <= 0 或 编辑只读 则
			返回()
		结束 如果
		本对象.编辑压重做(编辑文本, 编辑光标)
		撤销数 = 撤销数 - 1
		编辑文本 = 撤销栈[撤销数]
		编辑光标 = 撤销光标栈[撤销数]
		编辑选起 = 编辑光标
		编辑选止 = 编辑光标
		编辑组词起 = -1
		编辑组词止 = -1
		最近编辑事件 = [[undo]]
		本对象.编辑通知变化()
		绘制窗口.编辑同步静态(本对象)
	结束 方法

	方法 编辑重做()
		如果 重做数 <= 0 或 编辑只读 则
			返回()
		结束 如果
		变量 当前文本 : 文本 = 编辑文本
		变量 当前光标 : 整数 = 编辑光标
		重做数 = 重做数 - 1
		编辑文本 = 重做栈[重做数]
		编辑光标 = 重做光标栈[重做数]
		如果 撤销数 < 64 则
			撤销栈[撤销数] = 当前文本
			撤销光标栈[撤销数] = 当前光标
			撤销数 = 撤销数 + 1
		结束 如果
		编辑选起 = 编辑光标
		编辑选止 = 编辑光标
		编辑组词起 = -1
		编辑组词止 = -1
		最近编辑事件 = [[redo]]
		本对象.编辑通知变化()
		绘制窗口.编辑同步静态(本对象)
	结束 方法

	方法 编辑提交()
		本对象.结束组词()
		本对象.编辑校验()
		编辑已触碰 = 真
		最近编辑事件 = [[submit]]
		本对象.提交钩子()
		绘制窗口.编辑提交静态(本对象)
		绘制窗口.请求刷新静态()
	结束 方法

	方法 编辑占位显示() : 逻辑型
		返回 编辑文本 == [[]] 且 编辑组词起 < 0
	结束 方法

	方法 编辑掩码文本() : 文本
		返回 绘制文本工具.掩码(编辑文本)
	结束 方法

	方法 编辑显示文本() : 文本
		如果 本对象.编辑占位显示() 则
			返回 编辑占位文本
		结束 如果
		如果 编辑输入类型 == 2 则
			返回 本对象.编辑掩码文本()
		结束 如果
		返回 编辑文本
	结束 方法

	// 点是否落在编辑文本区（设计坐标）：浮层+编辑组件
	// （对话框）只有编辑区点按才聚焦/定位光标，标题与
	// 确认取消区不抢焦点、不弹键盘。
	方法 编辑区命中(横 : 小数, 纵 : 小数) : 逻辑型
		变量 设计横 : 小数 = (横 - 内部左) / 本对象.横比值()
		变量 设计纵 : 小数 = (纵 - 内部上) / 本对象.纵比值()
		返回 设计横 >= 编辑区左 - 12.0 且 设计横 < 编辑区左 + 编辑区宽 + 12.0 且 设计纵 >= 编辑区上 - 24.0 且 设计纵 < 编辑区上 + 编辑区高 + 12.0
	结束 方法

	// 点按定位光标（等宽估算同绘制口径）。
	方法 编辑点定位(横 : 小数, 纵 : 小数)
		变量 设计横 : 小数 = (横 - 内部左) / 本对象.横比值() - 编辑区左
		变量 设计纵 : 小数 = (纵 - 内部上) / 本对象.纵比值() - 编辑区上
		变量 行高 : 小数 = 编辑字号 * 1.35
		变量 目标行 : 整数 = 0
		如果 编辑多行 且 行高 > 0.0 则
			目标行 = ((设计纵 / 行高) : 整数)
			如果 目标行 < 0 则
				目标行 = 0
			结束 如果
		结束 如果
		变量 行 : 整数 = 0
		变量 下标 : 整数 = 0
		变量 总 : 整数 = 本对象.编辑总字数()
		循环(行 < 目标行 且 下标 < 总)
			如果 绘制文本工具.取码点(编辑文本, 绘制文本工具.码点转字节(编辑文本, 下标)) == 10 则
				行 = 行 + 1
			结束 如果
			下标 = 下标 + 1
		结束 循环
		变量 累宽 : 小数 = 0.0
		变量 字节 : 整数 = 绘制文本工具.码点转字节(编辑文本, 下标)
		循环(下标 < 总)
			变量 码点 : 整数 = 绘制文本工具.取码点(编辑文本, 字节)
			如果 码点 == 10 则
				本对象.编辑落光标(下标)
				返回()
			结束 如果
			变量 宽 : 小数 = 绘制文本工具.字符宽(码点, 编辑字号)
			如果 设计横 < 累宽 + 宽 / 2.0 则
				本对象.编辑落光标(下标)
				返回()
			结束 如果
			累宽 = 累宽 + 宽
			字节 = 字节 + 绘制文本工具.码点字节宽(编辑文本, 字节)
			下标 = 下标 + 1
		结束 循环
		本对象.编辑落光标(下标)
	结束 方法

	方法 编辑落光标(下标 : 整数)
		编辑光标 = 下标
		编辑选起 = 下标
		编辑选止 = 下标
		最近编辑事件 = [[caret]]
		绘制窗口.请求刷新静态()
	结束 方法

	// 编辑文本绘制（生成面 textLayer 操作调用）：分行
	// 绘制 + 选区/光标/组词下划线/错误线，裁剪到文本
	// 区；单行横移保光标可见。几何等宽估算双载体同
	// 口径（真度量差异具名残差）。
	方法 绘制编辑文本(画布 : 绘制画布, 左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型, 字距 : 小数)
		变量 显示 : 文本 = 本对象.编辑显示文本()
		变量 行高 : 小数 = 编辑字号 * 1.35
		变量 单行移 : 小数 = 0.0
		如果 编辑多行 == 假 且 本对象.编辑占位显示() == 假 则
			变量 光标横 : 小数 = 0.0
			变量 字节0 : 整数 = 0
			变量 计0 : 整数 = 0
			循环(计0 < 编辑光标 且 文本取字节(编辑文本, 字节0) != 0)
				光标横 = 光标横 + 绘制文本工具.字符宽(绘制文本工具.取码点(编辑文本, 字节0), 编辑字号)
				字节0 = 字节0 + 绘制文本工具.码点字节宽(编辑文本, 字节0)
				计0 = 计0 + 1
			结束 循环
			如果 光标横 > 宽 - 4.0 则
				单行移 = 宽 - 4.0 - 光标横
			结束 如果
		结束 如果
		// 选区/光标/组词下划线为编辑 chrome，恒 normal；
		// 正文在图层混合模式下绘制，绘后恢复入参模式。
		变量 混合暂存 : 整数 = 画布.混合模式
		画布.设置混合模式(0)
		画布.保存状态()
		画布.裁剪矩形(左, 上, 左 + 宽, 上 + 高)
		如果 内部聚焦 且 编辑选止 > 编辑选起 则
			变量 选行 : 整数 = 0
			变量 选下标 : 整数 = 0
			变量 选横 : 小数 = 0.0
			变量 选字节 : 整数 = 0
			循环(文本取字节(编辑文本, 选字节) != 0)
				变量 选码点 : 整数 = 绘制文本工具.取码点(编辑文本, 选字节)
				如果 选码点 == 10 则
					选行 = 选行 + 1
					选横 = 0.0
				否则
					如果 选下标 >= 编辑选起 且 选下标 < 编辑选止 则
						变量 选上 : 小数 = 上 + (选行 : 小数) * 行高
						如果 编辑多行 == 假 则
							选上 = 上 + (高 - 行高) / 2.0
						结束 如果
						画布.填充矩形(左 + 单行移 + 选横, 选上, 左 + 单行移 + 选横 + 绘制文本工具.字符宽(选码点, 编辑字号), 选上 + 行高, 编辑选区色, 不透明度)
					结束 如果
					选横 = 选横 + 绘制文本工具.字符宽(选码点, 编辑字号)
				结束 如果
				选字节 = 选字节 + 绘制文本工具.码点字节宽(编辑文本, 选字节)
				选下标 = 选下标 + 1
			结束 循环
		结束 如果
		画布.设置混合模式(混合暂存)
		变量 行 : 整数 = 0
		变量 行文本 : 文本 = [[]]
		变量 字节 : 整数 = 0
		变量 总字节 : 整数 = 绘制文本工具.字节长度(显示)
		循环(字节 <= 总字节)
			变量 码点 : 整数 = 0
			如果 字节 < 总字节 则
				码点 = 绘制文本工具.取码点(显示, 字节)
			结束 如果
			如果 码点 == 0 或 码点 == 10 则
				变量 行上 : 小数 = 上 + (行 : 小数) * 行高
				变量 行高用 : 小数 = 行高
				如果 编辑多行 == 假 则
					行上 = 上
					行高用 = 高
				结束 如果
				如果 行文本 != [[]] 则
					画布.画文字(左 + 单行移, 行上, 宽, 行高用, 行文本, 编辑字号, 颜色, 不透明度, 粗体, 假, 字距)
				结束 如果
				行文本 = [[]]
				行 = 行 + 1
				如果 码点 == 0 则
					字节 = 总字节 + 1
				否则
					字节 = 字节 + 1
				结束 如果
			否则
				行文本 = 行文本 + 码点到文本(码点)
				字节 = 字节 + 绘制文本工具.码点字节宽(显示, 字节)
			结束 如果
		结束 循环
		画布.恢复状态()
		画布.设置混合模式(0)
		本对象.绘制编辑光标(画布, 左, 上, 宽, 高, 单行移, 不透明度)
		画布.设置混合模式(混合暂存)
	结束 方法

	方法 绘制编辑光标(画布 : 绘制画布, 左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 单行移 : 小数, 不透明度 : 小数)
		如果 内部聚焦 == 假 则
			返回()
		结束 如果
		变量 行高 : 小数 = 编辑字号 * 1.35
		变量 行 : 整数 = 0
		变量 横 : 小数 = 0.0
		变量 下标 : 整数 = 0
		变量 字节 : 整数 = 0
		变量 组词起横 : 小数 = -1.0
		变量 组词止横 : 小数 = -1.0
		变量 组词行 : 整数 = 0
		循环(文本取字节(编辑文本, 字节) != 0)
			如果 下标 == 编辑组词起 则
				组词起横 = 横
				组词行 = 行
			结束 如果
			如果 下标 == 编辑组词止 则
				组词止横 = 横
			结束 如果
			如果 下标 == 编辑光标 则
				变量 光标上 : 小数 = 上 + (行 : 小数) * 行高 + (行高 - 编辑字号 * 1.2) / 2.0
				如果 编辑多行 == 假 则
					光标上 = 上 + (高 - 编辑字号 * 1.2) / 2.0
				结束 如果
				画布.填充矩形(左 + 单行移 + 横, 光标上, 左 + 单行移 + 横 + 2.0, 光标上 + 编辑字号 * 1.2, 编辑光标色, 不透明度)
			结束 如果
			变量 码点 : 整数 = 绘制文本工具.取码点(编辑文本, 字节)
			如果 码点 == 10 则
				行 = 行 + 1
				横 = 0.0
			否则
				横 = 横 + 绘制文本工具.字符宽(码点, 编辑字号)
			结束 如果
			字节 = 字节 + 绘制文本工具.码点字节宽(编辑文本, 字节)
			下标 = 下标 + 1
		结束 循环
		如果 下标 == 编辑组词起 则
			组词起横 = 横
			组词行 = 行
		结束 如果
		如果 下标 == 编辑组词止 则
			组词止横 = 横
		结束 如果
		如果 下标 == 编辑光标 则
			变量 光标上2 : 小数 = 上 + (行 : 小数) * 行高 + (行高 - 编辑字号 * 1.2) / 2.0
			如果 编辑多行 == 假 则
				光标上2 = 上 + (高 - 编辑字号 * 1.2) / 2.0
			结束 如果
			画布.填充矩形(左 + 单行移 + 横, 光标上2, 左 + 单行移 + 横 + 2.0, 光标上2 + 编辑字号 * 1.2, 编辑光标色, 不透明度)
		结束 如果
		如果 组词起横 >= 0.0 且 组词止横 > 组词起横 则
			变量 线上 : 小数 = 上 + (组词行 : 小数) * 行高 + 行高 - 2.0
			如果 编辑多行 == 假 则
				线上 = 上 + 高 - 3.0
			结束 如果
			画布.填充矩形(左 + 单行移 + 组词起横, 线上, 左 + 单行移 + 组词止横, 线上 + 2.0, 编辑光标色, 不透明度 * 0.8)
		结束 如果
		如果 编辑有效 == 假 且 编辑已触碰 则
			画布.填充矩形(左, 上 + 高 - 2.0, 左 + 宽, 上 + 高, 编辑错误色, 不透明度)
		结束 如果
	结束 方法

	// 焦点组件编辑按键（键码 Android KeyEvent 口径）：
	// 退格/删除/左右/Home/End/全选/复制剪切粘贴/
	// 撤销重做/回车（单行提交、多行换行）/可打印码点。
	方法 处理编辑按键(键码 : 整数, 码点 : 整数, 修饰 : 整数) : 逻辑型
		如果 码点 == 1 则
			本对象.编辑全选()
			返回 真
		结束 如果
		如果 码点 == 3 则
			本对象.编辑复制()
			返回 真
		结束 如果
		如果 码点 == 24 则
			本对象.编辑剪切()
			返回 真
		结束 如果
		如果 码点 == 22 则
			本对象.编辑粘贴()
			返回 真
		结束 如果
		如果 码点 == 26 则
			本对象.编辑撤销()
			返回 真
		结束 如果
		如果 码点 == 25 则
			本对象.编辑重做()
			返回 真
		结束 如果
		如果 键码 == 67 则
			返回 本对象.编辑删除(假)
		结束 如果
		如果 键码 == 112 则
			返回 本对象.编辑删除(真)
		结束 如果
		如果 键码 == 21 则
			本对象.编辑移动光标(-1, 修饰 == 1)
			返回 真
		结束 如果
		如果 键码 == 22 则
			本对象.编辑移动光标(1, 修饰 == 1)
			返回 真
		结束 如果
		如果 键码 == 122 则
			本对象.编辑行首尾(真, 修饰 == 1)
			返回 真
		结束 如果
		如果 键码 == 123 则
			本对象.编辑行首尾(假, 修饰 == 1)
			返回 真
		结束 如果
		如果 键码 == 19 则
			返回 本对象.编辑上下行(-1)
		结束 如果
		如果 键码 == 20 则
			返回 本对象.编辑上下行(1)
		结束 如果
		如果 键码 == 66 或 键码 == 160 则
			如果 编辑多行 则
				本对象.插入编辑文本(码点到文本(10))
			否则
				本对象.编辑提交()
			结束 如果
			返回 真
		结束 如果
		如果 码点 >= 32 则
			本对象.插入编辑文本(码点到文本(码点))
			返回 真
		结束 如果
		返回 假
	结束 方法
'''
EDIT_BASE_STUB = r'''	// 能力裁剪：无 textEdit，编辑状态机段以桩替代（签名保留）。
	方法 编辑总字数() : 整数
		返回 0
	结束 方法
	方法 编辑钳选区()
	结束 方法
	方法 编辑校验()
	结束 方法
	方法 编辑通知变化()
	结束 方法
	方法 编辑压撤销(旧文本 : 文本, 旧光标 : 整数)
	结束 方法
	方法 编辑压重做(旧文本 : 文本, 旧光标 : 整数)
	结束 方法
	方法 编辑替换区间(起 : 整数, 止 : 整数, 新文本 : 文本, 记录撤销 : 逻辑型, 通知 : 逻辑型) : 整数
		返回 0
	结束 方法
	方法 插入编辑文本(新文本 : 文本)
	结束 方法
	方法 设置组词文本(新文本 : 文本)
	结束 方法
	方法 提交组词文本(新文本 : 文本)
	结束 方法
	方法 结束组词()
	结束 方法
	方法 取消组词()
	结束 方法
	方法 编辑删除(向前 : 逻辑型) : 逻辑型
		返回 假
	结束 方法
	方法 编辑设置选区(起 : 整数, 止 : 整数)
	结束 方法
	方法 编辑移动光标(方向 : 整数, 扩展选区 : 逻辑型)
	结束 方法
	方法 编辑行首尾(到行首 : 逻辑型, 扩展选区 : 逻辑型)
	结束 方法
	方法 编辑上下行(方向 : 整数) : 逻辑型
		返回 假
	结束 方法
	方法 编辑全选()
	结束 方法
	方法 编辑选中文本() : 文本
		返回 [[]]
	结束 方法
	方法 编辑复制()
	结束 方法
	方法 编辑剪切()
	结束 方法
	方法 编辑粘贴()
	结束 方法
	方法 编辑撤销()
	结束 方法
	方法 编辑重做()
	结束 方法
	方法 编辑提交()
	结束 方法
	方法 编辑占位显示() : 逻辑型
		返回 假
	结束 方法
	方法 编辑掩码文本() : 文本
		返回 [[]]
	结束 方法
	方法 编辑显示文本() : 文本
		返回 [[]]
	结束 方法
	方法 编辑区命中(横 : 小数, 纵 : 小数) : 逻辑型
		返回 假
	结束 方法
	方法 编辑点定位(横 : 小数, 纵 : 小数)
	结束 方法
	方法 编辑落光标(下标 : 整数)
	结束 方法
	方法 绘制编辑文本(画布 : 绘制画布, 左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 颜色 : 整数, 不透明度 : 小数, 粗体 : 逻辑型, 字距 : 小数)
	结束 方法
	方法 绘制编辑光标(画布 : 绘制画布, 左 : 小数, 上 : 小数, 宽 : 小数, 高 : 小数, 单行移 : 小数, 不透明度 : 小数)
	结束 方法
	方法 处理编辑按键(键码 : 整数, 码点 : 整数, 修饰 : 整数) : 逻辑型
		返回 假
	结束 方法
'''
EDIT_WINDOW_A_KERNEL = r'''	@静态
	方法 静态上屏(文本内容 : 文本, 是否组字 : 逻辑型)
		如果 当前窗口 == 空 则
			返回()
		结束 如果
		变量 窗口引用 : 绘制窗口 = 当前窗口
		窗口引用.处理上屏(文本内容, 是否组字)
	结束 方法

	@静态
	方法 静态结束组字()
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理结束组字()
		结束 如果
	结束 方法

	@静态
	方法 静态选区(起16 : 整数, 止16 : 整数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理选区(起16, 止16)
		结束 如果
	结束 方法

	// 命令码 1复制/2剪切/3粘贴/4全选（上下文菜单）。
	@静态
	方法 静态编辑命令(命令码 : 整数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理编辑命令(命令码)
		结束 如果
	结束 方法

	@静态
	方法 静态键盘高(像素高 : 整数, 密度值 : 小数)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理键盘高(像素高, 密度值)
		结束 如果
	结束 方法
'''
EDIT_WINDOW_A_STUB = r'''	// 能力裁剪：无 textEdit，窗口编辑静态回调以桩替代。
	@静态
	方法 静态上屏(文本内容 : 文本, 是否组字 : 逻辑型)
	结束 方法
	@静态
	方法 静态结束组字()
	结束 方法
	@静态
	方法 静态选区(起16 : 整数, 止16 : 整数)
	结束 方法
	@静态
	方法 静态编辑命令(命令码 : 整数)
	结束 方法
	@静态
	方法 静态键盘高(像素高 : 整数, 密度值 : 小数)
	结束 方法
'''
EDIT_WINDOW_B_KERNEL = r'''	// .t 侧粘贴/撤销后同步编辑器镜像并重启输入法
	// （IME 发起的变更不走此路，防清组字区）。
	@静态
	方法 编辑同步静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.同步编辑器镜像(组件)
			绘制平台.重启输入法(原生表面是否启用())
		结束 如果
	结束 方法

	@静态
	方法 编辑提交静态(组件 : 绘制组件基类)
		如果 当前窗口 != 空 则
			变量 窗口引用 : 绘制窗口 = 当前窗口
			窗口引用.处理编辑提交(组件)
		结束 如果
	结束 方法
'''
EDIT_WINDOW_B_STUB = r'''	// 能力裁剪：无 textEdit，窗口编辑同步静态以桩替代。
	@静态
	方法 编辑同步静态(组件 : 绘制组件基类)
	结束 方法
	@静态
	方法 编辑提交静态(组件 : 绘制组件基类)
	结束 方法
'''
EDIT_WINDOW_C_KERNEL = r'''	方法 同步编辑器镜像(组件 : 绘制组件基类)
		绘制平台.同步编辑器(组件.编辑文本, 绘制文本工具.码点转UTF16(组件.编辑文本, 组件.编辑选起), 绘制文本工具.码点转UTF16(组件.编辑文本, 组件.编辑选止), 组件.编辑输入类型, 组件.编辑动作, 组件.编辑多行)
	结束 方法

	方法 处理上屏(文本内容 : 文本, 是否组字 : 逻辑型)
		如果 焦点组件 == 空 则
			返回()
		结束 如果
		变量 当前焦点 : 绘制组件基类 = 焦点组件
		如果 当前焦点.编辑启用 == 假 则
			返回()
		结束 如果
		如果 是否组字 则
			当前焦点.设置组词文本(文本内容)
		否则
			当前焦点.提交组词文本(文本内容)
		结束 如果
		请求刷新显示()
	结束 方法

	方法 处理结束组字()
		如果 焦点组件 != 空 则
			变量 当前焦点 : 绘制组件基类 = 焦点组件
			当前焦点.结束组词()
			请求刷新显示()
		结束 如果
	结束 方法

	方法 处理选区(起16 : 整数, 止16 : 整数)
		如果 焦点组件 != 空 则
			变量 当前焦点 : 绘制组件基类 = 焦点组件
			如果 当前焦点.编辑启用 则
				当前焦点.编辑设置选区(绘制文本工具.UTF16转码点(当前焦点.编辑文本, 起16), 绘制文本工具.UTF16转码点(当前焦点.编辑文本, 止16))
			结束 如果
		结束 如果
	结束 方法

	方法 处理编辑命令(命令码 : 整数)
		如果 焦点组件 == 空 则
			返回()
		结束 如果
		变量 当前焦点 : 绘制组件基类 = 焦点组件
		如果 当前焦点.编辑启用 == 假 则
			返回()
		结束 如果
		如果 命令码 == 1 则
			当前焦点.编辑复制()
		否则 命令码 == 2
			当前焦点.编辑剪切()
		否则 命令码 == 3
			当前焦点.编辑粘贴()
		否则 命令码 == 4
			当前焦点.编辑全选()
		结束 如果
		请求刷新显示()
	结束 方法

	方法 处理编辑提交(组件 : 绘制组件基类)
		如果 组件.编辑动作 == 0 则
			键盘已请求 = 假
			绘制平台.显示输入法(假)
		否则 组件.编辑动作 == 1
			本对象.焦点移动(1)
		结束 如果
	结束 方法

	方法 处理键盘高(像素高 : 整数, 密度值 : 小数)
		变量 新高 : 小数 = 0.0
		如果 密度值 > 0.0 则
			新高 = (像素高 : 小数) / 密度值
		结束 如果
		如果 新高 != 键盘高 则
			键盘高 = 新高
			如果 键盘高 <= 0.0 则
				根平移量 = 0.0
			结束 如果
			请求刷新显示()
		结束 如果
	结束 方法
'''
EDIT_WINDOW_C_STUB = r'''	// 能力裁剪：无 textEdit，窗口编辑处理以桩替代。
	方法 同步编辑器镜像(组件 : 绘制组件基类)
	结束 方法
	方法 处理上屏(文本内容 : 文本, 是否组字 : 逻辑型)
	结束 方法
	方法 处理结束组字()
	结束 方法
	方法 处理选区(起16 : 整数, 止16 : 整数)
	结束 方法
	方法 处理编辑命令(命令码 : 整数)
	结束 方法
	方法 处理编辑提交(组件 : 绘制组件基类)
	结束 方法
	方法 处理键盘高(像素高 : 整数, 密度值 : 小数)
	结束 方法
'''

# ---------- 画笔盖印（BRUSH-MODEL.md 口径，生成期盖印） ----------
# 笔画图层在生成期按模型面同算法展开为盖印子形表（步进
# spacing*size 补末点、渐细 sqrt、速度/压感调宽、散布/抖动
# LCG 每印固定抽 4 数、种子 FNV-1a 派生、笔尖展平后弧长
# 重采样 32 点）；内核只做 softness/grain/glow 渲染与命中。
# 数值口径与 tools/drawlib.py _brush_commands 一致，导出器
# exporter-t 展开面同算法双实现，生成物逐字节等价。
BRUSH_TIP_N = 32
BRUSH_MAX_STAMPS = 10000
BRUSH_PARAM_SPEC = {
    "spacing": (0.25, 0.02, 4.0), "scatter": (0.0, 0.0, 2.0),
    "angleFollow": (1.0, 0.0, 1.0), "baseAngle": (0.0, -360.0, 360.0),
    "angleJitter": (0.0, 0.0, 180.0), "sizeJitter": (0.0, 0.0, 1.0),
    "taperStart": (0.0, 0.0, 1.0), "taperEnd": (0.0, 0.0, 1.0),
    "speedWidth": (0.0, -1.0, 1.0), "pressureWidth": (0.0, 0.0, 1.0),
    "opacity": (1.0, 0.0, 1.0), "flow": (1.0, 0.0, 1.0),
    "grain": (0.0, 0.0, 1.0), "softness": (0.0, 0.0, 1.0),
    "glow": (0.0, 0.0, 1.0), "stampCount": (1, 1, 16),
}
BRUSH_PARAM_ORDER = list(BRUSH_PARAM_SPEC)
# 渲染面参数 -> 生成变量名后缀（状态/变体覆盖可改，几何参数不重盖印）
BRUSH_RENDER_VARS = [("opacity", "画笔不透明"), ("flow", "画笔流量"),
                     ("grain", "画笔颗粒"), ("softness", "画笔软边"),
                     ("glow", "画笔发光")]
BRUSH_GEOMETRY_PARAMS = [k for k in BRUSH_PARAM_ORDER
                         if k not in dict(BRUSH_RENDER_VARS)]

class BrushError(ValueError):
    """具名画笔错误（code 同 BRUSH-MODEL.md §6）。"""
    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code

def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

def brush_flatten(shape):
    """形状展平（画笔口径同 drawlib flatten_shape：贝塞尔段
    64 步、椭圆 288 段、圆角每角 48 段、开放路径补末锚点）。"""
    stype = shape["type"]
    if stype == "ellipse":
        x, y, w, h = shape["rect"]
        return [(x + w / 2 + w / 2 * math.cos(2 * math.pi * i / 288),
                 y + h / 2 + h / 2 * math.sin(2 * math.pi * i / 288))
                for i in range(288)]
    if stype == "roundRect":
        x, y, w, h = shape["rect"]
        r = min(shape.get("radius", 0), w / 2, h / 2)
        pts = []
        for cx, cy, start in [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                              (x + r, y + h - r, 90), (x + r, y + r, 180)]:
            for i in range(49):
                a = math.radians(start + 90 * i / 48)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts
    anchors = [tuple(a) for a in shape["anchors"]]
    handles = shape.get("handles") or [None] * len(anchors)
    closed = shape.get("closed", True)
    seg_count = len(anchors) if closed else len(anchors) - 1
    pts = []
    for i in range(seg_count):
        p0 = anchors[i]
        p1 = anchors[(i + 1) % len(anchors)]
        h0 = handles[i]
        h1 = handles[(i + 1) % len(anchors)]
        c1 = tuple(h0[1]) if h0 else p0
        c2 = tuple(h1[0]) if h1 else p1
        steps = 64 if (h0 or h1) else 1
        for s in range(steps):
            t = s / steps
            u = 1 - t
            pts.append((u**3*p0[0] + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*p1[0],
                        u**3*p0[1] + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*p1[1]))
    if not closed:
        pts.append(anchors[-1])
    return pts

def brush_resample(pts, count=BRUSH_TIP_N):
    """闭合弧长重采样（同 drawlib resample_closed）。"""
    if not pts:
        return []
    segs, total = [], 0.0
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, d)); total += d
    if total == 0:
        return [pts[0]] * count
    out, idx, acc = [], 0, 0.0
    for k in range(count):
        target = total * k / count
        while idx < len(segs) - 1 and acc + segs[idx][2] < target:
            acc += segs[idx][2]; idx += 1
        a, b, d = segs[idx]
        t = 0.0 if d == 0 else (target - acc) / d
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out

def _brush_check_params(params, where):
    if params is None:
        return
    if not isinstance(params, dict):
        raise BrushError("bad-brush-params", f"{where} params 须为对象")
    for key, value in params.items():
        spec = BRUSH_PARAM_SPEC.get(key)
        if spec is None:
            raise BrushError("unknown-brush-param", f"未知画笔参数：{key}")
        _, lo, hi = spec
        if key == "stampCount":
            if not (isinstance(value, int) and not isinstance(value, bool)
                    and lo <= value <= hi):
                raise BrushError("bad-brush-param",
                                 f"stampCount 须为 {lo}..{hi} 整数：{value!r}")
        elif not (_is_num(value) and lo <= value <= hi):
            raise BrushError("bad-brush-param",
                             f"画笔参数 {key} 须在 {lo}..{hi}：{value!r}")
    taper = (params.get("taperStart", 0) + params.get("taperEnd", 0)
             if _is_num(params.get("taperStart", 0))
             and _is_num(params.get("taperEnd", 0)) else 0)
    if taper > 1:
        raise BrushError("bad-brush-taper", "taperStart+taperEnd 须不大于 1")

def brush_stamps(lib, layer, brush_spec):
    """笔画图层 -> 盖印表（图层设计坐标，未经实例/布局变换）。

    返回 {brush_id, params（合并后全量）, def_params（缺省+定义）,
    size, stamps:[{center,size,angle,paths}]}。具名错误抛 BrushError。
    """
    lid = layer["id"]
    if not isinstance(brush_spec, dict) or \
            ("ref" in brush_spec) == ("definition" in brush_spec):
        raise BrushError("bad-brush-layer",
                         f"brush 须恰有 ref 或 definition 之一（图层 {lid}）")
    if "definition" in brush_spec:
        brush_def = brush_spec["definition"]
    else:
        table = {}
        for b in (lib or {}).get("brushes") or []:
            if isinstance(b, dict) and b.get("id") and b["id"] not in table:
                table[b["id"]] = b
        brush_def = table.get(brush_spec.get("ref"))
        if brush_def is None:
            raise BrushError(
                "unknown-brush",
                f"引用未知画笔：{brush_spec.get('ref')!r}"
                f"（图层 {lid}，须在 library.brushes 声明）")
    if not isinstance(brush_def, dict) or \
            ("tipPath" in brush_def) == ("motif" in brush_def):
        raise BrushError("bad-brush-tip",
                         f"画笔须恰有 tipPath 或 motif 之一（图层 {lid}）")
    _brush_check_params(brush_def.get("params"), "画笔定义")
    _brush_check_params(brush_spec.get("params"), "笔画")
    size = brush_spec.get("size", 16)
    if not (_is_num(size) and 0 < size <= 512):
        raise BrushError("bad-brush-size",
                         f"brush.size 须在 (0,512]（图层 {lid}）")
    fill = layer.get("fill") or {}
    if ("token" in fill) == ("color" in fill):
        raise BrushError("bad-brush-paint",
                         f"笔画 fill 须恰有 token/color（图层 {lid}）")
    def_params = {k: spec[0] for k, spec in BRUSH_PARAM_SPEC.items()}
    def_params.update(brush_def.get("params") or {})
    params = dict(def_params)
    params.update(brush_spec.get("params") or {})
    if params["taperStart"] + params["taperEnd"] > 1:
        raise BrushError("bad-brush-taper",
                         f"taperStart+taperEnd 大于 1（图层 {lid}）")
    if "tipPath" in brush_def:
        tip_shapes = [brush_def["tipPath"]]
    else:
        tip_shapes = (brush_def.get("motif") or {}).get("paths") or []
        if not tip_shapes:
            raise BrushError("bad-brush-motif",
                             f"motif.paths 须为非空数组（图层 {lid}）")
    tip_outlines = [brush_resample(brush_flatten(s)) for s in tip_shapes]
    shape = layer["shape"]
    if shape.get("type") != "path":
        raise BrushError("bad-brush-shape",
                         f"笔画 shape 须为 path（图层 {lid}）")
    pts = brush_flatten(shape)
    closed = bool(shape.get("closed", True))
    seg_count = len(pts) if closed else len(pts) - 1
    segs, total = [], 0.0
    for i in range(max(seg_count, 0)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, d)); total += d
    step = params["spacing"] * size
    if total == 0:
        positions = [0.0]
    else:
        count = int(total / step)
        positions = [i * step for i in range(count + 1)]
        if total - positions[-1] > 1e-9:
            positions.append(total)
    stamp_total = len(positions) * int(params["stampCount"])
    if stamp_total > BRUSH_MAX_STAMPS:
        raise BrushError(
            "brush-stamp-overflow",
            f"笔画盖印数 {stamp_total} 超上限 {BRUSH_MAX_STAMPS}"
            f"（图层 {lid}，加大 spacing 或减小 size）")
    given = brush_spec.get("seed")
    if given is not None:
        if not (isinstance(given, int) and not isinstance(given, bool)
                and 0 <= given <= 0xFFFFFFFF):
            raise BrushError("bad-brush-seed",
                             f"brush.seed 须为 0..4294967295 整数（图层 {lid}）")
        state = given if given else 0x9E3779B9
    else:
        parts = [str(lid), str(brush_def.get("id")), format(size, ".6g")]
        parts += [format(params[k], ".6g") for k in BRUSH_PARAM_ORDER]
        state = 2166136261
        for byte in "|".join(parts).encode("utf-8"):
            state = ((state ^ byte) * 16777619) & 0xFFFFFFFF
        if not state:
            state = 0x9E3779B9
    samples = brush_spec.get("samples")

    def sample_at(u, key, fallback):
        sp = [(sm["at"], sm[key]) for sm in samples or []
              if isinstance(sm, dict) and key in sm and _is_num(sm.get("at"))]
        if not sp:
            return fallback
        if u <= sp[0][0]:
            return sp[0][1]
        if u >= sp[-1][0]:
            return sp[-1][1]
        for (a0, v0), (a1, v1) in zip(sp, sp[1:]):
            if a0 <= u <= a1:
                return v0 if a1 == a0 else v0 + (v1 - v0) * (u - a0) / (a1 - a0)
        return sp[-1][1]

    def draw():
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return state / 4294967296.0

    stamps = []
    seg_idx, acc = 0, 0.0
    for s in positions:
        while seg_idx < len(segs) - 1 and acc + segs[seg_idx][2] < s:
            acc += segs[seg_idx][2]; seg_idx += 1
        if segs:
            a, b, d = segs[seg_idx]
            t = 0.0 if d == 0 else min(1.0, max(0.0, (s - acc) / d))
            cx, cy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            tangent = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) \
                if d else params["baseAngle"]
        else:
            cx, cy = pts[0]
            tangent = params["baseAngle"]
        u = 0.0 if total == 0 else s / total
        taper = 1.0
        if params["taperStart"] > 0:
            taper = min(taper, math.sqrt(min(1.0, u / params["taperStart"])))
        if params["taperEnd"] > 0:
            taper = min(taper, math.sqrt(
                min(1.0, (1.0 - u) / params["taperEnd"])))
        speed = sample_at(u, "speed", 0.0)
        pressure = sample_at(u, "pressure", 1.0)
        speed_factor = 1.0 - params["speedWidth"] * 0.7 * min(
            1.0, max(0.0, speed / 800.0))
        pressure_factor = (1.0 - params["pressureWidth"]) \
            + params["pressureWidth"] * min(1.0, max(0.0, pressure))
        delta = (tangent - params["baseAngle"] + 180.0) % 360.0 - 180.0
        follow_angle = params["baseAngle"] + delta * params["angleFollow"]
        tx = math.cos(math.radians(tangent))
        ty = math.sin(math.radians(tangent))
        for _ in range(int(params["stampCount"])):
            r_along, r_perp, r_size, r_angle = draw(), draw(), draw(), draw()
            off_along = (r_along * 2 - 1) * params["scatter"] * size
            off_perp = (r_perp * 2 - 1) * params["scatter"] * size
            center = (cx + tx * off_along - ty * off_perp,
                      cy + ty * off_along + tx * off_perp)
            factor = taper * speed_factor * pressure_factor * (
                1.0 + (r_size * 2 - 1) * params["sizeJitter"])
            factor = min(4.0, max(0.02, factor))
            stamp_size = size * factor
            angle = follow_angle + (r_angle * 2 - 1) * params["angleJitter"]
            ca = math.cos(math.radians(angle))
            sa = math.sin(math.radians(angle))
            paths = [[(center[0] + (x * ca - y * sa) * stamp_size,
                       center[1] + (x * sa + y * ca) * stamp_size)
                      for x, y in outline] for outline in tip_outlines]
            stamps.append({"center": center, "size": stamp_size,
                           "angle": angle, "paths": paths})
    return {"brush_id": brush_def.get("id"), "params": params,
            "def_params": def_params, "size": size, "stamps": stamps}

def model_has_brush(comps):
    return any(isinstance(layer.get("brush"), dict)
               for comp in comps for layer in comp.get("layers", []))

# 内核画笔段（仅含画笔模型生成，无画笔生成物逐字节不变）：
# 绘制画布共享算法走各载体 填充多边形（安卓 Canvas / 原生
# 扫描线），softness 多遍缩放 alpha 羽化、glow 同色放大
# 多遍模糊层、grain 确定性网格镂空（哈希定格，强度生效）。
BRUSH_CANVAS_KERNEL = r'''
	// 画笔盖印渲染（双载体同算法）：顶点表起点处点数个点
	// 为一印子形（32 点），中心/印宽供软边与发光缩放。
	// 发光先画同色放大低 alpha 多遍（半径约 glow*印宽），
	// 软边多遍缩放 alpha 羽化，颗粒在印内确定性网格镂空。
	方法 画笔缩放填充(源表 : 小数[], 点数 : 整数, 中心横 : 小数, 中心纵 : 小数, 缩放 : 小数, 颜色 : 整数, 不透明度 : 小数)
		变量 临时表 : 小数[512]
		变量 i : 整数 = 0
		循环(i < 点数)
			临时表[i * 2] = 中心横 + (源表[i * 2] - 中心横) * 缩放
			临时表[i * 2 + 1] = 中心纵 + (源表[i * 2 + 1] - 中心纵) * 缩放
			i = i + 1
		结束 循环
		本对象.填充多边形(临时表, 点数, 颜色, 不透明度)
	结束 方法

	方法 画笔颗粒填充(源表 : 小数[], 点数 : 整数, 中心横 : 小数, 中心纵 : 小数, 印宽 : 小数, 颜色 : 整数, 不透明度 : 小数, 颗粒 : 小数, 序号 : 整数)
		变量 最小横 : 小数 = 源表[0]
		变量 最大横 : 小数 = 源表[0]
		变量 最小纵 : 小数 = 源表[1]
		变量 最大纵 : 小数 = 源表[1]
		变量 i : 整数 = 1
		循环(i < 点数)
			如果 源表[i * 2] < 最小横 则
				最小横 = 源表[i * 2]
			结束 如果
			如果 源表[i * 2] > 最大横 则
				最大横 = 源表[i * 2]
			结束 如果
			如果 源表[i * 2 + 1] < 最小纵 则
				最小纵 = 源表[i * 2 + 1]
			结束 如果
			如果 源表[i * 2 + 1] > 最大纵 则
				最大纵 = 源表[i * 2 + 1]
			结束 如果
			i = i + 1
		结束 循环
		变量 格宽 : 小数 = 印宽 / 6.0
		如果 格宽 < 0.8 则
			格宽 = 0.8
		结束 如果
		变量 格横起 : 整数 = ((最小横 / 格宽) : 整数)
		如果 (格横起 : 小数) > 最小横 / 格宽 则
			格横起 = 格横起 - 1
		结束 如果
		变量 格横止 : 整数 = ((最大横 / 格宽) : 整数)
		如果 (格横止 : 小数) > 最大横 / 格宽 则
			格横止 = 格横止 - 1
		结束 如果
		变量 格纵起 : 整数 = ((最小纵 / 格宽) : 整数)
		如果 (格纵起 : 小数) > 最小纵 / 格宽 则
			格纵起 = 格纵起 - 1
		结束 如果
		变量 格纵止 : 整数 = ((最大纵 / 格宽) : 整数)
		如果 (格纵止 : 小数) > 最大纵 / 格宽 则
			格纵止 = 格纵止 - 1
		结束 如果
		变量 当前表 : 小数[512]
		变量 中转表 : 小数[512]
		变量 格横 : 整数 = 格横起
		循环(格横 <= 格横止)
			变量 格纵 : 整数 = 格纵起
			循环(格纵 <= 格纵止)
				变量 哈希 : 整数 = ((格横 % 10007) * 3747 + (格纵 % 10007) * 6683 + 序号 * 2247) % 10000
				如果 哈希 < 0 则
					哈希 = 哈希 + 10000
				结束 如果
				如果 (哈希 : 小数) / 10000.0 >= 颗粒 * 0.55 则
					变量 当前数 : 整数 = 点数
					变量 k : 整数 = 0
					循环(k < 点数 * 2)
						当前表[k] = 源表[k]
						k = k + 1
					结束 循环
					变量 面 : 整数 = 0
					循环(面 < 4 且 当前数 > 0)
						变量 界 : 小数 = (格横 : 小数) * 格宽
						变量 轴 : 整数 = 0
						变量 保大 : 逻辑型 = 真
						如果 面 == 1 则
							界 = ((格横 + 1) : 小数) * 格宽
							保大 = 假
						否则 面 == 2
							界 = (格纵 : 小数) * 格宽
							轴 = 1
						否则 面 == 3
							界 = ((格纵 + 1) : 小数) * 格宽
							轴 = 1
							保大 = 假
						结束 如果
						变量 中转数 : 整数 = 0
						变量 e : 整数 = 0
						循环(e < 当前数)
							变量 下一 : 整数 = e + 1
							如果 下一 >= 当前数 则
								下一 = 0
							结束 如果
							变量 横1 : 小数 = 当前表[e * 2]
							变量 纵1 : 小数 = 当前表[e * 2 + 1]
							变量 横2 : 小数 = 当前表[下一 * 2]
							变量 纵2 : 小数 = 当前表[下一 * 2 + 1]
							变量 值1 : 小数 = 横1
							变量 值2 : 小数 = 横2
							如果 轴 == 1 则
								值1 = 纵1
								值2 = 纵2
							结束 如果
							变量 内1 : 逻辑型 = 值1 >= 界
							变量 内2 : 逻辑型 = 值2 >= 界
							如果 保大 == 假 则
								内1 = 值1 <= 界
								内2 = 值2 <= 界
							结束 如果
							如果 内1 则
								中转表[中转数 * 2] = 横1
								中转表[中转数 * 2 + 1] = 纵1
								中转数 = 中转数 + 1
							结束 如果
							如果 内1 != 内2 则
								变量 比例 : 小数 = (界 - 值1) / (值2 - 值1)
								中转表[中转数 * 2] = 横1 + (横2 - 横1) * 比例
								中转表[中转数 * 2 + 1] = 纵1 + (纵2 - 纵1) * 比例
								中转数 = 中转数 + 1
							结束 如果
							e = e + 1
						结束 循环
						k = 0
						循环(k < 中转数 * 2)
							当前表[k] = 中转表[k]
							k = k + 1
						结束 循环
						当前数 = 中转数
						面 = 面 + 1
					结束 循环
					如果 当前数 >= 3 则
						变量 格不透明 : 小数 = 不透明度 * (0.7 + 0.3 * ((哈希 % 100) : 小数) / 100.0)
						本对象.填充多边形(当前表, 当前数, 颜色, 格不透明)
					结束 如果
				结束 如果
				格纵 = 格纵 + 1
			结束 循环
			格横 = 格横 + 1
		结束 循环
	结束 方法

	方法 画笔盖印多边形(顶点 : 小数[], 起点 : 整数, 点数 : 整数, 中心横 : 小数, 中心纵 : 小数, 印宽 : 小数, 颜色 : 整数, 不透明度 : 小数, 软边 : 小数, 颗粒 : 小数, 发光 : 小数, 序号 : 整数)
		如果 点数 < 3 或 不透明度 <= 0.0
				或 本对象.视口相交(中心横 - 印宽 * 2.0,
					中心纵 - 印宽 * 2.0, 中心横 + 印宽 * 2.0,
					中心纵 + 印宽 * 2.0, 8.0) == 假 则
			返回()
		结束 如果
		变量 本表 : 小数[512]
		变量 i : 整数 = 0
		循环(i < 点数)
			本表[i * 2] = 顶点[(起点 + i) * 2]
			本表[i * 2 + 1] = 顶点[(起点 + i) * 2 + 1]
			i = i + 1
		结束 循环
		变量 软 : 小数 = 软边
		如果 软 < 0.0 则
			软 = 0.0
		结束 如果
		如果 软 > 1.0 则
			软 = 1.0
		结束 如果
		变量 粒 : 小数 = 颗粒
		如果 粒 < 0.0 则
			粒 = 0.0
		结束 如果
		如果 粒 > 1.0 则
			粒 = 1.0
		结束 如果
		变量 光 : 小数 = 发光
		如果 光 < 0.0 则
			光 = 0.0
		结束 如果
		如果 光 > 1.0 则
			光 = 1.0
		结束 如果
		如果 光 > 0.0 则
			变量 遍 : 整数 = 3
			循环(遍 >= 1)
				变量 光缩放 : 小数 = 1.0 + 2.0 * 光 * (遍 : 小数) / 3.0
				变量 光不透明 : 小数 = 不透明度 * (0.18 - 0.035 * (遍 : 小数))
				本对象.画笔缩放填充(本表, 点数, 中心横, 中心纵, 光缩放, 颜色, 光不透明)
				遍 = 遍 - 1
			结束 循环
		结束 如果
		变量 本体不透明 : 小数 = 不透明度
		如果 软 > 0.0 则
			本对象.画笔缩放填充(本表, 点数, 中心横, 中心纵, 1.0 + 0.4 * 软, 颜色, 不透明度 * 0.28)
			本对象.画笔缩放填充(本表, 点数, 中心横, 中心纵, 1.0 + 0.2 * 软, 颜色, 不透明度 * 0.42)
			本体不透明 = 不透明度 * (1.0 - 0.3 * 软)
		结束 如果
		如果 粒 > 0.0 则
			本对象.画笔颗粒填充(本表, 点数, 中心横, 中心纵, 印宽, 颜色, 本体不透明, 粒, 序号)
		否则
			本对象.填充多边形(本表, 点数, 颜色, 本体不透明)
		结束 如果
	结束 方法
'''

BRUSH_HIT_KERNEL = r'''
	// 画笔命中：跟随全部盖印子形（射线法），非笔画包围盒。
	方法 点在多边形段(顶点 : 小数[], 起点 : 整数, 点数 : 整数, 横 : 小数, 纵 : 小数) : 逻辑型
		变量 内 : 逻辑型 = 假
		变量 e : 整数 = 0
		循环(e < 点数)
			变量 下一 : 整数 = e + 1
			如果 下一 >= 点数 则
				下一 = 0
			结束 如果
			变量 纵1 : 小数 = 顶点[(起点 + e) * 2 + 1]
			变量 纵2 : 小数 = 顶点[(起点 + 下一) * 2 + 1]
			如果 (纵1 <= 纵 且 纵2 > 纵) 或 (纵2 <= 纵 且 纵1 > 纵) 则
				变量 横1 : 小数 = 顶点[(起点 + e) * 2]
				变量 横2 : 小数 = 顶点[(起点 + 下一) * 2]
				变量 交横 : 小数 = 横1 + (纵 - 纵1) * (横2 - 横1) / (纵2 - 纵1)
				如果 横 < 交横 则
					内 = 内 == 假
				结束 如果
			结束 如果
			e = e + 1
		结束 循环
		返回 内
	结束 方法

	方法 画笔命中(顶点 : 小数[], 印数 : 整数, 子形数 : 整数, 横 : 小数, 纵 : 小数) : 逻辑型
		变量 总形 : 整数 = 印数 * 子形数
		变量 形 : 整数 = 0
		循环(形 < 总形)
			如果 本对象.点在多边形段(顶点, 形 * 32, 32, 横, 纵) 则
				返回 真
			结束 如果
			形 = 形 + 1
		结束 循环
		返回 假
	结束 方法

	// 画笔图层绘制：描述 R;子形数,印数;渲染参数5;动画|块。
	方法 描述绘制画笔(画布 : 绘制画布, 序 : 整数, 描述 : 文本)
		变量 状态 : 描述图层状态 = 本对象.取描述状态(序)
		如果 本对象.描述样式命中(状态, 描述) == 假 则
			变量 块表 : 文本[32]
			变量 块数 : 整数 = 描述工具.分段(描述, 124, 块表, 32)
			变量 头表 : 文本[6]
			变量 头数 : 整数 = 描述工具.分段(块表[0], 59, 头表, 6)
			变量 形表 : 文本[2]
			变量 形数 : 整数 = 描述工具.分段(头表[1], 44, 形表, 2)
			状态.缓存子形数 = 描述工具.解析整数(形表[0])
			状态.缓存印数 = 描述工具.解析整数(形表[1])
			变量 参表 : 文本[5]
			变量 参个数 : 整数 = 描述工具.分段(头表[2], 44, 参表, 5)
			变量 b : 整数 = 0
			循环(b < 5)
				描述画笔参数[b] = 描述工具.解析数(参表[b])
				b = b + 1
			结束 循环
			本对象.描述样式重置()
			本对象.描述应用全部块(块表, 1, 块数, 状态)
			状态.缓存动画串 = 头表[3]
			本对象.描述样式存入(状态, 描述)
		结束 如果
		变量 子形数 : 整数 = 状态.缓存子形数
		变量 印数 : 整数 = 状态.缓存印数
		本对象.描述动画不透明(状态, 状态.缓存动画串)
		如果 描述图层可见 == 假 或 描述填充种类 != 1 则
			返回()
		结束 如果
		画布.设置混合模式(描述混合模式)
		变量 横比 : 小数 = 实际宽度 / 本对象.设计宽度()
		变量 纵比 : 小数 = 实际高度 / 本对象.设计高度()
		变量 当前中心别名 : 小数[] = 状态.当前中心表
		变量 印宽别名 : 小数[] = 状态.印宽表
		变量 印序 : 整数 = 0
		循环(印序 < 印数)
			变量 子序 : 整数 = 0
			循环(子序 < 子形数)
				画布.画笔盖印多边形(状态.当前表,
					(印序 * 子形数 + 子序) * 32, 32,
					当前中心别名[印序 * 2],
					当前中心别名[印序 * 2 + 1],
					印宽别名[印序] * (横比 + 纵比) / 2.0,
					描述填充色,
					描述不透明 * 描述画笔参数[0] *
						描述画笔参数[1],
					描述画笔参数[3], 描述画笔参数[2],
					描述画笔参数[4],
					印序 * 子形数 + 子序)
				子序 = 子序 + 1
			结束 循环
			印序 = 印序 + 1
		结束 循环
		画布.设置混合模式(0)
	结束 方法
'''

# 共享内核绳包（③ 2026-12-26）：内核抽为「绘制内核」绳包依赖，
# 版本锁定；导出库只留组件+字形+元数据+依赖声明。宿主绳包机制
# 无传递依赖解析（lib.json 未知字段忽略、引用=目录存在），引用
# 工程须同时把 绘制内核 与导出库放进 绳包/；--embed-kernel 为
# 内嵌回退（单绳包自含，旧形态）。字形仍随库（字符集逐库不同，
# 内核以非限定名引用 绘制字形，跨包解析已探针实证）。
KERNEL_ROPE_NAME = "绘制内核"
KERNEL_PKG = "绘制.内核"
KERNEL_VERSION = "1.0.0"

def kernel_capabilities(lib, comps):
    """能力裁剪判定（双导出器同口径，确定性）：
    brush=任一图层 brush；edit=required 含 textEdit/
    imeComposition/clipboard/keyboardAvoidance 或任一行为
    textEdit/input；glass=required 含 backdropBlur 或任一处
    fill.backdrop（递归）。"""
    # optional 只声明可选用、生成代码未必用到，不作裁剪依据；
    # 实际使用由 required + 行为/填充递归判定。
    declared = lib.get("capabilities") or {}
    caps = set(declared.get("required") or [])
    def has_backdrop(node):
        if isinstance(node, dict):
            fill = node.get("fill")
            if isinstance(fill, dict) and fill.get("backdrop"):
                return True
            return any(has_backdrop(v) for v in node.values())
        if isinstance(node, list):
            return any(has_backdrop(v) for v in node)
        return False
    has_edit = bool(caps & {"textEdit", "imeComposition",
                            "clipboard", "keyboardAvoidance"}) or any(
        (beh.get("primitive") in ("textEdit", "input"))
        for comp in comps for beh in comp.get("behaviors", []))
    has_glass = "backdropBlur" in caps or any(
        has_backdrop(comp) for comp in comps)
    return {"brush": model_has_brush(comps), "edit": has_edit,
            "glass": has_glass}

def render_kernel(pkg, has_brush, has_edit=True, has_glass=True):
    text = KERNEL.replace("__PKG__", pkg)
    text = text.replace("__BRUSH_CANVAS__",
                        BRUSH_CANVAS_KERNEL if has_brush else "")
    text = text.replace("__BRUSH_HIT__",
                        BRUSH_HIT_KERNEL if has_brush else "")
    for name, keep in (("EDIT_PLATFORM", has_edit),
                       ("EDIT_BASE", has_edit),
                       ("EDIT_WINDOW_A", has_edit),
                       ("EDIT_WINDOW_B", has_edit),
                       ("EDIT_WINDOW_C", has_edit),
                       ("GLASS_COLOR", has_glass),
                       ("GLASS_ANDROID", has_glass),
                       ("GLASS_RASTER", has_glass)):
        text = text.replace(
            "__" + name + "__",
            globals()[name + ("_KERNEL" if keep else "_STUB")].rstrip("\n"))
    return text

# ---------- 字形点阵（原生载体文字） ----------
def gen_glyphs(pkg, chars):
    rows_by_char, warn = {}, None
    try:
        from PIL import Image, ImageDraw, ImageFont
        font_path = None
        for cand in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
            if os.path.exists(cand):
                font_path = cand; break
        if not font_path:
            raise RuntimeError("no font found")
        font = ImageFont.truetype(font_path, 28)
        for ch in chars:
            img = Image.new("L", (32, 32), 0)
            ImageDraw.Draw(img).text((2, 2), ch, font=font, fill=255)
            px = img.tobytes()  # 一次取全部像素，勿逐像素 getpixel
            rows = []
            for y in range(32):
                bits = 0
                base = y * 32
                for x in range(32):
                    if px[base + x] > 100:
                        bits |= 1 << (31 - x)
                rows.append(bits - 2**32 if bits >= 2**31 else bits)
            rows_by_char[ch] = rows
    except Exception as e:
        warn = f"字形点阵未生成（{e}）：原生文字走系统字体光栅，缺字回退方框"
        print("警告: " + warn, file=sys.stderr)
        rows_by_char = {}
    # 打包表（旧逐字/逐行 if 链 121 字约 237KB）：码点表每字
    # 4 字符、点阵表每行 6 字符（高/低半字各 3 字符），字母表
    # A-Za-z0-9+/（值 0..63）；半字组合避开有符号溢出
    # （高>=32768 时 (高-65536)*65536+低）。空表=无点阵骨架，
    # 与 .t 导出器生成字形骨架逐字节一致。
    alpha = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"
             "abcdefghijklmnopqrstuvwxyz0123456789+/")

    def enc3(v):
        return alpha[v >> 12] + alpha[(v >> 6) & 63] + alpha[v & 63]

    code_table = "".join(
        alpha[(ord(ch) >> 18) & 63] + enc3(ord(ch) & 0x3FFFF)
        for ch in rows_by_char)
    bits_table = "".join(
        enc3((bits >> 16) & 0xFFFF) + enc3(bits & 0xFFFF)
        for rows in rows_by_char.values() for bits in rows)
    lines = [f"包名 {pkg}", "",
             "// 生成字形点阵 32x32（原生回退；系统字体优先，集外方框）。",
             "// 数据打包：码点表每字 4 字符、点阵表每行 6 字符"
             "（半字各 3 字符，字母表 A-Za-z0-9+/）。",
             "@全局类", "类 绘制字形",
             "\t@静态", "\t变量 解码码点 : 整数 = 0",
             "\t@静态", "\t变量 解码字节数 : 整数 = 0",
             "\t@静态", f"\t变量 字形数 : 整数 = {len(rows_by_char)}",
             "\t@静态", f"\t变量 码点表 : 文本 = [[{code_table}]]",
             "\t@静态", f"\t变量 点阵表 : 文本 = [[{bits_table}]]", ""]
    lines += ["\t@静态", "\t方法 解码(文本内容 : 文本, 索引 : 整数)",
              "\t\t变量 首字节 : 整数 = 文本取字节(文本内容, 索引)",
              "\t\t解码码点 = 65533", "\t\t解码字节数 = 1",
              "\t\t如果 首字节 == 0 则",
              "\t\t\t解码码点 = 0",
              "\t\t\t解码字节数 = 0",
              "\t\t\t返回()",
              "\t\t结束 如果",
              "\t\t如果 首字节 < 128 则",
              "\t\t\t解码码点 = 首字节",
              "\t\t\t返回()",
              "\t\t结束 如果",
              "\t\t变量 需要 : 整数 = 0", "\t\t变量 码点 : 整数 = 0",
              "\t\t如果 首字节 >= 194 且 首字节 <= 223 则",
              "\t\t\t需要 = 2",
              "\t\t\t码点 = 首字节 & 31",
              "\t\t否则 首字节 >= 224 且 首字节 <= 239",
              "\t\t\t需要 = 3",
              "\t\t\t码点 = 首字节 & 15",
              "\t\t否则 首字节 >= 240 且 首字节 <= 244",
              "\t\t\t需要 = 4",
              "\t\t\t码点 = 首字节 & 7",
              "\t\t否则", "\t\t\t返回()", "\t\t结束 如果",
              "\t\t变量 i : 整数 = 1", "\t\t循环(i < 需要)",
              "\t\t\t变量 续字节 : 整数 = 文本取字节(文本内容, 索引 + i)",
              "\t\t\t如果 续字节 < 128 或 续字节 > 191 则",
              "\t\t\t\t返回()", "\t\t\t结束 如果",
              "\t\t\t码点 = 码点 * 64 + (续字节 & 63)",
              "\t\t\ti = i + 1", "\t\t结束 循环",
              "\t\t解码码点 = 码点", "\t\t解码字节数 = 需要",
              "\t结束 方法", "",
              "\t@静态", "\t方法 是否宽字(码点 : 整数) : 逻辑型",
              "\t\t返回 码点 >= 4352", "\t结束 方法", "",
              "\t@静态", "\t方法 数字值(字节 : 整数) : 整数",
              "\t\t如果 字节 >= 65 且 字节 <= 90 则",
              "\t\t\t返回 字节 - 65", "\t\t结束 如果",
              "\t\t如果 字节 >= 97 且 字节 <= 122 则",
              "\t\t\t返回 字节 - 71", "\t\t结束 如果",
              "\t\t如果 字节 >= 48 且 字节 <= 57 则",
              "\t\t\t返回 字节 + 4", "\t\t结束 如果",
              "\t\t如果 字节 == 43 则",
              "\t\t\t返回 62", "\t\t结束 如果",
              "\t\t返回 63", "\t结束 方法", "",
              "\t@静态", "\t方法 查找(码点 : 整数) : 整数",
              "\t\t变量 i : 整数 = 0",
              "\t\t循环(i < 字形数)",
              "\t\t\t变量 基 : 整数 = i * 4",
              "\t\t\t变量 值 : 整数 = ((数字值(文本取字节(码点表, 基)) * 64"
              " + 数字值(文本取字节(码点表, 基 + 1))) * 64"
              " + 数字值(文本取字节(码点表, 基 + 2))) * 64"
              " + 数字值(文本取字节(码点表, 基 + 3))",
              "\t\t\t如果 值 == 码点 则",
              "\t\t\t\t返回 i", "\t\t\t结束 如果",
              "\t\t\ti = i + 1", "\t\t结束 循环",
              "\t\t返回 -1", "\t结束 方法", "",
              "\t@静态", "\t方法 取半字(基 : 整数) : 整数",
              "\t\t返回 (数字值(文本取字节(点阵表, 基)) * 64"
              " + 数字值(文本取字节(点阵表, 基 + 1))) * 64"
              " + 数字值(文本取字节(点阵表, 基 + 2))",
              "\t结束 方法", "",
              "\t@静态", "\t方法 取行(索引 : 整数, 行 : 整数) : 整数",
              "\t\t如果 索引 < 0 或 索引 >= 字形数 或 行 < 0 或 行 > 31 则",
              "\t\t\t返回 0", "\t\t结束 如果",
              "\t\t变量 基 : 整数 = (索引 * 32 + 行) * 6",
              "\t\t变量 高 : 整数 = 取半字(基)",
              "\t\t变量 低 : 整数 = 取半字(基 + 3)",
              "\t\t如果 高 >= 32768 则",
              "\t\t\t返回 (高 - 65536) * 65536 + 低",
              "\t\t结束 如果",
              "\t\t返回 高 * 65536 + 低",
              "\t结束 方法", "结束 类", ""]
    return "\n".join(lines), warn, len(rows_by_char)

# ---------- 组件生成 ----------
# 生成期展开：嵌套实例与图标在生成期递归展开为扁平绘制
# 操作（母版改动重新生成即跟随）；顶层组件的变体/状态/
# 属性保留运行时分支，实例的变体/状态/overrides 在展开
# 时烘焙（令牌仍运行时解析，亮暗跟随）。覆盖序：
# 基础 < 变体 < 状态(hover<focused<pressed<selected<
# disabled) < 实例 overrides < 动画不透明度。
PROP_NAMES = {"text": "文字", "title": "标题", "body": "正文",
              "selected": "选中", "hover": "悬停", "focused": "聚焦",
              "subtitle": "副标题", "value": "值", "valueText": "值文本",
              "onAmount": "开关量", "expanded": "展开",
              "expandProgress": "展开进度", "scrollOffset": "滚动偏移",
              "label": "标签", "cancelText": "取消文字",
              "confirmText": "确认文字"}
EVENT_NAMES = {"clicked": "被单击", "selectionChanged": "选择变化",
               "valueChanged": "值变化", "scrollChanged": "滚动变化",
               "overlayChanged": "浮层变化", "longPressed": "被长按",
               "swiped": "被滑动", "dragged": "被拖动",
               "focusChanged": "焦点变化", "textChanged": "文字变化",
               "submitted": "已提交", "confirmed": "已确认",
               "cancelled": "已取消"}
AXIS_NAMES = {"size": "尺寸", "tone": "色调"}
STATE_ORDER = ["hover", "focused", "pressed", "selected", "expanded",
               "disabled"]
STATE_COND = {"hover": "内部悬停", "focused": "内部聚焦",
              "pressed": "内部按下", "selected": "内部选中",
              "expanded": "内部展开",
              "disabled": "内部可用 == 假"}
BASE_STATE_PROPS = {"selected", "hover", "focused", "expanded"}

def layer_natural_rect(layer):
    kind = layer.get("kind")
    if kind in ("text", "icon", "instance", "image") and layer.get("rect"):
        return list(layer["rect"])
    shape = layer.get("shape") or {}
    if shape.get("rect"):
        return list(shape["rect"])
    pts = flatten(shape)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]

def path_points(comp, layer_id):
    """positionBinding/valueDrag 路径几何（设计坐标折线点表）。"""
    layer = next((l for l in comp["layers"] if l["id"] == layer_id), None)
    if layer is None or layer.get("kind") != "path":
        return []
    pts = flatten(layer["shape"])
    if layer["shape"].get("closed") and pts:
        pts = pts + [pts[0]]
    return pts

def point_at_arc(pts, ratio):
    if not pts:
        return (0.0, 0.0)
    lengths = [math.hypot(pts[i+1][0]-pts[i][0], pts[i+1][1]-pts[i][1])
               for i in range(len(pts)-1)]
    target = sum(lengths) * max(0.0, min(1.0, ratio))
    acc = 0.0
    for i, seg in enumerate(lengths):
        if acc + seg >= target or i == len(lengths) - 1:
            t = (target - acc) / seg if seg > 0 else 0.0
            return (pts[i][0] + (pts[i+1][0]-pts[i][0]) * t,
                    pts[i][1] + (pts[i+1][1]-pts[i][1]) * t)
        acc += seg
    return pts[-1]

def layout_cells(comp, params):
    """layout 原语格矩形（设计坐标，口径同 drawlib layout_rects）。"""
    dw, dh = comp["designSize"]
    rect = params.get("rect") or [0, 0, dw, dh]
    padding = params.get("padding", 0)
    pad = [padding]*4 if isinstance(padding, (int, float)) else list(padding)
    pad_t, pad_r, pad_b, pad_l = pad
    avail_x, avail_y = rect[0] + pad_l, rect[1] + pad_t
    avail_w = max(0.0, rect[2] - pad_l - pad_r)
    avail_h = max(0.0, rect[3] - pad_t - pad_b)
    gap = params.get("gap", 0)
    items = list(params.get("items") or [])
    layers = {l["id"]: l for l in comp["layers"]}
    natural = {lid: layer_natural_rect(layers[lid]) for lid in items
               if lid in layers}
    direction = params.get("direction", "column")
    align = params.get("align", "stretch")
    justify = params.get("justify", "start")
    def cross(pos, avail, extent, mode):
        if mode == "center":
            return pos + (avail - extent) / 2, extent
        if mode == "end":
            return pos + avail - extent, extent
        if mode == "stretch":
            return pos, avail
        return pos, extent
    result = {}
    if direction in ("column", "row"):
        vertical = direction == "column"
        extents = [natural[lid][3 if vertical else 2] for lid in items]
        total = sum(extents) + gap * max(0, len(items) - 1)
        avail_main = avail_h if vertical else avail_w
        cursor = avail_y if vertical else avail_x
        extra = 0.0
        if justify == "center":
            cursor += (avail_main - total) / 2
        elif justify == "end":
            cursor += avail_main - total
        elif justify == "spaceBetween" and len(items) > 1:
            extra = max(0.0, (avail_main - total) / (len(items) - 1))
        for lid, extent in zip(items, extents):
            nat = natural[lid]
            if vertical:
                x, w = cross(avail_x, avail_w, nat[2], align)
                result[lid] = [x, cursor, w, nat[3]]
            else:
                y, h = cross(avail_y, avail_h, nat[3], align)
                result[lid] = [cursor, y, nat[2], h]
            cursor += extent + gap + extra
    elif direction == "stack":
        for lid in items:
            nat = natural[lid]
            if align == "stretch":
                result[lid] = [avail_x, avail_y, avail_w, avail_h]
                continue
            if justify in ("start", "spaceBetween"):
                x, w = nat[0], nat[2]
            else:
                x, w = cross(avail_x, avail_w, nat[2], justify)
            if align == "start":
                y, h = nat[1], nat[3]
            else:
                y, h = cross(avail_y, avail_h, nat[3], align)
            result[lid] = [x, y, w, h]
    elif direction == "grid":
        columns = params.get("columns") or max(
            1, math.ceil(math.sqrt(len(items)))) if items else 1
        rows = math.ceil(len(items) / columns) if items else 0
        cell_w = (avail_w - gap * (columns - 1)) / columns if columns else 0
        cell_h = (avail_h - gap * (rows - 1)) / rows if rows else 0
        for index, lid in enumerate(items):
            col, row = index % columns, index // columns
            cell_x = avail_x + col * (cell_w + gap)
            cell_y = avail_y + row * (cell_h + gap)
            nat = natural[lid]
            x, w = cross(cell_x, cell_w, min(nat[2], cell_w), align)
            y, h = cross(cell_y, cell_h, min(nat[3], cell_h),
                         justify if justify != "spaceBetween" else "center")
            if align == "stretch":
                y, h = cell_y, cell_h
            result[lid] = [x, y, w, h]
    return result

def behavior_of(comp, primitive):
    return next((b for b in comp.get("behaviors", [])
                 if b.get("primitive") == primitive), None)

def prop_of(comp, pid):
    return next((p for p in comp.get("properties", []) if p["id"] == pid),
                None)


def color_expr(spec):
    if spec is None:
        return None
    if spec.get("token"):
        return f"绘制主题.令牌({tstr(spec['token'])})"
    if spec.get("color"):
        return str(parse_color(spec["color"]))
    return None

def expand_ops(lib, comps_by_id, comp, ox, oy, sx, sy, ctx, prefix):
    """ctx: top(bool) fixed_state(list) fixed_variants(dict)
    prop_values(dict bind->literal) overrides(dict) constraints
    返回 ops 列表；坐标已变换到顶层组件设计坐标。"""
    ops = []
    seed_by_layer, seed_kind_by_layer = {}, {}
    op_by_layer, anim_kind_by_layer = {}, {}
    animations = comp.get("animations", [])
    for anim in animations:
        # seed 种类：1=appear（出现进度）2=progressBinding
        # （绑定进度，如滑杆/进度填充生长）；bound 胜 appear，
        # 同 anim_kind_by_layer 口径。旧版只认 appear，
        # fillBar 恒全满（值 70 填充 100% 根因）。
        skind = 2 if anim.get("progressBinding") else \
            1 if anim["id"] == "appear" else 0
        if not skind:
            continue
        for kf in anim.get("keyframes", []):
            for lid, fields in kf.get("layers", {}).items():
                if kf["at"] == 0 and fields.get("seed") and \
                        seed_kind_by_layer.get(lid, 0) <= skind:
                    seed_by_layer[lid] = fields["seed"]
                    seed_kind_by_layer[lid] = skind
    # 动画不透明度每图层只取一个动画、记 at=0/at=1 两端：
    # bound（首个 progressBinding 动画，drawlib evaluate 默认
    # scrub 口径、生成面绑定进度/缓动同源）优先于 appear
    # （id=appear 且无 progressBinding，出现进度通道）；同图层
    # 两者都有时 bound 胜、appear 不叠加。缺一端按 drawlib
    # _layer_opacity 补：该端无 opacity 且 born=fade 为 0，
    # 否则为图层基础不透明度——生成面乘法口径下即因子 1.0。
    bound_anim = next((a for a in animations
                       if a.get("progressBinding")), None)
    appear_anim = next((a for a in animations
                        if a["id"] == "appear"
                        and not a.get("progressBinding")), None)
    for kind, anim in (("appear", appear_anim), ("bound", bound_anim)):
        if anim is None:
            continue
        ends = {}
        for kf in anim.get("keyframes", []):
            if kf["at"] not in (0, 1):
                continue
            for lid, fields in kf.get("layers", {}).items():
                if fields.get("opacity") is not None:
                    ends.setdefault(lid, {})[kf["at"]] = fields["opacity"]
                elif fields.get("born") == "fade":
                    ends.setdefault(lid, {})[kf["at"]] = 0
        for lid, end in ends.items():
            op_by_layer[lid] = {0: end.get(0, 1.0), 1: end.get(1, 1.0)}
            anim_kind_by_layer[lid] = kind
    # 本层覆盖块：[(条件表达式或None, {图层id:{字段}})]
    blocks = []
    axes = comp.get("variantAxes", [])
    vo = comp.get("variantOverrides", {})
    for axis in axes:
        aid = axis["id"]
        for value, per_layer in vo.get(aid, {}).items():
            if ctx["top"]:
                cond = f"内部{AXIS_NAMES.get(aid, aid)} == {tstr(value)}"
                blocks.append((cond, per_layer))
            elif ctx["fixed_variants"].get(aid, axis.get("default")) == value:
                blocks.append((None, per_layer))
    so = comp.get("stateOverrides", {})
    for state in STATE_ORDER:
        if state not in so:
            continue
        if ctx["top"]:
            blocks.append((STATE_COND[state], so[state]))
        elif state in ctx["fixed_state"]:
            blocks.append((None, so[state]))
    if ctx.get("overrides"):
        blocks.append((None, ctx["overrides"]))

    def layer_blocks(lid):
        return [(cond, per[lid]) for cond, per in blocks if lid in per]

    for layer in comp["layers"]:
        lid = layer["id"]
        kind = layer["kind"]
        cons = ctx.get("constraints") or layer.get("constraints")
        top_layer = lid if ctx["top"] else ctx.get("top_layer", lid)
        if kind == "instance":
            child = comps_by_id[layer["component"]]
            rx, ry, rw, rh = layer["rect"]
            dw, dh = child["designSize"]
            state = layer.get("state", [])
            state = [state] if isinstance(state, str) else list(state)
            props = dict(layer.get("properties", {}))
            if props.get("selected") is True and "selected" not in state:
                state.append("selected")
            if props.get("expanded") is True and "expanded" not in state:
                state.append("expanded")
            sub_ctx = {"top": False, "fixed_state": state,
                       "fixed_variants": dict(layer.get("variants", {})),
                       "prop_values": props,
                       "overrides": layer.get("overrides", {}),
                       "constraints": layer.get("constraints"),
                       "top_layer": top_layer}
            child_ops = expand_ops(lib, comps_by_id, child,
                                   ox + rx * sx, oy + ry * sy,
                                   sx * rw / dw, sy * rh / dh,
                                   sub_ctx, prefix + lid + "/")
            # instance 外层 blend 作用于无自有 blend 的子 op
            # （base blend 为 normal 时回填，子层自有优先）
            inst_blend = layer.get("blend", "normal")
            if inst_blend != "normal":
                for child_op in child_ops:
                    if child_op["base"].get("blend", "normal") \
                            == "normal":
                        child_op["base"]["blend"] = inst_blend
            ops += child_ops
            continue
        if kind == "icon":
            icon = lib["icons"][layer["icon"]]
            vw, vh = icon["viewBox"]
            rx, ry, rw, rh = layer["rect"]
            for il in icon["layers"]:
                verts = resample_shape(il["shape"])
                verts = [(ox + (rx + x * rw / vw) * sx,
                          oy + (ry + y * rh / vh) * sy) for x, y in verts]
                base = {"fill": layer.get("fill") or il.get("fill"),
                        "stroke": il.get("stroke"),
                        "opacity": layer.get("opacity", 1),
                        "visible": layer.get("visible", True),
                        "blend": il.get("blend")
                        or layer.get("blend", "normal")}
                ops.append({"kind": "path", "id": prefix + lid,
                            "verts": verts, "base": base,
                            "blocks": layer_blocks(lid),
                            "constraints": cons, "seed": None, "seed_kind": 1,
                            "top_layer": top_layer,
                            "position_binding": None,
                            "anim_opacity": op_by_layer.get(lid),
                            "anim_kind": anim_kind_by_layer.get(lid)})
            continue
        if kind == "path" and isinstance(layer.get("brush"), dict):
            # 笔画图层：生成期盖印（烘焙覆盖先浅合并 brush，
            # 同 drawlib _apply_override；运行时块渲染参数在
            # 绘制段赋值，几何参数不重盖印并具名警告）
            blocks_l = layer_blocks(lid)
            brush_spec = dict(layer["brush"])
            for cond, fields in blocks_l:
                if cond is None and isinstance(fields.get("brush"), dict):
                    brush_spec = {**brush_spec, **fields["brush"]}
            result = brush_stamps(lib, layer, brush_spec)
            scale = (sx + sy) / 2
            stamps = []
            verts = []
            for st in result["stamps"]:
                center = (ox + st["center"][0] * sx,
                          oy + st["center"][1] * sy)
                paths = [[(ox + x * sx, oy + y * sy) for x, y in path]
                         for path in st["paths"]]
                stamps.append({"center": center,
                               "size": st["size"] * scale,
                               "angle": st["angle"], "paths": paths})
                for path in paths:
                    verts.extend(path)
            seed = seed_by_layer.get(lid)
            if seed:
                seed = (ox + seed[0] * sx, oy + seed[1] * sy)
            base = {"fill": layer.get("fill"),
                    "opacity": layer.get("opacity", 1),
                    "visible": layer.get("visible", True),
                    "blend": layer.get("blend", "normal")}
            binding = layer.get("positionBinding")
            if binding and not ctx["top"]:
                val = ctx["prop_values"].get(binding["property"])
                if val is None:
                    p = prop_of(comp, binding["property"]) or {}
                    val = p.get("default", binding.get("min", 0))
                lo, hi = binding.get("min", 0), binding.get("max", 1)
                ratio = (float(val) - lo) / (hi - lo) if hi > lo else 0.0
                px, py = point_at_arc(
                    path_points(comp, binding["pathLayer"]), ratio)
                nat = layer_natural_rect(layer)
                dx = (px - (nat[0] + nat[2] / 2)) * sx
                dy = (py - (nat[1] + nat[3] / 2)) * sy
                verts = [(x + dx, y + dy) for x, y in verts]
                for st in stamps:
                    st["center"] = (st["center"][0] + dx,
                                    st["center"][1] + dy)
                    st["paths"] = [[(x + dx, y + dy) for x, y in path]
                                   for path in st["paths"]]
                binding = None
            ops.append({"kind": "brush", "id": prefix + lid,
                        "verts": verts, "stamps": stamps,
                        "sub_count": len(stamps[0]["paths"]) if stamps else 0,
                        "brush_id": result["brush_id"],
                        "brush_size": result["size"],
                        "brush_params": result["params"],
                        "brush_def_params": result["def_params"],
                        "base": base, "blocks": blocks_l,
                        "constraints": cons, "seed": seed,
                            "seed_kind": seed_kind_by_layer.get(lid, 1),
                        "top_layer": top_layer,
                        "position_binding": binding,
                        "anim_opacity": op_by_layer.get(lid),
                        "anim_kind": anim_kind_by_layer.get(lid)})
            continue
        if kind == "path":
            verts = resample_shape(layer["shape"])
            verts = [(ox + x * sx, oy + y * sy) for x, y in verts]
            seed = seed_by_layer.get(lid)
            if seed:
                seed = (ox + seed[0] * sx, oy + seed[1] * sy)
            base = {"fill": layer.get("fill"), "stroke": layer.get("stroke"),
                    "shadow": layer.get("shadow"),
                    "opacity": layer.get("opacity", 1),
                    "visible": layer.get("visible", True),
                    "blend": layer.get("blend", "normal")}
            # 阴影偏移随实例缩放（顶层再随实际尺寸缩放）
            if base["shadow"]:
                sh = dict(base["shadow"])
                sh["dx"] = sh.get("dx", 0) * sx; sh["dy"] = sh.get("dy", 0) * sy
                sh["blur"] = sh.get("blur", 0) * (sx + sy) / 2
                base["shadow"] = sh
            binding = layer.get("positionBinding")
            if binding and not ctx["top"]:
                # 实例内绑定生成期烘焙（属性值已知）
                val = ctx["prop_values"].get(binding["property"])
                if val is None:
                    p = prop_of(comp, binding["property"]) or {}
                    val = p.get("default", binding.get("min", 0))
                lo, hi = binding.get("min", 0), binding.get("max", 1)
                ratio = (float(val) - lo) / (hi - lo) if hi > lo else 0.0
                px, py = point_at_arc(
                    path_points(comp, binding["pathLayer"]), ratio)
                nat = layer_natural_rect(layer)
                dx = (px - (nat[0] + nat[2] / 2)) * sx
                dy = (py - (nat[1] + nat[3] / 2)) * sy
                verts = [(x + dx, y + dy) for x, y in verts]
                binding = None
            ops.append({"kind": "path", "id": prefix + lid, "verts": verts,
                        "base": base, "blocks": layer_blocks(lid),
                        "constraints": cons, "seed": seed,
                            "seed_kind": seed_kind_by_layer.get(lid, 1),
                        "top_layer": top_layer,
                        "position_binding": binding,
                        "anim_opacity": op_by_layer.get(lid),
                        "anim_kind": anim_kind_by_layer.get(lid)})
            continue
        if kind == "text":
            style = lib.get("textStyles", {}).get(layer.get("style"), {})
            rect = layer["rect"]
            trect = [ox + rect[0] * sx, oy + rect[1] * sy,
                     rect[2] * sx, rect[3] * sy]
            bind = layer.get("bind")
            text_edit_op = False
            if ctx["top"] and not bind:
                # 无 bind 的静态文本图层（如搜索钮「搜索」）：
                # 用图层字面文本，不得生成 内部None。
                content = tstr(str(layer.get("text", "")))
            elif ctx["top"]:
                bprop = prop_of(comp, bind) or {}
                field = f"内部{PROP_NAMES.get(bind, bind)}"
                te = behavior_of(comp, "textEdit") or behavior_of(comp, "input")
                if te and te.get("params", {}).get("textLayer") == lid:
                    content = "编辑显示文本()"
                    text_edit_op = True
                elif bprop.get("type") == "number":
                    content = f"格式化数值({field})"
                elif bprop.get("type") == "boolean":
                    content = f"逻辑文本({field})"
                else:
                    content = field
            else:
                val = ctx["prop_values"].get(bind)
                if val is None and not bind:
                    val = layer.get("text", "")
                if val is None:
                    prop = next((p for p in comp.get("properties", [])
                                 if p["id"] == bind), {})
                    val = prop.get("default", "")
                content = tstr(str(val))
            fill = layer.get("fill")
            if not fill and style.get("colorToken"):
                fill = {"token": style["colorToken"]}
            base = {"fill": fill, "fontSize": style.get("fontSize", 16),
                    "opacity": layer.get("opacity", 1),
                    "visible": layer.get("visible", True),
                    "blend": layer.get("blend", "normal")}
            binding = layer.get("positionBinding")
            if binding and not ctx["top"]:
                val = ctx["prop_values"].get(binding["property"])
                if val is None:
                    p = prop_of(comp, binding["property"]) or {}
                    val = p.get("default", binding.get("min", 0))
                lo, hi = binding.get("min", 0), binding.get("max", 1)
                ratio = (float(val) - lo) / (hi - lo) if hi > lo else 0.0
                px, py = point_at_arc(
                    path_points(comp, binding["pathLayer"]), ratio)
                trect = [trect[0] + (px - (rect[0] + rect[2] / 2)) * sx,
                         trect[1] + (py - (rect[1] + rect[3] / 2)) * sy,
                         trect[2], trect[3]]
                binding = None
            ops.append({"kind": "text", "id": prefix + lid, "rect": trect,
                        "content": content, "base": base,
                        "blocks": layer_blocks(lid), "constraints": cons,
                        "bold": style.get("fontWeight", 400) >= 600,
                        "align": layer.get("align"),
                        "letterSpacing": style.get("letterSpacing", 0),
                        "top_layer": top_layer,
                        "position_binding": binding,
                        "text_edit": text_edit_op,
                        "anim_opacity": op_by_layer.get(lid),
                        "anim_kind": anim_kind_by_layer.get(lid)})
            continue
    return ops

# 图层混合模式码（描述 m=）：0 normal 1 multiply 2 screen 3 overlay
BLEND_CODES = {"normal": 0, "multiply": 1, "screen": 2, "overlay": 3}

# ---------- 数据驱动描述编码（优化②） ----------
# 组件.t 每图层一行描述，内核 描述绘制* 解释执行；语法
# 见内核 描述图层状态注释。纯 .t 导出器 生成面 同编码，
# 双导出器逐字节等价。顶点打包串 1 位小数（判定容差内）。
def desc_escape(s):
    out = []
    for ch in str(s):
        if ch in ";|=,%:]":
            out.append("%%%02X" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)

_DESC_NUM1_CACHE = {}

def desc_num1(x):
    """1 位小数去尾（整数不带 .0），与 .t 定点去尾同口径。"""
    hit = _DESC_NUM1_CACHE.get(x)
    if hit is None:
        hit = f"{round(float(x), 1):.1f}"
        if hit.endswith(".0"):
            hit = hit[:-2]
        if len(_DESC_NUM1_CACHE) < 65536:
            _DESC_NUM1_CACHE[x] = hit
    return hit

def desc_verts(verts):
    return ",".join(desc_num1(v) for pt in verts for v in pt)

def desc_color(spec):
    if not spec:
        return "n"
    if spec.get("token"):
        return "t:" + desc_escape(spec["token"])
    if spec.get("color"):
        return f"c:{parse_color(spec['color'])}"
    return "n"

def desc_fill(fill):
    if not fill:
        return "0"
    backdrop = fill.get("backdrop")
    if backdrop:
        color = desc_color(backdrop)
        if color == "n":
            color = "c:-16777216"
        return (f"3,{fnum(backdrop.get('blur', 12))},{color},"
                f"{fnum(backdrop.get('opacity', 0.45))}")
    grad = fill.get("gradient")
    if grad:
        return desc_gradient(grad, 2, 4)
    return f"1,{desc_color(fill)}"

# C4 渐变描述：linear 种类码 2（填充）/2（描边）=
# 码,轴横,轴纵,停靠数,at,色...；radial 码 4（填充）/3（描边）=
# 码,中心横,中心纵,半径比,停靠数,at,色...（中心/半径为包围盒
# 相对值，内核按顶点包围盒换算）。
def desc_gradient(grad, linear_code, radial_code):
    if grad.get("type", "linear") == "radial":
        center = grad.get("center", [0.5, 0.5])
        parts = [f"{radial_code},{fnum(center[0])},{fnum(center[1])},"
                 f"{fnum(grad.get('radius', 0.5))},{len(grad['stops'])}"]
    else:
        angle = math.radians(grad.get("angle", 0))
        ax, ay = math.cos(angle), math.sin(angle)
        parts = [f"{linear_code},{fnum(round(ax, 6))},"
                 f"{fnum(round(ay, 6))},{len(grad['stops'])}"]
    for stop in grad["stops"]:
        parts.append(f"{fnum(stop['at'])},{desc_color(stop)}")
    return ",".join(parts)

# C4 描边样式后缀：,虚线段,虚线间隙,虚线偏移,端点码,连接码,
# 对齐码；全缺省不发（旧描述逐字节不变）。码表与内核一致。
CAP_CODES = {"butt": 0, "round": 1, "square": 2}
JOIN_CODES = {"miter": 0, "round": 1, "bevel": 2}
ALIGN_CODES = {"center": 0, "inside": 1, "outside": 2}

def desc_stroke_style(stroke):
    dash = stroke.get("dash") or {}
    cap = stroke.get("cap", "butt")
    join = stroke.get("join", "miter")
    align = stroke.get("align", "center")
    if cap not in CAP_CODES:
        raise ValueError(f"bad-stroke-cap: {cap!r}")
    if join not in JOIN_CODES:
        raise ValueError(f"bad-stroke-join: {join!r}")
    if align not in ALIGN_CODES:
        raise ValueError(f"bad-stroke-align: {align!r}")
    if not dash and cap == "butt" and join == "miter" \
            and align == "center":
        return ""
    return (f",{fnum(dash.get('on', 0))},{fnum(dash.get('off', 0))},"
            f"{fnum(dash.get('offset', 0))},{CAP_CODES[cap]},"
            f"{JOIN_CODES[join]},{ALIGN_CODES[align]}")

def desc_stroke(stroke):
    """s= 值：1,色,宽[样式] / 2,轴...,停靠...,宽[样式] /
    3,中心...,停靠...,宽[样式] / 0 无描边。"""
    if not stroke:
        return "0"
    width = fnum(stroke.get("width", 1))
    style = desc_stroke_style(stroke)
    grad = stroke.get("gradient")
    if grad:
        return f"{desc_gradient(grad, 2, 3)},{width}{style}"
    if stroke.get("backdrop"):
        # backdrop 只作填充语义；描边 backdrop 旧编码为无色，
        # 保持旧形（求值面发 backdropBlur，导出具名残差见报告）
        return f"1,n,{width}{style}"
    return f"1,{desc_color(stroke)},{width}{style}"

def desc_assigns(fields, is_text=False, brush_op=None,
                 brush_base=False):
    """字段表 -> 描述赋值串（; 分隔）：f/s/h/o/z/v/m/b，
    m=混合码（0 normal 1 multiply 2 screen 3 overlay）。"""
    parts = []
    if "fill" in fields:
        if is_text:
            if color_expr(fields["fill"]):
                parts.append(f"t={desc_color(fields['fill'])}")
        else:
            parts.append(f"f={desc_fill(fields['fill'])}")
    if "stroke" in fields and not is_text:
        parts.append("s=" + desc_stroke(fields["stroke"]))
    if "shadow" in fields and not is_text:
        sh = fields["shadow"]
        if sh:
            parts.append(
                f"h=1,{fnum(sh.get('dx', 0))},{fnum(sh.get('dy', 0))},"
                f"{fnum(sh.get('blur', 0))},{desc_color(sh)},"
                f"{fnum(sh.get('opacity', 0.35))}")
        else:
            parts.append("h=0")
    if "opacity" in fields:
        parts.append(f"o={fnum(fields['opacity'])}")
    if "fontSize" in fields and is_text:
        parts.append(f"z={fnum(fields['fontSize'])}")
    if "visible" in fields:
        parts.append(f"v={1 if fields['visible'] else 0}")
    if "blend" in fields:
        # m= 混合码：基础块 normal 不发（缺省），覆盖块含 blend
        # 必发（含 m=0 复位 normal）
        if fields["blend"] not in BLEND_CODES:
            raise ValueError(f"bad-blend: {fields['blend']!r}")
        code = BLEND_CODES[fields["blend"]]
        if code or not brush_base:
            parts.append(f"m={code}")
    if brush_op is not None and not brush_base and "brush" in fields:
        # 运行时覆盖 brush：params 整表替换（同 drawlib 浅合并），
        # 渲染参数全量赋值（缺项回定义/缺省）；几何参数已生成期
        # 盖印、不重盖印，具名警告不静默。
        b = fields["brush"] if isinstance(fields["brush"], dict) else {}
        bparams = b.get("params") if isinstance(b.get("params"), dict) \
            else None
        geometry = [k for k in ("ref", "definition", "size", "seed",
                                "samples") if k in b]
        if bparams:
            geometry += [k for k in BRUSH_GEOMETRY_PARAMS if k in bparams]
        if geometry:
            print(f"警告: brush-geometry-override-not-restamped"
                  f"（图层 {brush_op['id']}）：状态/变体覆盖的画笔"
                  f"几何参数 {','.join(geometry)} 不重盖印，渲染参数生效",
                  file=sys.stderr)
        if bparams is not None:
            values = [fnum(bparams.get(
                key, brush_op["brush_def_params"][key]))
                for key, _var in BRUSH_RENDER_VARS]
            parts.append("b=" + ",".join(values))
    return ";".join(parts)

def desc_cond(cond):
    """展开块条件表达式 -> 描述条件码（基础块 cond=None）。"""
    if cond is None:
        return ""
    state = {"内部悬停": "h", "内部聚焦": "f", "内部按下": "p",
             "内部选中": "s", "内部展开": "e",
             "内部可用 == 假": "d"}
    if cond in state:
        return state[cond]
    # 变体：内部<轴名> == [[<值>]]
    prefix = "内部"
    marker = " == [["
    if cond.startswith(prefix) and marker in cond \
            and cond.endswith("]]"):
        axis = cond[len(prefix):cond.index(marker)]
        value = cond[cond.index(marker) + len(marker):-2]
        return f"v{desc_escape(axis)}={desc_escape(value)}"
    raise ValueError(f"未知描述条件: {cond}")

def desc_blocks(op, base, runtime_blocks, is_text=False):
    """基础块 + 运行时块 -> | 分隔描述块串。"""
    brush_op = op if op["kind"] == "brush" else None
    blocks = [":" + desc_assigns(base, is_text, brush_op,
                                 brush_base=True)]
    for cond, fields in runtime_blocks:
        # 覆盖描边未给 width/样式时保留基础值（drawlib
        # _apply_override 同口径；条件块间互保为具名边缘）
        if isinstance(fields.get("stroke"), dict) \
                and isinstance(base.get("stroke"), dict):
            fields = dict(fields)
            stroke = dict(fields["stroke"])
            for keep in ("width", "dash", "cap", "join", "align"):
                if keep not in stroke and keep in base["stroke"]:
                    stroke[keep] = base["stroke"][keep]
            fields["stroke"] = stroke
        assigns = desc_assigns(fields, is_text, brush_op)
        if assigns:
            blocks.append(desc_cond(cond) + ":" + assigns)
    return "|".join(blocks)

def desc_anim(op, appear_pts, bound_pts):
    ao = op.get("anim_opacity")
    if not ao or 0 not in ao or 1 not in ao:
        return "0"
    if op.get("anim_kind") == "bound":
        kind, pts = 2, bound_pts
    else:
        kind, pts = 1, appear_pts
    return (f"{kind},{fnum(ao[0])},{fnum(ao[1])},"
            + ",".join(fnum(p) for p in pts))

def desc_cons(cons, axis):
    """约束 -> 描述轴码：0缩放 1锚低 2锚高 3居中 4,a,b拉伸。"""
    if not cons:
        return "0"
    stretch = cons.get("stretchX" if axis == "x" else "stretchY")
    if stretch:
        return f"4,{fnum(stretch[0])},{fnum(stretch[1])}"
    anchor = cons.get("anchor", {})
    lo = anchor.get("left" if axis == "x" else "top", False)
    hi = anchor.get("right" if axis == "x" else "bottom", False)
    if lo and hi:
        return "0"
    if lo:
        return "1"
    if hi:
        return "2"
    return "3"

def desc_refresh(op, appear_pts, bound_pts=None):
    seed = op.get("seed")
    kind = op.get("seed_kind", 1) if seed else 0
    if seed:
        head = (f"{kind},{fnum(round(seed[0], 3))},"
                f"{fnum(round(seed[1], 3))}")
    else:
        head = "0,0,0"
    pts = bound_pts if kind == 2 and bound_pts else appear_pts
    head += "," + ",".join(fnum(p) for p in pts)
    return (head + ";" + desc_cons(op.get("constraints"), "x")
            + ";" + desc_cons(op.get("constraints"), "y"))


def gen_components(pkg, lib, comps):
    # 令牌表数据驱动：名=亮值,暗值;... 一行，内核查表
    # （旧逐令牌 if 链 250+ 行/组件库）。
    light = lib["tokens"].get("light", {})
    dark = lib["tokens"].get("dark", {})
    entries = []
    for name in sorted(set(light) | set(dark)):
        lv = parse_color(light[name]) if name in light else -16777216
        dv = parse_color(dark[name]) if name in dark else -16777216
        entries.append(f"{desc_escape(name)}={lv},{dv}")
    L = [f"包名 {pkg}", "",
         "// 令牌表（亮/暗）与组件接线：中立模型生成。",
         "@全局类", "类 绘制主题",
         "\t@静态", "\t方法 令牌(名 : 文本) : 整数",
         "\t\t返回 描述工具.令牌表查询("
         + tstr(";".join(entries))
         + ", 名, 绘制窗口.当前深色())",
         "\t结束 方法", "结束 类", ""]
    root_name = lib.get("root", {}).get("name", "根容器")
    has_backdrop = any(
        (layer.get("fill") or {}).get("backdrop")
        for comp in comps for layer in comp.get("layers", []))
    root_cfg = lib.get("root", {}) or {}
    root_insets = root_cfg.get("insets", {}) or {}
    avoid_mode = {"resize": 0, "pan": 1, "none": 2}.get(
        root_cfg.get("keyboardAvoidance", "resize"), 0)
    dark_mode = {"follow": 0, "light": 1, "dark": 2}.get(
        root_cfg.get("darkMode", "follow"), 0)
    L += [f"@设计器元数据(分组=[[绘制]], 说明=[[{lib['name']}根容器]], 容器=真)",
          f"类 {root_name} : 绘制根布局",
          "\t方法 取背景色() : 整数",
          "\t\t返回 绘制主题.令牌([[surface]])",
          "\t结束 方法",
          "\t方法 需要毛玻璃() : 逻辑型",
          f"\t\t返回 {'真' if has_backdrop else '假'}",
          "\t结束 方法"]
    for side, mname in (("top", "声明边距上"), ("bottom", "声明边距下"),
                        ("left", "声明边距左"), ("right", "声明边距右")):
        L += [f"\t方法 {mname}() : 小数",
              f"\t\t返回 {fnum(root_insets.get(side, 0))}",
              "\t结束 方法"]
    L += ["\t方法 避让模式() : 整数", f"\t\t返回 {avoid_mode}", "\t结束 方法",
          "\t方法 深色模式() : 整数", f"\t\t返回 {dark_mode}", "\t结束 方法",
          "结束 类", ""]
    comps_by_id = {c["id"]: c for c in comps}
    for comp in comps:
        L += gen_one_component(lib, comp, comps_by_id)
    return "\n".join(L)

def _trigger(comp, event_id, indent=2):
    if event_id and any(e["id"] == event_id for e in comp.get("events", [])):
        return ["\t" * indent +
                f"触发无参事件({tstr(EVENT_NAMES.get(event_id, event_id))})"]
    return []

def gen_behavior_wiring(lib, comp):
    """behaviors/stateMachine/progressBinding 接线：配置行为把
    原语参数写进基类字段，钩子把基类原语结果同步回属性/事件。"""
    L = []
    beh = {("textEdit" if b.get("primitive") == "input"
            else b.get("primitive")): b
           for b in comp.get("behaviors", [])}
    cfg = ["\t方法 配置行为()"]
    layout = beh.get("layout")
    if layout:
        p = layout.get("params", {})
        direction = {"column": 0, "row": 1, "stack": 2, "grid": 3}
        align = {"start": 0, "center": 1, "end": 2, "stretch": 3}
        justify = {"start": 0, "center": 1, "end": 2, "spaceBetween": 3}
        padding = p.get("padding", 0)
        pad = [padding] * 4 if isinstance(padding, (int, float)) else list(padding)
        cfg += [f"\t\t布局方向 = {direction.get(p.get('direction', 'column'), 0)}",
                f"\t\t布局间隔值 = {fnum(p.get('gap', 0))}",
                f"\t\t布局内边距上 = {fnum(pad[0])}",
                f"\t\t布局内边距右 = {fnum(pad[1])}",
                f"\t\t布局内边距下 = {fnum(pad[2])}",
                f"\t\t布局内边距左 = {fnum(pad[3])}",
                f"\t\t布局对齐 = {align.get(p.get('align', 'stretch'), 3)}",
                f"\t\t布局主轴对齐 = {justify.get(p.get('justify', 'start'), 0)}",
                f"\t\t布局列数 = {int(p.get('columns', 2))}"]
    scroll = beh.get("scroll")
    if scroll:
        p = scroll.get("params", {})
        axis = {"vertical": 0, "horizontal": 1, "both": 2}
        vp = p.get("viewport", [0, 0, comp["designSize"][0], comp["designSize"][1]])
        cs = p.get("contentSize", comp["designSize"])
        cfg += ["\t\t滚动启用 = 真",
                f"\t\t滚动轴 = {axis.get(p.get('axis', 'vertical'), 0)}",
                f"\t\t滚动视口左 = {fnum(vp[0])}",
                f"\t\t滚动视口上 = {fnum(vp[1])}",
                f"\t\t滚动视口宽 = {fnum(vp[2])}",
                f"\t\t滚动视口高 = {fnum(vp[3])}",
                f"\t\t滚动内容宽 = {fnum(cs[0])}",
                f"\t\t滚动内容高 = {fnum(cs[1])}",
                f"\t\t滚动项尺寸 = {fnum(p.get('itemSize', 0))}",
                f"\t\t滚动项数 = {int(p.get('itemCount', 0))}",
                f"\t\t滚动预取 = {fnum(p.get('overscan', 0))}"]
        if scroll.get("property") and prop_of(comp, scroll["property"]):
            field = "内部" + PROP_NAMES.get(scroll["property"], scroll["property"])
            target = "滚动偏移横" if p.get("axis") == "horizontal" else "滚动偏移纵"
            cfg.append(f"\t\t{target} = {field}")
    sem = comp.get("semantics", {})
    focus = beh.get("focus")
    if focus or sem.get("focusable"):
        order = lib.get("focusOrder", [])
        idx = order.index(comp["id"]) if comp["id"] in order else 999
        cfg += ["\t\t如果 焦点已锁定 == 假 则",
                "\t\t\t可聚焦 = 真",
                "\t\t结束 如果",
                f"\t\t焦点序号 = {idx}"]
        if focus and focus.get("params", {}).get("group"):
            cfg.append(f"\t\t焦点组 = {tstr(focus['params']['group'])}")
    if beh.get("tap") or comp.get("hitAreas"):
        cfg.append("\t\t点击启用 = 真")
    if (comp.get("stateOverrides") or {}).get("focused"):
        cfg.append("\t\t焦点环已设计 = 真")
    select = beh.get("select")
    if select:
        p = select.get("params", {})
        mode = {"toggle": 1, "single": 2, "multiple": 3}
        cfg += [f"\t\t选择模式 = {mode.get(p.get('mode', 'toggle'), 1)}"]
        if p.get("group"):
            cfg.append(f"\t\t选择组 = {tstr(p['group'])}")
        if p.get("value") is not None:
            cfg.append(f"\t\t选择值 = {tstr(str(p['value']))}")
    drag = beh.get("valueDrag")
    if drag:
        p = drag.get("params", {})
        axis = {"horizontal": 0, "vertical": 1, "path": 2}
        cfg += ["\t\t值拖动启用 = 真",
                f"\t\t值最小 = {fnum(p.get('min', 0))}",
                f"\t\t值最大 = {fnum(p.get('max', 1))}",
                f"\t\t值步进 = {fnum(p.get('step', 0))}",
                f"\t\t值轴 = {axis.get(p.get('axis', 'horizontal'), 0)}"]
        track = next((l for l in comp["layers"]
                      if l["id"] == p.get("trackLayer")), None)
        if track:
            r = layer_natural_rect(track)
            cfg += [f"\t\t值轨道左 = {fnum(r[0])}",
                    f"\t\t值轨道上 = {fnum(r[1])}",
                    f"\t\t值轨道宽 = {fnum(r[2])}",
                    f"\t\t值轨道高 = {fnum(r[3])}"]
        if drag.get("property") and prop_of(comp, drag["property"]):
            field = "内部" + PROP_NAMES.get(drag["property"], drag["property"])
            cfg.append(f"\t\t当前值 = {field}")
            cfg.append(f"\t\t语义值文本 = 格式化数值({field})")
    gesture = beh.get("gesture")
    if gesture:
        p = gesture.get("params", {})
        kinds = p.get("kinds", [])
        if "longPress" in kinds:
            cfg.append("\t\t手势长按启用 = 真")
        if "drag" in kinds:
            cfg.append("\t\t手势拖动启用 = 真")
        if "swipe" in kinds:
            cfg.append("\t\t手势滑动启用 = 真")
        cfg += [f"\t\t长按毫秒 = {int(p.get('longPressMs', 450))}",
                f"\t\t滑动阈值 = {fnum(p.get('swipeThreshold', 48))}"]
    overlay = beh.get("overlay")
    if overlay:
        p = overlay.get("params", {})
        cfg += ["\t\t浮层启用 = 真",
                f"\t\t浮层种类 = {tstr(p.get('kind', 'popup'))}",
                f"\t\t浮层模态 = {'真' if p.get('modal') else '假'}",
                f"\t\t浮层外点关闭 = {'真' if p.get('dismissOnOutside', True) else '假'}",
                f"\t\t浮层返回关闭 = {'真' if p.get('dismissOnBack', True) else '假'}",
                f"\t\t浮层焦点陷阱 = {'真' if p.get('focusTrap', p.get('modal')) else '假'}",
                "\t\t如果 内部展开 则",
                "\t\t\t本对象.打开浮层()",
                "\t\t结束 如果"]
    text_edit = beh.get("textEdit")
    if text_edit:
        p = text_edit.get("params", {})
        type_code = {"text": 0, "number": 1, "password": 2, "email": 3,
                     "phone": 4, "search": 5}.get(p.get("inputType", "text"), 0)
        action_default = "none" if p.get("multiline") else "done"
        action_code = {"done": 0, "next": 1, "search": 2, "send": 3,
                       "none": 4}.get(p.get("action", action_default), 0)
        validate = p.get("validate", {}) or {}
        cfg += ["\t\t编辑启用 = 真",
                f"\t\t编辑多行 = {'真' if p.get('multiline') else '假'}",
                f"\t\t编辑只读 = {'真' if p.get('readOnly') else '假'}",
                f"\t\t编辑占位文本 = {tstr(p.get('placeholder', ''))}",
                f"\t\t编辑最大长度 = {int(p.get('maxLength', 0))}",
                f"\t\t编辑输入类型 = {type_code}",
                f"\t\t编辑动作 = {action_code}",
                f"\t\t编辑必填 = {'真' if validate.get('required') else '假'}",
                f"\t\t编辑最小长度 = {int(validate.get('minLength', 0))}"]
        tokens = lib.get("tokens", {}).get("light", {})
        if "caret" in tokens:
            cfg.append("\t\t编辑光标色 = 绘制主题.令牌([[caret]])")
        if "selection" in tokens:
            cfg.append("\t\t编辑选区色 = 绘制主题.令牌([[selection]])")
        if "error" in tokens:
            cfg.append("\t\t编辑错误色 = 绘制主题.令牌([[error]])")
        text_layer = next((l for l in comp["layers"]
                           if l["id"] == p.get("textLayer")), None)
        if text_layer and text_layer.get("rect"):
            r = text_layer["rect"]
            style = lib.get("textStyles", {}).get(
                text_layer.get("style"), {})
            cfg += [f"\t\t编辑区左 = {fnum(r[0])}",
                    f"\t\t编辑区上 = {fnum(r[1])}",
                    f"\t\t编辑区宽 = {fnum(r[2])}",
                    f"\t\t编辑区高 = {fnum(r[3])}",
                    f"\t\t编辑字号 = {fnum(style.get('fontSize', 16))}"]
        if text_edit.get("property") and prop_of(comp, text_edit["property"]):
            field = "内部" + PROP_NAMES.get(text_edit["property"],
                                            text_edit["property"])
            if p.get("initialText"):
                cfg += [f"\t\t如果 {field} == [[]] 则",
                        f"\t\t\t{field} = {tstr(p['initialText'])}",
                        "\t\t结束 如果"]
            cfg += [f"\t\t编辑文本 = {field}",
                    "\t\t编辑光标 = 绘制文本工具.码点个数(编辑文本)",
                    "\t\t编辑选起 = 编辑光标",
                    "\t\t编辑选止 = 编辑光标",
                    "\t\t编辑校验()"]
    sm = comp.get("stateMachine")
    if sm:
        cfg.append(f"\t\t状态机当前 = {tstr(sm.get('initial', ''))}")
    # progressBinding / onAmount / expandProgress initial sync
    if prop_of(comp, "onAmount"):
        cfg += ["\t\t如果 内部选中 则",
                "\t\t\t绑定进度 = 1.0",
                "\t\t否则",
                "\t\t\t绑定进度 = 归一化比例(内部开关量, 0.0, 1.0)",
                "\t\t结束 如果"]
    elif prop_of(comp, "expandProgress"):
        cfg += ["\t\t如果 内部展开 则",
                "\t\t\t绑定进度 = 1.0",
                "\t\t否则",
                "\t\t\t绑定进度 = 归一化比例(内部展开进度, 0.0, 1.0)",
                "\t\t结束 如果"]
    else:
        for anim in comp.get("animations", []):
            pb = anim.get("progressBinding") or {}
            if pb.get("property") and prop_of(comp, pb["property"]):
                field = "内部" + PROP_NAMES.get(pb["property"], pb["property"])
                cfg.append(
                    f"\t\t绑定进度 = 归一化比例({field}, "
                    f"{fnum(pb.get('min', 0))}, {fnum(pb.get('max', 1))})")
    cfg.append("\t结束 方法")
    L += cfg
    # hooks
    if drag:
        L.append("\t方法 值变化钩子(新值 : 小数)")
        if drag.get("property") and prop_of(comp, drag["property"]):
            field = "内部" + PROP_NAMES.get(drag["property"], drag["property"])
            L.append(f"\t\t{field} = 新值")
        for _anim in comp.get("animations", []):
            _pb = _anim.get("progressBinding") or {}
            if _pb.get("property") == drag.get("property"):
                L.append("\t\t绑定进度 = 归一化比例(新值, "
                         f"{fnum(_pb.get('min', 0))}, "
                         f"{fnum(_pb.get('max', 1))})")
        if prop_of(comp, "valueText"):
            L.append("\t\t内部值文本 = 格式化数值(新值)")
        L += _trigger(comp, drag.get("event") or "valueChanged")
        L.append("\t结束 方法")
    if select:
        L.append("\t方法 选择变化钩子(已选 : 逻辑型)")
        if prop_of(comp, "onAmount"):
            L += ["\t\t如果 已选 则",
                  "\t\t\t绘制窗口.登记绑定动画静态(本对象, 240, 绑定进度, 1.0)",
                  "\t\t否则",
                  "\t\t\t绘制窗口.登记绑定动画静态(本对象, 240, 绑定进度, 0.0)",
                  "\t\t结束 如果"]
        if sm and any(t.get("trigger") == "select"
                      for t in sm.get("transitions", [])):
            L.append("\t\t变量 已转移 : 逻辑型 = 本对象.状态转移([[select]])")
        L += _trigger(comp, select.get("event") or "selectionChanged")
        L.append("\t结束 方法")
    if overlay or prop_of(comp, "expanded"):
        L.append("\t方法 展开变化钩子(已展开 : 逻辑型)")
        if overlay:
            L += ["\t\t如果 已展开 则",
                  "\t\t\t本对象.打开浮层()",
                  "\t\t否则",
                  "\t\t\t本对象.强制关闭浮层()",
                  "\t\t结束 如果"]
        if sm:
            L.append("\t\t变量 已转移 : 逻辑型 = 本对象.状态转移([[toggle]])")
        elif prop_of(comp, "expandProgress"):
            L += ["\t\t如果 已展开 则",
                  "\t\t\t绘制窗口.登记绑定动画静态(本对象, 240, 绑定进度, 1.0)",
                  "\t\t否则",
                  "\t\t\t绘制窗口.登记绑定动画静态(本对象, 240, 绑定进度, 0.0)",
                  "\t\t结束 如果"]
        if overlay:
            L += _trigger(comp, overlay.get("event") or "overlayChanged")
        if select and select.get("property") == "expanded":
            L += _trigger(comp, select.get("event") or "selectionChanged")
        L.append("\t结束 方法")
    if scroll:
        L.append("\t方法 滚动变化钩子(偏移 : 小数)")
        if scroll.get("property") and prop_of(comp, scroll["property"]):
            field = "内部" + PROP_NAMES.get(scroll["property"], scroll["property"])
            L.append(f"\t\t{field} = 偏移")
        L += _trigger(comp, scroll.get("event") or "scrollChanged")
        L.append("\t结束 方法")
    if gesture:
        L.append("\t方法 手势钩子(种类 : 文本)")
        for kind, event in (("longPress", "longPressed"), ("swipe", "swiped"),
                            ("drag", "dragged")):
            trig = _trigger(comp, event, indent=3)
            if trig:
                L.append(f"\t\t如果 种类 == {tstr(kind)} 则")
                L += trig
                L.append("\t\t结束 如果")
        L.append("\t结束 方法")
    if text_edit:
        L.append("\t方法 文字变化钩子(新文本 : 文本)")
        if text_edit.get("property") and prop_of(comp, text_edit["property"]):
            field = "内部" + PROP_NAMES.get(text_edit["property"],
                                            text_edit["property"])
            L.append(f"\t\t{field} = 新文本")
        L.append("\t\t语义值文本 = 新文本")
        L += _trigger(comp, text_edit.get("event") or "textChanged")
        L.append("\t结束 方法")
        submit_event = (text_edit.get("params", {}).get("submitEvent")
                        or "submitted")
        if any(e["id"] == submit_event for e in comp.get("events", [])):
            L.append("\t方法 提交钩子()")
            L += _trigger(comp, submit_event)
            L.append("\t结束 方法")
    if any(e["id"] == "focusChanged" for e in comp.get("events", [])):
        L.append("\t方法 焦点变化钩子(已聚焦 : 逻辑型)")
        L += _trigger(comp, "focusChanged")
        L.append("\t结束 方法")
    if prop_of(comp, "onAmount") or prop_of(comp, "expandProgress"):
        field = "内部开关量" if prop_of(comp, "onAmount") else "内部展开进度"
        L += ["\t方法 同步绑定进度钩子()",
              f"\t\t{field} = 绑定进度",
              "\t结束 方法"]
    if sm:
        anims = {a["id"]: a for a in comp.get("animations", [])}
        L.append("\t方法 状态转移(触发 : 文本) : 逻辑型")
        for tr in sm.get("transitions", []):
            L.append(f"\t\t如果 状态机当前 == {tstr(tr.get('from', ''))} "
                     f"且 触发 == {tstr(tr.get('trigger', ''))} 则")
            L.append(f"\t\t\t状态机当前 = {tstr(tr.get('to', ''))}")
            anim = anims.get(tr.get("animation"))
            if anim:
                target = 1.0 if tr.get("to") in (
                    "expanded", "open", "on", "selected") else 0.0
                L.append(
                    f"\t\t\t绘制窗口.登记绑定动画静态(本对象, "
                    f"{int(anim.get('durationMs', 240))}, 绑定进度, "
                    f"{fnum(target)})")
            L.append("\t\t\t返回 真")
            L.append("\t\t结束 如果")
        L.append("\t\t返回 假")
        L.append("\t结束 方法")
    if drag and drag.get("params", {}).get("axis") == "path":
        pts = path_points(comp, drag["params"].get("pathLayer"))
        L.append("\t方法 填值路径()")
        L.append(f"\t\t描述填路径(1000, {tstr(desc_verts(pts))})")
        L.append("\t结束 方法")
        L.append("\t方法 路径拖动比例(横 : 小数, 纵 : 小数) : 小数")
        L.append("\t\t填值路径()")
        L.append(f"\t\t返回 最近路径比例(描述路径表(1000), {len(pts)}, "
                 "(横 - 左) / 横比值(), (纵 - 上) / 纵比值())")
        L.append("\t结束 方法")
    return L


def gen_one_component(lib, comp, comps_by_id):
    name = comp["name"]; dw, dh = comp["designSize"]
    anim = next((a for a in comp.get("animations", []) if a["id"] == "appear"), None)
    motion = lib.get("motions", {}).get(anim["motion"], {}) if anim else {}
    pts = motion.get("points", [0, 0, 1, 1]) if motion.get("type") == "bezier" else [0, 0, 1, 1]
    ctx = {"top": True, "fixed_state": [], "fixed_variants": {},
           "prop_values": {}, "overrides": {}, "constraints": None}
    ops = expand_ops(lib, comps_by_id, comp, 0, 0, 1, 1, ctx, "")
    # layout 原语：生成期把 items 图层包围盒映射到格矩形
    layout_b = behavior_of(comp, "layout")
    if layout_b:
        cells = layout_cells(comp, layout_b.get("params", {}))
        layers_by_id = {l["id"]: l for l in comp["layers"]}
        for op in ops:
            cell = cells.get(op.get("top_layer"))
            if not cell:
                continue
            nat = layer_natural_rect(layers_by_id[op["top_layer"]])
            if nat[2] <= 0 or nat[3] <= 0:
                continue
            def _map(x, y, nat=nat, cell=cell):
                return (cell[0] + (x - nat[0]) * cell[2] / nat[2],
                        cell[1] + (y - nat[1]) * cell[3] / nat[3])
            if op["kind"] in ("path", "brush"):
                op["verts"] = [_map(x, y) for x, y in op["verts"]]
                if op.get("seed"):
                    op["seed"] = _map(*op["seed"])
                if op["kind"] == "brush":
                    cell_scale = (cell[2] / nat[2] + cell[3] / nat[3]) / 2
                    for st in op["stamps"]:
                        st["center"] = _map(*st["center"])
                        st["size"] = st["size"] * cell_scale
                        st["paths"] = [[_map(x, y) for x, y in path]
                                       for path in st["paths"]]
            else:
                r = op["rect"]
                x1, y1 = _map(r[0], r[1]); x2, y2 = _map(r[0] + r[2], r[1] + r[3])
                op["rect"] = [x1, y1, x2 - x1, y2 - y1]
    overlay_b = behavior_of(comp, "overlay")
    overlay_content = set()
    if overlay_b:
        overlay_content = set(
            overlay_b.get("params", {}).get("content", []))
        # 浮层内容绘制序提升到最后
        ops = ([o for o in ops if o.get("top_layer") not in overlay_content]
               + [o for o in ops if o.get("top_layer") in overlay_content])
    scroll_b = behavior_of(comp, "scroll")
    scroll_items = set(scroll_b.get("params", {}).get("items", [])) \
        if scroll_b else set()
    bound_anim = next((a for a in comp.get("animations", [])
                       if a.get("progressBinding")), None)
    bound_motion = lib.get("motions", {}).get(
        bound_anim["motion"], {}) if bound_anim else {}
    bound_pts = bound_motion.get("points", [0, 0, 1, 1]) \
        if bound_motion.get("type") == "bezier" else [0, 0, 1, 1]
    L = [f"@设计器元数据(分组=[[绘制]], 说明=[[{name}]])",
         f"类 {name} : 绘制组件基类"]
    for ev in comp.get("events", []):
        L.append(f"\t定义事件 {EVENT_NAMES.get(ev['id'], ev['id'])}()")
    for prop in comp.get("properties", []):
        if prop["id"] in BASE_STATE_PROPS:
            continue
        pn = PROP_NAMES.get(prop["id"], prop["id"])
        typ = {"text": "文本", "boolean": "逻辑型", "number": "小数",
               "enum": "文本"}.get(prop.get("type"), "文本")
        default = prop.get("default", "")
        dexpr = (tstr(str(default)) if typ == "文本"
                 else "真" if default is True else "假" if typ == "逻辑型"
                 else fnum(default or 0))
        L.append(f"\t变量 内部{pn} : {typ} = {dexpr}")
        L.append(f"\t属性读 {pn}() : {typ}")
        L.append(f"\t\t返回 内部{pn}")
        L.append("\t结束 属性")
        L.append(f"\t属性写 {pn}(值 : {typ})")
        L.append(f"\t\t内部{pn} = 值")
        if prop["id"] == "value" and typ == "小数":
            L.append("\t\t当前值 = 值")
            if prop_of(comp, "valueText"):
                L.append("\t\t内部值文本 = 格式化数值(值)")
            for _anim in comp.get("animations", []):
                _pb = _anim.get("progressBinding") or {}
                if _pb.get("property") == "value":
                    L.append("\t\t绑定进度 = 归一化比例(值, "
                             f"{fnum(_pb.get('min', 0))}, "
                             f"{fnum(_pb.get('max', 1))})")
        elif prop["id"] in ("onAmount", "expandProgress"):
            L.append("\t\t绑定进度 = 值")
        elif prop["id"] == "scrollOffset":
            L.append("\t\t滚动偏移纵 = 值")
        _te = behavior_of(comp, "textEdit") or behavior_of(comp, "input")
        if _te and _te.get("property") == prop["id"] and typ == "文本":
            L += ["\t\t编辑文本 = 值",
                  "\t\t编辑光标 = 绘制文本工具.码点个数(编辑文本)",
                  "\t\t编辑选起 = 编辑光标",
                  "\t\t编辑选止 = 编辑光标",
                  "\t\t编辑组词起 = -1",
                  "\t\t编辑组词止 = -1",
                  "\t\t编辑校验()"]
        L.append("\t\t绘制窗口.请求刷新静态()")
        L.append("\t结束 属性")
    for axis in comp.get("variantAxes", []):
        an = AXIS_NAMES.get(axis["id"], axis["id"])
        L.append(f"\t变量 内部{an} : 文本 = {tstr(axis.get('default', ''))}")
        L.append(f"\t属性读 {an}() : 文本")
        L.append(f"\t\t返回 内部{an}")
        L.append("\t结束 属性")
        L.append(f"\t属性写 {an}(值 : 文本)")
        L.append(f"\t\t内部{an} = 值")
        L.append("\t\t绘制窗口.请求刷新静态()")
        L.append("\t结束 属性")
    # 描述钩子：令牌色/变体值供内核描述解释回调
    L += ["\t方法 令牌色(名 : 文本) : 整数",
          "\t\t返回 绘制主题.令牌(名)", "\t结束 方法"]
    axes = comp.get("variantAxes", [])
    if axes:
        L.append("\t方法 变体值(轴名 : 文本) : 文本")
        for axis in axes:
            an = AXIS_NAMES.get(axis["id"], axis["id"])
            L.append(f"\t\t如果 轴名 == {tstr(an)} 则")
            L.append(f"\t\t\t返回 内部{an}")
            L.append("\t\t结束 如果")
        L.append("\t\t返回 [[]]")
        L.append("\t结束 方法")
    L += ["\t方法 设计宽度() : 小数", f"\t\t返回 {fnum(dw)}", "\t结束 方法",
          "\t方法 设计高度() : 小数", f"\t\t返回 {fnum(dh)}", "\t结束 方法"]
    if anim:
        L += ["\t方法 出现时长毫秒() : 整数",
              f"\t\t返回 {int(anim['durationMs'])}", "\t结束 方法",
              "\t方法 是否自动出现() : 逻辑型",
              f"\t\t返回 {'真' if anim.get('trigger') == 'appear' else '假'}",
              "\t结束 方法"]
    sem = comp.get("semantics", {})
    def _sem_expr(pid):
        pn = PROP_NAMES.get(pid, pid)
        p = prop_of(comp, pid) or {}
        if p.get("type") == "number":
            return f"格式化数值(内部{pn})"
        if p.get("type") == "boolean":
            return f"逻辑文本(内部{pn})"
        return f"内部{pn}"
    if sem.get("role"):
        L += ["\t方法 语义角色() : 文本", f"\t\t返回 {tstr(sem['role'])}", "\t结束 方法"]
    if sem.get("labelFrom"):
        L += ["\t方法 语义标签() : 文本",
              f"\t\t返回 {_sem_expr(sem['labelFrom'])}", "\t结束 方法"]
    if sem.get("valueFrom"):
        _te = behavior_of(comp, "textEdit") or behavior_of(comp, "input")
        if (_te and _te.get("params", {}).get("inputType") == "password"
                and sem["valueFrom"] == _te.get("property")):
            L += ["\t方法 语义值() : 文本",
                  "\t\t返回 编辑掩码文本()", "\t结束 方法"]
        else:
            L += ["\t方法 语义值() : 文本",
                  f"\t\t返回 {_sem_expr(sem['valueFrom'])}", "\t结束 方法"]
    L += gen_behavior_wiring(lib, comp)
    # 行模板去重：与先行 path 操作仅差平移（1 位小数口径）
    # 的操作复用模板顶点+偏移（滚动列表虚拟行不逐行展开）。
    template_of = {}
    rounded = {}
    for i, op in enumerate(ops):
        if op["kind"] != "path":
            continue
        rounded[i] = [(round(x, 1), round(y, 1)) for x, y in op["verts"]]
    for i, op in enumerate(ops):
        if op["kind"] != "path" or not rounded[i]:
            continue
        for j in range(i):
            if j not in rounded or len(rounded[j]) != len(rounded[i]) \
                    or not rounded[j]:
                continue
            dx = round(rounded[i][0][0] - rounded[j][0][0], 1)
            dy = round(rounded[i][0][1] - rounded[j][0][1], 1)
            if all(round(x - rounded[j][k][0], 1) == dx
                   and round(y - rounded[j][k][1], 1) == dy
                   for k, (x, y) in enumerate(rounded[i])):
                template_of[i] = (j, dx, dy)
                break
    # 填顶点/刷新：每图层描述行，解释在内核一份
    for i, op in enumerate(ops):
        if op["kind"] not in ("path", "brush"):
            continue
        is_brush = op["kind"] == "brush"
        L.append(f"\t方法 填顶点{i}()")
        if i in template_of:
            j, dx, dy = template_of[i]
            L.append(f"\t\t填顶点{j}()")
            L.append(f"\t\t描述填顶点模板({i}, {j}, "
                     f"{fnum(dx)}, {fnum(dy)})")
        elif is_brush:
            centers = ",".join(
                desc_num1(v) for st in op["stamps"]
                for v in st["center"])
            sizes = ",".join(desc_num1(st["size"])
                             for st in op["stamps"])
            L.append(f"\t\t描述填画笔({i}, {tstr(desc_verts(op['verts']))}, "
                     f"{tstr(centers)}, {tstr(sizes)}, "
                     f"{len(op['stamps'])})")
        else:
            L.append(f"\t\t描述填顶点({i}, {tstr(desc_verts(op['verts']))})")
        L.append("\t结束 方法")
        L.append(f"\t方法 刷新当前表{i}()")
        L.append(f"\t\t填顶点{i}()")
        L.append(f"\t\t描述刷新({i}, {tstr(desc_refresh(op, pts, bound_pts))})")
        binding = op.get("position_binding")
        if binding:
            bpts = path_points(comp, binding["pathLayer"])
            nat = layer_natural_rect(next(
                l for l in comp["layers"] if l["id"] == op["top_layer"]))
            cx, cy = nat[0] + nat[2] / 2, nat[1] + nat[3] / 2
            bp = prop_of(comp, binding["property"]) or {}
            bfield = "内部" + PROP_NAMES.get(binding["property"],
                                             binding["property"])
            ratio_expr = (f"归一化比例({bfield}, "
                          f"{fnum(binding.get('min', 0))}, "
                          f"{fnum(binding.get('max', 1))})")
            if bp.get("type") == "boolean":
                ratio_expr = f"逻辑比例({bfield})"
            npts = len(op["verts"])
            L.append(f"\t\t填路径{i}()")
            L.append(f"\t\t路径取点(描述路径表({i}), {len(bpts)}, {ratio_expr})")
            L.append(f"\t\t变量 绑横移{i} : 小数 = (路径点横 - {fnum(round(cx, 3))}) * 实际宽度 / {fnum(dw)}")
            L.append(f"\t\t变量 绑纵移{i} : 小数 = (路径点纵 - {fnum(round(cy, 3))}) * 实际高度 / {fnum(dh)}")
            L.append(f"\t\t变量 当前别名{i} : 小数[] = 描述当前表({i})")
            L.append(f"\t\t变量 j{i} : 整数 = 0")
            L.append(f"\t\t循环(j{i} < {npts})")
            L.append(f"\t\t\t当前别名{i}[j{i} * 2] = 当前别名{i}[j{i} * 2] + 绑横移{i}")
            L.append(f"\t\t\t当前别名{i}[j{i} * 2 + 1] = 当前别名{i}[j{i} * 2 + 1] + 绑纵移{i}")
            L.append(f"\t\t\tj{i} = j{i} + 1")
            L.append("\t\t结束 循环")
            if is_brush:
                L.append(f"\t\t变量 当前中心别名{i} : 小数[] = 取描述状态({i}).当前中心表")
                L.append(f"\t\t变量 n{i} : 整数 = 0")
                L.append(f"\t\t循环(n{i} < {len(op['stamps'])})")
                L.append(f"\t\t\t当前中心别名{i}[n{i} * 2] = 当前中心别名{i}[n{i} * 2] + 绑横移{i}")
                L.append(f"\t\t\t当前中心别名{i}[n{i} * 2 + 1] = 当前中心别名{i}[n{i} * 2 + 1] + 绑纵移{i}")
                L.append(f"\t\t\tn{i} = n{i} + 1")
                L.append("\t\t结束 循环")
        L.append("\t结束 方法")
        if binding:
            bpts = path_points(comp, binding["pathLayer"])
            L.append(f"\t方法 填路径{i}()")
            L.append(f"\t\t描述填路径({i}, {tstr(desc_verts(bpts))})")
            L.append("\t结束 方法")
    for i, op in enumerate(ops):
        if op["kind"] == "text" and op.get("position_binding"):
            tpts = path_points(comp, op["position_binding"]["pathLayer"])
            L.append(f"\t方法 填路径{i}()")
            L.append(f"\t\t描述填路径({i}, {tstr(desc_verts(tpts))})")
            L.append("\t结束 方法")
    # 绘制：每操作一行描述（滚动裁剪/浮层遮罩接线保留生成）
    L.append("\t方法 绘制内容(画布 : 绘制画布)")
    scroll_idx = [i for i, o in enumerate(ops)
                  if o.get("top_layer") in scroll_items]
    overlay_idx = [i for i, o in enumerate(ops)
                   if o.get("top_layer") in overlay_content]
    for i, op in enumerate(ops):
        is_text = op["kind"] == "text"
        guard_conds = []
        if i in scroll_idx:
            if i == scroll_idx[0]:
                vp = scroll_b.get("params", {}).get(
                    "viewport", [0, 0, dw, dh])
                L.append("\t\t变量 横比 : 小数 = 实际宽度 / "
                         f"{fnum(dw)}")
                L.append("\t\t变量 纵比 : 小数 = 实际高度 / "
                         f"{fnum(dh)}")
                L.append("\t\t画布.保存状态()")
                L.append(
                    f"\t\t画布.裁剪矩形(左 + {fnum(vp[0])} * 横比, "
                    f"上 + {fnum(vp[1])} * 纵比, "
                    f"左 + {fnum(vp[0] + vp[2])} * 横比, "
                    f"上 + {fnum(vp[1] + vp[3])} * 纵比)")
                L.append("\t\t画布.平移画布(0.0 - 滚动偏移横 * 横比, "
                         "0.0 - 滚动偏移纵 * 纵比)")
            if is_text:
                r = op["rect"]
                bbox = (r[0], r[1], r[0] + r[2], r[1] + r[3])
            else:
                xs = [v[0] for v in op["verts"]]
                ys = [v[1] for v in op["verts"]]
                bbox = (min(xs), min(ys), max(xs), max(ys))
            guard_conds.append(
                "滚动项可见(%s, %s, %s, %s)" % tuple(
                    fnum(round(v, 3)) for v in bbox))
        if i in overlay_idx:
            guard_conds.append("(浮层打开 或 绑定进度 > 0.01)")
        if guard_conds:
            L.append("\t\t如果 " + " 且 ".join(guard_conds) + " 则")
            if overlay_idx and i == overlay_idx[0]:
                scrim_opacity = 0.35 if overlay_b.get(
                    "params", {}).get("modal") else 0.15
                scrim = ("绘制主题.令牌([[scrim]])"
                         if "scrim" in lib.get("tokens", {}).get("light", {})
                         else str(parse_color("#17233BFF")))
                # 遮罩按组件轮廓（大面积路径 op 并集）填充，
                # 不按 bounds 矩形：切角/圆角外不得溢出灰盒。
                for j, sop in enumerate(ops):
                    if sop["kind"] != "path":
                        continue
                    xs = [v[0] for v in sop["verts"]]
                    ys = [v[1] for v in sop["verts"]]
                    if (max(xs) - min(xs)) * (max(ys) - min(ys)) \
                            < 0.15 * dw * dh:
                        continue
                    L.append(f"\t\t刷新当前表{j}()")
                    L.append(
                        f"\t\t画布.填充多边形(描述当前表({j}), "
                        f"描述点数({j}), {scrim}, "
                        f"{fnum(scrim_opacity)} * 绑定进度)")
        indent = "\t\t\t" if guard_conds else "\t\t"
        base = dict(op["base"])
        runtime_blocks = []
        for cond, fields in op["blocks"]:
            if cond is None:
                base.update(fields)
            else:
                runtime_blocks.append((cond, fields))
        anim_desc = desc_anim(op, pts, bound_pts)
        if is_text:
            rect = op["rect"]
            edit_flag = 0
            if op.get("text_edit"):
                edit_flag = 2 if "placeholder" in lib.get(
                    "tokens", {}).get("light", {}) else 1
            desc = (
                "T;"
                + ",".join(fnum(round(v, 3)) for v in rect)
                + ";" + desc_cons(op.get("constraints"), "x")
                + ";" + desc_cons(op.get("constraints"), "y")
                + f";{1 if op['bold'] else 0},"
                  f"{1 if op['align'] == 'center' else 0},"
                  f"{fnum(op['letterSpacing'])},{edit_flag}"
                + ";" + anim_desc
                + "|" + desc_blocks(op, base, runtime_blocks,
                                    is_text=True))
            tbinding = op.get("position_binding")
            if tbinding:
                tpts = path_points(comp, tbinding["pathLayer"])
                tcx = rect[0] + rect[2] / 2
                tcy = rect[1] + rect[3] / 2
                bp = prop_of(comp, tbinding["property"]) or {}
                bfield = "内部" + PROP_NAMES.get(tbinding["property"],
                                                 tbinding["property"])
                ratio_expr = (f"归一化比例({bfield}, "
                              f"{fnum(tbinding.get('min', 0))}, "
                              f"{fnum(tbinding.get('max', 1))})")
                if bp.get("type") == "boolean":
                    ratio_expr = f"逻辑比例({bfield})"
                L.append(f"{indent}填路径{i}()")
                L.append(f"{indent}路径取点(描述路径表({i}), "
                         f"{len(tpts)}, {ratio_expr})")
                L.append(f"{indent}变量 绑横移{i} : 小数 = "
                         f"(路径点横 - {fnum(round(tcx, 3))}) * "
                         f"实际宽度 / {fnum(dw)}")
                L.append(f"{indent}变量 绑纵移{i} : 小数 = "
                         f"(路径点纵 - {fnum(round(tcy, 3))}) * "
                         f"实际高度 / {fnum(dh)}")
                L.append(f"{indent}描述绘制文本(画布, {op['content']}, "
                         f"{tstr(desc)}, 绑横移{i}, 绑纵移{i})")
            else:
                L.append(f"{indent}描述绘制文本(画布, {op['content']}, "
                         f"{tstr(desc)}, 0.0, 0.0)")
        elif op["kind"] == "brush":
            brush_values = ",".join(
                fnum(op["brush_params"][key])
                for key, _var in BRUSH_RENDER_VARS)
            desc = (f"R;{op['sub_count']},{len(op['stamps'])};"
                    + brush_values + ";" + anim_desc
                    + "|" + desc_blocks(op, base, runtime_blocks))
            L.append(f"{indent}刷新当前表{i}()")
            L.append(f"{indent}描述绘制画笔(画布, {i}, {tstr(desc)})")
        else:
            desc = ("P;" + anim_desc + "|"
                    + desc_blocks(op, base, runtime_blocks))
            L.append(f"{indent}刷新当前表{i}()")
            L.append(f"{indent}描述绘制路径(画布, {i}, {tstr(desc)})")
        if guard_conds:
            L.append("\t\t结束 如果")
        if scroll_idx and i == scroll_idx[-1]:
            L.append("\t\t画布.恢复状态()")
    L.append("\t结束 方法")
    hit = comp.get("hitAreas", [])
    if hit:
        follow_area = next((a for a in hit if a.get("follow")), None)
        if follow_area:
            follow = follow_area.get("follow")
            idx = next((i for i, op in enumerate(ops)
                        if op["kind"] in ("path", "brush")
                        and op["id"] == follow), None)
            if idx is not None:
                L.append("\t方法 命中形状(横坐标 : 小数, 纵坐标 : 小数) : 逻辑型")
                L.append(f"\t\t本对象.刷新当前表{idx}()")
                if ops[idx]["kind"] == "brush":
                    L.append(
                        f"\t\t返回 本对象.画笔命中(描述当前表({idx}), "
                        f"{len(ops[idx]['stamps'])}, "
                        f"{ops[idx]['sub_count']}, 横坐标, 纵坐标)")
                else:
                    L.append(f"\t\t返回 本对象.点在多边形(描述当前表({idx}), 描述点数({idx}), 横坐标, 纵坐标)")
                L.append("\t结束 方法")
                ev = EVENT_NAMES.get(follow_area.get("event", "clicked"), "被单击")
                L.append("\t方法 触发点击()")
                L.append(f"\t\t触发无参事件({tstr(ev)})")
                L.append("\t结束 方法")
        rect_areas = [a for a in hit if a.get("rect")]
        if rect_areas:
            L.append("\t方法 命中区域序号(横 : 小数, 纵 : 小数) : 整数")
            L.append("\t\t变量 设计横 : 小数 = (横 - 左) / 横比值()")
            L.append("\t\t变量 设计纵 : 小数 = (纵 - 上) / 纵比值()")
            for k, area in enumerate(rect_areas):
                r = area["rect"]
                L.append(f"\t\t如果 设计横 >= {fnum(r[0])} 且 设计横 < {fnum(r[0] + r[2])} 且 设计纵 >= {fnum(r[1])} 且 设计纵 < {fnum(r[1] + r[3])} 则")
                L.append(f"\t\t\t返回 {k}")
                L.append("\t\t结束 如果")
            L.append("\t\t返回 -1")
            L.append("\t结束 方法")
            overlay_b2 = behavior_of(comp, "overlay")
            close_on = []
            if overlay_b2:
                close_on = overlay_b2.get("params", {}).get("closeOnEvents")
                if close_on is None:
                    close_on = (["confirmed", "cancelled"]
                                if overlay_b2.get("params", {}).get("kind")
                                == "dialog" else [])
            L.append("\t方法 触发区域事件(序号 : 整数)")
            for k, area in enumerate(rect_areas):
                L.append(f"\t\t如果 序号 == {k} 则")
                if area.get("event") in close_on:
                    L.append("\t\t\t本对象.关闭浮层()")
                ev = EVENT_NAMES.get(area.get("event", "clicked"),
                                     area.get("event", "clicked"))
                L.append(f"\t\t\t触发无参事件({tstr(ev)})")
                L.append("\t\t结束 如果")
            L.append("\t结束 方法")
    L.append("结束 类")
    L.append("")
    return L


# ---------- 元数据 / 绳包 ----------
def _round6(v):
    r = round(float(v), 6)
    return 0.0 if r == 0 else r

def preview_scene(lib, comp, comps_by_id):
    """预览实际场景：展开后操作（渐变/阴影/嵌套/图标均在内）。
    顶点不再存副本（元数据瘦身 2026-12-26）：path/brush 层存
    顶点引用 [组件.t 操作序, 起点, 点数]，设计器从同绳包
    源代码/组件.t 的 填顶点N 重建；组件.t 顶点经 layout 格
    映射、预览顶点未映射，引用带逆变换 顶点变换
    [ax,bx,ay,by]（预览 = ax*x+bx, ay*y+by，非恒等才存）。
    退化（格宽/高为零、缩放出界）时保留 points 内联兜底。
    tokens/textStyles/motions/preview 不再逐组件复制，上提
    信封 绘制库，读取端注入（旧场景内联形仍可读）。"""
    ctx = {"top": True, "fixed_state": [], "fixed_variants": {},
           "prop_values": {}, "overrides": {}, "constraints": None}
    ops = expand_ops(lib, comps_by_id, comp, 0, 0, 1, 1, ctx, "")
    layout_b = behavior_of(comp, "layout")
    scroll_b = behavior_of(comp, "scroll")
    overlay_b = behavior_of(comp, "overlay")
    layout_items = set(layout_b.get("params", {}).get("items", [])) \
        if layout_b else set()
    scroll_items = set(scroll_b.get("params", {}).get("items", [])) \
        if scroll_b else set()
    overlay_content = set(overlay_b.get("params", {}).get("content", [])) \
        if overlay_b else set()
    # 组件.t 操作序：gen_one_component 先 layout 格映射、再把
    # overlay 内容稳定后置；预览序是展开序，引用须指生成序。
    gen_order = ([i for i, o in enumerate(ops)
                  if o.get("top_layer") not in overlay_content]
                 + [i for i, o in enumerate(ops)
                    if o.get("top_layer") in overlay_content])
    gen_index = {preview_i: gen_i
                 for gen_i, preview_i in enumerate(gen_order)}
    cells = layout_cells(comp, layout_b.get("params", {})) \
        if layout_b else {}
    layers_by_id = {l["id"]: l for l in comp["layers"]}

    def vertex_ref(op, preview_i, offset, count, inline_pts):
        """返回 (键, 值) 列表：顶点引用(+顶点变换) 或 points 兜底。"""
        top = op.get("top_layer")
        transform = None
        if top in cells:
            nat = layer_natural_rect(layers_by_id[top])
            cell = cells[top]
            if nat[2] > 0 and nat[3] > 0:
                if cell[2] <= 0 or cell[3] <= 0:
                    return [("points", inline_pts)]
                ax = nat[2] / cell[2]
                ay = nat[3] / cell[3]
                bx = nat[0] - cell[0] * ax
                by = nat[1] - cell[1] * ay
                if not (0.0001 <= ax <= 1e15 and 0.0001 <= ay <= 1e15
                        and abs(bx) < 1e15 and abs(by) < 1e15):
                    return [("points", inline_pts)]
                transform = [_round6(ax), _round6(bx),
                             _round6(ay), _round6(by)]
                if transform == [1.0, 0.0, 1.0, 0.0]:
                    transform = None
        out = [("顶点引用", [gen_index[preview_i], offset, count])]
        if transform is not None:
            out.append(("顶点变换", transform))
        return out

    layers = []
    for preview_i, op in enumerate(ops):
        base = dict(op["base"])
        for cond, fields in op["blocks"]:
            if cond is None:
                base.update(fields)
        marks = {
            "backdrop": bool((base.get("fill") or {}).get("backdrop")),
            "layout": op.get("top_layer") in layout_items,
            "scroll": op.get("top_layer") in scroll_items,
            "overlay": op.get("top_layer") in overlay_content,
            "textEdit": bool(op.get("text_edit")),
            "positionBinding": op.get("position_binding"),
            "visible": base.get("visible", True)}
        if base.get("blend", "normal") != "normal":
            marks["blend"] = base["blend"]
        if op["kind"] == "brush":
            # 预览渲染实际盖印：每印子形一 path 层，透明度已乘
            # brush opacity*flow，brush 字段带渲染参数供预览羽化。
            params = op["brush_params"]
            alpha = float(base.get("opacity", 1) * params["opacity"]
                          * params["flow"])
            for si, st in enumerate(op["stamps"]):
                for fi, path in enumerate(st["paths"]):
                    layers.append(dict(
                        [("id", op["id"]), ("kind", "path")]
                        + vertex_ref(
                            op, preview_i,
                            (si * op["sub_count"] + fi) * 32, 32,
                            [[round(x, 2), round(y, 2)]
                             for x, y in path])
                        + [("fill", base.get("fill")), ("stroke", None),
                           ("shadow", None),
                           ("constraints", op.get("constraints")),
                           ("opacity", alpha)]
                        + list(marks.items())
                        + [("brush", {
                            "ref": op["brush_id"] or "", "index": si,
                            "sub": fi,
                            "center": [round(st["center"][0], 2),
                                       round(st["center"][1], 2)],
                            "size": round(st["size"], 2),
                            "softness": float(params["softness"]),
                            "grain": float(params["grain"]),
                            "glow": float(params["glow"])})]))
        elif op["kind"] == "path":
            layers.append(dict(
                [("id", op["id"]), ("kind", "path")]
                + vertex_ref(op, preview_i, 0, len(op["verts"]),
                             [[round(x, 2), round(y, 2)]
                              for x, y in op["verts"]])
                + [("fill", base.get("fill")),
                   ("stroke", base.get("stroke")),
                   ("shadow", base.get("shadow")),
                   ("constraints", op.get("constraints")),
                   ("opacity", base.get("opacity", 1))]
                + list(marks.items())))
        else:
            layers.append({
                "id": op["id"], "kind": "text", "rect": op["rect"],
                "content": op["content"], "fill": base.get("fill"),
                "fontSize": base.get("fontSize"),
                "align": op["align"], "opacity": base.get("opacity", 1),
                **marks})
    anim = next((a for a in comp.get("animations", []) if a["id"] == "appear"), None)
    markers = sorted({k for layer in layers for k in
                      ("backdrop", "blend", "brush", "layout",
                       "scroll", "overlay", "textEdit")
                      if layer.get(k)})
    return {
        "schema": "drawlib-preview/" + lib["schema"].split("/")[1],
        "markers": markers,
        "behaviors": comp.get("behaviors", []),
        "stateMachine": comp.get("stateMachine"),
        "semantics": comp.get("semantics", {}),
        "designSize": comp["designSize"],
        "layers": layers,
        "states": comp.get("states", []),
        "stateOverrides": comp.get("stateOverrides", {}),
        "variantAxes": comp.get("variantAxes", []),
        "variantOverrides": comp.get("variantOverrides", {}),
        "appear": ({"durationMs": anim["durationMs"], "motion": anim["motion"],
                    "keyframes": anim["keyframes"]} if anim else None),
    }

def common_props():
    """公共属性schema：通用行为属性只存一份（元数据瘦身）。
    前段=基础 8 项（宽度/高度默认值 -2，读取端按条目默认属性
    覆盖为设计尺寸），后段=状态 4+动画 2；条目 属性schema
    只存自身差异，公共属性段声明合并段，读取端按
    前段+差异+后段 还原旧序。适用逐组件重复，公共表不存，
    读取端补 [种]。旧格式（无公共表、全量数组）仍可读。"""
    front = []
    for p in base_props(""):
        q = {k: v for k, v in p.items() if k != "适用"}
        front.append(q)
    back = []
    for state_name in ("选中", "悬停", "聚焦", "展开"):
        back.append({
            "名": state_name, "类型": "逻辑型", "原始类型": "逻辑型",
            "通道": "自身", "默认值": False, "单位": "",
            "分组": "状态", "可设计": True, "可读": True, "可写": True,
            "声明于": "绘制组件基类"})
    for name, default in (("绑定进度", 0.0), ("出现进度", 1.0)):
        back.append({
            "名": name, "类型": "小数", "原始类型": "小数", "通道": "自身",
            "默认值": default, "单位": "", "分组": "动画",
            "可设计": True, "可读": True, "可写": True,
            "声明于": "绘制组件基类"})
    return {"前段": front, "后段": back}

# 元数据混合序列化：信封/注册表条目 indent=1 可读，体积大头
# （绘制预览/属性schema/公共属性schema/绘制库）单行紧凑。
# 实测 minilib：全紧凑更小但单行不可读，混合形仍在
# TLB-ANALYSIS §C 预计区间内，选混合（见 META-SLIM-REPORT）。
_META_COMPACT_KEYS = {"绘制预览", "属性schema", "公共属性schema", "绘制库"}

def dumps_metadata(meta, indent=0, key=None):
    if key in _META_COMPACT_KEYS:
        return json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
    pad = " " * (indent + 1)
    pad0 = " " * indent
    if isinstance(meta, dict):
        if not meta:
            return "{}"
        return ("{\n" + ",\n".join(
            pad + json.dumps(k, ensure_ascii=False) + ": "
            + dumps_metadata(v, indent + 1, k)
            for k, v in meta.items()) + "\n" + pad0 + "}")
    if isinstance(meta, list):
        if not meta:
            return "[]"
        return ("[\n" + ",\n".join(
            pad + dumps_metadata(v, indent + 1) for v in meta)
            + "\n" + pad0 + "]")
    return json.dumps(meta, ensure_ascii=False)

def gen_metadata(lib, comps):
    registry = []
    root_name = lib.get("root", {}).get("name", "根容器")
    registry.append({
        "种": root_name, "名": root_name, "种类": "绘制", "分组": "绘制",
        "父类": "绘制根布局", "容器": True, "抽象": False, "内部": False,
        "可拖放": True, "说明": f"{lib['name']}根容器",
        "来源": "adapter_aster.py 生成",
        "行为": [{"primitive": "rootContainer"}],
        "公共属性段": ["前段"],
        "属性schema": [], "事件集": [],
        "默认属性": {"宽度": -2, "高度": -2, "可见": True, "可用": True},
        "示例属性": {}})
    total_props = total_events = 0
    comps_by_id = {c["id"]: c for c in comps}
    for comp in comps:
        # Default node size = design size: wrap (-2) made the
        # designer preview a 37x11dp sliver (device 2026-12-25).
        dw, dh = comp.get("designSize", [-2, -2])
        # 差异属性：基础/状态/动画进公共表，宽度/高度默认值
        # 由读取端按默认属性（设计尺寸）覆盖公共前段。
        props = []
        for prop in comp.get("properties", []):
            if prop["id"] in BASE_STATE_PROPS:
                continue
            typ = {"text": "文本", "boolean": "逻辑型", "number": "小数",
                   "enum": "文本"}.get(prop.get("type"), "文本")
            props.append({
                "名": PROP_NAMES.get(prop["id"], prop["id"]), "类型": typ,
                "原始类型": typ, "通道": "自身",
                "默认值": prop.get("default", ""), "单位": "", "分组": "绘制",
                "可设计": True, "可读": True, "可写": True,
                "适用": [comp["name"]], "声明于": comp["name"]})
        for axis in comp.get("variantAxes", []):
            props.append({
                "名": AXIS_NAMES.get(axis["id"], axis["id"]), "类型": "文本",
                "原始类型": "文本", "通道": "自身",
                "默认值": axis.get("default", ""), "单位": "",
                "分组": "变体", "可设计": True, "可读": True, "可写": True,
                "可选值": axis.get("values", []),
                "适用": [comp["name"]], "声明于": comp["name"]})
        events = [{"名": EVENT_NAMES.get(e["id"], e["id"]),
                   "签名": EVENT_NAMES.get(e["id"], e["id"]) + "()"}
                  for e in comp.get("events", [])]
        # 属性总数口径不变：合并还原后的每组件属性数。
        total_props += len(props) + 14; total_events += len(events)
        focus_order = lib.get("focusOrder", [])
        registry.append({
            "种": comp["name"], "名": comp["name"], "种类": "绘制",
            "分组": "绘制", "父类": "绘制组件基类", "容器": False,
            "抽象": False, "内部": False, "可拖放": True,
            "说明": comp["name"], "来源": "adapter_aster.py 生成",
            "行为": comp.get("behaviors", []),
            "语义": comp.get("semantics", {}),
            "状态机": comp.get("stateMachine"),
            "焦点序": focus_order.index(comp["id"])
                      if comp["id"] in focus_order else None,
            "公共属性段": ["前段", "后段"],
            "属性schema": props, "事件集": events,
            "默认属性": {"宽度": dw, "高度": dh, "可见": True, "可用": True},
            "示例属性": {},
            "预览形态": {"list": "列表", "slider": "滑杆",
                        "switch": "开关", "container": "容器",
                        "textbox": "输入框"}.get(
                            comp.get("semantics", {}).get("role"), "按钮"),
            "绘制预览": preview_scene(lib, comp, comps_by_id)})
    return {
        "schema版本": 1,
        "来源": f"adapter_aster.py（中立模型 {lib['schema']} 生成）",
        "组件数": len(registry),
        "可拖放组件数": len(registry),
        "属性总数": total_props, "事件总数": total_events,
        "配置表特殊键": ["父布局", "根布局", "标识", "语义标识"],
        "公共属性schema": common_props(),
        "预览令牌": {k: v[:7] for k, v in lib["tokens"]["light"].items()},
        "绘制库": {"schema": lib["schema"], "id": lib["id"],
                   "version": lib["version"],
                   "focusOrder": lib.get("focusOrder", []),
                   "examples": lib.get("examples", []),
                   "dependencies": lib.get("dependencies", []),
                   "budgets": lib.get("budgets", {}),
                   "preview": lib.get("preview", {}),
                   "capabilities": lib.get("capabilities", {}),
                   "root": lib.get("root", {}),
                   "icons": sorted(lib.get("icons", {}).keys()),
                   # 场景级库数据只存一份，读取端注入每场景。
                   "tokens": lib["tokens"],
                   "textStyles": lib.get("textStyles", {}),
                   "motions": lib.get("motions", {})},
        "组件注册表": registry}

def base_props(owner):
    out = []
    for name, typ, default, designable in [
            ("左", "小数", 0.0, False), ("上", "小数", 0.0, False),
            ("实际宽度", "小数", 0.0, False), ("实际高度", "小数", 0.0, False),
            ("宽度", "小数", -2, True), ("高度", "小数", -2, True),
            ("可见", "逻辑型", True, True), ("可用", "逻辑型", True, True)]:
        out.append({"名": name, "类型": typ, "原始类型": typ, "通道": "自身",
                    "默认值": default, "单位": "dp" if typ == "小数" else "",
                    "分组": "通用", "可设计": designable, "可读": True,
                    "可写": designable, "适用": [owner], "声明于": "绘制组件基类"})
    return out

def gen_initial(pkg, lib, comps):
    """源代码/初始代码.t：测试入口（制作绳包打包排除）。
    根容器 + 逐组件按设计尺寸实例；首个带 clicked 事件的组件
    点按计数回写其文字/标题属性，验证本库组件可运行。"""
    root_name = lib.get("root", {}).get("name", "根容器")
    lines = [f"包名 {pkg}", "",
             f"// {lib['name']}测试入口：引用本库组件验证功能。",
             "// 本文件只用于测试当前绳包，制作绳包打包时排除，",
             "// 不进 .tlb、不随引用工程构建。", "",
             "类 启动窗口 : 绘制窗口",
             "\t@组件配置({宽度=-1, 高度=-1}, 根布局=真)",
             f"\t变量 主布局 : {root_name}", ""]
    first_click = None
    for i, comp in enumerate(comps):
        dw, dh = comp.get("designSize", [-2, -2])
        lines.append(f"\t@组件配置({{宽度={fnum(dw)}, 高度={fnum(dh)}}}, "
                     f"父布局=主布局)")
        lines.append(f"\t变量 组件{i + 1} : {comp['name']}")
        lines.append("")
        if first_click is None and any(
                e.get("id") == "clicked" for e in comp.get("events", [])):
            prop = None
            for pid in ("text", "title", "label"):
                if any(pr.get("id") == pid
                       for pr in comp.get("properties", [])):
                    prop = PROP_NAMES.get(pid, pid)
                    break
            first_click = (i + 1, prop)
    lines.append("\t变量 点按计数 : 整数 = 0")
    lines.append("")
    lines.append("\t事件 启动窗口:创建完毕()")
    lines.append("\t\t主布局.布局间隔 = 8.0")
    lines.append("\t结束 事件")
    if first_click is not None:
        idx, prop = first_click
        lines.append("")
        lines.append(f"\t事件 组件{idx}:被单击()")
        lines.append("\t\t点按计数 = 点按计数 + 1")
        if prop is not None:
            lines.append(f"\t\t组件{idx}.{prop} = [[点按 ]] + "
                         "点按计数.到文本() + [[ 次]]")
        lines.append("\t结束 事件")
    lines.append("结束 类")
    return "\n".join(lines) + "\n"

def main(argv):
    if len(argv) < 3:
        print(__doc__); return 2
    model_dir, out_dir = argv[1], argv[2]
    extra_glyphs = ""
    if "--glyphs" in argv:
        extra_glyphs = argv[argv.index("--glyphs") + 1]
    lib = json.load(open(os.path.join(model_dir, "library.json"), encoding="utf-8"))
    assert lib["schema"] in ("drawlib/1", "drawlib/1.1", "drawlib/1.2", "drawlib/1.3"), lib["schema"]
    global SCHEMA
    SCHEMA = lib["schema"]
    comps = []
    for cid in lib["components"]:
        comps.append(json.load(open(
            os.path.join(model_dir, "components", cid + ".json"), encoding="utf-8")))
    # Package segment must be a legal .t identifier: map any
    # non [A-Za-z0-9_] char (e.g. '-' in chain-lib) to '_' and
    # prefix digit-leading ids; original id stays in sourceModel.
    seg = "".join(c if (c.isascii() and (c.isalnum() or c == "_"))
                  else "_" for c in lib["id"])
    if not seg or seg[0].isdigit():
        seg = "lib" + seg
    pkg = "绘制." + seg
    chars = set(extra_glyphs) | set("0123456789.:：%+-/ ")
    chars |= set("必填长度不足超过上限•点按次")
    for comp in comps:
        for prop in comp.get("properties", []):
            chars |= set(str(prop.get("default", "")))
        for layer in comp.get("layers", []):
            for val in layer.get("properties", {}).values():
                chars |= set(str(val))
        for beh in comp.get("behaviors", []):
            params = beh.get("params", {}) or {}
            for key in ("placeholder", "initialText"):
                if params.get(key):
                    chars |= set(str(params[key]))
    glyph_text, glyph_warn, glyph_count = gen_glyphs(pkg, sorted(chars))
    project_mode = "--project" in argv
    # 工程模式内核并入源代码单包打包（用户 2026-12-28 选定）。
    embed_kernel = "--embed-kernel" in argv or project_mode
    caps = kernel_capabilities(lib, comps)
    kernel_text = render_kernel(
        pkg if embed_kernel else KERNEL_PKG,
        caps["brush"], caps["edit"], caps["glass"])
    files = {}
    if embed_kernel:
        files["源代码/内核.t"] = kernel_text
    files["源代码/字形.t"] = glyph_text
    files["源代码/组件.t"] = gen_components(pkg, lib, comps)
    files["源代码/初始代码.t"] = gen_initial(pkg, lib, comps)
    meta = gen_metadata(lib, comps)
    files["组件元数据.json"] = dumps_metadata(meta) + "\n"
    if project_mode:
        ref_line = ("引用：本工程即绳包工程，源代码/ 为库源码（内核.t "
                    "已并入源代码），制作绳包单 .tlb 自含，引用工程只导入"
                    "本包，构建时一并传入 源代码/*.t 与基本库。\n")
    elif embed_kernel:
        ref_line = ("引用：把本目录放进工程 绳包/，构建时一并传入 "
                    "源代码/*.t 与基本库（内核已内嵌，单绳包自含）。\n")
    else:
        ref_line = (f"引用：把本目录与同级 {KERNEL_ROPE_NAME} 绳包一并放进工程 "
                    f"绳包/（依赖 {KERNEL_ROPE_NAME} {KERNEL_VERSION}，版本锁定；"
                    "宿主无传递依赖解析，只导入本库不自动带内核），"
                    "构建时一并传入两绳包 源代码/*.t 与基本库。\n")
    files["README.md"] = (
        f"# {lib['name']}（绘制绳包）\n\n由 adapter_aster.py 从中立模型 "
        f"{lib['id']} {lib['version']} 生成，勿手改生成物。\n"
        + ref_line +
        f"测试：源代码/初始代码.t 为测试入口（展示各组件、点按计数），"
        f"制作绳包打包时排除，不进 .tlb。\n"
        f"入口窗口继承 绘制窗口，根布局用 {lib.get('root',{}).get('name','根容器')}。\n")
    # lib.json: host rope reference marker (ListProjectTieLibs
    # only lists 绳包/<name>/ dirs carrying lib.json; without it
    # designer discovery sees registries=0, device-proven
    # 2026-12-25). dependencies is ignored by today's host
    # (no transitive resolution); 绳包.json carries the same
    # declaration through MakeTieLibPackage packing.
    deps = [] if embed_kernel else [
        {"name": KERNEL_ROPE_NAME, "version": KERNEL_VERSION}]
    files["lib.json"] = json.dumps(
        {"name": lib["name"],
         "description": f"{lib['name']}（绘制生成的自绘 UI 库）",
         "project": pkg, "version": lib["version"],
         "author": "", "contact": "", "dependencies": deps},
        ensure_ascii=False) + "\n"
    for rel, text in files.items():
        write_generated(os.path.join(out_dir, rel), text, out_dir, rel)
    manifest = {
        "name": lib["name"], "version": lib["version"], "schemaVersion": 1,
        "package": pkg,
        "testEntry": "源代码/初始代码.t（测试入口，制作绳包打包排除）",
        "layout": ("工程根/{lib.json,绳包.json,README.md,组件元数据.json,源代码/*.t}（内核并入源代码单包）"
                   if project_mode else
                   f"绳包/{lib['name']}/{{lib.json,绳包.json,README.md,组件元数据.json,源代码/*.t}}"),
        "sourceModel": {"id": lib["id"], "schema": lib["schema"]},
        "componentCount": len(comps) + 1,
        "paletteCount": len(comps) + 1,
        "dependencies": [] if embed_kernel else [
            {"name": KERNEL_ROPE_NAME, "version": KERNEL_VERSION,
             "package": KERNEL_PKG, "capabilities": caps}],
        "files": []}
    for rel in sorted(files):
        data = open(os.path.join(out_dir, rel), "rb").read()
        manifest["files"].append(
            {"path": rel, "bytes": len(data), "sha256": sha(data)})
    write_generated(os.path.join(out_dir, "绳包.json"),
                    json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                    out_dir, "绳包.json")
    if not embed_kernel:
        kernel_dir = (os.path.join(out_dir, "绳包", KERNEL_ROPE_NAME)
                      if project_mode else
                      os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                                   KERNEL_ROPE_NAME))
        kfiles = {
            "源代码/内核.t": kernel_text,
            "README.md": (
                f"# {KERNEL_ROPE_NAME}（绘制绳包）\n\n"
                f"绘制生成的自绘 UI 共享运行时 {KERNEL_VERSION}，勿手改生成物。\n"
                "引用：与依赖它的绘制库一并放进工程 绳包/，构建时一并传入 "
                "源代码/*.t 与基本库；版本与库 绳包.json 的 dependencies 锁定一致。\n"
                "字形由各绘制库自带（字符集逐库不同），内核以非限定名引用 绘制字形。\n"),
            "lib.json": json.dumps(
                {"name": KERNEL_ROPE_NAME,
                 "description": f"{KERNEL_ROPE_NAME}（绘制生成的自绘 UI 共享运行时）",
                 "project": KERNEL_PKG, "version": KERNEL_VERSION,
                 "author": "", "contact": "", "dependencies": []},
                ensure_ascii=False) + "\n"}
        for rel, text in kfiles.items():
            write_generated(os.path.join(kernel_dir, rel), text,
                            kernel_dir, rel)
        kmanifest = {
            "name": KERNEL_ROPE_NAME, "version": KERNEL_VERSION,
            "schemaVersion": 1, "package": KERNEL_PKG,
            "layout": f"绳包/{KERNEL_ROPE_NAME}/{{lib.json,绳包.json,README.md,源代码/内核.t}}",
            "capabilities": caps, "files": []}
        for rel in sorted(kfiles):
            data = open(os.path.join(kernel_dir, rel), "rb").read()
            kmanifest["files"].append(
                {"path": rel, "bytes": len(data), "sha256": sha(data)})
        write_generated(os.path.join(kernel_dir, "绳包.json"),
                        json.dumps(kmanifest, ensure_ascii=False,
                                   indent=1) + "\n",
                        kernel_dir, "绳包.json")
    if project_mode and os.path.isdir(os.path.join(out_dir, "绳包", KERNEL_ROPE_NAME)):
        print("提示: 旧 绳包/绘制内核 目录仍在（旧版依赖绳包产物），"
              "内核已并入源代码，未自动删除，可自行清理", file=sys.stderr)
    print(f"done: {lib['name']} components={len(comps)} glyphs={glyph_count}"
          + (f" warn={glyph_warn}" if glyph_warn else ""))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
