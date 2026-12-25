// EPLAN Electric P8 2.9 SP1 (2.9.4 x64), .NET Framework 4.7.2/4.8 x64.
// Export mode:
//   CabinetAdapter.exe [export] VariantBin Blank.zw9 MacroRoot job.json OutputRoot
// Import mode:
//   CabinetAdapter.exe import VariantBin ProjectElkOrZw1 OutputJson
// Compatible with C# 5 (built-in .NET 4.x csc.exe) and MSBuild / VS 2022.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Web.Script.Serialization;
using System.Windows.Media.Media3D;
using Eplan.EplApi.Starter;
using Eplan.EplApi.System;
using Eplan.EplApi.ApplicationFramework;
using Eplan.EplApi.DataModel;
using Eplan.EplApi.DataModel.EObjects;
using Eplan.EplApi.DataModel.E3D;
using Eplan.EplApi.DataModel.MasterData;
using Eplan.EplApi.HEServices;
using PointD = Eplan.EplApi.Base.PointD;
using DocType = Eplan.EplApi.DataModel.DocumentTypeManager.DocumentType;
using File = System.IO.File;
using Path = System.IO.Path;

#pragma warning disable 0649
class Job { public int jobVersion; public string mode; public CabinetData project; public Sheet[] pages; public Swap swap; public Link[] links; public Mount[] layout; }
class CabinetData { public int schemaVersion; public string id, revision, units; public Part[] devices; public Wire[] wires; }
class Part { public string id, tag, kind, model, macro, macro3d, order; public Contact[] pins; }
class Mount { public string id; public double x, y, z, angle; public double? barLength; }
class Contact { public string id, no, layer, side; }
class Wire { public string id, no, @from, to, color; public decimal? area; }
class Sheet { public string name, number; public Slot[] slots; }
class Slot { public string id; public double x, y; }
class Swap { public string wire, spare; }
class Link { public string id; public double? workbenchMm, cutMm; }
#pragma warning restore 0649

