// =============================================================================
// Parque Tecnológico - Conector de acesso remoto (Windows): UltraVNC e AnyDesk
//
// O navegador só abre programas que registram um "endereço" no Windows. O conector é registrado para
//   ultravnc://IP:porta  -> encontra o UltraVNC instalado (qualquer versão, 32 ou 64 bits) e abre
//                           vncviewer.exe IP::porta
//   parque-anydesk:ID    -> encontra o AnyDesk instalado ou portátil (aberto, em Downloads, Área de Trabalho,
//                           Documentos, raiz dos discos... ou indicado pelo usuário) e abre AnyDesk.exe ID, que já
//                           conecta no ID (o link anydesk: do próprio AnyDesk nem sempre preenche/abre)
//
// Uso (feito pelo navegador):  ParqueConector.exe "ultravnc://192.168.1.10:5900"
//                              ParqueConector.exe "parque-anydesk:123456789"
// Teste do instalador:         ParqueConector.exe --check   (bit 1 = falta UltraVNC, bit 2 = falta AnyDesk)
//
// Compilado no Linux com Mono (build.sh): roda no .NET Framework 4, presente em todo Windows 10/11.
// =============================================================================
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Conector Parque Tecnológico")]
[assembly: AssemblyDescription("Abre o UltraVNC e o AnyDesk a partir do Parque Tecnológico")]
[assembly: AssemblyProduct("Parque Tecnológico")]
[assembly: AssemblyCompany("Parque Tecnológico")]
[assembly: AssemblyVersion("1.3.5.0")]
[assembly: AssemblyFileVersion("1.3.5.0")]

static class ParqueConector
{
    const string Title = "Parque Tecnológico - Conector";

    // só IP/nome, porta e ID: qualquer site pode chamar estes endereços, então nada além disso chega aos programas
    static readonly Regex VncAddress = new Regex(@"^ultravnc:(?://)?(?<host>[A-Za-z0-9.\-]{1,253})(?::(?<port>\d{1,5}))?/?$",
                                                 RegexOptions.IgnoreCase);
    // ID numérico, apelido (nome@ad) ou IP; nunca começa com "-" (não vira opção de linha de comando do AnyDesk)
    static readonly Regex AnyDeskAddress = new Regex(@"^parque-anydesk:(?://)?(?<id>[A-Za-z0-9][A-Za-z0-9@._\-]{0,63})/?$",
                                                     RegexOptions.IgnoreCase);

