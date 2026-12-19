from tkinter import *
from PIL import Image, ImageTk, ImageFilter, ImageEnhance, ImageOps, ImageDraw
import os
import subprocess
import time

# =====================================================================
# PENGATURAN UTAMA
# Username tetap menggunakan variabel ini agar menu BESTMOMEN nomor 5
# yang mengubah baris `USERNAME = ...` tetap berfungsi.
# =====================================================================
CORRECT_PASSWORD = "1234"  # Ganti password melalui menu BESTMOMEN
USERNAME = "Bestmomen"    # Ganti username melalui menu BESTMOMEN nomor 5

BASE = os.path.dirname(os.path.abspath(__file__)) + "/"
WALLPAPER = BASE + "background.jpg"
AVATAR = BASE + "logo.png"
EYE_OPEN = BASE + "eye_open.png"
EYE_CLOSE = BASE + "eye_closed.png"
SPINNER = BASE + "spinner.png"

# Warna tampilan Windows 11
TEXT_COLOR = "#FFFFFF"
MUTED_COLOR = "#D8E4F5"
ENTRY_BG = "#152B50"
ENTRY_FG = "#FFFFFF"
ACCENT = "#60AFFF"

# Tombol panah (Enter) di kanan kotak input
BTN_FILL = "#152B50"
BTN_FILL_HOVER = "#1E4A8A"
BTN_OUTLINE = "#B9D7FF"
BTN_ARROW = "#FFFFFF"

password_visible = False
placeholder_active = True
first_launch = True
power_shutdown_started = False


# =====================================================================
# SINKRONISASI ZONA WAKTU ANDROID
# Debian proot sering tidak punya tzdata untuk zona perangkat (atau TZ
# tidak diwariskan), sehingga time.localtime() diam-diam jatuh ke UTC.
# Karena itu offset diambil langsung dari Android, lalu dipasang TZ yang
# tidak bergantung pada file tzdata.
# =====================================================================
def _run_android(name, *args):
    """Jalankan perintah Android (getprop/date) dari dalam Debian proot.

    Untuk `date` hanya /system/bin/date yang dipakai: `date` di PATH adalah
    date Debian yang memakai /etc/localtime Debian (sering UTC), bukan jam
    Android, jadi hasilnya tidak boleh dipercaya sebagai offset Android.
    """
    import shlex
    candidates = [("/system/bin/" + name,) + args]
    if name != "date":
        candidates.append((name,) + args)
        candidates.append(
            ("sh", "-c", "PATH=/system/bin:/system/xbin:$PATH exec "
             + " ".join(shlex.quote(x) for x in ((name,) + args)))
        )
    for cmd in candidates:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
        except Exception:
            continue
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0]
    return ""


def _parse_utc_offset(raw):
    """'+0700' / '-0530' -> detik offset dari UTC, atau None."""
    if not raw or len(raw) < 5 or raw[0] not in "+-":
        return None
    digits = raw[1:].replace(":", "")
    if not digits[:4].isdigit():
        return None
    sign = -1 if raw[0] == "-" else 1
    return sign * (int(digits[:2]) * 3600 + int(digits[2:4]) * 60)


def _posix_tz(offset_seconds):
    """TZ format POSIX untuk offset tetap, mis. +7 jam -> 'XXX-7'."""
    total = abs(offset_seconds)
    minutes = total // 60
    hh, mm = divmod(minutes, 60)
    # Tanda POSIX terbalik: UTC+7 ditulis '-7'.
    text = "XXX%s%d" % ("-" if offset_seconds >= 0 else "+", hh)
    if mm:
        text += ":%02d" % mm
    return text


# Offset cadangan untuk zona Indonesia bila tzdata Debian tidak lengkap
# dan offset Android tidak bisa dibaca sama sekali.
_FALLBACK_ZONE_OFFSETS = {
    "Asia/Jakarta": 7 * 3600,
    "Asia/Pontianak": 7 * 3600,
    "Asia/Makassar": 8 * 3600,
    "Asia/Ujung_Pandang": 8 * 3600,
    "Asia/Jayapura": 9 * 3600,
}


