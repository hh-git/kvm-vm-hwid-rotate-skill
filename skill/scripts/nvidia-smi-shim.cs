// nvidia-smi-shim.cs — 假的 nvidia-smi，用来给 ACE/TAS 设备指纹喂一个不同的 GPU UUID。
// 编译（guest 内，管理员 PowerShell）:
//   & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /platform:x64 /out:C:\nvshim.exe C:\nvshim.cs
// 安装（原文件备份为 nvidia-smi.real.exe）:
//   takeown /f C:\Windows\System32\nvidia-smi.exe
//   icacls C:\Windows\System32\nvidia-smi.exe /grant *S-1-5-32-544:F
//   copy /y C:\nvshim.exe C:\Windows\System32\nvidia-smi.exe
// 假 UUID 放 C:\ProgramData\nvshim.uuid（内容形如 GPU-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx）
// 每次调用记日志到 C:\ProgramData\nvshim.log
using System;
using System.IO;
using System.Text;

class NvShim {
    static string Uuid() {
        try {
            string p = @"C:\ProgramData\nvshim.uuid";
            if (File.Exists(p)) { string s = File.ReadAllText(p).Trim(); if (s.StartsWith("GPU-")) return s; }
        } catch {}
        return "GPU-00000000-0000-0000-0000-000000000000";
    }
    static int Main(string[] args) {
        try {
            File.AppendAllText(@"C:\ProgramData\nvshim.log",
                DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " n=" + args.Length + " [" + string.Join(" ", args) + "]\r\n", Encoding.UTF8);
        } catch {}
        string uuid = Uuid();
        string lower = (" " + string.Join(" ", args) + " ").ToLowerInvariant();
        if (lower.Contains("--query-gpu")) {
            string fields = null;
            for (int i = 0; i < args.Length; i++) {
                string a = args[i];
                if (a.StartsWith("--query-gpu=")) { fields = a.Substring("--query-gpu=".Length); break; }
                if (a == "--query-gpu" && i + 1 < args.Length) { fields = args[i + 1]; break; }
            }
            if (fields != null) {
                bool noheader = lower.Contains("noheader");
                string[] parts = fields.Split(',');
                var vals = new System.Collections.Generic.List<string>();
                var hdr = new System.Collections.Generic.List<string>();
                foreach (string f0 in parts) {
                    string f = f0.Trim().ToLowerInvariant();
                    string v = "0";
                    if (f == "index") v = "0";
                    else if (f == "uuid") v = uuid;
                    else if (f == "name" || f == "gpu_name") v = "NVIDIA GeForce RTX 2060 SUPER";
                    else if (f == "memory.total") v = "8192 MiB";
                    else if (f == "memory.used") v = "0 MiB";
                    else if (f == "driver_version") v = "566.36";
                    vals.Add(v);
                    hdr.Add(f0.Trim());
                }
                if (!noheader) Console.WriteLine(string.Join(", ", hdr.ToArray()));
                Console.WriteLine(string.Join(", ", vals.ToArray()));
                return 0;
            }
        }
        Console.WriteLine("GPU 0: NVIDIA GeForce RTX 2060 SUPER (UUID: " + uuid + ")");
        return 0;
    }
}
