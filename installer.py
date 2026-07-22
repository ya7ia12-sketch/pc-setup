"""
installer.py - Post-Format Smart Auto Installer
=================================================
يقوم هذا السكربت بـ:
  1) جلب قائمة التطبيقات من apps.json على السحابة (أو استخدام قائمة احتياطية عند الفشل)
  2) تحديث Winget نفسه أولاً
  3) تثبيت كل تطبيق بشكل صامت مع timeout ومعالجة override
  4) تخطي أي تطبيق مثبت مسبقاً
  5) تسجيل كل شيء في C:\\Users\\Public\\InstallLog.txt
  6) إظهار تنبيه نهائي + حفظ ملف تذكير على سطح المكتب للتطبيقات التي تحتاج تفعيل يدوي
"""

import json
import subprocess
import urllib.request
import os
import sys
import time
from datetime import datetime

# ============================================================
#  [1] الإعدادات والمتغيرات
# ============================================================

# رابط apps.json على السحابة (استبدله برابطك الخاص - راجع خطوات الرفع أسفل)
APPS_JSON_URL = "https://raw.githubusercontent.com/ya7ia12-sketch/pc-setup/refs/heads/main/apps.json"

LOG_PATH = r"C:\Users\Public\InstallLog.txt"
DESKTOP_REMINDER_PATH = os.path.join(
    os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"),
    "تذكير - تفعيل يدوي.txt"
)

TIMEOUT_SECONDS = 300  # 5 دقائق كحد أقصى افتراضي لكل برنامج

# مهلات مخصصة للبرامج ذات الحجم الكبير (مثل Office ~3-4 جيجابايت)
# التي قد تحتاج وقتاً أطول خصوصاً مع اتصال إنترنت بطيء
CUSTOM_TIMEOUTS = {
    "Microsoft.Office": 1200,  # 20 دقيقة
}

# ---- القائمة الاحتياطية (Fallback) في حال فشل تحميل apps.json ----
FALLBACK_APPS = [
    {"id": "Google.Chrome", "name": "Google Chrome", "silent": True, "override": None, "manual_activation": False},
    {"id": "Mozilla.Firefox", "name": "Mozilla Firefox", "silent": True, "override": None, "manual_activation": False},
    {"id": "Microsoft.Office", "name": "Microsoft Office 365", "silent": True, "override": None, "manual_activation": True},
    {"id": "Telegram.TelegramDesktop", "name": "Telegram", "silent": True, "override": None, "manual_activation": False},
    {"id": "Notion.Notion", "name": "Notion", "silent": True, "override": None, "manual_activation": False},
    {"id": "Bitwarden.Bitwarden", "name": "Bitwarden", "silent": True, "override": None, "manual_activation": False},
    {"id": "RARLab.WinRAR", "name": "WinRAR", "silent": True, "override": "/S", "manual_activation": False},
    {"id": "Tonec.InternetDownloadManager", "name": "Internet Download Manager", "silent": True, "override": "/VERYSILENT", "manual_activation": True},
    {"id": "ShareX.ShareX", "name": "ShareX", "silent": True, "override": None, "manual_activation": False},
    {"id": "VideoLAN.VLC", "name": "VLC Media Player", "silent": True, "override": None, "manual_activation": False},
    {"id": "Python.Python.3.12", "name": "Python 3.12", "silent": True, "override": None, "manual_activation": False},
    {"id": "Microsoft.VisualStudioCode", "name": "Visual Studio Code", "silent": True, "override": None, "manual_activation": False},
    {"id": "Git.Git", "name": "Git", "silent": True, "override": None, "manual_activation": False},
    {"id": "OpenJS.NodeJS", "name": "Node.js", "silent": True, "override": None, "manual_activation": False},
    {"id": "Notepad++.Notepad++", "name": "Notepad++", "silent": True, "override": None, "manual_activation": False},
]


# ============================================================
#  [2] دوال مساعدة - التسجيل (Logging)
# ============================================================

