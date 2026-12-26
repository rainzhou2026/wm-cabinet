#ifndef BuildRoot
  #error BuildRoot must point to the Windows build directory.
#endif
#define Product "无觅智柜"
#define ProjectURL "https://github.com/rainzhou2026/wm-cabinet"
#define Program "WMCabinet.exe"

[Setup]
AppId={{4733B179-0A18-4D08-979D-A43B48D08AD1}
AppName={#Product}
AppVersion={#Release}
AppVerName={#Product} V{#Release} 智能器件版
AppPublisher=无觅科技
AppPublisherURL={#ProjectURL}
AppSupportURL={#ProjectURL}/issues
AppUpdatesURL={#ProjectURL}/releases
VersionInfoDescription={#Product} 智能器件版 Windows 安装程序
VersionInfoProductName={#Product}
VersionInfoVersion={#FileVersion}
VersionInfoProductVersion={#Release}.0
VersionInfoProductTextVersion={#Release}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
PrivilegesRequired=lowest
AppMutex=Local\WMCabinet.Desktop.4733B179
CloseApplications=no
DefaultDirName={localappdata}\Programs\WMCabinet
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=no
DisableFinishedPage=no
UninstallDisplayName={#Product} WM Cabinet
UninstallDisplayIcon={app}\{#Program}
WizardStyle=modern
ShowLanguageDialog=no
SetupIconFile={#BuildRoot}\cabinet.ico
OutputBaseFilename=WM-Cabinet-{#Release}-Windows-x64-Setup
Compression=lzma2/max
SolidCompression=yes
SetupLogging=no

[Languages]
Name: "zh"; MessagesFile: "{#BuildRoot}\ChineseSimplified.isl"

[Messages]
ReadyLabel1=欢迎安装 [name/ver]。
ReadyLabel2a=点击“安装”即可开始安装。程序已包含运行环境，无需另装 Python。
ReadyLabel2b=点击“安装”即可开始安装。程序已包含运行环境，无需另装 Python。
FinishedLabel=安装完成。以后双击桌面上的“无觅智柜”即可打开工作台。%n%n工程数据保存在当前用户的独立目录中，卸载和升级时会保留。
SetupAppRunningError=无觅智柜正在运行。请先保存工程，在“无觅智柜 · 运行管理”窗口中点击“退出程序”，然后重试。
UninstallAppRunningError=请先保存工程，在“无觅智柜 · 运行管理”窗口中点击“退出程序”，然后重试卸载。
UninstalledAll=已卸载 %1。个人工程和导出文件仍保留在本机。

[Files]
Source: "{#BuildRoot}\app\WMCabinet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userdesktop}\{#Product}"; Filename: "{app}\{#Program}"; WorkingDir: "{app}"; Comment: "打开无觅智柜电气设计工作台"
Name: "{userprograms}\{#Product}"; Filename: "{app}\{#Program}"; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#Program}"; Description: "启动无觅智柜并打开浏览器"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[Code]
function UpdateReadyMemo(Space, NewLine, UserInfo, DirInfo, TypeInfo, ComponentsInfo, GroupInfo, TasksInfo: String): String;
begin
  Result := '安装到当前 Windows 用户' + NewLine +
    ExpandConstant('{app}') + NewLine + NewLine +
    '桌面和开始菜单将创建“无觅智柜”快捷方式。' + NewLine +
    '首次启动自动准备示例器件。点击左下角“智能元器件导入中心”可联网搜索或导入本机资料。' + NewLine +
    '本地文件在本机处理。照片识别依赖 Windows OCR 语言组件，联网查询需要网络。' + NewLine +
    'EPLAN 原生导入和导出需另装 Electric P8 2.9 SP1 x64 并具备相应 API 许可。' + NewLine + NewLine +
    '工程与导出文件' + NewLine +
    ExpandConstant('{localappdata}\WMCabinet\workspace') + NewLine + NewLine +
    '本版用于学习和方案设计，实际选型与接线需经专业人员复核。';
end;
