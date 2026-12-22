// EPLAN 2026, .NET Framework 4.8.1 x64. Run with:
// CabinetAdapter.exe VariantBin Blank.zw9 MacroRoot m0.json OutputRoot
// Replace m0.json with job.json for a saved workbench version.
// The program never opens an existing customer project as its output.
using System;
using System.IO;
using System.Linq;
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

// Public fields are populated directly from the versioned JSON payload.
#pragma warning disable CS0649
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
#pragma warning restore CS0649

class Program
{
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 33554432 };
    static readonly Dictionary<string,object> Result = new Dictionary<string,object>();
    static readonly List<object> Events = new List<object>();
    static string Dir, Template, Root, Step, LayoutError;
    static bool RoutingComplete = true;
    static Job Job;
    static Dictionary<string,Part> Parts;
    static readonly Dictionary<string,string> Macros = new Dictionary<string,string>();

    static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    // The caller supplies all file system roots. Only local, relative EMA references under Root
    // may come from the saved project. No project string is evaluated as an EPLAN command.
    static string Macro(string path)
    {
        Require(!String.IsNullOrWhiteSpace(path) && !Path.IsPathRooted(path)
            && path.EndsWith(".ema", StringComparison.OrdinalIgnoreCase)
            && path.IndexOfAny(new[] { ':', '$', '%', '\\' }) == -1, "需要相对路径的 .ema 窗口宏");
        string file = Root;
        foreach (var segment in path.Split('/')) {
            Require(segment.Length > 0 && segment.TrimEnd(' ', '.') == segment, "宏路径异常");
            file = Path.Combine(file, segment);
            Require((File.GetAttributes(file) & FileAttributes.ReparsePoint) == 0, "宏路径包含重解析点");
        }
        Require(File.Exists(file), "未找到 " + path);
        return file;
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length != 5) {
            Console.Error.WriteLine("CabinetAdapter.exe VariantBin Blank.zw9 MacroRoot job.json OutputRoot");
            return 2;
        }
        bool ok = false;
        try {
            args = args.Select(Path.GetFullPath).ToArray();
            Dir = Path.Combine(args[4], "EPLAN_" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(Dir);
            Step = "读取版本与核对宏";
            Template = args[1];
            Root = args[2];
            Job = Json.Deserialize<Job>(File.ReadAllText(args[3]));
            Require(Job.jobVersion == 1 && (Job.mode == "M0" || Job.mode == "M3")
                && Job.project.schemaVersion == 1 && Job.project.units == "mm", "不支持的任务或单位");
            Result["project"] = new { Job.project.id, Job.project.revision, Job.mode };
            Parts = Job.project.devices.Where(d => d.kind != "duct" && d.kind != "rail").ToDictionary(d => d.id);
            var slots = Job.pages.SelectMany(s => s.slots).Select(s => s.id).ToArray();
            Require(Parts.Count > 0 && slots.Length == Parts.Count && slots.Distinct().Count() == Parts.Count
                && slots.All(Parts.ContainsKey), "电气器件和插入点不匹配");
            foreach (var d in Parts.Values) {
                try { Macros.Add(d.id, Macro(d.macro)); }
                catch (Exception ex) {
                    var page = Job.pages.Single(s => s.slots.Any(t => t.id == d.id));
                    Events.Add(new { d.id, d.tag, d.model, d.macro, page.name, page.number,
                        pins = d.pins.Select(t => t.no).ToArray(), error = ex.Message });
                }
            }
            Job.pages = Job.pages.Where(s => s.slots.All(t => Macros.ContainsKey(t.id))).ToArray();
            Require(Job.pages.Length > 0, "没有具备完整宏的页面");
            Require(File.Exists(Template) && Path.GetExtension(Template).ToLowerInvariant() == ".zw9", "缺 .zw9 基础项目");
            var variant = Path.Combine(args[0], "W3u.exe");
            Require(File.Exists(variant), "未找到产品目录中的 W3u.exe");
            Result["eplanVersion"] = FileVersionInfo.GetVersionInfo(variant).ProductVersion;
            Step = "绑定 EPLAN 2026 并初始化许可";
            new ComHelper().InitializeComSecurity();
            var resolver = new AssemblyResolver();
            resolver.SetEplanBinPath(args[0]);
            resolver.PinToEplan();
            Run(args[0]);
            ok = true;
        } catch (Exception ex) {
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
        if (Dir != null && Directory.Exists(Dir)) {
            string file = Path.Combine(Dir, "result.json");
            File.WriteAllText(file, report);
            Console.WriteLine(file);
        } else Console.Error.WriteLine(report);
        return !ok ? 1 : RoutingComplete ? 0 : 3;
    }

    // Keep the first use of native EPLAN types after AssemblyResolver.PinToEplan().
    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Run(string bin)
    {
        var app = new EplApplication { EplanBinFolder = bin };
        app.Init("");
        try {
            Result["licenseVariant"] = app.License;
            using (new LockingStep()) {
                var manager = new ProjectManager();
                string original = Path.Combine(Dir, "Cabinet.elk");
                string copy = Path.Combine(Dir, "restored", "Rewired.elk");
                string archive = Path.Combine(Dir, "Cabinet.zw1");
                Step = "由基础项目创建独立工程";
                Project p = manager.CreateProject(original, Template);
                try {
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
                } finally { p.Close(); }
                Step = "从备份恢复到空目录";
                Directory.CreateDirectory(Path.GetDirectoryName(copy));
                Action("restore", copy, "ARCHIVENAME", archive, "UNPACKPROJECT", "0");
                Require(File.Exists(copy), "未找到恢复后的项目");
                p = manager.OpenProjects.FirstOrDefault(x => String.Equals(x.ProjectLinkFilePath, copy,
                    StringComparison.OrdinalIgnoreCase)) ?? manager.OpenProject(copy);
                try {
                    Check(p, "恢复", false);
                    if (Job.mode == "M0") {
                        SwapTerminal(p);
                        Check(p, "改接", false);
                        Reports(p);
                        Route(p, "改接", false);
                        Route(p, "移位后", true);
                    }
                } finally { p.Close(); }
                Step = "重开恢复工程";
                p = manager.OpenProject(copy);
                try { Check(p, "重开", false); }
                finally { p.Close(); }
            }
        } finally { app.Exit(); }
    }

    static void Place(Project p, Sheet sheet)
    {
        Step = "原理图 " + sheet.number + " " + sheet.name;
        var page = new Page(p, DocType.Circuit, new PagePropertyList { PAGE_NAME = sheet.number });
        page.Properties.PAGE_NOMINATIOMN = sheet.name;
        foreach (Slot slot in sheet.slots) {
            Part d = Parts[slot.id];
            Step = sheet.name + " " + d.tag + " " + d.id;
            var items = new Insert().WindowMacro(Macros[d.id], WindowMacro.Enums.RepresentationType.Default,
                0, page, new PointD(slot.x, slot.y), Insert.MoveKind.Absolute);
            var functions = items.OfType<Function>().Where(f => !(f is ConnectionDefinitionPoint)).ToArray();
            var terminals = functions.OfType<Terminal>().ToArray();
            string dt = "-" + d.tag.TrimStart('-');
            if (d.kind == "terminal") {
                Require(terminals.Length > 0 && functions.All(f => f is Terminal || f is TerminalStrip),
                    "端子宏须含端子，其他功能仅允许端子排定义");
                foreach (var strip in functions.OfType<TerminalStrip>()) strip.VisibleName = dt;
                foreach (var t in terminals) {
                    string no = Number(t);
                    Require(d.pins.Any(pin => pin.no == no), "宏中有未映射的端子 " + no);
                    t.VisibleName = dt + ":" + no;
                    t.Properties.FUNC_PINORTERMINALNUMBER = no;
                }
            } else {
                Require(functions.Length == 1 && terminals.Length == 0, "器件宏须有一个独立器件功能");
                functions[0].VisibleName = dt;
            }
            // The macro inserts the actual function definition, terminals and part references.
            // Do not treat an order number as an EPLAN part number.
            var refs = functions.SelectMany(f => f.ArticleReferences).Select(a => a.PartNr).ToArray();
            Require(refs.Any(n => !String.IsNullOrWhiteSpace(n)), "宏未带入部件");
            if (!String.IsNullOrWhiteSpace(d.order))
                Require(functions.SelectMany(f => f.Articles).Any(a => a.Properties.ARTICLE_ORDERNR.ToString() == d.order),
                    "工程部件库未匹配订货号 " + d.order);
            Events.Add(new { page = page.Name, d.id, d.tag, parts = refs, functions = functions.Length,
                terminals = terminals.Length });
        }
    }

    static string Number(Function f) => f.Properties.FUNC_PINORTERMINALNUMBER.ToString();
    static string Tag(Function f) => f.Properties.FUNC_DEVICETAG_FULL.ToString();
    static IEnumerable<Function> Electrical(Project p) => p.Pages.Where(page => page.PageType == DocType.Circuit)
        .SelectMany(page => page.Functions).Where(f => !(f is ConnectionDefinitionPoint) && !(f is TerminalStrip));

    // A pin ID maps only through an exact functional designation. Never infer by array order.
    sealed class End
    {
        public Function Object;
        public Contact Pin;
        public bool Matches(SymbolReference symbol, Pin pin, Connection c)
        {
            if (symbol == null || pin == null || symbol.ObjectIdentifier != Object.ObjectIdentifier) return false;
            if (!(Object is Terminal t)) return pin.Name == Pin.no;
            var side = Pin.side == "内侧" ? t.InternalConnections : t.ExternalConnections;
            return side.Any(x => x.Conn != null && x.Conn.ObjectIdentifier == c.ObjectIdentifier);
        }
    }

    static Dictionary<string,End> Map(Project p)
    {
        var functions = Electrical(p).ToArray();
        var byId = new Dictionary<string,End>();
        foreach (Part d in Parts.Values) {
            var objects = functions.Where(f => Tag(f) == d.tag.TrimStart('-')).ToArray();
            Require(objects.Length > 0 && d.pins.Length > 0, d.tag + " 缺功能或逻辑接点");
            foreach (Contact pin in d.pins) {
                string label = d.tag + ":" + pin.no;
                Require(!String.IsNullOrWhiteSpace(pin.no), label + " 接点号为空");
                Function[] matches;
                if (d.kind == "terminal") {
                    Require(pin.side == "内侧" || pin.side == "外侧", label + " 端子内外侧待核对");
                    matches = objects.Where(f => f is Terminal && Number(f) == pin.no).ToArray();
                    // EPLAN may encode a single-level strip as blank/0. A multi-level strip
                    // must supply an explicit level for every match.
                    bool single = matches.Length == 1;
                    matches = matches.Where(f => {
                        string level = f.Properties.FUNC_TERMINALLEVEL.ToString();
                        return level == pin.layer || (single && pin.layer == "1" && (level == "" || level == "0"));
                    }).ToArray();
                } else {
                    matches = objects.Where(f => f.Pins.Count(t => t.Name == pin.no) == 1).ToArray();
                }
                Require(matches.Length == 1, label + " 逻辑接点不存在或不唯一");
                byId.Add(pin.id, new End { Object = matches[0], Pin = pin });
            }
        }
        return byId;
    }

    static Connection Find(Wire w, Dictionary<string,End> byId)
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
        if (write) {
            foreach (Wire w in Job.project.wires) {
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
        foreach (Wire w in Job.project.wires) {
            Step = stage + "核对连接 " + w.id + " " + w.no;
            Connection c = Find(w, endpoints);
            Require(used.Add(c.ObjectIdentifier), "多条导线映射到同一条连接");
            Require(c.Properties.CONNECTION_DESIGNATION.ToString() == w.no, "线号回读不一致");
            Events.Add(new { stage, w.id, w.no, source = w.@from, target = w.to,
                c.ObjectIdentifier, a = endpoints[w.@from].Object.Name, b = endpoints[w.to].Object.Name });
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
        // Swap actual electrical placements, leaving terminal designations and CDP untouched.
        var point = old.Location;
        old.Location = spare.Location;
        spare.Location = point;
        Events.Add(new { w.id, w.no, previous = w.to, target = Job.swap.spare });
        w.to = Job.swap.spare; // In memory only, for read-back of the restored copy.
    }

    static void Action(string name, string project, params string[] pairs)
    {
        var ctx = new ActionCallingContext();
        ctx.AddParameter("TYPE", "PROJECT");
        ctx.AddParameter("PROJECTNAME", project);
        for (int i = 0; i < pairs.Length; i += 2) ctx.AddParameter(pairs[i], pairs[i+1]);
        Require(new CommandLineInterpreter().Execute(name, ctx), "EPLAN 命令失败 " + name);
    }

    static void Reports(Project p)
    {
        Step = "更新项目报表";
        Action("reports", p.ProjectLinkFilePath);
        var types = p.Pages.Select(page => page.PageType).ToArray();
        Events.Add(new { step = Step, pages = types.Select(t => t.ToString()).ToArray(),
            check = "在 EPLAN 核对三类报表行、端子去向及部件数量" });
        Require(types.Contains(DocType.TerminalDiagram) && types.Contains(DocType.ConnectionList)
            && (types.Contains(DocType.PartsList) || types.Contains(DocType.PartsSumList)),
            "端子图、连接清单或物料报表未生成，请核对基础项目报表模板和页数许可");
    }

    // M0 can use a single prebuilt fixture or a Layout.ema assembly. M3 accepts one
    // calibrated 3D window macro per placement. Do not silently route a stale base layout.
    static void PlaceLayout(Project p)
    {
        string current = "Pro Panel";
        try {
            if (Job.mode == "M0" && p.InstallationSpaces.Length == 1) {
                Result["layout"] = "采用基础项目已有的独立测试布局";
                return;
            }
            Require(p.InstallationSpaces.Length == 0, "版本任务需要不含既有布局空间的基础项目");
            var mounts = Job.mode == "M0" ? new[] { new Mount { id = "M0" } } : Job.layout;
            Require(mounts != null && mounts.Length != 0, "缺三维放置数据");
            var devices = Job.project.devices.ToDictionary(d => d.id);
            var files = new Dictionary<string,string>();
            foreach (Mount m in mounts) {
                try { files[m.id] = Macro(Job.mode == "M0" ? "Layout.ema" : devices[m.id].macro3d); }
                catch (Exception ex) { Events.Add(new { m.id, layoutError = ex.Message }); }
            }
            Require(files.Count == mounts.Length, "缺少三维宏，未创建布局空间");
            var space = new InstallationSpace();
            space.Create(p, "Cabinet");
            foreach (Mount m in mounts) {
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
                if (part.kind == "terminal") {
                    foreach (var pin in part.pins)
                        Require(functions.Any(f => f.Properties.FUNC_DEVICETAG_FULL.ToString() == part.tag.TrimStart('-')
                            && f.Properties.FUNC_PINORTERMINALNUMBER.ToString() == pin.no), "缺三维端子 " + pin.no);
                } else {
                    Require(functions.Length == 1, "每个三维器件宏需要一个主功能");
                    var f = functions[0];
                    f.Name = "-" + part.tag.TrimStart('-');
                    if (part.kind == "duct") ((Duct)f).Length = m.barLength.Value;
                    if (part.kind == "rail") ((MountingRail)f).Length = m.barLength.Value;
                }
            }
            Result["layout"] = "已插入三维宏，需在 Pro Panel 核对抓点、朝向、安装面及部件";
        } catch (Exception ex) {
            LayoutError = current + " " + ex.Message;
            Result["layout"] = LayoutError;
        }
    }

    // A 2D success or a workbench length is never used as a routing result.
    static void Route(Project p, string stage, bool move)
    {
        string error = null;
        Dictionary<string,End> ends = null;
        try {
            Require(LayoutError == null, LayoutError);
            var spaces = p.InstallationSpaces;
            Require(spaces.Length == 1, "需要一个已布置并映射端点的 Pro Panel 布局空间");
            ends = Map(p);
            if (move) {
                var w = Job.project.wires.Single(x => x.id == Job.swap.wire);
                var routed = Find(w, ends).Connection3D;
                Require(routed != null && routed.IsRouted, "移位前未布通");
                string source = Tag(ends[w.@from].Object);
                var item = new[] { routed.StartObject, routed.EndObject }
                    .Single(f => f != null && f.Properties.FUNC_DEVICETAG_FULL.ToString() == source);
                item.Move(10, 0, 0); // M0 restored fixture only. Move by +10 mm on X.
                Events.Add(new { stage, source, dx = 10 });
            }
            var service = new ConnectionService3D();
            service.CreateRoutingSegments(spaces[0]);
            service.RouteConnections(spaces[0], Connection3D.Enums.RoutingType.RoutingWithNetwork);
        } catch (Exception ex) { error = ex.Message; }
        int count = 0;
        foreach (Wire w in Job.project.wires) {
            try {
                Require(error == null, error);
                var routed = Find(w, ends).Connection3D;
                Require(routed != null && routed.IsRouted && routed.RoutePoints.Length > 1, "没有有效三维路径");
                var points = routed.RoutePoints.Select(v => new[] { v.X, v.Y, v.Z }).ToArray();
                double mm = 0;
                for (int i = 1; i < points.Length; i++)
                    mm += Math.Sqrt(points[i].Zip(points[i-1], (x,y) => (x-y)*(x-y)).Sum());
                var link = Job.links?.SingleOrDefault(l => l.id == w.id);
                Events.Add(new { stage, w.id, w.no, route = "已回读", points, polylineMm = mm,
                    nativeLength = routed.Properties.CONNECTION_WIRELENGTH.ToString(),
                    workbenchMm = link?.workbenchMm, geometricDeltaMm = mm - link?.workbenchMm,
                    cutMm = link?.cutMm });
                count++;
            } catch (Exception ex) {
                Events.Add(new { stage, w.id, w.no, route = "未完成", reason = ex.Message });
            }
        }
        Result["routing"] = new { stage, readBack = count, total = Job.project.wires.Length,
            missing = Job.project.wires.Length - count, error };
        RoutingComplete &= count > 0 && count == Job.project.wires.Length;
    }
}
