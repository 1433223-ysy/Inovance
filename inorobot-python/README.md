# InoRobotLab Python 控制接口

本项目用 Python 实现汇川 IMC100 远程以太网字符串协议，并提供 Windows 桌面自动化和离线工程检查工具。控制柜客户端只依赖 Python 标准库，可以独立于 RobotLab 运行。命令以本机 InoRobotLab 3.22.001.000 随附的《远程以太网控制功能用户手册》为依据，对应 API 4.24.4 系列。实际可用指令取决于控制柜固件、机型、控制权限和运行模式。

## 安装和运行

在本目录使用 Python 3.10 或更高版本。直接执行下列命令可以先试用，无需安装。

```powershell
python -m inorobot demo
python -m inorobot catalog --access read
python -m inorobot catalog IMC100_MovJ_P
python -m unittest discover -s tests -v
```

`demo` 在本机回环地址启动一个临时应答程序，模拟 DO0 从关到开并读回。它只实现该示例涉及的命令。要在其他 Python 项目中导入 SDK，可在当前目录运行 `python -m pip install .`。

## 对接控制柜

在本目录执行 `python -m inorobot shell` 可打开交互式命令行。首次从仓库检出时，复制 `.env.example` 为 `.env`，填写 `INOROBOT_HOST`。默认 TCP 端口为 2222。程序从当前目录读取 `.env`，也支持 `--env-file <路径>`。连接参数按命令行选项、同名环境变量、配置文件、内置默认值的顺序取值。启动只建立连接，初始状态可用以下命令查询。

```text
Get_Mode
Get_RobJPHere
CurCtrlDev
CurPermit
```

同一个提示符支持 [271 个查询、控制及会话命令](cli_commands.csv)。每次输入一条，名称区分大小写，含空格的单个参数用双引号包起。输入 `help Jog` 可筛选点动命令。CSV 中尖括号表示须替换的参数，斜线分隔可选调用形式，详细结构以对应手册行号为准。`UserLogin <级别>` 会另行提示输入密码。

**从命令行控制关节运动**。例如，在 Robot 机械单元、手动模式和关节坐标下，申请普通许可 `AcqPermit`，用 `Motor ON` 使能并用 `Get_MotorSts` 确认返回 `=1`。数据流关闭时可用 `Set_Vel 1` 设置 1% 全局速度，选 `InchMode ON`、`Set_InchStep 1`，再输入 `AxisInch 1 1` 让 J1 正向移动一个 G1 步长。用 `Get_MotionSts` 和 `Get_RobJPHere` 核对结果。寸动示例会改变当前倍率和寸动设置，请按实际工艺选择。六轴目标位置运动使用数据流模式及 `MovJAbsRobJP`，参数见命令目录第 46 项。

交互终端的 `RemovePermit` 会退出数据流、发送去使能、确认静止并释放本连接的许可。仍持有许可时，`exit` 或输入结束也会执行这一收尾过程。通信中断后程序报错并退出，现场需核对设备状态。管道输入遇到第一条错误就结束，不继续执行后面的命令。

以下命令使用 PowerShell 变量 `$robotHost` 表示实际控制柜地址。读取状态只建立查询连接。厂家远程 API 默认使用 TCP 2222。有多个观察量的 `status` 按顺序逐条读取。

```powershell
$robotHost = Read-Host '输入控制柜地址'
python -m inorobot status --host $robotHost
python -m inorobot joints --host $robotHost
python -m inorobot pose --host $robotHost
python -m inorobot query --host $robotHost Get_TaskRunSts 0
```

```python
from inorobot import Client

def read_robot(host):
    with Client(host) as robot:
        return {
            "firmware": robot.query("Get_FwVersion"),
            "controller_owner": robot.query("CurCtrlDev"),
            "position": robot.pose(),
            "joints": robot.joints(),
        }
```

`query(name, *args)` 和 `control(name, *args)` 提供底层调用，返回去掉封装的原始应答，例如 `=1` 或 `ok`。列表或位姿参数按手册作为字符串传入，保留内部逗号、方括号和分号。`pose()` 区分当前工具相对当前工件的位姿、臂形参数和外部轴。`joints()` 保留协议中的八个关节槽位和六个外部轴槽位，第七、八关节槽位为预留位。控制器返回的 `e编号` 会转换成 `ControllerError`，可读取 `.code` 和 `.message`。