def sync_android_timezone():
    """Samakan waktu lokal proses ini dengan jam/zona perangkat Android."""
    zone = os.environ.get("ANDROID_TZ", "").strip() or _run_android(
        "getprop", "persist.sys.timezone"
    )
    # start (Termux) sudah menghitung offset dari /system/bin/date dan
    # mengimpornya sebagai ANDROID_TZ_OFFSET; kalau tidak ada, coba sendiri.
    offset = _parse_utc_offset(os.environ.get("ANDROID_TZ_OFFSET", "").strip())
    if offset is None:
        offset = _parse_utc_offset(_run_android("date", "+%z"))

    if offset is None:
        # Offset tidak bisa dibaca langsung: andalkan nama zona bila ada.
        if zone:
            try:
                os.environ["TZ"] = zone
                time.tzset()
                tm = time.localtime()
                local_offset = getattr(tm, "tm_gmtoff", None)
                if local_offset is None:
                    local_offset = -time.timezone
                fallback = _FALLBACK_ZONE_OFFSETS.get(zone)
                if local_offset == 0 and fallback:
                    # tzdata Debian tidak mengenal zona ini -> jam jadi UTC.
                    os.environ["TZ"] = _posix_tz(fallback)
                    time.tzset()
            except Exception:
                pass
        return

    # 1) Coba nama zona resmi dulu (menangani DST) selama tzdata Debian
    #    benar-benar menghasilkan offset yang sama dengan Android.
    if zone:
        try:
            os.environ["TZ"] = zone
            time.tzset()
            tm = time.localtime()
            local_offset = getattr(tm, "tm_gmtoff", None)
            if local_offset is None:
                local_offset = -time.timezone
            if local_offset == offset:
                return
        except Exception:
            pass

    # 2) Fallback: offset tetap POSIX, tidak butuh tzdata sama sekali.
    try:
        os.environ["TZ"] = _posix_tz(offset)
        time.tzset()
    except Exception:
        pass


sync_android_timezone()

# =====================================================================
# ROOT WINDOW
# =====================================================================
root = Tk()
root.title("Windows 11 Sign-in")
root.attributes("-fullscreen", True)
root.configure(bg="#071B55")
root.attributes("-alpha", 0)
#root.overrideredirect(True)

screen_w = root.winfo_screenwidth()
screen_h = root.winfo_screenheight()
center_x = screen_w // 2

# =====================================================================
# BACKGROUND: wallpaper dibuat sedikit gelap dan blur agar teks terbaca
# =====================================================================
try:
    bg_img = Image.open(WALLPAPER).convert("RGB")
    bg_img = ImageOps.fit(bg_img, (screen_w, screen_h), method=Image.Resampling.LANCZOS)

    # Blur proporsional terhadap lebar layar (Windows 11 memakai blur tebal).
    blur_radius = max(8, min(26, int(screen_w * 0.012)))
    bg_img = bg_img.filter(ImageFilter.GaussianBlur(blur_radius))

    # Lapisan gelap dibuat dengan alpha-composite di PIL, BUKAN
    # stipple="gray75" di canvas. Stipple X11 adalah pola dither 1-bit,
    # jadi pada area luas muncul sebagai pola garis/petak halus.
    overlay = Image.new("RGBA", bg_img.size, (6, 23, 71, 118))
    bg_img = Image.alpha_composite(bg_img.convert("RGBA"), overlay).convert("RGB")
except Exception:
    bg_img = Image.new("RGB", (screen_w, screen_h), "#092B82")

bg = ImageTk.PhotoImage(bg_img)
canvas = Canvas(root, width=screen_w, height=screen_h, highlightthickness=0, bd=0)
canvas.pack(fill="both", expand=True)
canvas.create_image(0, 0, anchor="nw", image=bg)

# =====================================================================
# AVATAR BULAT
# =====================================================================

