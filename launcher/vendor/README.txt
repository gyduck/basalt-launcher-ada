launcher/vendor —— CPU 温度 / 封装功耗传感器库（可选组件）
==========================================================

本目录随桌面启动器一起分发，仅供 launcher/telemetry.py 在读取 CPU 温度与
CPU Package 功耗时加载（LibreHardwareMonitorLib 0.9.6，win-x64，net472）。

文件来源（均为官方 NuGet 包内的未修改二进制）：
  LibreHardwareMonitorLib.dll               LibreHardwareMonitorLib 0.9.6   MPL-2.0
  DiskInfoToolkit.dll                       DiskInfoToolkit 1.1.2
  BlackSharp.Core.dll                       BlackSharp.Core 1.0.7
  HidSharp.dll                              HidSharp 2.6.4                  Apache-2.0
  RAMSPDToolkit-NDD.dll                     RAMSPDToolkit-NDD 1.4.2
  System.Management.dll                     System.Management 10.0.2        MIT
  System.CodeDom.dll                        System.CodeDom 10.0.2           MIT
  System.Memory.dll                         System.Memory 4.6.3             MIT
  System.Buffers.dll                        System.Buffers 4.6.0            MIT
  System.Numerics.Vectors.dll               System.Numerics.Vectors 4.6.0   MIT
  System.Runtime.CompilerServices.Unsafe.dll ...Unsafe 6.1.2                 MIT
  System.Threading.AccessControl.dll        System.Threading.AccessControl 10.0.3 MIT
  System.Security.AccessControl.dll         System.Security.AccessControl 6.0.1   MIT
  System.Security.Principal.Windows.dll     System.Security.Principal.Windows 5.0.0 MIT

项目主页：
  https://github.com/LibreHardwareMonitor/LibreHardwareMonitor

说明：
  * 0.9.5 起 LibreHardwareMonitor 改用 PawnIO 驱动读取 MSR，不再内置 WinRing0
    （WinRing0 会被 Microsoft Defender 标记为 VulnerableDriver/HackTool）。
  * 读取 CPU 核心温度（DTS）与封装功耗（RAPL）需要：
      1) 启动器以管理员身份运行；
      2) 系统已安装 PawnIO 驱动（https://github.com/namazso/PawnIO.Setup/releases）。
    缺少任一条件时读数为空，启动器会退回"ACPI 热区"温度或显示提示，不影响其他功能。
  * 如果不需要该组件，可删除整个 vendor 目录，启动器会自动降级。