def log(message, also_print=True):
    """يسجل رسالة في ملف اللوق مع الوقت، ويطبعها في الطرفية اختيارياً"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception as e:
        # لو فشل الكتابة في المسار العام، لا نوقف السكربت
        print(f"[تحذير] فشل الكتابة في ملف اللوق: {e}")
    if also_print:
        print(line)


# ============================================================
#  [3] جلب apps.json من السحابة
# ============================================================

def fetch_apps_list():
    log("جاري محاولة جلب apps.json من السحابة ...")
    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(
                APPS_JSON_URL, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            log(f"تم جلب apps.json بنجاح ({len(data)} تطبيق).")
            return data
        except Exception as e:
            log(f"[محاولة {attempt}/{max_retries}] فشل جلب apps.json: {e}")
            if attempt < max_retries:
                time.sleep(3)

    log("[تحذير] فشلت كل المحاولات لجلب apps.json من السحابة.")
    log("[*] سيتم استخدام القائمة الاحتياطية (Fallback List) المدمجة في السكربت.")
    return FALLBACK_APPS


# ============================================================
#  [4] تحديث Winget نفسه أولاً
# ============================================================

def update_winget():
    log("جاري التحقق من تحديث Winget (App Installer) ...")
    try:
        subprocess.run(
            ["winget", "upgrade", "--id", "Microsoft.AppInstaller",
             "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            timeout=120, capture_output=True, text=True
        )
        log("تم التحقق من Winget.")
    except subprocess.TimeoutExpired:
        log("[تحذير] انتهت المهلة أثناء تحديث Winget، سيتم المتابعة بالنسخة الحالية.")
    except Exception as e:
        log(f"[تحذير] تعذر تحديث Winget: {e}")


# ============================================================
#  [5] التحقق مما إذا كان التطبيق مثبتاً مسبقاً
# ============================================================

def is_already_installed(app_id):
    """
    يتحقق من وجود التطبيق مسبقاً باستخدام --exact لمطابقة الـ ID الكامل
    فقط (وليس تطابق نصي جزئي)، لتفادي False Positives بين IDs متشابهة
    (مثال: Python.Python.3.12 مقابل Python.Python.3).
    """
    try:
        result = subprocess.run(
            ["winget", "list", "--id", app_id, "--exact", "--source", "winget"],
            capture_output=True, text=True, timeout=60
        )
        # winget list يعيد returncode = 0 مع وجود أسطر بيانات فعلية عند العثور
        # على تطابق تام؛ نتحقق من الاثنين معاً لأقصى دقة.
        if result.returncode != 0:
            return False
        lines = [l for l in result.stdout.strip().splitlines() if l.strip()]
        # أول سطرين عادة عناوين/فواصل (Name/Id/...)، فوجود أكثر من ذلك يعني تطابق فعلي
        return len(lines) > 2 and app_id.lower() in result.stdout.lower()
    except Exception:
        return False


# ============================================================
#  [6] تثبيت تطبيق واحد
# ============================================================

def install_app(app):
    app_id = app.get("id")
    name = app.get("name", app_id)
    override = app.get("override")

    if is_already_installed(app_id):
        log(f"[تخطي] {name} ({app_id}) مثبت مسبقاً.")
        return "skipped"

    log(f"[*] جاري تثبيت {name} ({app_id}) ...")

    cmd = [
        "winget", "install", "--id", app_id,
        "--silent",
        "--accept-package-agreements", "--accept-source-agreements",
        "--source", "winget",
        "--disable-interactivity",
    ]
    if override:
        cmd.extend(["--override", override])

    app_timeout = CUSTOM_TIMEOUTS.get(app_id, TIMEOUT_SECONDS)
    if app_timeout != TIMEOUT_SECONDS:
        log(f"    ⏱️ مهلة مخصصة لهذا التطبيق: {app_timeout} ثانية (حجم كبير متوقع)")

    # رموز الخروج التي تُعتبر "نجاح":
    #   0    -> نجح التثبيت عادياً
    #   3010 -> نجح التثبيت لكن يتطلب إعادة تشغيل النظام (شائع في MSI/بعض حزم Winget)
    SUCCESS_CODES = {0, 3010}

    try:
        result = subprocess.run(
            cmd, timeout=app_timeout, capture_output=True, text=True
        )
        if result.returncode in SUCCESS_CODES:
            if result.returncode == 3010:
                log(f"[نجح] تم تثبيت {name} بنجاح (يتطلب إعادة تشغيل الجهاز لاحقاً).")
                return "success_reboot_required"
            log(f"[نجح] تم تثبيت {name} بنجاح.")
            return "success"
        else:
            log(f"[فشل] {name} - رمز الخروج: {result.returncode} | {result.stderr.strip()[:200]}")
            return "failed"
    except subprocess.TimeoutExpired:
        log(f"[انتهت المهلة] {name} تجاوز {app_timeout} ثانية، تم تخطيه والانتقال للتالي.")
        return "timeout"
    except Exception as e:
        log(f"[خطأ غير متوقع] {name}: {e}")
        return "error"


# ============================================================
#  [7] كتابة ملف التذكير على سطح المكتب
# ============================================================

def write_desktop_reminder(manual_apps):
    if not manual_apps:
        return
    try:
        lines = [
            "تذكير هام - تفعيل التطبيقات يدوياً",
            "=" * 40,
            "",
            "التطبيقات التالية تحتاج منك فتحها وتفعيلها يدوياً:",
            "",
        ]
        for app in manual_apps:
            lines.append(f"  • {app.get('name')}")
        lines.append("")
        lines.append(f"تم إنشاء هذا الملف تلقائياً بتاريخ {datetime.now().strftime('%Y-%m-%d %H:%M')}")

        with open(DESKTOP_REMINDER_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        log(f"تم حفظ ملف التذكير على سطح المكتب: {DESKTOP_REMINDER_PATH}")
    except Exception as e:
        log(f"[تحذير] فشل إنشاء ملف التذكير على سطح المكتب: {e}")


# ============================================================
#  [8] الدالة الرئيسية
# ============================================================

def main():
    log("=" * 60)
    log("بدء تشغيل Post-Format Smart Auto Installer")
    log("=" * 60)

    update_winget()
    apps = fetch_apps_list()

    results = {
        "success": [], "success_reboot_required": [],
        "skipped": [], "failed": [], "timeout": [], "error": []
    }
    manual_activation_apps = []

    for app in apps:
        status = install_app(app)
        results.setdefault(status, []).append(app.get("name"))
        if app.get("manual_activation"):
            manual_activation_apps.append(app)

    # ---- الملخص النهائي ----
    all_success = results["success"] + results["success_reboot_required"]
    log("=" * 60)
    log("ملخص التثبيت:")
    log(f"  ✅ نجح: {len(all_success)} -> {', '.join(all_success) or '-'}")
    log(f"  ⏭️  تم تخطيه (مثبت مسبقاً): {len(results['skipped'])} -> {', '.join(results['skipped']) or '-'}")
    log(f"  ❌ فشل: {len(results['failed'])} -> {', '.join(results['failed']) or '-'}")
    log(f"  ⏱️  انتهت المهلة: {len(results['timeout'])} -> {', '.join(results['timeout']) or '-'}")
    if results["success_reboot_required"]:
        log(f"  🔄 يتطلب إعادة تشغيل الجهاز بسبب: {', '.join(results['success_reboot_required'])}")
    log("=" * 60)

    write_desktop_reminder(manual_activation_apps)

    if manual_activation_apps:
        print("\n" + "!" * 60)
        print("!! تنبيه هام: التطبيقات التالية تحتاج تفعيل يدوي منك:")
        for app in manual_activation_apps:
            print(f"   - {app.get('name')}")
        print("!! راجع ملف التذكير الموجود على سطح المكتب.")
        print("!" * 60 + "\n")

    if results["success_reboot_required"]:
        print("\n" + "~" * 60)
        print("~~ يُنصح بإعادة تشغيل الجهاز لإتمام تثبيت بعض التطبيقات بشكل كامل:")
        for name in results["success_reboot_required"]:
            print(f"   - {name}")
        print("~" * 60 + "\n")

    log("انتهى تنفيذ السكربت.")


if __name__ == "__main__":
    main()