# =====================================================================
# AVATAR BULAT - HIGH QUALITY / ANTI-ALIASING
# =====================================================================
def make_avatar(path, size):
    SCALE = 4
    BORDER = 4

    high_size = size * SCALE
    border_px = BORDER * SCALE
    inner_size = high_size - (border_px * 2)

    try:
        image = Image.open(path).convert("RGBA")

        image = ImageOps.fit(
            image,
            (inner_size, inner_size),
            method=Image.Resampling.LANCZOS
        )

    except Exception:
        image = Image.new(
            "RGBA",
            (inner_size, inner_size),
            "#E8F2FF"
        )

        draw = ImageDraw.Draw(image)
        draw.ellipse(
            (
                inner_size * .27,
                inner_size * .15,
                inner_size * .73,
                inner_size * .61
            ),
            fill="#5279B9"
        )
        draw.ellipse(
            (
                inner_size * .12,
                inner_size * .57,
                inner_size * .88,
                inner_size * 1.35
            ),
            fill="#5279B9"
        )

    # Mask lingkaran dengan resolusi tinggi
    mask = Image.new("L", (inner_size, inner_size), 0)

    ImageDraw.Draw(mask).ellipse(
        (0, 0, inner_size - 1, inner_size - 1),
        fill=255
    )

    image.putalpha(mask)

    # Kanvas transparan untuk avatar dan bingkai
    result = Image.new(
        "RGBA",
        (high_size, high_size),
        (0, 0, 0, 0)
    )

    result.alpha_composite(
        image,
        (border_px, border_px)
    )

    # Bingkai putih dibuat pada resolusi tinggi
    draw = ImageDraw.Draw(result)

    draw.ellipse(
        (
            border_px // 2,
            border_px // 2,
            high_size - border_px // 2 - 1,
            high_size - border_px // 2 - 1
        ),
        outline="#FFFFFF",
        width=border_px
    )

    # Perkecil dengan kualitas maksimal
    result = result.resize(
        (size + 8, size + 8),
        Image.Resampling.LANCZOS
    )

    return ImageTk.PhotoImage(result)


avatar_size = max(112, min(154, int(screen_h * 0.145)))
avatar_img = make_avatar(AVATAR, avatar_size)

avatar_y = int(screen_h * 0.405)

canvas.create_image(
    center_x,
    avatar_y,
    image=avatar_img
)


# =====================================================================
# USERNAME - jangan ubah nama variabel USERNAME, dipakai menu BESTMOMEN
# =====================================================================
username_y = avatar_y + avatar_size // 2 + 43
username_text = canvas.create_text(
    center_x, username_y,
    text=USERNAME,
    font=("Segoe UI", 23, "bold"),
    fill=TEXT_COLOR,
    anchor="center"
)

# =====================================================================
# PASSWORD / PIN FIELD
# =====================================================================
field_width = min(340, int(screen_w * 0.30))
field_height = 46
field_y = username_y + 72

# Kotak input + tombol panah dihitung sebagai satu grup supaya tetap
# simetris terhadap center_x.
btn_size = field_height
btn_gap = 10
group_width = field_width + btn_gap + btn_size
field_left = center_x - group_width // 2
field_right = field_left + field_width

FIELD_RADIUS = 12


