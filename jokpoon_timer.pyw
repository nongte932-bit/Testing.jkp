"""
Jokpoon Timer - ตัวจับเวลาจกปูน แบบ Overlay ลอยทับเกม
- ตั้ง FiveM เป็นโหมด Windowed / Borderless (ไม่ใช่ Fullscreen แท้)
- ดับเบิลคลิกไฟล์นี้เพื่อเปิด (ต้องมี Python และติ๊ก Add to PATH)
- รูปแบบเวลา: นาที.วินาที เช่น 20.30 = 20 นาที 30 วินาที
- ชื่อสถานที่เดียวกัน = การ์ดเดียวกัน กด ＋ บนการ์ดเพื่อเพิ่มเวลาเข้าสถานที่นั้น
"""
import tkinter as tk
import time, json, os, sys, threading, uuid
import ctypes, io, math, wave
from array import array
from ctypes import wintypes

try:
    import winsound
except ImportError:
    winsound = None

# เมื่อแพ็กเป็น .exe ให้เก็บ timers.json ไว้ข้างไฟล์ .exe (ไม่ใช่โฟลเดอร์ชั่วคราว)
BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                       else os.path.abspath(__file__))
SAVE = os.path.join(BASE, "timers.json")
FONT, MONO = "Leelawadee UI", "Consolas"

BG, PANEL, HEAD, LINE = "#0c0c0f", "#16161b", "#101014", "#2a2a33"
FG, MUTED = "#f2f2f5", "#8a8a96"
ACC, RED, OK, YELLOW = "#ff2e4d", "#ff2e4d", "#2dff8a", "#ffd23f"
BTN, BTN_HOV = "#22222b", "#3a3a46"
NEAR_BG, DONE_BG, DONE_BG2 = "#26220d", "#10301f", "#0f1f17"
PH = "ชื่อสถานที่..."
W = 340  # ความกว้างของ overlay

# ปุ่มลัดซ่อน/แสดง: modifier Alt=1, Ctrl=2, Shift=4 (ตั้งเองได้ในหน้า ⚙ ตั้งค่า)
MOD_KEYS = {"Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
            "Meta_L", "Meta_R", "Super_L", "Super_R", "Win_L", "Win_R",
            "Caps_Lock", "Num_Lock", "ISO_Level3_Shift"}
KEY_NAMES = {0x2D: "Insert", 0x2E: "Delete", 0x24: "Home", 0x23: "End",
             0x21: "PageUp", 0x22: "PageDown", 0x13: "Pause", 0x91: "ScrollLock",
             0x20: "Space", 0x09: "Tab"}
FREE_KEYS = {0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x13, 0x91}  # กดเดี่ยวๆ ได้ (นอกจาก F1-F24)

SORTS = ["soon", "running", "added"]
SORT_NAMES = {"soon": "ใกล้ครบก่อน (พร้อมแล้วอยู่บนสุด)",
              "running": "ใกล้ครบก่อน (พร้อมแล้วไว้ล่างสุด)",
              "added": "ตามลำดับที่เพิ่ม"}

# เสียงเตือน: เหลือ 2 นาที (เหลือง) = ติ๊ดต่ำ 2 ครั้ง / ครบเวลา = ไล่เสียงสูงขึ้น (freq 0 = เว้นจังหวะ)
SND_HALF = [(600, 140), (0, 90), (600, 140)]
SND_DONE = [(880, 150), (1100, 150), (1320, 150), (1760, 450)]
SND_TEST = [(900, 120)]  # เสียงยืนยันตอนกดเปิดเสียง


def fmt(sec):
    sec = max(0, int(sec + 0.999))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return (f"{h}:" if h else "") + f"{m:02d}:{s:02d}"


