// ERP360 Local native Windows SCM adapter; .NET Framework 4.x.
using System;
using System.Diagnostics;
using System.IO;
using System.ServiceProcess;
using System.Threading;

internal sealed class ERP360Service : ServiceBase
{
    private readonly string root;
    private readonly string python;
    private Process child;
    private int stopping;
    internal ERP360Service(string name, string installation, string interpreter)
    {
        ServiceName = name;
        root = Path.GetFullPath(installation);
        python = Path.GetFullPath(interpreter);
        CanStop = true;
        CanShutdown = true;
        AutoLog = true;
    }
    private static string Quote(string value)
    {
        // Paths are absolute file paths, with no trailing directory separator.
        return "\"" + value.TrimEnd('\\') + "\"";
    }
    protected override void OnStart(string[] args)
    {
        if (!File.Exists(python) || !File.Exists(Path.Combine(root, "server_task.py")))
            throw new InvalidOperationException("ERP360 runtime or server launcher not found.");
        Interlocked.Exchange(ref stopping, 0);
        Process p = new Process();
        p.StartInfo = new ProcessStartInfo {
            FileName = python,
            Arguments = Quote(Path.Combine(root, "server_task.py")) + " --target " + Quote(root) + " --service-managed",
            WorkingDirectory = root,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true
        };
        p.EnableRaisingEvents = true;
        p.Exited += delegate {
            ThreadPool.QueueUserWorkItem(delegate(object ignored) {
                if (Interlocked.CompareExchange(ref stopping, 1, 0) != 0) return;
                ExitCode = p.ExitCode == 0 ? 1 : p.ExitCode;
                try { Stop(); }
                catch (Exception ex) { Trace.TraceError(ex.Message); }
            });
        };
        child = p;
        if (!p.Start()) throw new InvalidOperationException("ERP360 failed to launch.");
    }
    private void StopChild(bool scmWait)
    {
        Interlocked.Exchange(ref stopping, 1);
        Process p = child;
        if (p == null || p.HasExited) return;
        try {
            p.StandardInput.WriteLine("STOP");
            p.StandardInput.Flush();
            p.StandardInput.Close();
        }
        catch (IOException) { /* Process may already be exiting. */ }
        // Never terminate the database process forcibly. SCM receives wait hints
        // while Uvicorn drains requests and the supervisor finishes backups.
        for (int i = 0; i < 42; ++i) {
            if (scmWait) RequestAdditionalTime(20000);
            if (p.WaitForExit(10000)) return;
        }
        throw new System.TimeoutException("ERP360 did not stop in time; inspect server logs before maintenance.");
    }
    protected override void OnStop() { StopChild(true); }
    protected override void OnShutdown()
    {
        try { StopChild(false); }
        finally { base.OnShutdown(); }
    }
    internal static int Main(string[] args)
    {
        if (args.Length != 3 || !args[0].StartsWith("ERP360Local-", StringComparison.Ordinal))
            return 2;
        ServiceBase.Run(new ERP360Service(args[0], args[1], args[2]));
        return 0;
    }
}
