# PyInstaller: đóng gói Desktop thành thư mục dist\desktop\GiaSuExcel\ (T7.10). Chạy qua build.ps1.
#
# Dùng dạng thư mục (onedir) thay vì một file: khởi động nhanh hơn vì không phải giải nén mỗi lần chạy
# (spike T0.3), và Inno Setup gói cả thư mục thành một file cài đặt.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

HERE = Path(SPECPATH)
ROOT = HERE.parents[2]
NAME = "GiaSuExcel"

datas = [
    *collect_data_files("excel_core"),  # data/*.json: danh mục Ribbon, hộp thoại, hàm, mã lỗi
    *collect_data_files("tutor_desktop"),  # ui/resources: ảnh mascot
    # excel_core tìm lược đồ ở thư mục cha của package (script/schema.py, authoring/schema.py)
    (str(ROOT / "schemas" / "tutor-script" / "v1"), "schemas/tutor-script/v1"),
    (str(ROOT / "schemas" / "authoring" / "v1"), "schemas/authoring/v1"),
]
binaries = collect_dynamic_libs("uiautomation")  # UIAutomationClient_VC140_X64.dll

a = Analysis(
    [str(HERE / "launcher.py")],
    pathex=[],
    binaries=binaries,
    datas=datas,
    # pywin32 chỉ import win32timezone (từ mã C) khi Excel trả về ô ngày tháng: PyInstaller không tự thấy
    hiddenimports=["win32timezone"],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