写操作使用同一个持久连接。先在厂商软件选择远程以太网控制设备，再按控制柜的用户等级要求调用 `login()`、显式调用 `acquire()`，随后才能调用 `control()`。SDK 提供 `set_digital_output()`、`set_program_running()` 和 `move_to_global_point()` 等常用方法。点位运动使用控制柜已有的 GP 点，要求控制器处于数据流模式。收到确认只代表指令应答，实际运动完成应另查运动状态。

可运行示例见 [examples/set_output.py](examples/set_output.py)。安装项目后执行 `python examples/set_output.py --help` 查看用法。该示例检查电机已去使能和指定 DO 的配置权，对调用者指定的输出写入并读回。请仅选择已确认用途的输出，现场外设可能随 DO 动作。

调用者负责结束所启动的工序。申请过控制权的会话应按本机以太网手册附录 4 的顺序收尾，确认电机去使能后释放许可，再关闭连接。退出 Python 上下文只关闭套接字。连接中断或超时会抛出 `ExchangeError` 并关闭会话，写入结果可能未知，应先核对状态再决定后续操作。客户端不自动重发。

## 查命令、参数、指令和故障

```powershell
$lab = 'E:\Program Files\Inovance\InoRobotLab'
python -m inorobot catalog MovJGP
python -m inorobot reference MovJGP --install $lab --archiver 'C:\Program Files\NVIDIA Corporation\NVIDIA app\7z.exe'
python -m inorobot instructions --install $lab MovJ
python -m inorobot alarm --install $lab 0x0001
```

`catalog` 内含 271 个远程命令名，其中 146 个归为查询、121 个归为控制、4 个用于会话。附录中的 282 条请求有同名重载，另有建立和关闭连接两条。目录保留字符串表的原序号和对应函数表的名称。遇到同一序号用于多条命令时，用名字定位。`reference` 从本机中文版 CHM 读取指定命令的参数、返回值和备注，需要可读取 CHM 的 7-Zip；若 `7z` 已在 PATH 中可省略 `--archiver`。该读取器按本次核对的 CHM 结构实现。

`instructions` 查询厂商程序编辑器的本地指令库，`alarm` 查询本机故障字典。两者支持 `--language en`。解释器指令在机器人程序中执行，与以太网命令分属两套接口。

## 工程与桌面

`python -m inorobot project <工程.prj>` 枚举导出目录中的程序、位置点和数据文件，用于检查工作副本。文件列表反映磁盘内容；任务激活状态和编译结果由厂商工程系统决定。

```powershell
$labProcess = Get-Process -Name RobotLab | Select-Object -First 1
python -m inorobot desktop --install $lab --pid $labProcess.Id
```

`inorobot.desktop.Desktop` 通过进程号和可执行文件路径锁定窗口。`elements()` 返回控件名、类型、标识及支持的 UI Automation 模式。`act()` 可对唯一匹配且已启用的控件调用其支持的操作。枚举只反映当前窗口和已打开页面，不代表全部菜单均提供可调用模式。独立测试窗口和真实软件的验证结果见 [功能覆盖与验证](COVERAGE.md)。

对只暴露传统 MSAA 接口的窗口，可在桌面枚举命令后加 `--msaa`。`legacy_elements()` 返回带名称、角色、子路径和默认动作的条目。`legacy_invoke(item)` 在调用前再次核对进程、名称、角色及可用状态。用同一窗口中刚读取的条目调用，随后读取状态确认业务结果。

Windows PowerShell 5.1 可以离线读取本版本三个托管程序集的公开接口签名。例如以下命令可以查看已安装软件声明的工程文档接口。元数据供定位功能使用，具体对象由厂商进程创建。

```powershell
powershell.exe -NoProfile -File .\tools\inspect-contracts.ps1 -Install $lab -Filter '*ProgramDocument*'
```

## 开源许可

本目录原创代码和文档使用 [MIT 许可证](LICENSE)。运行时读取的厂商手册、软件、配置字典和工程文件由用户本机提供。Python 包只分发独立实现及接口标识。
