import os
import sys
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
from collections import deque

# 配置
SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
APP_TITLE = "病例分类"

# 主题样式（仅界面美化）
class ThemedStyle(ttk.Style):
    def __init__(self, master, dark=True):
        super().__init__(master)
        self.configure_theme(dark)

    def configure_theme(self, dark=True):
        self.theme_use("clam")
        if dark:
            bg  = "#101214"; fg  = "#EDEFF2"; sub = "#161A1D"
            acc = "#3D7EFF"; mut = "#98A1B2"; cnv = "#0B0D0F"
        else:
            bg  = "#F7F8FB"; fg  = "#1F2328"; sub = "#FFFFFF"
            acc = "#3D7EFF"; mut = "#5B6776"; cnv = "#ECF0F4"

        self.configure(".", background=bg, foreground=fg, fieldbackground=sub, borderwidth=0)
        for w in ("TFrame","TLabel","TButton","TMenubutton","TNotebook","TCheckbutton","TRadiobutton"):
            self.configure(w, background=bg, foreground=fg)
        self.configure("Toolbar.TFrame", background=sub)
        self.configure("Status.TFrame",  background=sub)
        self.configure("Muted.TLabel",   foreground=mut, background=sub)
        self.configure("Accent.TButton", padding=(10,6))
        self.map("Accent.TButton", background=[("active", acc)], foreground=[("active", fg)])
        self.configure("TProgressbar", background=acc, troughcolor=sub, bordercolor=sub)

        self.canvas_bg = cnv
        self.bg = bg
        self.fg = fg
        self.mut = mut

class CaseClassifierApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1000x720")

        # 主题
        self.style = ThemedStyle(root, dark=True)
        self.dark_mode = True

        # 数据（保持原功能）
        self.folder = None
        self.files = []
        self.index = 0
        self.current_image_tk = None
        self.history = deque(maxlen=100)

        # 目标目录
        self.base_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
        self.positive_dir = os.path.join(self.base_dir, "阳性")
        self.negative_dir = os.path.join(self.base_dir, "阴性")
        self.skip_dir     = os.path.join(self.base_dir, "跳过")   # 新增：跳过目录
        os.makedirs(self.positive_dir, exist_ok=True)
        os.makedirs(self.negative_dir, exist_ok=True)
        os.makedirs(self.skip_dir, exist_ok=True)                 # 新增：创建跳过目录

        # 界面（控件纯中文）
        self._build_menu()
        self._build_toolbar()
        self._build_center()
        self._build_statusbar()

        # 热键
        self._bind_hotkeys()

        self._update_status("就绪")

    # 菜单（纯中文）
    def _build_menu(self):
        menubar = tk.Menu(self.root, tearoff=False)

        m_file = tk.Menu(menubar, tearoff=False)
        m_file.add_command(label="选择", command=self.choose_folder)
        m_file.add_separator()
        m_file.add_command(label="退出", command=self.root.quit)
        menubar.add_cascade(label="文件", menu=m_file)

        m_view = tk.Menu(menubar, tearoff=False)
        m_view.add_command(label="主题", command=self.toggle_theme)
        m_view.add_command(label="说明", command=lambda: messagebox.showinfo(
            "说明",
            "本界面仅优化外观，功能不变。"
        ))
        menubar.add_cascade(label="视图", menu=m_view)

        self.root.config(menu=menubar)

    # 工具条（纯中文）
    def _build_toolbar(self):
        bar = ttk.Frame(self.root, style="Toolbar.TFrame", padding=(10,8))
        bar.pack(side=tk.TOP, fill=tk.X)

        def btn(text, cmd, w=10):
            return ttk.Button(bar, text=text, command=cmd, style="Accent.TButton", width=w)

        btn("选择", self.choose_folder, 10).pack(side=tk.LEFT, padx=4)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=12)
        btn("阴性", lambda: self.classify("阴性"), 10).pack(side=tk.LEFT, padx=4)
        btn("阳性", lambda: self.classify("阳性"), 10).pack(side=tk.LEFT, padx=4)
        btn("跳过", self.skip, 10).pack(side=tk.LEFT, padx=4)
        btn("撤销", self.undo, 10).pack(side=tk.LEFT, padx=4)

        # 右侧仅显示“进度”（不含数字字符）
        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress = ttk.Progressbar(bar, variable=self.progress_var, maximum=1.0, length=260)
        self.progress.pack(side=tk.RIGHT, padx=(8,4))
        self.lbl_progress = ttk.Label(bar, text="进度", style="Muted.TLabel")
        self.lbl_progress.pack(side=tk.RIGHT, padx=(4,8))

    # 中心画布
    def _build_center(self):
        self.canvas = tk.Canvas(self.root, bg=self.style.canvas_bg, highlightthickness=0, bd=0, relief="flat")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self._draw_text_center("请选择")
        self.root.bind("<Configure>", lambda e: self.redraw())

    # 状态栏（纯中文）
    def _build_statusbar(self):
        status = ttk.Frame(self.root, style="Status.TFrame", padding=(10,5))
        status.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_left = ttk.Label(status, text="", style="Muted.TLabel")
        self.status_left.pack(side=tk.LEFT)
        self.status_right = ttk.Label(status, text="", style="Muted.TLabel")
        self.status_right.pack(side=tk.RIGHT)

    # 状态更新
    def _update_status(self, text_left="", text_right=""):
        if text_left != "":
            self.status_left.config(text=text_left)
        if text_right != "":
            self.status_right.config(text=text_right)

    def _draw_text_center(self, text, fill=None, size=16):
        self.canvas.delete("all")
        c_w = self.canvas.winfo_width() or 960
        c_h = self.canvas.winfo_height() or 640
        self.canvas.create_text(
            c_w//2, c_h//2, text=text,
            fill=(fill or self.style.mut),
            font=("Microsoft YaHei", size),
            anchor="center"
        )

    # 主题切换（按钮与菜单中文保留）
    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.style.configure_theme(self.dark_mode)
        self.redraw()

    # ——以下为原有功能逻辑（不变，除 skip 外）——
    def choose_folder(self):
        folder = filedialog.askdirectory(title="选择")
        if not folder:
            return
        self.folder = folder
        self._update_status("已选")
        items = sorted(os.listdir(self.folder))
        self.files = [
            os.path.join(self.folder, f)
            for f in items
            if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS
            and os.path.isfile(os.path.join(self.folder, f))
        ]
        self.index = 0
        if not self.files:
            messagebox.showinfo("提示", "未发现")
        self.update_progress()
        self.show_current()

    def update_progress(self):
        total = len(self.files)
        cur = min(self.index + 1, total) if total else 0
        self.progress_var.set((cur/total) if total else 0.0)
        self.lbl_progress.config(text="进度")

    def show_current(self):
        self.canvas.delete("all")
        if not self.files or self.index >= len(self.files):
            self._draw_text_center("结束")
            self._update_status(text_right="")
            return

        path = self.files[self.index]
        try:
            img = Image.open(path).convert("RGB")
        except Exception:
            self._draw_text_center("失败")
            self._update_status(text_right="")
            return

        c_w = self.canvas.winfo_width() or 960
        c_h = self.canvas.winfo_height() or 640
        img = self.scale_to_fit(img, c_w, c_h)
        self.current_image_tk = ImageTk.PhotoImage(img)

        x = c_w // 2
        y = c_h // 2
        self.canvas.create_image(x, y, image=self.current_image_tk)

        # 顶部条仅背景，不显示文件名
        self.canvas.create_rectangle(0, 0, c_w, 34, fill=self.style.bg, outline="")

        self.update_progress()
        self._update_status(text_left="显示")

    def scale_to_fit(self, img, max_w, max_h, margin=32):
        w, h = img.size
        max_w = max(100, max_w - margin * 2)
        max_h = max(100, max_h - margin * 2)
        ratio = min(max_w / w, max_h / h)
        new_size = (max(1, int(w * ratio)), max(1, int(h * ratio)))
        return img.resize(new_size, Image.LANCZOS)

    def classify(self, label):
        if not self.files or self.index >= len(self.files):
            return
        src = self.files[self.index]
        dst_dir = self.positive_dir if label == "阳性" else self.negative_dir
        dst = os.path.join(dst_dir, os.path.basename(src))
        dst = self._avoid_name_conflict(dst)
        try:
            shutil.move(src, dst)
            self.history.append((src, dst))
        except Exception:
            messagebox.showerror("提示", "失败")
            return
        self.index += 1
        self.update_progress()
        self.show_current()
        self._update_status(text_left="完成")

    def _avoid_name_conflict(self, dst_path):
        if not os.path.exists(dst_path):
            return dst_path
        base, ext = os.path.splitext(dst_path)
        i = 1
        while True:
            cand = f"{base}_{i}{ext}"
            if not os.path.exists(cand):
                return cand
            i += 1

    def skip(self):
        """优化：将跳过的图片移动到“跳过”目录，并记录历史，可撤销。"""
        if not self.files or self.index >= len(self.files):
            return
        src = self.files[self.index]
        dst = os.path.join(self.skip_dir, os.path.basename(src))
        dst = self._avoid_name_conflict(dst)
        try:
            shutil.move(src, dst)
            self.history.append((src, dst))   # 与 classify 相同格式，undo 可用
        except Exception:
            messagebox.showerror("提示", "失败")
            return
        self.index += 1
        self.update_progress()
        self.show_current()
        self._update_status(text_left="跳过")

    def undo(self):
        if not self.history:
            messagebox.showinfo("提示", "无可撤销")
            return
        src_moved_from, dst_moved_to = self.history.pop()
        try:
            orig_folder = os.path.dirname(src_moved_from)
            os.makedirs(orig_folder, exist_ok=True)
            dst_back = os.path.join(orig_folder, os.path.basename(dst_moved_to))
            dst_back = self._avoid_name_conflict(dst_back)
            shutil.move(dst_moved_to, dst_back)
        except Exception:
            messagebox.showerror("提示", "失败")
            return

        self.index = max(0, self.index - 1)
        if 0 <= self.index < len(self.files):
            self.files[self.index] = dst_back
        self.update_progress()
        self.show_current()
        self._update_status(text_left="撤销")

    def redraw(self):
        if self.files and self.index < len(self.files):
            self.show_current()
        else:
            self.canvas.delete("all")
            self._draw_text_center("选择")

    # 热键仍可用（未在控件上显示）
    def _bind_hotkeys(self):
        r = self.root
        r.bind("<Key-y>", lambda e: self.classify("阳性"))
        r.bind("<Key-Y>", lambda e: self.classify("阳性"))
        r.bind("<Key-n>", lambda e: self.classify("阴性"))
        r.bind("<Key-N>", lambda e: self.classify("阴性"))
        r.bind("<Key-s>", lambda e: self.skip())
        r.bind("<Key-S>", lambda e: self.skip())
        r.bind("<Control-z>", lambda e: self.undo())
        r.bind("<Control-Z>", lambda e: self.undo())
        r.bind("<Control-o>", lambda e: self.choose_folder())
        r.bind("<Control-O>", lambda e: self.choose_folder())
        r.bind("<Control-t>", lambda e: self.toggle_theme())
        r.bind("<Control-T>", lambda e: self.toggle_theme())
        r.bind("<Control-q>", lambda e: self.root.quit())

def main():
    root = tk.Tk()
    app = CaseClassifierApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