    static string DataDir
    {
        get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"ParqueTecnologico\Conector"); }
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--check")
            return (FindVncViewer() != null ? 0 : 1) | (FindAnyDesk(false) != null ? 0 : 2);

        string url = args.Length > 0 ? Uri.UnescapeDataString(args[0].Trim()) : "";
        Match m = VncAddress.Match(url);
        if (m.Success)
        {
            string host = m.Groups["host"].Value;
            int port = m.Groups["port"].Success ? int.Parse(m.Groups["port"].Value) : 5900;
            if (port < 1 || port > 65535)
                return Fail("Porta inválida: " + port);
            string viewer = FindVncViewer();
            if (viewer == null)
                return Fail("O UltraVNC não foi encontrado neste computador.\n\nInstale o UltraVNC (pelo menos o Viewer) e tente de novo.");
            return Start(viewer, host + "::" + port, "UltraVNC");
        }
        m = AnyDeskAddress.Match(url);
        if (m.Success)
        {
            string anydesk = FindAnyDesk(true);
            if (anydesk == null)
                return Fail("O AnyDesk não foi encontrado neste computador.\n\nInstale o AnyDesk ou indique o AnyDesk.exe portátil no próximo clique.");
            return Start(anydesk, m.Groups["id"].Value, "AnyDesk");
        }
        return Fail("Endereço inválido recebido do navegador:\n" + url);
    }

    static int Start(string exe, string arguments, string name)
    {
        try
        {
            Process.Start(new ProcessStartInfo(exe, arguments)
            {
                UseShellExecute = false,
                WorkingDirectory = DirectoryOf(exe) ?? "",
            });
            Log("Aberto " + exe + " " + arguments);
            return 0;
        }
        catch (Exception ex)
        {
            return Fail("Não foi possível abrir o " + name + " (" + exe + "):\n" + ex.Message);
        }
    }

    // ---------------------------------------------------------------- localizar o UltraVNC
    static string FindVncViewer()
    {
        string cache = Path.Combine(DataDir, "vncviewer.txt");
        string saved = ReadCache(cache);
        if (IsVncViewer(saved)) return saved;

        var candidates = new List<string>();
        // 1) programas instalados (Painel de Controle), registro de 64 e 32 bits e do usuário
        AddFromUninstall("UltraVNC", "vncviewer.exe", candidates);
        // 2) "App Paths" do Windows
        AddAppPath("vncviewer.exe", candidates);
        // 3) pastas padrão das versões conhecidas
        foreach (string b in ProgramFolders())
            foreach (string sub in new[] { @"uvnc bvba\UltraVNC", @"uvnc bvba\UltraVNC Viewer", "UltraVNC", @"uvnc\UltraVNC", @"UltraVNC\Viewer" })
                candidates.Add(Path.Combine(b, sub, "vncviewer.exe"));
        foreach (string c in candidates)
            if (IsVncViewer(c)) return Remember(cache, c);

        // 4) busca em Arquivos de Programas (mais lenta; só quando nada acima achou)
        foreach (string b in ProgramFolders())
        {
            string found = Search(b, 4, "vncviewer.exe");
            if (found != null) return Remember(cache, found);
        }
        return null;
    }

    // ---------------------------------------------------------------- localizar o AnyDesk
    /// <summary>
    /// AnyDesk instalado ou portátil (o .exe baixado e executado sem instalar). Ordem: o último usado (guardado),
    /// o AnyDesk que já está aberto, o instalado (registro e pastas padrão), uma busca do portátil nas pastas do
    /// usuário e na raiz dos discos e, por fim (só no clique, não no --check), uma janela para o usuário apontar o .exe.
    /// </summary>
    static string FindAnyDesk(bool askUser)
    {
        string cache = Path.Combine(DataDir, "anydesk.txt");
        string saved = ReadCache(cache);
        if (IsAnyDesk(saved)) return saved;

        // 1) AnyDesk já aberto (o portátil fica aberto na bandeja enquanto é usado)
        string running = RunningAnyDesk();
        if (running != null) return Remember(cache, running);

        var candidates = new List<string>();
        // 2) o próprio endereço anydesk: registrado pelo AnyDesk (aponta para o programa em uso)
        foreach (RegistryHive hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine })
            foreach (string cls in new[] { "anydesk", "AnyDesk" })
                AddCommand(ReadValue(hive, RegistryView.Registry64, @"SOFTWARE\Classes\" + cls + @"\shell\open\command", ""), candidates);
        // 3) programas instalados, App Paths e pastas padrão
        AddFromUninstall("AnyDesk", "AnyDesk.exe", candidates);
        AddAppPath("AnyDesk.exe", candidates);
        foreach (string b in ProgramFolders())
            candidates.Add(Path.Combine(b, @"AnyDesk\AnyDesk.exe"));
        foreach (string c in candidates)
            if (IsAnyDesk(c)) return Remember(cache, c);

        // 4) AnyDesk portátil
        string portable = FindPortableAnyDesk();
        if (portable != null) return Remember(cache, portable);

        // 5) o usuário aponta o arquivo (fica guardado para os próximos cliques)
        if (askUser)
        {
            string chosen = AskForAnyDesk();
            if (chosen != null) return Remember(cache, chosen);
        }
        return null;
    }

    static string RunningAnyDesk()
    {
        foreach (Process p in Process.GetProcesses())
        {
            try
            {
                if (!p.ProcessName.StartsWith("AnyDesk", StringComparison.OrdinalIgnoreCase)) continue;
                string file = p.MainModule.FileName;      // o serviço do AnyDesk instalado (outro usuário) dá acesso negado: segue
                if (IsAnyDesk(file)) return file;
            }
            catch (Exception) { }
            finally { p.Dispose(); }
        }
        return null;
    }

    /// <summary>Procura AnyDesk*.exe nas pastas do usuário (Downloads, Área de Trabalho, Documentos, OneDrive...) e na raiz dos discos.</summary>
    static string FindPortableAnyDesk()
    {
        string profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var places = new List<KeyValuePair<string, int>>();    // pasta, profundidade
        Action<string, int> add = (dir, depth) => { if (!string.IsNullOrEmpty(dir)) places.Add(new KeyValuePair<string, int>(dir, depth)); };
        add(Path.Combine(profile, "Downloads"), 3);
        add(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), 3);
        add(Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory), 2);
        add(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), 3);
        add(Environment.GetEnvironmentVariable("OneDrive"), 3);
        add(profile, 1);
        foreach (DriveInfo d in DriveInfo.GetDrives())
        {
            try { if (d.DriveType == DriveType.Fixed && d.IsReady) add(d.RootDirectory.FullName, 2); }   // ex.: C:\AnyDesk\AnyDesk.exe, C:\Ferramentas\AnyDesk.exe
            catch (Exception) { }
        }

        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        Stopwatch clock = Stopwatch.StartNew();                // limite de tempo: o clique não pode ficar esperando
        foreach (var place in places)
        {
            string found = SearchPortable(place.Key, place.Value, seen, clock);
            if (found != null) return found;
        }
        return null;
    }

    static readonly string[] SkipFolders = { "Windows", "Program Files", "Program Files (x86)", "ProgramData", "$Recycle.Bin",
                                             "System Volume Information", "Recovery", "PerfLogs", "Users", "AppData", "node_modules", ".git" };

    static string SearchPortable(string dir, int depth, HashSet<string> seen, Stopwatch clock)
    {
        if (clock.ElapsedMilliseconds > 5000 || !seen.Add(dir)) return null;
        try
        {
            if (!Directory.Exists(dir)) return null;
            string best = null;                                // vários downloads: o mais recente
            foreach (string f in Directory.GetFiles(dir, "AnyDesk*.exe"))
                if (IsAnyDesk(f) && (best == null || File.GetLastWriteTime(f) > File.GetLastWriteTime(best))) best = f;
            if (best != null || depth == 0) return best;
            foreach (string sub in Directory.GetDirectories(dir))
            {
                var info = new DirectoryInfo(sub);
                if ((info.Attributes & (FileAttributes.ReparsePoint | FileAttributes.System)) != 0) continue;
                if (Array.Exists(SkipFolders, n => n.Equals(info.Name, StringComparison.OrdinalIgnoreCase))) continue;   // pastas do sistema; Users já entra pelo perfil
                string found = SearchPortable(sub, depth - 1, seen, clock);
                if (found != null) return found;
            }
        }
        catch (Exception) { }          // pasta sem permissão: segue
        return null;
    }

    static string AskForAnyDesk()
    {
        if (MessageBox.Show("O AnyDesk não foi encontrado neste computador (instalado ou portátil).\n\n" +
                            "Se você usa o AnyDesk portátil, clique em OK e indique o arquivo AnyDesk.exe: ele fica guardado para as próximas vezes.",
                            Title, MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK)
            return null;
        using (var dialog = new OpenFileDialog())
        {
            dialog.Title = "Onde está o AnyDesk.exe?";
            dialog.Filter = "AnyDesk (AnyDesk*.exe)|AnyDesk*.exe|Programas (*.exe)|*.exe";
            dialog.InitialDirectory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads");
            while (dialog.ShowDialog() == DialogResult.OK)
            {
                if (IsAnyDesk(dialog.FileName)) return dialog.FileName;
                MessageBox.Show("Este arquivo não é o AnyDesk:\n" + dialog.FileName, Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }
        return null;
    }

    // ---------------------------------------------------------------- registro e arquivos
    static IEnumerable<string> ProgramFolders()
    {
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (string b in new[] {
            Environment.GetEnvironmentVariable("ProgramW6432"), Environment.GetEnvironmentVariable("ProgramFiles"),
            Environment.GetEnvironmentVariable("ProgramFiles(x86)"),
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData) + @"\Programs" })
            if (!string.IsNullOrEmpty(b) && seen.Add(b) && Directory.Exists(b)) yield return b;
    }

    static void AddFromUninstall(string displayName, string exe, List<string> candidates)
    {
        foreach (RegistryHive hive in new[] { RegistryHive.LocalMachine, RegistryHive.CurrentUser })
            foreach (RegistryView view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
            {
                try
                {
                    using (RegistryKey root = RegistryKey.OpenBaseKey(hive, view))
                    using (RegistryKey un = root.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"))
                    {
                        if (un == null) continue;
                        foreach (string name in un.GetSubKeyNames())
                        {
                            using (RegistryKey app = un.OpenSubKey(name))
                            {
                                if (app == null) continue;
                                string display = app.GetValue("DisplayName") as string ?? "";
                                if (display.IndexOf(displayName, StringComparison.OrdinalIgnoreCase) < 0) continue;
                                // o próprio conector ("Parque Tecnológico - Conector (UltraVNC e AnyDesk)") também cita os nomes
                                if (display.IndexOf("Parque", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                                foreach (string valueName in new[] { "InstallLocation", "DisplayIcon", "UninstallString" })
                                {
                                    string v = app.GetValue(valueName) as string;
                                    if (valueName == "DisplayIcon") AddCommand(v, candidates);   // o próprio .exe (DisplayIcon do AnyDesk)
                                    string dir = DirectoryOf(v);
                                    if (dir != null) candidates.Add(Path.Combine(dir, exe));
                                }
                            }
                        }
                    }
                }
                catch (Exception) { }
            }
    }

    static void AddAppPath(string exe, List<string> candidates)
    {
        foreach (RegistryHive hive in new[] { RegistryHive.LocalMachine, RegistryHive.CurrentUser })
        {
            string v = ReadValue(hive, RegistryView.Registry64, @"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\" + exe, "");
            if (!string.IsNullOrEmpty(v)) candidates.Add(v.Trim().Trim('"'));
        }
    }

    /// <summary>O .exe de um comando do registro: "C:\x\AnyDesk.exe" "%1", C:\x\winvnc.exe,0 etc.</summary>
    static void AddCommand(string value, List<string> candidates)
    {
        string exe = ExeOf(value);
        if (exe != null) candidates.Add(exe);
    }

    static string ExeOf(string value)
    {
        if (string.IsNullOrEmpty(value)) return null;
        string v = value.Trim();
        if (v.StartsWith("\"")) { int end = v.IndexOf('"', 1); v = end > 0 ? v.Substring(1, end - 1) : v.Trim('"'); }
        int exe = v.IndexOf(".exe", StringComparison.OrdinalIgnoreCase);
        return exe > 0 ? v.Substring(0, exe + 4) : null;
    }

    /// <summary>Pasta de um valor do registro: "C:\x\unins000.exe" /x, "C:\x\winvnc.exe",0 ou só "C:\x\".</summary>
    static string DirectoryOf(string value)
    {
        if (string.IsNullOrEmpty(value)) return null;
        string v = ExeOf(value) ?? value.Trim().Trim('"');
        int comma = v.LastIndexOf(',');
        if (comma > 2 && !v.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) v = v.Substring(0, comma);
        // corta na última "\" (caminho do Windows), sem depender do Path do sistema
        if (v.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) { int slash = v.LastIndexOf('\\'); v = slash > 0 ? v.Substring(0, slash) : ""; }
        v = v.TrimEnd('\\');
        return v.Length > 2 ? v : null;
    }

    static string ReadValue(RegistryHive hive, RegistryView view, string key, string name)
    {
        try
        {
            using (RegistryKey root = RegistryKey.OpenBaseKey(hive, view))
            using (RegistryKey k = root.OpenSubKey(key))
                return k == null ? null : k.GetValue(name) as string;
        }
        catch (Exception) { return null; }
    }

    static string Search(string dir, int depth, string exe)
    {
        try
        {
            string file = Path.Combine(dir, exe);
            if (IsVncViewer(file)) return file;
            if (depth == 0) return null;
            foreach (string sub in Directory.GetDirectories(dir))
            {
                string found = Search(sub, depth - 1, exe);
                if (found != null) return found;
            }
        }
        catch (Exception) { }          // pasta sem permissão: segue
        return null;
    }

    /// <summary>
    /// Confere pelo nome do arquivo e pelos dados da versão que é o programa certo: o TightVNC também tem
    /// vncviewer.exe, e desinstaladores (unins000.exe) e o próprio conector citam "UltraVNC"/"AnyDesk" no nome.
    /// </summary>
    static bool IsVncViewer(string path)
    {
        return FileNameIs(path, "vncviewer") && VersionInfoHas(path, "ultravnc", "uvnc");
    }

    static bool IsAnyDesk(string path)
    {
        // AnyDesk.exe, AnyDesk (1).exe baixado de novo, AnyDesk_<marca>.exe do cliente personalizado
        return FileNameIs(path, "anydesk") && VersionInfoHas(path, "anydesk", "philandro");
    }

    static bool FileNameIs(string path, string start)
    {
        if (string.IsNullOrEmpty(path)) return false;
        string name = path.Substring(path.LastIndexOfAny(new[] { '\\', '/' }) + 1);
        return name.StartsWith(start, StringComparison.OrdinalIgnoreCase) && name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>Produto ou fabricante do .exe (não a descrição livre, que um instalador qualquer pode citar).</summary>
    static bool VersionInfoHas(string path, params string[] marks)
    {
        try
        {
            if (!File.Exists(path)) return false;
            FileVersionInfo info = FileVersionInfo.GetVersionInfo(path);
            string text = ((info.ProductName ?? "") + " " + (info.CompanyName ?? "")).Trim().ToLowerInvariant();
            if (text.Length == 0) return true;          // sem dados de versão legíveis: vale o nome do arquivo
            if (text.Contains("parque")) return false;
            foreach (string mark in marks)
                if (text.Contains(mark)) return true;
            return false;
        }
        catch (Exception) { return false; }
    }

    static string ReadCache(string cache)
    {
        try { return File.Exists(cache) ? File.ReadAllText(cache).Trim() : null; }
        catch (Exception) { return null; }
    }

    static string Remember(string cache, string path)
    {
        try { Directory.CreateDirectory(DataDir); File.WriteAllText(cache, path); } catch (Exception) { }
        return path;
    }

    // ---------------------------------------------------------------- mensagens
    static void Log(string msg)
    {
        try
        {
            Directory.CreateDirectory(DataDir);
            File.AppendAllText(Path.Combine(DataDir, "conector.log"), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + msg + Environment.NewLine);
        }
        catch (Exception) { }
    }

    static int Fail(string msg)
    {
        Log("ERRO: " + msg.Replace("\n", " "));
        MessageBox.Show(msg, Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 1;
    }
}