def make_rounded_box(width, height, radius, fill, outline, outline_width=1):
    """Kotak membulat anti-aliased (canvas Tk tidak punya rounded rect)."""
    S = 4
    w, h = width * S, height * S
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (0, 0, w - 1, h - 1),
        radius=radius * S,
        fill=fill,
        outline=outline,
        width=outline_width * S
    )
    img = img.resize((width, height), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


# Bingkai kotak input (membulat)
field_box_img = make_rounded_box(
    field_width, field_height, FIELD_RADIUS, ENTRY_BG, "#B9D7FF"
)
canvas.create_image(
    field_left + field_width // 2, field_y, image=field_box_img
)

pwd = Entry(
    root,
    show="●",
    font=("Segoe UI", 16),
    justify="left",
    bd=0,
    bg=ENTRY_BG,
    fg=ENTRY_FG,
    insertbackground=TEXT_COLOR,
    highlightthickness=0,
    relief="flat"
)
pwd.place(
    x=field_left + 16,
    y=field_y,
    width=field_width - 62,
    height=field_height - 4,
    anchor="w"
)

# Pastikan kolom input tetap berada di tengah dan menerima fokus keyboard.
def focus_password(event=None):
    if root.winfo_exists():
        pwd.focus_force()


# =====================================================================
# IKON MATA: selaludirender putih, apa pun warna asli PNG-nya
# =====================================================================
def load_tinted_icon(path, size, color=(255, 255, 255)):
    """Ubah glyph (biasanya hitam) menjadi warna tertentu, latar transparan.

    - PNG dengan transparansi -> alpha dipakai sebagai mask.
    - PNG opaque (mis. hitam di atas putih) -> kebalikan luminance dipakai
      sebagai mask, jadi background putih tidak ikut menjadi kotak putih.
    """
    img = Image.open(path).convert("RGBA")
    img = img.resize((size, size), Image.Resampling.LANCZOS)

    alpha = img.getchannel("A")
    if alpha.getextrema()[0] >= 250:
        mask = ImageOps.invert(img.convert("L"))
    else:
        mask = alpha

    tinted = Image.new("RGBA", img.size, color + (0,))
    tinted.putalpha(mask)
    return ImageTk.PhotoImage(tinted)


eye_icon = None
eye_open_img = None
eye_close_img = None
try:
    eye_open_img = load_tinted_icon(EYE_OPEN, 24)
    eye_close_img = load_tinted_icon(EYE_CLOSE, 24)
    eye_icon = canvas.create_image(field_right - 25, field_y, image=eye_open_img)
except Exception:
    pass

# =====================================================================
# TOMBOL PANAH (ENTER) DI SEBELAH KANAN KOTAK INPUT
# =====================================================================
def make_go_button(size, hover=False):
    """Render tombol kotak membulat + panah ke kanan (anti-aliased)."""
    S = 4
    w = h = size * S
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    fill = BTN_FILL_HOVER if hover else BTN_FILL
    draw.rounded_rectangle(
        (S // 2, S // 2, w - S // 2 - 1, h - S // 2 - 1),
        radius=8 * S,
        fill=fill,
        outline=BTN_OUTLINE,
        width=S
    )

    cx, cy = w // 2, h // 2
    length = int(size * 0.34) * S
    head_len = int(size * 0.14) * S
    head_half = int(size * 0.14) * S
    thick = max(2, int(size * 0.045)) * S

    draw.rectangle(
        (cx - length // 2, cy - thick // 2,
         cx + length // 2 - head_len, cy + thick // 2),
        fill=BTN_ARROW
    )
    draw.polygon(
        [
            (cx + length // 2 - head_len, cy - head_half),
            (cx + length // 2, cy),
            (cx + length // 2 - head_len, cy + head_half),
        ],
        fill=BTN_ARROW
    )

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


go_img_normal = make_go_button(btn_size, False)
go_img_hover = make_go_button(btn_size, True)

go_btn = canvas.create_image(
    field_right + btn_gap + btn_size // 2,
    field_y,
    image=go_img_normal
)


def go_button_click(event=None):
    # Persis seperti menekan Enter di keyboard.
    unlock()


def go_button_enter(event=None):
    canvas.itemconfig(go_btn, image=go_img_hover)
    canvas.config(cursor="hand2")


def go_button_leave(event=None):
    canvas.itemconfig(go_btn, image=go_img_normal)
    canvas.config(cursor="")


canvas.tag_bind(go_btn, "<Button-1>", go_button_click)
canvas.tag_bind(go_btn, "<Enter>", go_button_enter)
canvas.tag_bind(go_btn, "<Leave>", go_button_leave)

# =====================================================================
# PLACEHOLDER
# =====================================================================
PLACEHOLDER_TEXT = "PIN / Password"
PLACEHOLDER_COLOR = "#AFC3E0"


def apply_placeholder():
    global placeholder_active
    placeholder_active = True
    pwd.config(fg=PLACEHOLDER_COLOR, show="")
    pwd.delete(0, END)
    pwd.insert(0, PLACEHOLDER_TEXT)


def remove_placeholder(event=None):
    global placeholder_active, first_launch
    if placeholder_active:
        pwd.delete(0, END)
        pwd.config(fg=ENTRY_FG, show="●")
        placeholder_active = False
    first_launch = False


def restore_placeholder(event=None):
    if pwd.get() == "":
        apply_placeholder()


def delayed_placeholder():
    if first_launch:
        apply_placeholder()


pwd.bind("<FocusIn>", remove_placeholder)
pwd.bind("<FocusOut>", restore_placeholder)
root.after(250, delayed_placeholder)


def toggle_password(event=None):
    global password_visible
    if placeholder_active:
        return
    password_visible = not password_visible
    pwd.config(show="" if password_visible else "●")
    if eye_icon is not None:
        canvas.itemconfig(eye_icon, image=eye_close_img if password_visible else eye_open_img)


if eye_icon is not None:
    canvas.tag_bind(eye_icon, "<Button-1>", toggle_password)
    canvas.tag_bind(
        eye_icon, "<Enter>", lambda event: canvas.config(cursor="hand2")
    )
    canvas.tag_bind(
        eye_icon, "<Leave>", lambda event: canvas.config(cursor="")
    )

# =====================================================================
# TEKS DI BAWAH KOLOM PASSWORD
# =====================================================================
forgot_y = field_y + 52
forgot_text = canvas.create_text(
    center_x, forgot_y,
    text="I forgot my PIN",
    font=("Segoe UI", 11),
    fill=MUTED_COLOR
)

options_y = forgot_y + 48
options_text = canvas.create_text(
    center_x, options_y,
    text="Sign-in options",
    font=("Segoe UI", 11),
    fill=MUTED_COLOR
)

# =====================================================================
# STATUS / ERROR
# =====================================================================
error_text = canvas.create_text(
    center_x, options_y + 35,
    text="",
    font=("Segoe UI", 11),
    fill="#FFD5D5"
)


def show_message(message):
    canvas.itemconfig(error_text, text=message)
    root.after(3500, lambda: canvas.itemconfig(error_text, text=""))


canvas.tag_bind(
    forgot_text,
    "<Button-1>",
    lambda event: show_message("Silakan hubungi administrator untuk bantuan password.")
)
canvas.tag_bind(forgot_text, "<Enter>", lambda event: canvas.itemconfig(forgot_text, fill=TEXT_COLOR))
canvas.tag_bind(forgot_text, "<Leave>", lambda event: canvas.itemconfig(forgot_text, fill=MUTED_COLOR))

# =====================================================================
# POWER BUTTON - METODE SAMA PERSIS DENGAN ARCMENU
# =====================================================================
def shutdown_to_termux(event=None):
    global power_shutdown_started

    if power_shutdown_started:
        return "break"

    power_shutdown_started = True
    canvas.itemconfig(power_text, fill="#60AFFF")
    show_message("Memutus koneksi Termux:X11...")

    def execute_shutdown():
        try:
            subprocess.Popen([
                "bash", "-lc",
                "pkill -f '[c]om.termux.x11'"
            ])
        except Exception as exc:
            power_shutdown_started = False
            show_message("Gagal memutus Termux:X11: " + str(exc))

    # Beri jeda singkat seperti ArcMenu sebelum menjalankan pkill.
    root.after(300, execute_shutdown)
    return "break"

# =====================================================================
# IKON BAWAH KANAN: jaringan, aksesibilitas, power
# =====================================================================
footer_y = screen_h - 34
footer_font = ("Segoe UI Symbol", 17)
canvas.create_text(screen_w - 112, footer_y, text="◔", font=footer_font, fill=TEXT_COLOR)
canvas.create_text(screen_w - 70, footer_y, text="⚙", font=("Segoe UI", 16), fill=TEXT_COLOR)

power_text = canvas.create_text(
    screen_w - 28,
    footer_y,
    text="⏻",
    font=("Segoe UI Symbol", 20),
    fill=TEXT_COLOR
)

canvas.tag_bind(power_text, "<Button-1>", shutdown_to_termux)
canvas.tag_bind(
    power_text,
    "<Enter>",
    lambda event: canvas.itemconfig(power_text, fill="#60AFFF")
)
canvas.tag_bind(
    power_text,
    "<Leave>",
    lambda event: canvas.itemconfig(
        power_text,
        fill="#60AFFF" if power_shutdown_started else TEXT_COLOR
    )
)

# =====================================================================
# JAM & TANGGAL (sudut kiri bawah)
# Jam mengikuti waktu lokal proses. Zona waktu disinkronkan dari Android
# oleh sync_android_timezone() di atas (dan dari start), jadi tetap benar
# walau tzdata Debian tidak punya zona perangkat atau TZ tidak diwariskan.
# =====================================================================
try:
    import tkinter.font as tkfont
    _font_families = set(tkfont.families())
except Exception:
    _font_families = set()


def pick_font(*names):
    """Pilih font pertama yang benar-benar terpasang."""
    for name in names:
        if name in _font_families:
            return name
    return "DejaVu Sans"


HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
BULAN = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember")


def clock_label(now=None):
    """('09:02', 'Senin, 16 November') dari waktu lokal perangkat."""
    if now is None:
        now = time.localtime()
    jam = time.strftime("%H:%M", now)
    tanggal = "%s, %d %s" % (
        HARI[now.tm_wday],
        now.tm_mday,
        BULAN[now.tm_mon - 1]
    )
    return jam, tanggal


clock_size = max(34, min(64, int(screen_h * 0.062)))
date_size = max(11, min(17, int(screen_h * 0.021)))
clock_family = pick_font("Segoe UI Light", "Segoe UI",
                         "DejaVu Sans Light", "DejaVu Sans")

clock_x = max(28, int(screen_w * 0.055))
# tanggal dinaikkan sedikit di atas ikon footer (power dll)
date_y = screen_h - max(58, int(screen_h * 0.078))
clock_y = date_y - int(date_size * 1.6)

clock_text = canvas.create_text(
    clock_x, clock_y,
    text="",
    anchor="sw",
    font=(clock_family, clock_size),
    fill=TEXT_COLOR
)

date_text = canvas.create_text(
    clock_x, date_y,
    text="",
    anchor="sw",
    font=(clock_family, date_size),
    fill="#E4EEFC"
)

_last_clock = [None, None]
_clock_ticks = [0]


def update_clock():
    """Perbarui jam tiap detik; tanggal ikut berganti saat tengah malam."""
    try:
        if not root.winfo_exists():
            return
        # Sinkron ulang zona waktu tiap 30 detik (zona bisa berubah tanpa
        # menutup lockscreen, dan perhitungan DST ikut segar).
        _clock_ticks[0] += 1
        if _clock_ticks[0] % 30 == 0:
            sync_android_timezone()
        jam, tanggal = clock_label()
        if jam != _last_clock[0]:
            _last_clock[0] = jam
            _last_clock[1] = tanggal
            canvas.itemconfig(clock_text, text=jam)
            canvas.itemconfig(date_text, text=tanggal)
        root.after(1000, update_clock)
    except Exception:
        return


update_clock()

# =====================================================================
# SPINNER
# =====================================================================
spinner_frames = []
try:
    spinner_raw = Image.open(SPINNER).convert("RGBA").resize((30, 30))
    spinner_raw = ImageEnhance.Brightness(spinner_raw).enhance(1.5)
    for angle in range(0, 360, 30):
        spinner_frames.append(ImageTk.PhotoImage(spinner_raw.rotate(angle)))
except Exception:
    spinner_frames = []

spinner_icon = None
if spinner_frames:
    spinner_icon = canvas.create_image(center_x, options_y + 35, image=spinner_frames[0], state="hidden")


def animate_spinner(frame=0):
    if not spinner_frames or spinner_icon is None:
        return None
    canvas.itemconfig(spinner_icon, image=spinner_frames[frame])
    return root.after(65, animate_spinner, (frame + 1) % len(spinner_frames))


# =====================================================================
# SHAKE EFFECT (tanpa time.sleep agar UI tidak membeku)
# =====================================================================
def shake(step=0):
    offsets = [10, -10, 8, -8, 5, -5, 2, -2, 0]
    if step < len(offsets):
        root.geometry(f"{screen_w}x{screen_h}{offsets[step]:+d}+0")
        root.after(22, shake, step + 1)
    else:
        root.geometry(f"{screen_w}x{screen_h}+0+0")


# =====================================================================
# FADE OUT / UNLOCK
# =====================================================================
def fade_out(step=20):
    if step >= 0:
        root.attributes("-alpha", step / 20)
        root.after(18, fade_out, step - 1)
    else:
        root.destroy()


def unlock(event=None):
    entered = "" if placeholder_active else pwd.get()
    if entered == CORRECT_PASSWORD:
        fade_out()
        return "break"

    if spinner_icon is not None:
        canvas.itemconfig(spinner_icon, state="normal")
        spin_job = animate_spinner()
    else:
        spin_job = None

    def stop_spinner():
        if spin_job is not None:
            try:
                root.after_cancel(spin_job)
            except Exception:
                pass
        if spinner_icon is not None:
            canvas.itemconfig(spinner_icon, state="hidden")
        canvas.itemconfig(error_text, text="The PIN or password is incorrect. Try again.")
        root.after(3500, lambda: canvas.itemconfig(error_text, text=""))
        pwd.delete(0, END)
        pwd.focus_set()
        shake()

    root.after(850, stop_spinner)
    return "break"


# Enter harus bekerja baik dari kolom password maupun saat fokus berpindah.
root.bind_all("<Return>", unlock)
root.bind_all("<KP_Enter>", unlock)
pwd.bind("<Return>", unlock)
pwd.bind("<KP_Enter>", unlock)

# Klik area kosong tidak menghilangkan fokus password.

# =====================================================================
# FADE IN
# =====================================================================
def fade_in(step=0):
    if step <= 20:
        root.attributes("-alpha", step / 20)
        root.after(18, fade_in, step + 1)
    else:
        pwd.focus_force()


root.after(80, fade_in)
root.after(550, focus_password)
root.mainloop()