class Program
{
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 67108864 };
    static readonly UTF8Encoding Utf8NoBom = new UTF8Encoding(false);
    static readonly Dictionary<string, object> Result = new Dictionary<string, object>();
    static readonly List<object> Events = new List<object>();
    static string Dir, Template, Root, Step, LayoutError;
    static bool RoutingComplete = true;
    static Job Job;
    static Dictionary<string, Part> Parts;
    static readonly Dictionary<string, string> Macros = new Dictionary<string, string>();

    static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    static string Macro(string path)
    {
        Require(!String.IsNullOrWhiteSpace(path) && !Path.IsPathRooted(path)
            && path.EndsWith(".ema", StringComparison.OrdinalIgnoreCase)
            && path.IndexOfAny(new[] { ':', '$', '%', '\\' }) == -1, "需要相对路径的 .ema 窗口宏");
        string file = Root;
        foreach (var segment in path.Split('/'))
        {
            Require(segment.Length > 0 && segment.TrimEnd(' ', '.') == segment, "宏路径异常");
            file = Path.Combine(file, segment);
            Require((File.GetAttributes(file) & FileAttributes.ReparsePoint) == 0, "宏路径包含重解析点");
        }
        Require(File.Exists(file), "未找到 " + path);
        return file;
    }

    static string SafeProp(PropertyValue prop)
    {
        try
        {
            if (prop == null || prop.IsEmpty) return "";
            string s = prop.ToString();
            return s == null ? "" : s.Trim();
        }
        catch { return ""; }
    }

    [STAThread]
    static int Main(string[] args)
    {
        // The workbench reads the report path from redirected stdout, including Chinese paths.
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), Utf8NoBom) { AutoFlush = true });
        if (args.Length >= 1 && String.Equals(args[0], "probe", StringComparison.OrdinalIgnoreCase))
        {
            return RunProbeMain(args.Skip(1).ToArray());
        }
        if (args.Length >= 1 && String.Equals(args[0], "import", StringComparison.OrdinalIgnoreCase))
        {
            return RunImportMain(args.Skip(1).ToArray());
        }
        if (args.Length >= 1 && String.Equals(args[0], "export", StringComparison.OrdinalIgnoreCase))
        {
            args = args.Skip(1).ToArray();
        }
        return RunExportMain(args);
    }

    static void InitResolver(string variantBin)
    {
        var variant = Path.Combine(variantBin, "W3u.exe");
        Require(File.Exists(variant), "未找到产品目录中的 W3u.exe: " + variantBin);
        Result["eplanVersion"] = FileVersionInfo.GetVersionInfo(variant).ProductVersion;
        Step = "绑定 EPLAN 2.9 SP1 (x64) 并初始化许可";
        var resolver = new AssemblyResolver();
        resolver.SetEplanBinPath(variantBin);
        resolver.PinToEplan();
    }

    static int RunProbeMain(string[] args)
    {
        if (args.Length != 1)
        {
            Console.Error.WriteLine("CabinetAdapter.exe probe VariantBin");
            return 2;
        }
        bool ok = false;
        try
        {
            string variantBin = Path.GetFullPath(args[0]);
            Result["mode"] = "probe";
            InitResolver(variantBin);
            RunProbe(variantBin);
            ok = true;
        }
        catch (Exception ex)
        {
            Result["failure"] = new { step = Step, error = ex.GetBaseException().Message };
        }
        Result["status"] = ok ? "EPLAN 2.9 SP1 API 初始化成功" : "EPLAN 2.9 SP1 API 初始化失败";
        Console.WriteLine(Json.Serialize(Result));
        return ok ? 0 : 1;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void RunProbe(string bin)
    {
        var app = new EplApplication();
        app.EplanBinFolder = bin;
        app.Init("");
        try
        {
            Result["licenseVariant"] = app.License;
        }
        finally
        {
            app.Exit();
        }
    }

    static int RunImportMain(string[] args)
    {
        if (args.Length != 3)
        {
            Console.Error.WriteLine("CabinetAdapter.exe import VariantBin ProjectElkOrZw1 OutputJson");
            return 2;
        }
        string outputJson = null;
        bool ok = false;
        try
        {
            string variantBin = Path.GetFullPath(args[0]);
            string sourceFile = Path.GetFullPath(args[1]);
            outputJson = Path.GetFullPath(args[2]);
            Step = "校验源工程文件";
            Require(File.Exists(sourceFile), "未找到 EPLAN 工程文件: " + sourceFile);
            string ext = Path.GetExtension(sourceFile).ToLowerInvariant();
            Require(ext == ".elk" || ext == ".zw1", "仅支持导入 .elk 或 .zw1 工程文件");
            Result["mode"] = "import";
            Result["sourceFile"] = sourceFile;
            InitResolver(variantBin);
            RunImport(variantBin, sourceFile);
            ok = true;
        }
        catch (Exception ex)
        {
            Result["failure"] = new { step = Step, error = ex.GetBaseException().Message };
        }
        Result["events"] = Events;
        Result["status"] = ok ? "已从 EPLAN 2.9 SP1 成功导入工程数据" : "EPLAN 工程导入未完成";
        string report = Json.Serialize(Result);
        if (!String.IsNullOrEmpty(outputJson))
        {
            string parent = Path.GetDirectoryName(outputJson);
            if (!String.IsNullOrEmpty(parent) && !Directory.Exists(parent)) Directory.CreateDirectory(parent);
            File.WriteAllText(outputJson, report, Utf8NoBom);
            Console.WriteLine(outputJson);
        }
        else
        {
            Console.Error.WriteLine(report);
        }
        return ok ? 0 : 1;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void RunImport(string bin, string sourceFile)
    {
        var app = new EplApplication();
        app.EplanBinFolder = bin;
        app.Init("");
        string tempDir = null;
        try
        {
            Result["licenseVariant"] = app.License;
            using (new LockingStep())
            {
                var manager = new ProjectManager();
                string elkPath = sourceFile;
                if (Path.GetExtension(sourceFile).Equals(".zw1", StringComparison.OrdinalIgnoreCase))
                {
                    Step = "从 .zw1 备份解压临时工程";
                    tempDir = Path.Combine(Path.GetTempPath(), "WMCabinet_Import_" + Guid.NewGuid().ToString("N"));
                    Directory.CreateDirectory(tempDir);
                    string baseName = Path.GetFileNameWithoutExtension(sourceFile);
                    elkPath = Path.Combine(tempDir, baseName + ".elk");
                    Action("restore", elkPath, "ARCHIVENAME", sourceFile, "UNPACKPROJECT", "0");
                    if (!File.Exists(elkPath))
                    {
                        var found = Directory.GetFiles(tempDir, "*.elk", SearchOption.AllDirectories).FirstOrDefault();
                        Require(!String.IsNullOrEmpty(found), "从 .zw1 解压后未找到 .elk 工程文件");
                        elkPath = found;
                    }
                }
                Step = "打开 EPLAN 工程";
                Project p = manager.OpenProjects.FirstOrDefault(x =>
                    String.Equals(x.ProjectLinkFilePath, elkPath, StringComparison.OrdinalIgnoreCase));
                bool openedByUs = (p == null);
                if (openedByUs) p = manager.OpenProject(elkPath);
                try
                {
                    Step = "读取页、器件与连接";
                    ExtractProject(p);
                }
                finally
                {
                    if (openedByUs && p != null) p.Close();
                }
            }
        }
        finally
        {
            app.Exit();
            if (!String.IsNullOrEmpty(tempDir) && Directory.Exists(tempDir))
            {
                try { Directory.Delete(tempDir, true); } catch { }
            }
        }
    }

    static void ExtractProject(Project p)
    {
        Result["projectName"] = p.ProjectName;
        var circuitPages = p.Pages.Where(pg => pg.PageType == DocType.Circuit).ToArray();
        Result["pages"] = circuitPages.Select(pg => new
        {
            name = pg.Name,
            title = SafeProp(pg.Properties.PAGE_NOMINATIOMN)
        }).ToArray();

        var devMap = new Dictionary<string, Dictionary<string, object>>(StringComparer.OrdinalIgnoreCase);
        var pinSets = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);
        var pinLists = new Dictionary<string, List<object>>(StringComparer.OrdinalIgnoreCase);
        var objToTag = new Dictionary<long, string>();
        var objIsTerminal = new Dictionary<long, bool>();
        var objTermNo = new Dictionary<long, string>();
        var objTermLayer = new Dictionary<long, string>();

        foreach (Page page in circuitPages)
        {
            string sheetName = SafeProp(page.Properties.PAGE_NOMINATIOMN);
            if (String.IsNullOrEmpty(sheetName)) sheetName = page.Name;
            foreach (Function f in page.Functions)
            {
                if (f is ConnectionDefinitionPoint || f is TerminalStrip) continue;
                string tag = Tag(f);
                if (String.IsNullOrWhiteSpace(tag)) continue;
                bool isTerm = (f is Terminal);
                objToTag[f.ObjectIdentifier] = tag;
                objIsTerminal[f.ObjectIdentifier] = isTerm;

                Dictionary<string, object> dev;
                if (!devMap.TryGetValue(tag, out dev))
                {
                    string partNr = "";
                    string orderNr = "";
                    string desc = "";
                    try
                    {
                        var aref = f.ArticleReferences.FirstOrDefault(a => !String.IsNullOrWhiteSpace(a.PartNr));
                        if (aref != null) partNr = aref.PartNr.Trim();
                        var art = f.Articles.FirstOrDefault();
                        if (art != null)
                        {
                            orderNr = SafeProp(art.Properties.ARTICLE_ORDERNR);
                            desc = SafeProp(art.Properties.ARTICLE_DESCR1);
                        }
                    }
                    catch { }
                    if (String.IsNullOrEmpty(desc)) desc = SafeProp(f.Properties.FUNC_TEXT);
                    dev = new Dictionary<string, object>
                    {
                        { "tag", tag },
                        { "kind", isTerm ? "terminal" : "device" },
                        { "partNr", partNr },
                        { "order", orderNr },
                        { "model", !String.IsNullOrEmpty(partNr) ? partNr : orderNr },
                        { "description", desc },
                        { "sheet", sheetName },
                        { "page", page.Name }
                    };
                    devMap[tag] = dev;
                    pinSets[tag] = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    pinLists[tag] = new List<object>();
                }
                else
                {
                    if (isTerm) dev["kind"] = "terminal";
                    if (String.IsNullOrEmpty((string)dev["order"]))
                    {
                        try
                        {
                            var art = f.Articles.FirstOrDefault();
                            if (art != null) dev["order"] = SafeProp(art.Properties.ARTICLE_ORDERNR);
                        }
                        catch { }
                    }
                }

                if (isTerm)
                {
                    string no = Number(f);

                    string layer = SafeProp(f.Properties.FUNC_TERMINALLEVEL);
                    if (String.IsNullOrEmpty(layer) || layer == "0") layer = "1";
                    objTermNo[f.ObjectIdentifier] = no;
                    objTermLayer[f.ObjectIdentifier] = layer;
                    if (String.IsNullOrEmpty(no)) continue;
                    foreach (string side in new[] { "内侧", "外侧" })
                    {
                        string key = no + "|" + layer + "|" + side;
                        if (pinSets[tag].Add(key))
                        {
                            pinLists[tag].Add(new { no = no, layer = layer, side = side });
                        }
                    }
                }
                else
                {
                    foreach (Pin pin in f.Pins)
                    {
                        string pno = pin.Name == null ? "" : pin.Name.Trim();
                        if (String.IsNullOrEmpty(pno)) continue;
                        string key = pno + "|1|";
                        if (pinSets[tag].Add(key))
                        {
                            pinLists[tag].Add(new { no = pno, layer = "1", side = "" });
                        }
                    }
                }
            }
        }

        foreach (var kv in devMap)
        {
            kv.Value["pins"] = pinLists[kv.Key].ToArray();
        }

        var wires = new List<object>();
        var seenConn = new HashSet<long>();
        foreach (Page page in circuitPages)
        {
            foreach (Function f in page.Functions)
            {
                if (f is ConnectionDefinitionPoint || f is TerminalStrip) continue;
                foreach (Connection c in f.Connections)
                {
                    if (!c.IsPlaced || !seenConn.Add(c.ObjectIdentifier)) continue;
                    var sSym = c.StartSymbolReference;
                    var eSym = c.EndSymbolReference;
                    var sPin = c.StartPin;
                    var ePin = c.EndPin;
                    if (sSym == null || eSym == null || sPin == null || ePin == null) continue;
                    string sTag, eTag;
                    if (!objToTag.TryGetValue(sSym.ObjectIdentifier, out sTag)) continue;
                    if (!objToTag.TryGetValue(eSym.ObjectIdentifier, out eTag)) continue;

                    string sNo = objIsTerminal[sSym.ObjectIdentifier] ? objTermNo[sSym.ObjectIdentifier] : (sPin.Name ?? "").Trim();
                    string eNo = objIsTerminal[eSym.ObjectIdentifier] ? objTermNo[eSym.ObjectIdentifier] : (ePin.Name ?? "").Trim();
                    string sLayer = objIsTerminal[sSym.ObjectIdentifier] ? objTermLayer[sSym.ObjectIdentifier] : "1";
                    string eLayer = objIsTerminal[eSym.ObjectIdentifier] ? objTermLayer[eSym.ObjectIdentifier] : "1";
                    string sSide = ResolveTerminalSide(sSym, c);
                    string eSide = ResolveTerminalSide(eSym, c);

                    string wireNo = SafeProp(c.Properties.CONNECTION_DESIGNATION);
                    string area = SafeProp(c.Properties.CONNECTION_WIRECROSSSECTION);
                    string color = SafeProp(c.Properties.CONNECTION_WIRENUMBER);
                    string length = SafeProp(c.Properties.CONNECTION_WIRELENGTH);

                    wires.Add(new
                    {
                        objectId = c.ObjectIdentifier,
                        no = wireNo,
                        area = area,
                        color = color,
                        length = length,
                        fromTag = sTag,
                        fromPin = sNo,
                        fromLayer = sLayer,
                        fromSide = sSide,
                        toTag = eTag,
                        toPin = eNo,
                        toLayer = eLayer,
                        toSide = eSide
                    });
                }
            }
        }

        Result["devices"] = devMap.Values.ToArray();
        Result["wires"] = wires.ToArray();
        Result["skippedConnections"] = seenConn.Count - wires.Count;
        Events.Add(new { pages = circuitPages.Length, devices = devMap.Count, wires = wires.Count });
    }

    static string ResolveTerminalSide(SymbolReference sym, Connection c)
    {
        Terminal t = sym as Terminal;
        if (t == null) return "";
        try
        {
            if (t.InternalConnections.Any(x => x.Conn != null && x.Conn.ObjectIdentifier == c.ObjectIdentifier))
                return "内侧";
            if (t.ExternalConnections.Any(x => x.Conn != null && x.Conn.ObjectIdentifier == c.ObjectIdentifier))
                return "外侧";
        }
        catch { }
        return "";
    }

    static int RunExportMain(string[] args)
    {
        if (args.Length != 5)
        {
            Console.Error.WriteLine("CabinetAdapter.exe [export] VariantBin Blank.zw9 MacroRoot job.json OutputRoot");
            return 2;
        }
        bool ok = false;
        try
        {
            args = args.Select(Path.GetFullPath).ToArray();
            Dir = Path.Combine(args[4], "EPLAN_" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(Dir);
            Step = "读取版本与核对宏";
            Template = args[1];
            Root = args[2];
            Job = Json.Deserialize<Job>(File.ReadAllText(args[3], Encoding.UTF8));
            Require(Job.jobVersion == 1 && (Job.mode == "M0" || Job.mode == "M3")
                && Job.project.schemaVersion == 1 && Job.project.units == "mm", "不支持的任务或单位");
            Result["project"] = new { Job.project.id, Job.project.revision, Job.mode };
            Parts = Job.project.devices.Where(d => d.kind != "duct" && d.kind != "rail").ToDictionary(d => d.id);
            var slots = Job.pages.SelectMany(s => s.slots).Select(s => s.id).ToArray();
            Require(Parts.Count > 0 && slots.Length == Parts.Count && slots.Distinct().Count() == Parts.Count
                && slots.All(Parts.ContainsKey), "电气器件和插入点不匹配");
            foreach (var d in Parts.Values)
            {
                try { Macros.Add(d.id, Macro(d.macro)); }
                catch (Exception ex)
                {
                    var page = Job.pages.Single(s => s.slots.Any(t => t.id == d.id));
                    Events.Add(new
                    {
                        d.id,
                        d.tag,
                        d.model,
                        d.macro,
                        page.name,
                        page.number,
                        pins = d.pins.Select(t => t.no).ToArray(),
                        error = ex.Message
                    });
                }
            }
            Job.pages = Job.pages.Where(s => s.slots.All(t => Macros.ContainsKey(t.id))).ToArray();
            Require(Job.pages.Length > 0, "没有具备完整宏的页面");
            Require(File.Exists(Template) && Path.GetExtension(Template).ToLowerInvariant() == ".zw9", "缺 .zw9 基础项目");
            InitResolver(args[0]);
            RunExport(args[0]);
            ok = true;
        }
        catch (Exception ex)
        {
            Result["failure"] = new { step = Step, error = ex.GetBaseException().Message };
        }
        Result["events"] = Events;
        Result["status"] = !ok ? "原生任务未完成" : RoutingComplete
            ? "已回读连接、备份和布线路径，报表行与三维对象待核对"
            : "已回读连接与备份，三维布线未完成，报表行待核对";
        if (!Result.ContainsKey("routing")) Result["routing"] = "未调用 Pro Panel";
        Result["files"] = Dir == null ? new string[0] :
            new[] { "Cabinet.elk", "Cabinet.zw1", @"restored\Rewired.elk" }
                .Select(name => Path.Combine(Dir, name)).Where(File.Exists).ToArray();
        string report = Json.Serialize(Result);
        if (Dir != null && Directory.Exists(Dir))
        {
            string file = Path.Combine(Dir, "result.json");
            File.WriteAllText(file, report, Utf8NoBom);
            Console.WriteLine(file);
        }
        else Console.Error.WriteLine(report);
        return !ok ? 1 : RoutingComplete ? 0 : 3;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void RunExport(string bin)
    {
        var app = new EplApplication();
        app.EplanBinFolder = bin;
        app.Init("");
        try
        {
            Result["licenseVariant"] = app.License;
            using (new LockingStep())
            {
                var manager = new ProjectManager();
                string original = Path.Combine(Dir, "Cabinet.elk");
                string copy = Path.Combine(Dir, "restored", "Rewired.elk");
                string archive = Path.Combine(Dir, "Cabinet.zw1");
                Step = "由基础项目创建独立工程";
                Project p = manager.CreateProject(original, Template);
                try
                {
                    Require(!p.Pages.Any(page => page.PageType == DocType.Circuit), "请使用不含既有多线原理图的基础项目");
                    foreach (var sheet in Job.pages) Place(p, sheet);
                    Require(Macros.Count == Parts.Count, "缺宏，已保留具备完整宏的原理图页面");
                    PlaceLayout(p);
                    Check(p, "初始", true);
                    Reports(p);
                    Route(p, "初始", false);
                    Step = "备份 .zw1";
                    Action("backup", p.ProjectLinkFilePath, "DESTINATIONPATH", Dir,
                        "ARCHIVENAME", "Cabinet.zw1", "BACKUPMETHOD", "BACKUP");
                    Require(File.Exists(archive) && new FileInfo(archive).Length > 0, "未产生项目备份");
                }
                finally { p.Close(); }
                Step = "从备份恢复到空目录";
                Directory.CreateDirectory(Path.GetDirectoryName(copy));
                Action("restore", copy, "ARCHIVENAME", archive, "UNPACKPROJECT", "0");
                Require(File.Exists(copy), "未找到恢复后的项目");
                p = manager.OpenProjects.FirstOrDefault(x => String.Equals(x.ProjectLinkFilePath, copy,
                    StringComparison.OrdinalIgnoreCase)) ?? manager.OpenProject(copy);
                try
                {
                    Check(p, "恢复", false);
                    if (Job.mode == "M0")
                    {
                        SwapTerminal(p);
                        Check(p, "改接", false);
                        Reports(p);
                        Route(p, "改接", false);
                        Route(p, "移位后", true);
                    }
                }
                finally { p.Close(); }
                Step = "重开恢复工程";
                p = manager.OpenProject(copy);
                try { Check(p, "重开", false); }
                finally { p.Close(); }
            }
        }
        finally { app.Exit(); }
    }

    static void Place(Project p, Sheet sheet)
    {
        Step = "原理图 " + sheet.number + " " + sheet.name;
        var page = new Page(p, DocType.Circuit, new PagePropertyList { PAGE_NAME = sheet.number });
        page.Properties.PAGE_NOMINATIOMN = sheet.name;
        foreach (Slot slot in sheet.slots)
        {
            Part d = Parts[slot.id];
            Step = sheet.name + " " + d.tag + " " + d.id;
            var items = new Insert().WindowMacro(Macros[d.id], WindowMacro.Enums.RepresentationType.Default,
                0, page, new PointD(slot.x, slot.y), Insert.MoveKind.Absolute);
            var functions = items.OfType<Function>().Where(f => !(f is ConnectionDefinitionPoint)).ToArray();
            var terminals = functions.OfType<Terminal>().ToArray();
            string dt = "-" + d.tag.TrimStart('-');
            if (d.kind == "terminal")
            {
                Require(terminals.Length > 0 && functions.All(f => f is Terminal || f is TerminalStrip),
                    "端子宏须含端子，其他功能仅允许端子排定义");
                foreach (var strip in functions.OfType<TerminalStrip>()) strip.VisibleName = dt;
                foreach (var t in terminals)
                {
                    string no = Number(t);
                    Require(d.pins.Any(pin => pin.no == no), "宏中有未映射的端子 " + no);
                    t.VisibleName = dt + ":" + no;
                    t.Properties.FUNC_PINORTERMINALNUMBER = no;
                }
            }
            else
            {
                Require(functions.Length == 1 && terminals.Length == 0, "器件宏须有一个独立器件功能");
                functions[0].VisibleName = dt;
            }
            var refs = functions.SelectMany(f => f.ArticleReferences).Select(a => a.PartNr).ToArray();
            Require(refs.Any(n => !String.IsNullOrWhiteSpace(n)), "宏未带入部件");
            if (!String.IsNullOrWhiteSpace(d.order))
                Require(functions.SelectMany(f => f.Articles).Any(a => SafeProp(a.Properties.ARTICLE_ORDERNR) == d.order),
                    "工程部件库未匹配订货号 " + d.order);
            Events.Add(new
            {
                page = page.Name,
                d.id,
                d.tag,
                parts = refs,
                functions = functions.Length,
                terminals = terminals.Length
            });
        }
    }

    static string Number(Function f) { return SafeProp(f.Properties.FUNC_PINORTERMINALNUMBER); }
    static string Tag(Function f) { return SafeProp(f.Properties.FUNC_DEVICETAG_FULL); }
    static IEnumerable<Function> Electrical(Project p)
    {
        return p.Pages.Where(page => page.PageType == DocType.Circuit)
            .SelectMany(page => page.Functions).Where(f => !(f is ConnectionDefinitionPoint) && !(f is TerminalStrip));
    }

    sealed class End
    {
        public Function Object;
        public Contact Pin;
        public bool Matches(SymbolReference symbol, Pin pin, Connection c)
        {
            if (symbol == null || pin == null || symbol.ObjectIdentifier != Object.ObjectIdentifier) return false;
            Terminal t = Object as Terminal;
            if (t == null) return pin.Name == Pin.no;
            var side = Pin.side == "内侧" ? t.InternalConnections : t.ExternalConnections;
            return side.Any(x => x.Conn != null && x.Conn.ObjectIdentifier == c.ObjectIdentifier);
        }
    }

    static Dictionary<string, End> Map(Project p)
    {
        var functions = Electrical(p).ToArray();
        var byId = new Dictionary<string, End>();
        foreach (Part d in Parts.Values)
        {
            var objects = functions.Where(f => Tag(f) == d.tag.TrimStart('-')).ToArray();
            Require(objects.Length > 0 && d.pins.Length > 0, d.tag + " 缺功能或逻辑接点");
            foreach (Contact pin in d.pins)
            {
                string label = d.tag + ":" + pin.no;
                Require(!String.IsNullOrWhiteSpace(pin.no), label + " 接点号为空");
                Function[] matches;
                if (d.kind == "terminal")
                {
                    Require(pin.side == "内侧" || pin.side == "外侧", label + " 端子内外侧待核对");
                    matches = objects.Where(f => f is Terminal && Number(f) == pin.no).ToArray();
                    bool single = matches.Length == 1;
                    matches = matches.Where(f =>
                    {
                        string level = SafeProp(f.Properties.FUNC_TERMINALLEVEL);
                        return level == pin.layer || (single && pin.layer == "1" && (level == "" || level == "0"));
                    }).ToArray();
                }
                else
                {
                    matches = objects.Where(f => f.Pins.Count(t => t.Name == pin.no) == 1).ToArray();
                }
                Require(matches.Length == 1, label + " 逻辑接点不存在或不唯一");
                byId.Add(pin.id, new End { Object = matches[0], Pin = pin });
            }
        }
        return byId;
    }

    static Connection Find(Wire w, Dictionary<string, End> byId)
    {
        Require(byId.ContainsKey(w.@from) && byId.ContainsKey(w.to), w.no + " 缺端点");
        var a = byId[w.@from];
        var b = byId[w.to];
        var matches = a.Object.Connections.Where(c => c.IsPlaced &&
            ((a.Matches(c.StartSymbolReference, c.StartPin, c) && b.Matches(c.EndSymbolReference, c.EndPin, c))
            || (a.Matches(c.EndSymbolReference, c.EndPin, c) && b.Matches(c.StartSymbolReference, c.StartPin, c)))).ToArray();
        Require(matches.Length == 1, w.no + " 真实连接不存在或不唯一，检查宏接点方向、插入点、跨页引用");
        return matches[0];
    }

    static void Check(Project p, string stage, bool write)
    {
        Step = stage + "生成真实连接";
        new Generate().Connections(p, true);
        var endpoints = Map(p);
        if (write)
        {
            foreach (Wire w in Job.project.wires)
            {
                Step = "设置连接定义点 " + w.id + " " + w.no;
                var c = Find(w, endpoints);
                Require(c.ConnectionDefPoints.Length == 1 && !String.IsNullOrWhiteSpace(w.no), "需要唯一连接定义点和有效线号");
                var attrs = c.ConnectionDefPointProperties;
                attrs.CONNECTION_DESIGNATION = w.no;
                if (w.area.HasValue) attrs.CONNECTION_WIRECROSSSECTION = w.area.Value.ToString();
                if (!String.IsNullOrWhiteSpace(w.color)) attrs.CONNECTION_WIRENUMBER = w.color;
            }
            new Generate().Connections(p, true);
            endpoints = Map(p);
        }
        var used = new HashSet<long>();
        foreach (Wire w in Job.project.wires)
        {
            Step = stage + "核对连接 " + w.id + " " + w.no;
            Connection c = Find(w, endpoints);
            Require(used.Add(c.ObjectIdentifier), "多条导线映射到同一条连接");
            Require(SafeProp(c.Properties.CONNECTION_DESIGNATION) == w.no, "线号回读不一致");
            Events.Add(new
            {
                stage,
                w.id,
                w.no,
                source = w.@from,
                target = w.to,
                c.ObjectIdentifier,
                a = endpoints[w.@from].Object.Name,
                b = endpoints[w.to].Object.Name
            });
        }
        var all = Electrical(p).SelectMany(f => f.Connections).Where(c => c.IsPlaced)
            .Select(c => c.ObjectIdentifier).Distinct();
        Require(used.SetEquals(all), "宏内含工作台以外的连接，检查自动连接和跨页引用");
        Events.Add(new { stage, contacts = endpoints.Count, wires = used.Count, pages = p.Pages.Length });
    }

    static void SwapTerminal(Project p)
    {
        Step = "改接到同排备用端子";
        Wire w = Job.project.wires.Single(x => x.id == Job.swap.wire);
        var map = Map(p);
        var old = map[w.to].Object as Terminal;
        var spare = map[Job.swap.spare].Object as Terminal;
        Require(old != null && spare != null && Tag(old) == Tag(spare)
            && old.Connections.Length == 1 && spare.Connections.Length == 0, "未找到空闲的同排备用端子");
        var point = old.Location;
        old.Location = spare.Location;
        spare.Location = point;
        Events.Add(new { w.id, w.no, previous = w.to, target = Job.swap.spare });
        w.to = Job.swap.spare;
    }

    static void Action(string name, string project, params string[] pairs)
    {
        var ctx = new ActionCallingContext();
        ctx.AddParameter("TYPE", "PROJECT");
        ctx.AddParameter("PROJECTNAME", project);
        for (int i = 0; i < pairs.Length; i += 2) ctx.AddParameter(pairs[i], pairs[i + 1]);
        Require(new CommandLineInterpreter().Execute(name, ctx), "EPLAN 命令失败 " + name);
    }

    static void Reports(Project p)
    {
        Step = "更新项目报表";
        Action("reports", p.ProjectLinkFilePath);
        var types = p.Pages.Select(page => page.PageType).ToArray();
        Events.Add(new
        {
            step = Step,
            pages = types.Select(t => t.ToString()).ToArray(),
            check = "在 EPLAN 核对三类报表行、端子去向及部件数量"
        });
        Require(types.Contains(DocType.TerminalDiagram) && types.Contains(DocType.ConnectionList)
            && (types.Contains(DocType.PartsList) || types.Contains(DocType.PartsSumList)),
            "端子图、连接清单或物料报表未生成，请核对基础项目报表模板和页数许可");
    }

    static void PlaceLayout(Project p)
    {
        string current = "Pro Panel";
        try
        {
            if (Job.mode == "M0" && p.InstallationSpaces.Length == 1)
            {
                Result["layout"] = "采用基础项目已有的独立测试布局";
                return;
            }
            Require(p.InstallationSpaces.Length == 0, "版本任务需要不含既有布局空间的基础项目");
            var mounts = Job.mode == "M0" ? new[] { new Mount { id = "M0" } } : Job.layout;
            Require(mounts != null && mounts.Length != 0, "缺三维放置数据");
            var devices = Job.project.devices.ToDictionary(d => d.id);
            var files = new Dictionary<string, string>();
            foreach (Mount m in mounts)
            {
                try { files[m.id] = Macro(Job.mode == "M0" ? "Layout.ema" : devices[m.id].macro3d); }
                catch (Exception ex) { Events.Add(new { m.id, layoutError = ex.Message }); }
            }
            Require(files.Count == mounts.Length, "缺少三维宏，未创建布局空间");
            var space = new InstallationSpace();
            space.Create(p, "Cabinet");
            foreach (Mount m in mounts)
            {
                current = m.id;
                var matrix = Matrix3D.Identity;
                matrix.Rotate(new Quaternion(new Vector3D(0, 0, 1), m.angle));
                matrix.Translate(new Vector3D(m.x, m.y, m.z));
                var items = new Insert3D().WindowMacro(files[m.id], 0, space, matrix, Insert3D.MoveKind.Absolute,
                    WindowMacro.Enums.NumerationMode.None);
                Require(items.OfType<Placement3D>().Any(), "宏中没有三维放置对象");
                Events.Add(new { placement = m.id, m.x, m.y, m.z, m.angle, objects = items.Length });
                if (Job.mode == "M0") continue;
                Part part = devices[m.id];
                var functions = items.OfType<Function3D>().ToArray();
                if (part.kind == "terminal")
                {
                    foreach (var pin in part.pins)
                        Require(functions.Any(f => SafeProp(f.Properties.FUNC_DEVICETAG_FULL) == part.tag.TrimStart('-')
                            && SafeProp(f.Properties.FUNC_PINORTERMINALNUMBER) == pin.no), "缺三维端子 " + pin.no);
                }
                else
                {
                    Require(functions.Length == 1, "每个三维器件宏需要一个主功能");
                    var f = functions[0];
                    f.Name = "-" + part.tag.TrimStart('-');
                    if (part.kind == "duct") ((Duct)f).Length = m.barLength.Value;
                    if (part.kind == "rail") ((MountingRail)f).Length = m.barLength.Value;
                }
            }
            Result["layout"] = "已插入三维宏，需在 Pro Panel 核对抓点、朝向、安装面及部件";
        }
        catch (Exception ex)
        {
            LayoutError = current + " " + ex.Message;
            Result["layout"] = LayoutError;
        }
    }

    static void Route(Project p, string stage, bool move)
    {
        string error = null;
        Dictionary<string, End> ends = null;
        try
        {
            Require(LayoutError == null, LayoutError);
            var spaces = p.InstallationSpaces;
            Require(spaces.Length == 1, "需要一个已布置并映射端点的 Pro Panel 布局空间");
            ends = Map(p);
            if (move)
            {
                var w = Job.project.wires.Single(x => x.id == Job.swap.wire);
                var routed = Find(w, ends).Connection3D;
                Require(routed != null && routed.IsRouted, "移位前未布通");
                string source = Tag(ends[w.@from].Object);
                var item = new[] { routed.StartObject, routed.EndObject }
                    .Single(f => f != null && SafeProp(f.Properties.FUNC_DEVICETAG_FULL) == source);
                item.Move(10, 0, 0);
                Events.Add(new { stage, source, dx = 10 });
            }
            var service = new ConnectionService3D();
            service.CreateRoutingSegments(spaces[0]);
            service.RouteConnections(new List<StorableObject> { spaces[0] });
        }
        catch (Exception ex) { error = ex.Message; }
        int count = 0;
        foreach (Wire w in Job.project.wires)
        {
            try
            {
                Require(error == null, error);
                var routed = Find(w, ends).Connection3D;
                Require(routed != null && routed.IsRouted && routed.RoutePoints.Length > 1, "没有有效三维路径");
                var points = routed.RoutePoints.Select(v => new[] { v.X, v.Y, v.Z }).ToArray();
                double mm = 0;
                for (int i = 1; i < points.Length; i++)
                    mm += Math.Sqrt(points[i].Zip(points[i - 1], (x, y) => (x - y) * (x - y)).Sum());
                Link link = Job.links == null ? null : Job.links.SingleOrDefault(l => l.id == w.id);
                double? wbMm = link == null ? (double?)null : link.workbenchMm;
                double? cutMm = link == null ? (double?)null : link.cutMm;
                double? deltaMm = wbMm.HasValue ? (double?)(mm - wbMm.Value) : null;
                Events.Add(new
                {
                    stage,
                    w.id,
                    w.no,
                    route = "已回读",
                    points,
                    polylineMm = mm,
                    nativeLength = SafeProp(routed.Properties.CONNECTION_WIRELENGTH),
                    workbenchMm = wbMm,
                    geometricDeltaMm = deltaMm,
                    cutMm = cutMm
                });
                count++;
            }
            catch (Exception ex)
            {
                Events.Add(new { stage, w.id, w.no, route = "未完成", reason = ex.Message });
            }
        }
        Result["routing"] = new
        {
            stage,
            readBack = count,
            total = Job.project.wires.Length,
            missing = Job.project.wires.Length - count,
            error
        };
        RoutingComplete &= count > 0 && count == Job.project.wires.Length;
    }
}
