launcher/vendor/pawnio —— 内置 PawnIO 驱动安装程序（可选组件）
=============================================================

本目录随桌面启动器一起分发，用于在监测页点击「安装 PawnIO 驱动」时就地
安装 PawnIO 驱动（LibreHardwareMonitor 0.9.6 读取 CPU 核心温度 / 封装功耗
所需的 MSR 驱动），不必再手动去浏览器下载。

文件与校验（未修改的官方二进制原样分发）：
  PawnIO_setup.exe                  官方安装程序 PawnIO Setup 2.2.0
                                    SHA-256 1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032
                                    大小 3,410,960 字节；数字签名有效：CN=namazso.eu
  LICENSE-PawnIO-GPL-2.0.txt        GNU General Public License v2（PawnIO 项目许可证）

来源：
  项目仓库  https://github.com/namazso/PawnIO          （GPL-2.0）
  发布页    https://github.com/namazso/PawnIO.Setup/releases/tag/2.2.0
  安装包    https://github.com/namazso/PawnIO.Setup/releases/download/2.2.0/PawnIO_setup.exe

再分发说明：
  * 安装程序内明确写明 "This installer can be redistributed unmodified."
    因此这里只原样附带，不做任何改动；升级版本时需同步更新 setup.exe、
    LICENSE 与 launcher/elevate.py 中的 PAWNIO_VERSION / PAWNIO_SHA256。
  * 启动器在运行前会校验上面的 SHA-256，不一致会拒绝执行并回退到打开下载页。

安装方式（由 launcher/elevate.py 调用）：
  PawnIO_setup.exe -install -silent
    官方命令行：[-install] [-uninstall] [-unrestricted] [-debuginfo] [-silent]
    静默模式无界面；提权由 ShellExecuteExW(..., "runas", ...) 的 UAC 弹窗完成
    （启动器已是管理员时直接起子进程，不再弹 UAC）。
    退出码 0 成功；3010 / 1641 表示需要重启 Windows 后生效；1223 表示取消 UAC。
  卸载：PawnIO_setup.exe -uninstall（或系统「应用和功能」里的 PawnIO）。

安全提示：
  PawnIO 是内核驱动，需要管理员权限安装；安装位置 %ProgramFiles%\PawnIO。
  本组件仅为可选：删除整个 pawnio 目录后启动器会自动禁用内置安装，
  按钮改为在浏览器打开官方发布页。
