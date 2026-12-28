"""从隔离环境中已安装的公开 wheel 构建简体中文 Windows x64 安装包。

在装有 Inno Setup 6 的 Windows x64 上使用独立的 Python 3.12 虚拟环境。
例如在仓库根目录执行
    python -m pip install pyinstaller==6.22.3 dist/wm_cabinet-0.5.1-py3-none-any.whl
    python tools/windows/build.py --work ../work/windows-v050 --out ../deliverables
未安装中文翻译时，可提前将 ChineseSimplified.isl 放到 --work 目录。
"""
import argparse
import hashlib
import importlib.metadata as meta
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
import tarfile

HERE = Path(__file__).resolve().parent
LANG = "ChineseSimplified.isl"
TRANSLATION = "https://raw.githubusercontent.com/jrsoftware/issrc/refs/heads/main/Files/Languages/" + LANG


def bundle_geometry_tools(work,app,notices):
    """DWG 使用独立进程转换。保留发行包对应源码及许可文件。"""
    cache=work/'libredwg'
    cache.mkdir(exist_ok=True)
    for name,checksum in (
        ('libredwg-0.15-win64.zip','d1470a554df855d6adc6423e6e6dc564ff1ac64506d552c34816ce6b454e23da'),
        ('libredwg-0.15.tar.xz','fa24ad4798fcb68ac3432bc6658f037a58d094bde764fa2ca32d86a25266b48d')):
        path=cache/name
        if not path.exists():
            urllib.request.urlretrieve('https://github.com/LibreDWG/libredwg/releases/download/0.15/'+name,path)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:
            raise RuntimeError('请核对 LibreDWG 包 '+name)
    tool=app/'tools/LibreDWG'
    tool.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(cache/'libredwg-0.15-win64.zip') as bundle:
        for name in ('dwg2dxf.exe','libredwg-0.dll','libiconv-2.dll','libpcre2-16-0.dll','libpcre2-8-0.dll'):
            (tool/name).write_bytes(bundle.read(name))
    license_path=notices/'LibreDWG'
    license_path.mkdir(exist_ok=True)
    source=cache/'libredwg-0.15.tar.xz'
    shutil.copyfile(source,license_path/source.name)
    with tarfile.open(source) as bundle:
        (license_path/'COPYING').write_bytes(bundle.extractfile('libredwg-0.15/COPYING').read())
    occt=notices/'OpenCASCADE'
    occt.mkdir(exist_ok=True)
    for name in ('LICENSE_LGPL_21.txt','OCCT_LGPL_EXCEPTION.txt'):
        file=work/'notices'/name
        if not file.exists():
            file.parent.mkdir(exist_ok=True)
            urllib.request.urlretrieve('https://raw.githubusercontent.com/Open-Cascade-SAS/OCCT/V7_9_3/'+name,file)
        shutil.copyfile(file,occt/name)
    shutil.copyfile(notices/'pypdfium2/licenses/BUILD_LICENSES/SHARED/Apache-2.0.txt',occt/'Apache-2.0.txt')
    (occt/'NOTICE.txt').write_text('STEP processing uses Open CASCADE Technology 7.9.3 (LGPL 2.1 with OCCT exception).\n'
        'https://github.com/Open-Cascade-SAS/OCCT/tree/V7_9_3\n'
        'cadquery-ocp-novtk 7.9.3.1.1 (Apache-2.0) https://pypi.org/project/cadquery-ocp-novtk/7.9.3.1.1/\n',encoding='utf-8')