def fmt_up(sec):
    sec = max(0, int(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return (f"{h}:" if h else "") + f"{m:02d}:{s:02d}"


def clock(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def parse_time(raw):
    """20.30 -> 1230 วินาที, 5 -> 300, .45 -> 45"""
    raw = raw.strip().replace(":", ".").replace(",", ".")
    left, _, right = raw.partition(".")
    return int(left or 0) * 60 + int(right or 0)


def make_wav(pattern, vol):
    """สร้างเสียงเตือนเป็น WAV ในหน่วยความจำ ปรับความดังได้ (vol 0-100)"""
    rate = 22050
    amp = 30000 * (max(0, min(100, vol)) / 100) ** 1.5
    fade = int(rate * 0.006)
    buf = array("h", [0] * int(rate * 0.04))
    for f, d in pattern:
        n = int(rate * d / 1000)
        for i in range(n):
            if f:
                env = min(1.0, i / fade, (n - i) / fade)
                buf.append(int(amp * env * math.sin(2 * math.pi * f * i / rate)))
            else:
                buf.append(0)
        buf.extend([0] * int(rate * 0.03))
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(buf.tobytes())
    return bio.getvalue()


def key_name(vk, keysym):
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x30 <= vk <= 0x5A:
        return chr(vk)
    return KEY_NAMES.get(vk, keysym)


def gkey(name):
    return name.strip().casefold()


WARN_SEC = 120  # เหลือกี่วินาทีจะเป็นสีเหลือง + เสียงเตือน


def warn_at(dur):
    """เหลือง/เตือนเมื่อเหลือ 2 นาที (ถ้าตั้งเวลาไม่เกิน 2 นาที ใช้ครึ่งหนึ่งของเวลาแทน)"""
    return WARN_SEC if dur > WARN_SEC else dur * 0.5


def dur_str(sec):
    m, s = divmod(int(sec), 60)
    return str(m) if s == 0 else f"{m}.{s:02d}"


def created(t):
    return t.get("created", t["end"] - t["dur"])


class App:
    def __init__(self):
        self.root = r = tk.Tk()
        r.title("Jokpoon Timer")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=ACC)

        self.timers, self.rows, self.order = [], {}, []
        self.settings = {"last": "30", "alpha": 0.9, "x": 40, "y": 40, "sort": "soon", "mute": False, "volume": 70,
                         "hk_mods": 3, "hk_vk": 0x48, "hk_name": "Ctrl+Alt+H"}
        self.compact = False
        self.ph = True
        self.add_open = None      # key ของการ์ดที่กำลังกด ＋ เพิ่มเวลา
        self.add_text = None
        self.add_entry = None
        self.hidden = False
        self.hk_event = threading.Event()
        self.hk_thread = None
        self.recording = False
        self.settings_open = False
        self.snd_lock = threading.Lock()
        self.load()
        r.attributes("-alpha", self.settings["alpha"])
        r.geometry(f"+{self.settings['x']}+{self.settings['y']}")

        self.body = tk.Frame(r, bg=BG)
        self.body.pack(padx=1, pady=1, fill="both", expand=True)
        self.build()
        self.rebuild_rows()
        self.hk_ok = self.start_hotkey()
        self.update_hk_label()
        self.poll_hotkey()
        self.tick()
        self.keep_on_top()

    # ================= UI =================
    def entry(self, parent, **kw):
        return tk.Entry(parent, bg=PANEL, fg=FG, insertbackground=ACC,
                        relief="flat", highlightthickness=1,
                        highlightbackground=LINE, highlightcolor=ACC, **kw)

    def btn(self, parent, text, cmd, hot=FG, size=11, bg=BTN):
        lb = tk.Label(parent, text=text, bg=bg, fg=MUTED, font=(FONT, size),
                      padx=6, cursor="hand2")
        lb.bind("<Button-1>", lambda e: cmd())
        lb.bind("<Enter>", lambda e: lb.config(bg=BTN_HOV, fg=hot))
        lb.bind("<Leave>", lambda e: lb.config(bg=bg, fg=MUTED))
        return lb

    def build(self):
        b = self.body
        tk.Frame(b, bg=ACC, height=2).pack(fill="x")
        tk.Frame(b, width=W, height=1, bg=BG).pack()  # กำหนดความกว้าง

        head = tk.Frame(b, bg=HEAD)
        head.pack(fill="x")
        title = tk.Label(head, text="◢ JOKPOON", bg=HEAD, fg=ACC,
                         font=(MONO, 12, "bold"), padx=8, pady=5)
        title.pack(side="left")
        self.status = tk.Label(head, text="", bg=HEAD, fg=MUTED, font=(FONT, 8))
        self.status.pack(side="left")
        for w in (head, title, self.status):
            w.bind("<Button-1>", self.drag_start)
            w.bind("<B1-Motion>", self.drag_move)
            w.bind("<ButtonRelease-1>", lambda e: self.save())

        def hbtn(text, cmd, hot=FG):
            lb = tk.Label(head, text=text, bg=HEAD, fg=MUTED, font=(FONT, 11),
                          padx=6, cursor="hand2")
            lb.bind("<Button-1>", lambda e: cmd())
            lb.bind("<Enter>", lambda e: lb.config(fg=hot))
            lb.bind("<Leave>", lambda e: lb.config(fg=MUTED))
            lb.pack(side="right")
            return lb

        hbtn("✕", self.quit, RED)
        hbtn("▁", self.toggle_compact)
        self.mute_btn = hbtn("🔔", self.toggle_mute, YELLOW)
        self.update_mute_btn()
        hbtn("⚙", self.toggle_settings, FG)

        self.setf = tk.Frame(b, bg=BG)   # ที่วางแผงตั้งค่า (ซ่อนไว้จนกว่าจะกด ⚙)
        self.setf.pack(fill="x")
        self.build_settings()

        # ---- ฟอร์มสร้างสถานที่ใหม่ ----
        self.form = tk.Frame(b, bg=BG, padx=8, pady=8)
        self.form.pack(fill="x")
        self.name = self.entry(self.form, font=(FONT, 11))
        self.name.pack(fill="x", ipady=4)
        self.ph_set()
        self.name.bind("<FocusIn>", self.name_in)
        self.name.bind("<FocusOut>", self.name_out)

        row = tk.Frame(self.form, bg=BG)
        row.pack(fill="x", pady=(6, 0))
        self.mins = self.entry(row, font=(MONO, 13, "bold"), width=7, justify="center")
        self.mins.insert(0, self.settings["last"])
        self.mins.pack(side="left", ipady=3)
        tk.Label(row, text="นาที.วิ  เช่น 20.30", bg=BG, fg=MUTED,
                 font=(FONT, 8)).pack(side="left", padx=8)
        go = tk.Label(row, text="▶  เริ่ม", bg=ACC, fg="#000", cursor="hand2",
                      font=(FONT, 11, "bold"), padx=14, pady=3)
        go.pack(side="right")
        go.bind("<Button-1>", lambda e: self.add())
        go.bind("<Enter>", lambda e: go.config(bg="#ff6a80"))
        go.bind("<Leave>", lambda e: go.config(bg=ACC))
        for e in (self.name, self.mins):
            e.bind("<Button-1>", lambda ev: ev.widget.after(10, ev.widget.focus_force))
            e.bind("<Return>", lambda ev: self.add())

        chips = tk.Frame(self.form, bg=BG)
        chips.pack(fill="x", pady=(8, 0))
        for label, val in [("5", "5"), ("10", "10"), ("15", "15"), ("30", "30"),
                           ("45", "45"), ("1ชม.", "60"), ("2ชม.", "120")]:
            c = self.btn(chips, label, lambda v=val: self.set_mins(v), FG, 9)
            c.pack(side="left", padx=(0, 4))

        tk.Frame(b, bg=LINE, height=1).pack(fill="x")
        self.sortlbl = tk.Label(b, text="", bg=BG, fg=MUTED, anchor="w", cursor="hand2",
                                font=(FONT, 8), padx=10, pady=3)
        self.sortlbl.pack(fill="x")
        self.sortlbl.bind("<Button-1>", lambda e: self.cycle_sort())
        self.sortlbl.bind("<Enter>", lambda e: self.sortlbl.config(fg=FG))
        self.sortlbl.bind("<Leave>", lambda e: self.sortlbl.config(fg=MUTED))
        self.update_sort_label()
        self.listf = tk.Frame(b, bg=BG, padx=8)
        self.listf.pack(fill="both", expand=True, pady=(0, 6))

    def ph_set(self):
        self.name.delete(0, "end")
        self.name.insert(0, PH)
        self.name.config(fg=MUTED)
        self.ph = True

    def name_in(self, e):
        if self.ph:
            self.name.delete(0, "end")
            self.name.config(fg=FG)
            self.ph = False

    def name_out(self, e):
        if not self.name.get().strip():
            self.ph_set()

    def set_mins(self, v):
        self.mins.delete(0, "end")
        self.mins.insert(0, v)

    def err(self, widget):
        widget.config(highlightbackground=RED)
        self.root.after(500, lambda: widget.config(highlightbackground=LINE))

    def drag_start(self, e):
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()

    def drag_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def change_alpha(self, d):
        a = min(1.0, max(0.3, self.settings["alpha"] + d))
        self.settings["alpha"] = a
        self.root.attributes("-alpha", a)
        self.save()

    def toggle_compact(self):
        self.compact = not self.compact
        if self.compact:
            self.form.pack_forget()
        else:
            self.form.pack(fill="x", after=self.setf)

    def update_mute_btn(self):
        if self.settings.get("mute"):
            self.mute_btn.config(text="🔕", fg=RED)
            self.mute_btn.bind("<Leave>", lambda e: self.mute_btn.config(fg=RED))
        else:
            self.mute_btn.config(text="🔔", fg=YELLOW)
            self.mute_btn.bind("<Leave>", lambda e: self.mute_btn.config(fg=YELLOW))

    def toggle_mute(self):
        self.settings["mute"] = not self.settings.get("mute", False)
        self.update_mute_btn()
        self.save()
        if not self.settings["mute"]:
            self.play(SND_TEST)

    def update_sort_label(self):
        self.sortlbl.config(text="⇅ เรียง: " + SORT_NAMES[self.settings["sort"]] + "  (คลิกเพื่อเปลี่ยน)")

    def cycle_sort(self):
        cur = self.settings.get("sort", "soon")
        self.settings["sort"] = SORTS[(SORTS.index(cur) + 1) % len(SORTS)]
        self.update_sort_label()
        self.save()
        self.rebuild_rows()

    # ================= ตั้งค่า (⚙) =================
    def build_settings(self):
        sb = tk.Frame(self.setf, bg=HEAD, padx=10, pady=8)
        self.setbody = sb
        sb.columnconfigure(1, weight=1)

        def lab(text, r, c=0, **kw):
            lb = tk.Label(sb, text=text, bg=HEAD, fg=kw.pop("fg", FG), font=(FONT, 9), anchor="w", **kw)
            lb.grid(row=r, column=c, sticky="w", pady=2)
            return lb

        def scale(r, lo, hi, init, cmd, release):
            sc = tk.Scale(sb, from_=lo, to=hi, orient="horizontal", showvalue=0,
                          bg=HEAD, troughcolor=PANEL, fg=FG, highlightthickness=0,
                          bd=0, relief="flat", sliderlength=16, width=12,
                          activebackground=ACC, command=cmd)
            sc.set(init)
            sc.bind("<ButtonRelease-1>", lambda e: release())
            sc.grid(row=r, column=1, sticky="ew", padx=8)
            return sc

        lab("🔊 ความดังเสียง", 0)
        self.vol_lbl = lab("", 0, 2, fg=MUTED, width=5)
        scale(0, 0, 100, self.settings.get("volume", 70), self.on_volume, self.volume_done)
        lab("◐ ความทึบ", 1)
        self.alpha_lbl = lab("", 1, 2, fg=MUTED, width=5)
        scale(1, 30, 100, int(self.settings["alpha"] * 100), self.on_alpha, self.save)

        tf = tk.Frame(sb, bg=HEAD)
        tf.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 2))
        self.btn(tf, "▶ ทดสอบเสียงเตือน (2 นาที)", lambda: self.play(SND_HALF, True), FG, 9).pack(side="left", padx=(0, 6))
        self.btn(tf, "▶ ทดสอบเสียงครบเวลา", lambda: self.play(SND_DONE, True), FG, 9).pack(side="left")

        lab("⌨ ปุ่มลัดซ่อน/แสดง", 3)
        self.hkname = lab("", 3, 1, fg=YELLOW)
        self.rec_btn = self.btn(sb, "ตั้งปุ่มลัด", self.begin_record, FG, 9)
        self.rec_btn.grid(row=3, column=2, sticky="e")
        self.hkmsg = tk.Label(sb, text="", bg=HEAD, fg=MUTED, font=(FONT, 8),
                              anchor="w", justify="left", wraplength=300)
        self.hkmsg.grid(row=4, column=0, columnspan=3, sticky="w")

    def toggle_settings(self):
        if self.recording:
            self.finish_record(None)
        self.settings_open = not self.settings_open
        if self.settings_open:
            self.setbody.pack(fill="x")
        else:
            self.setbody.pack_forget()

    def on_volume(self, v):
        self.settings["volume"] = int(float(v))
        self.vol_lbl.config(text=f"{self.settings['volume']}%")

    def volume_done(self):
        self.save()
        self.play(SND_TEST, True)

    def on_alpha(self, v):
        a = int(float(v)) / 100
        self.settings["alpha"] = a
        self.root.attributes("-alpha", a)
        self.alpha_lbl.config(text=f"{int(a * 100)}%")

    # ================= ปุ่มลัดซ่อน/แสดง =================
    def start_hotkey(self):
        """ลงทะเบียนปุ่มลัดแบบ global (ใช้ได้แม้กำลังเล่นเกม) เฉพาะ Windows"""
        if os.name != "nt":
            return False
        mods = self.settings.get("hk_mods", 3)
        vk = self.settings.get("hk_vk", 0x48)
        ready, res = threading.Event(), {}

        def run():
            u = ctypes.windll.user32
            res["tid"] = ctypes.windll.kernel32.GetCurrentThreadId()
            res["ok"] = bool(u.RegisterHotKey(None, 1, mods | 0x4000, vk))
            ready.set()
            if not res["ok"]:
                return
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    self.hk_event.set()
            u.UnregisterHotKey(None, 1)

        t = threading.Thread(target=run, daemon=True)
        t.start()
        ready.wait(2)
        self.hk_thread = (t, res)
        return res.get("ok", False)

    def stop_hotkey(self):
        if not self.hk_thread or os.name != "nt":
            return
        t, res = self.hk_thread
        if res.get("ok") and res.get("tid"):
            ctypes.windll.user32.PostThreadMessageW(res["tid"], 0x0012, 0, 0)  # WM_QUIT
            t.join(1)
        self.hk_thread = None

    def hk_msg(self, text, color=MUTED):
        self.hkmsg.config(text=text, fg=color)

    def update_hk_label(self):
        self.hkname.config(text=self.settings.get("hk_name", "Ctrl+Alt+H"))
        if os.name != "nt":
            self.hk_msg("ปุ่มลัดใช้ได้เฉพาะ Windows", RED)
        elif self.hk_ok:
            self.hk_msg("กดปุ่มนี้เพื่อซ่อน/แสดง overlay ขณะเล่นเกม", MUTED)
        else:
            self.hk_msg("ปุ่มนี้ใช้ไม่ได้ (มีโปรแกรมอื่นใช้อยู่) ลองตั้งปุ่มอื่น", RED)

    def begin_record(self):
        if self.recording:
            self.finish_record(None)
            return
        self.recording = True
        self.stop_hotkey()  # กันไม่ให้ปุ่มลัดเดิมซ่อนหน้าต่างระหว่างตั้งค่า
        self.rec_btn.config(text="ยกเลิก")
        self.hk_msg("กดปุ่มที่ต้องการตอนนี้ (เช่น Ctrl+Alt+H, F9)  Esc = ยกเลิก", YELLOW)
        self.root.bind("<KeyPress>", self.on_key)
        self.root.focus_force()

    def on_key(self, e):
        if not self.recording or e.keysym in MOD_KEYS:
            return
        if e.keysym == "Escape":
            self.finish_record(None)
            return
        st = e.state
        mods = (2 if st & 0x4 else 0) | (1 if st & 0x20000 else 0) | (4 if st & 0x1 else 0)
        vk = e.keycode  # บน Windows keycode ของ Tk = Virtual-Key code
        if not mods and not (0x70 <= vk <= 0x87 or vk in FREE_KEYS):
            self.hk_msg("ปุ่มนี้ต้องกดร่วมกับ Ctrl / Alt / Shift (หรือใช้ F1-F12)", RED)
            return
        parts = [n for b, n in ((2, "Ctrl"), (1, "Alt"), (4, "Shift")) if mods & b]
        parts.append(key_name(vk, e.keysym))
        self.finish_record((mods, vk, "+".join(parts)))

    def finish_record(self, new):
        self.root.unbind("<KeyPress>")
        self.recording = False
        self.rec_btn.config(text="ตั้งปุ่มลัด")
        if not new:
            self.hk_ok = self.start_hotkey()
            self.update_hk_label()
            return
        st = self.settings
        old = (st.get("hk_mods", 3), st.get("hk_vk", 0x48), st.get("hk_name", "Ctrl+Alt+H"))
        st["hk_mods"], st["hk_vk"], st["hk_name"] = new
        self.hk_ok = self.start_hotkey()
        if self.hk_ok:
            self.save()
            self.update_hk_label()
            self.hk_msg(f"ตั้งปุ่มลัดเป็น {new[2]} เรียบร้อย", OK)
        else:  # ปุ่มใหม่ถูกใช้อยู่ ย้อนกลับไปปุ่มเดิม
            st["hk_mods"], st["hk_vk"], st["hk_name"] = old
            self.hk_ok = self.start_hotkey()
            self.update_hk_label()
            self.hk_msg(f"{new[2]} ถูกโปรแกรมอื่นใช้อยู่ ใช้ {old[2]} ต่อไป", RED)

    def poll_hotkey(self):
        if self.hk_event.is_set():
            self.hk_event.clear()
            self.toggle_visible()
        self.root.after(100, self.poll_hotkey)

    def toggle_visible(self):
        if self.hidden:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.root.lift()
        else:
            self.root.withdraw()
        self.hidden = not self.hidden

    def quit(self):
        self.stop_hotkey()
        self.save()
        self.root.destroy()

    # ================= data =================
    def groups(self):
        """[(key, [timers เรียงตามเวลาครบ])] เรียงสถานที่ตามโหมดที่เลือก"""
        now = time.time()
        g = {}
        for t in self.timers:
            g.setdefault(gkey(t["name"]), []).append(t)
        for l in g.values():
            l.sort(key=lambda t: t["end"])
        mode = self.settings.get("sort", "soon")
        if mode == "added":
            key = lambda l: min(created(t) for t in l)
        elif mode == "running":
            key = lambda l: (all(t["end"] <= now for t in l), l[0]["end"])
        else:
            key = lambda l: l[0]["end"]
        return sorted(g.items(), key=lambda kv: key(kv[1]))

    def new_pile(self, name, dur, now):
        return {"id": uuid.uuid4().hex[:8], "name": name, "dur": dur,
                "end": now + dur, "alerted": False, "half": False, "created": now}

    def add(self):
        """สร้างสถานที่ใหม่ (ถ้าชื่อซ้ำกับที่มีอยู่ จะเพิ่มเข้าการ์ดเดิม)"""
        name = "" if self.ph else self.name.get().strip()
        try:
            total = parse_time(self.mins.get())
        except ValueError:
            total = 0
        if not name:
            self.err(self.name)
            return
        if total <= 0:
            self.err(self.mins)
            return
        same = [t for t in self.timers if gkey(t["name"]) == gkey(name)]
        if same:
            name = same[0]["name"]
        self.timers.append(self.new_pile(name, total, time.time()))
        self.settings["last"] = self.mins.get().strip()
        self.ph_set()
        self.add_open = None
        self.root.focus_set()
        self.save()
        self.rebuild_rows()

    def open_add(self, key):
        self.keep_add_text()
        self.add_open = key
        self.add_text = None
        self.rebuild_rows()
        if self.add_entry:
            self.add_entry.focus_force()
            self.add_entry.select_range(0, "end")

    def keep_add_text(self):
        try:
            if self.add_entry and self.add_entry.winfo_exists():
                self.add_text = self.add_entry.get()
        except Exception:
            pass

    def cancel_add(self):
        self.add_open = None
        self.add_entry = None
        self.rebuild_rows()

    def confirm_add(self, key, ent):
        try:
            total = parse_time(ent.get())
        except ValueError:
            total = 0
        if total <= 0:
            self.err(ent)
            return
        piles = [t for t in self.timers if gkey(t["name"]) == key]
        if piles:
            name = min(piles, key=created)["name"]
            self.timers.append(self.new_pile(name, total, time.time()))
            self.save()
        self.add_open = None
        self.add_entry = None
        self.rebuild_rows()

    def reset_pile(self, t):
        t["end"] = time.time() + t["dur"]
        t["alerted"] = False
        t["half"] = False
        self.save()
        self.rebuild_rows()

    def delete_pile(self, t):
        if t in self.timers:
            self.timers.remove(t)
        self.save()
        self.rebuild_rows()

    def delete_group(self, key):
        self.timers = [t for t in self.timers if gkey(t["name"]) != key]
        if self.add_open == key:
            self.add_open = None
        self.save()
        self.rebuild_rows()

    # ================= cards =================
    def rebuild_rows(self):
        self.keep_add_text()
        for w in self.listf.winfo_children():
            w.destroy()
        self.rows = {}
        self.add_entry = None
        gs = self.groups()
        self.order = [k for k, _ in gs]
        if self.add_open not in self.order:
            self.add_open = None
        if not gs:
            tk.Label(self.listf, bg=BG, fg=MUTED, font=(FONT, 9), pady=14,
                     text="ยังไม่มีตัวจับเวลา\nพิมพ์ชื่อสถานที่ + เวลา แล้วกด Enter").pack()
            return
        for k, piles in gs:
            self.make_card(k, piles)

    def make_card(self, key, piles):
        card = tk.Frame(self.listf, bg=PANEL)
        card.pack(fill="x", pady=3)
        stripe = tk.Frame(card, bg=RED, width=4)
        stripe.pack(side="left", fill="y")
        inner = tk.Frame(card, bg=PANEL)
        inner.pack(side="left", fill="both", expand=True)
        it = {"stripe": stripe, "rows": {}, "piles": piles}

        # ---- หัวการ์ด: ชื่อสถานที่ + ปุ่ม ＋ / ✕ ----
        hdr = tk.Frame(inner, bg=PANEL)
        hdr.pack(fill="x", padx=(10, 6), pady=(6, 2))
        name = min(piles, key=created)["name"]
        nm = name if len(name) <= 18 else name[:17] + "…"
        tk.Label(hdr, text=nm, bg=PANEL, fg=FG, font=(FONT, 11, "bold")).pack(side="left")
        it["sum"] = tk.Label(hdr, text="", bg=PANEL, fg=MUTED, font=(FONT, 8))
        it["sum"].pack(side="left", padx=8)
        self.btn(hdr, "✕", lambda k=key: self.delete_group(k), RED).pack(side="right", padx=(4, 0))
        self.btn(hdr, "＋ เวลา", lambda k=key: self.open_add(k), YELLOW, 10).pack(side="right")

        # ---- ช่องพิมพ์เวลาเพิ่ม (โผล่เมื่อกด ＋) ----
        if self.add_open == key:
            af = tk.Frame(inner, bg=PANEL)
            af.pack(fill="x", padx=(10, 6), pady=(0, 4))
            ent = self.entry(af, font=(MONO, 12, "bold"), width=8, justify="center")
            text = self.add_text if self.add_text is not None else dur_str(max(piles, key=created)["dur"])
            ent.insert(0, text)
            ent.pack(side="left", ipady=2)
            ent.bind("<Button-1>", lambda ev: ev.widget.after(10, ev.widget.focus_force))
            ent.bind("<Return>", lambda ev, k=key, e=ent: self.confirm_add(k, e))
            ent.bind("<Escape>", lambda ev: self.cancel_add())
            tk.Label(af, text="น.วิ", bg=PANEL, fg=MUTED, font=(FONT, 8)).pack(side="left", padx=6)
            self.btn(af, "✕", self.cancel_add, RED, 10).pack(side="right", padx=(4, 0))
            self.btn(af, "▶ เริ่ม", lambda k=key, e=ent: self.confirm_add(k, e), OK, 10).pack(side="right")
            self.add_entry = ent

        # ---- แถวเวลาแต่ละอัน ----
        for p in piles:
            rf = tk.Frame(inner, bg=PANEL)
            rf.pack(fill="x", padx=(10, 6), pady=1)
            top = tk.Frame(rf, bg=PANEL)
            top.pack(fill="x")
            tm = tk.Label(top, text="", bg=PANEL, fg=RED, font=(MONO, 15, "bold"),
                          width=8, anchor="w")
            tm.pack(side="left")
            sub = tk.Label(top, text="", bg=PANEL, fg=MUTED, font=(FONT, 8), anchor="w")
            sub.pack(side="left", fill="x", expand=True)
            self.btn(top, "✕", lambda p=p: self.delete_pile(p), RED, 9).pack(side="right", padx=(3, 0))
            self.btn(top, "↻", lambda p=p: self.reset_pile(p), OK, 10).pack(side="right")
            barbg = tk.Frame(rf, bg=HEAD, height=3)
            barbg.pack(fill="x", pady=(2, 3))
            bar = tk.Frame(barbg, bg=RED)
            bar.place(x=0, y=0, relheight=1, relwidth=0)
            it["rows"][p["id"]] = {"widgets": [rf, top, tm, sub], "tm": tm,
                                   "sub": sub, "bar": bar}
        tk.Frame(inner, bg=PANEL, height=3).pack()
        self.rows[key] = it

    # ================= sound =================
    def play(self, pattern, force=False):
        if self.settings.get("mute") and not force:
            return
        vol = self.settings.get("volume", 70)
        if vol <= 0:
            return

        def run():
            with self.snd_lock:
                if winsound:
                    try:
                        winsound.PlaySound(make_wav(pattern, vol), winsound.SND_MEMORY)
                    except Exception:
                        pass
        threading.Thread(target=run, daemon=True).start()

    # ================= tick =================
    def tick(self):
        now = time.time()
        blink = int(now * 2) % 2 == 0
        gs = self.groups()
        if self.add_open is None and [k for k, _ in gs] != self.order:
            self.rebuild_rows()
        n_run = n_ready = 0
        snd_done = snd_half = dirty = False

        for key, piles in gs:
            it = self.rows.get(key)
            if not it:
                continue
            first_col, any_ready, ready_c = None, False, 0

            for p in piles:
                r = it["rows"].get(p["id"])
                left, half = p["end"] - now, warn_at(p["dur"])

                # เสียงเตือน (เหลือ 2 นาที / ครบเวลา)
                if left <= 0:
                    p["half"] = True
                    if not p.get("alerted"):
                        p["alerted"] = True
                        snd_done = dirty = True
                elif left <= half and not p.get("half"):
                    p["half"] = True
                    dirty = True
                    if half - left < 3:
                        snd_half = True

                if left <= 0:
                    n_ready += 1
                    ready_c += 1
                    any_ready = True
                    col = OK
                    bgc = DONE_BG if (blink and -left < 10) else DONE_BG2
                    txt, fg = "+" + fmt_up(-left), OK
                    sub = f"ครบเมื่อ {clock(p['end'])} · ↻ เริ่มใหม่"
                    frac = 1
                elif left <= half:
                    n_run += 1
                    col = YELLOW
                    bgc = NEAR_BG if blink else PANEL
                    txt, fg = fmt(left), ("#fff1a8" if blink else YELLOW)
                    sub = f"พร้อม {clock(p['end'])}"
                    frac = 1 - left / p["dur"]
                else:
                    n_run += 1
                    col = RED
                    bgc = PANEL
                    txt, fg = fmt(left), RED
                    sub = f"พร้อม {clock(p['end'])}"
                    frac = 1 - left / p["dur"]
                if first_col is None:
                    first_col = col
                if r:
                    for wdg in r["widgets"]:
                        wdg.config(bg=bgc)
                    r["tm"].config(text=txt, fg=fg)
                    r["sub"].config(text=sub)
                    r["bar"].config(bg=col)
                    r["bar"].place_configure(relwidth=max(0, min(1, frac)))

            it["stripe"].config(bg=OK if any_ready else first_col)
            n = len(piles)
            if n > 1:
                if ready_c:
                    it["sum"].config(text=f"✔ พร้อม {ready_c}/{n}", fg=OK)
                else:
                    it["sum"].config(text=f"{n} รายการ", fg=MUTED)
            else:
                it["sum"].config(text="")

        if dirty:
            self.save()
        if snd_done:
            self.play(SND_DONE)
        elif snd_half:
            self.play(SND_HALF)

        parts = []
        if n_run:
            parts.append(f"● นับ {n_run}")
        if n_ready:
            parts.append(f"✔ พร้อม {n_ready}")
        self.status.config(text="  ".join(parts), fg=OK if n_ready else MUTED)
        self.root.after(500, self.tick)

    def keep_on_top(self):
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.after(3000, self.keep_on_top)

    # ================= storage =================
    def load(self):
        try:
            with open(SAVE, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                self.timers = data
            else:
                self.timers = data.get("timers", [])
                self.settings.update(data.get("settings", {}))
        except Exception:
            pass

    def save(self):
        try:
            self.settings["x"] = self.root.winfo_x()
            self.settings["y"] = self.root.winfo_y()
            with open(SAVE, "w", encoding="utf-8") as f:
                json.dump({"timers": self.timers, "settings": self.settings},
                          f, ensure_ascii=False)
        except Exception:
            pass


if __name__ == "__main__":
    App().root.mainloop()