def build(work, out, iscc):
    if sys.platform != "win32" or platform.machine().upper() != "AMD64" or sys.maxsize <= 2**32:
        raise SystemExit("请在 Windows x64 上使用 64 位 Python 构建")
    work.mkdir(exist_ok=True, parents=True)
    out.mkdir(exist_ok=True, parents=True)
    package = meta.distribution("wm-cabinet")
    version = package.version
    file_version = version + ".0"
    numbers = tuple(map(int, file_version.split(".")))
    if len(numbers) != 4:
        raise SystemExit("需要主版本号、次版本号和修订号")
    icon = work / "cabinet.ico"
    shutil.copyfile(HERE / icon.name, icon)
    translation = work / LANG
    if not translation.exists():
        installed = iscc.parent / "Languages" / LANG
        if installed.exists():
            shutil.copyfile(installed, translation)
        else:
            with urllib.request.urlopen(TRANSLATION, timeout=25) as r:
                translation.write_bytes(r.read())

    resource = work / "version.txt"
    resource.write_text(f"""VSVersionInfo(
        ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r}, mask=63,
                          flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
        kids=[StringFileInfo([StringTable('080404B0', [
            StringStruct('CompanyName', '无觅科技'),
            StringStruct('ProductName', '无觅智柜 WM Cabinet 智能器件版'),
            StringStruct('ProductVersion', '{version}'),
            StringStruct('FileDescription', '无觅智柜 · 智能器件版'),
            StringStruct('FileVersion', '{file_version}'),
            StringStruct('OriginalFilename', 'WMCabinet.exe')
        ])]), VarFileInfo([VarStruct('Translation', [2052,1200])])])""", encoding="utf-8")
    # 只带公开发行包的资源与版本元数据，不采集开发环境中的工程或 pip 安装来源。
    metadata = next(f for f in package.files if f.name == "METADATA")
    site=Path(meta.distribution('cadquery-ocp-novtk').locate_file(''))
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
        "--log-level", "WARN", "--noupx", "--name", "WMCabinet",
        "--specpath", str(work), "--workpath", str(work / "freeze"), "--distpath", str(work / "app"),
        "--icon", str(icon), "--version-file", str(resource),
        "--collect-data", "wm_cabinet", "--hidden-import", "wm_cabinet.setup_demo",
        "--hidden-import", "OCP.OCP", "--add-binary", f"{site / 'cadquery_ocp_novtk.libs' / '*.dll'}:cadquery_ocp_novtk.libs",
        "--collect-data", "ezdxf", "--collect-all", "pypdfium2_raw", "--collect-data", "pypdfium2",
        "--hidden-import", "winsdk.windows.foundation", "--hidden-import", "winsdk.windows.globalization",
        "--hidden-import", "winsdk.windows.foundation.collections", "--hidden-import", "winsdk._winrt",
        "--add-data", f"{metadata.locate()}:{metadata.parent}", "--add-data", f"{icon}:.",
        str(HERE / "launcher.py")
    ], cwd=work, check=True)

    app = work / "app" / "WMCabinet"
    # PyInstaller 也可能自动复制整个 dist-info，去掉 pip 的本机来源及安装清单。
    for name in ("direct_url.json", "RECORD", "REQUESTED", "INSTALLER"):
        (app / "_internal" / metadata.parent / name).unlink(missing_ok=True)
    resources = app / "_internal" / "wm_cabinet"
    for part in ("web/index.html", "web/switchgear.html", "web/vendor/three.module.min.js",
                 "web/training.js", "web/training-model.js", "web/training.css",
                 "web/import-center.js", "web/import-center.css", "web/pin-map.js", "web/switchgear-parts.js",
                 "recipes/servo-parts.json", "web/parts.png", "profiles/trusted-hosts.txt",
                 "eplan/Adapter.cs", "eplan/build_eplan29.ps1", "eplan/Probe.ps1", "standards/models.json"):
        if not (resources / part).is_file():
            raise FileNotFoundError(part)
    if any(f.name in ("workspace", "direct_url.json", "00_会话与交接.html") for f in app.rglob("*")):
        raise RuntimeError("检查打包环境，应用目录含本机数据")

    notices = app / "licenses"
    notices.mkdir(exist_ok=True)
    for dep in ("wm-cabinet", "openpyxl", "et-xmlfile", "Pillow", "pypdf", "reportlab",
                "certifi", "charset-normalizer", "pyinstaller", "ezdxf", "pypdfium2", "winsdk",
                "xlrd", "defusedxml", "numpy", "fonttools", "pyparsing", "typing_extensions"):
        dist = meta.distribution(dep)
        for f in dist.files:
            if 'licenses' in f.parts or f.name.lower().startswith(("license", "licence", "copying", "notice", "bitstream-vera-license")):
                dest = notices / dep / (Path(*f.parts[f.parts.index('licenses'):]) if 'licenses' in f.parts else f.name)
                dest.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(f.locate(), dest)
    bundle_geometry_tools(work,app,notices)
    prefix = Path(sys.base_prefix)
    shutil.copyfile(prefix / "LICENSE.txt", notices / "Python.txt")
    shutil.copyfile(prefix / "tcl" / "tk8.6" / "license.terms", notices / "Tk.txt")
    shutil.copyfile(iscc.parent / "license.txt", notices / "InnoSetup.txt")
    for name in ("LUCIDE-LICENSE", "THREE-LICENSE"):
        shutil.copyfile(resources / "web" / "vendor" / name, notices / (name + ".txt"))

    subprocess.run([str(iscc), "/Q", f"/DBuildRoot={work}", f"/DRelease={version}", f"/DFileVersion={file_version}", f"/O{out}",
                    str(HERE / "installer.iss")], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--iscc", type=Path, default=Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe")
    args = parser.parse_args()
    build(args.work.resolve(), args.out.resolve(), args.iscc.resolve())
