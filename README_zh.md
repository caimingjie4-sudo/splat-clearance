# Splat Clearance · 动态人体净距评估

[English](README.md) · [输入与测量指南](docs/guide_zh.md) · [几何算法](docs/geometry.md) · [复现核验](docs/validation.md)

在完成标定的 3D 高斯泼溅场景中，找出人体运动时离周围物体最近的部位、时刻和距离，并在离线报告里回放。

![合成工作间，1.600 秒时左前臂与中岛柜相距 41.1 毫米](docs/preview.png)

## 快速开始

在新的 Python 3.10 或更高版本环境中，进入仓库根目录运行以下命令。

```sh
python -m pip install .
python -m splat_clearance demo --lang zh
```

用浏览器直接打开 `clearance-demo/index.html`。选 **贴边**，点击 **全程最小**，再切换 **测量几何** 和 **3DGS**。拖动可旋转，滚轮可缩放，点击曲线可定位姿态。报告支持中英文和离线查看。浏览器不支持 WebGL 2 时会自动显示简化投影。

从源码安装需要 setuptools。安装后仅依赖 Python 标准库，合成演示无需另备扫描件、人体模型或显卡。再次运行可用 `-o` 指定**新目录**，以免覆盖已有结果。

## 同一条通道，换条路线会怎样？

在宽 860 毫米的合成通道中，同一个人体沿三条路线各走 4 秒，每条有 121 个输入姿态。三次净距最小的位置都在左前臂和中岛柜之间。

| 路线 | 测得最小净距 | 时刻 | 几何判定 |
| --- | ---: | ---: | --- |
| 居中 | 99.0 毫米 | 1.433 秒 | 分离 |
| 偏移 | 41.1 毫米 | 1.600 秒 | 进入示例设定的 50 毫米近距范围 |
| 贴边 | −29.9 毫米 | 1.767 秒 | 局部重叠 |

```sh
python -m splat_clearance demo --opening 0.96 --size 1.00 --lang zh -o wider
python examples/compare_openings.py
python -m splat_clearance run examples/thin-wall.json --lang zh -o crossing
```

[薄墙反例](examples/thin-wall.json)展示了逐帧检查容易漏掉的情况。两端输入姿态距墙都是 250 毫米，帧间搜索在 0.500 秒查到 −50 毫米。若设置 `--budget 0`，上下界跨过接触位置，程序会把这一段标成待复核。

## 接入自己的场景

1. 将 PLY 和可选的三角形 OBJ 配准到同一米制右手坐标系，Y 轴向上。用已知长度和独立标志点复查。
2. 提供实测的实体箱体或三角薄壳。`fit-box` 可以根据选区中的高斯中心拟合一个有方向的箱体草案。使用前要核对尺寸与覆盖范围。
3. 指定人体胶囊的两端、半径和带时间戳的关节坐标。[关节示例](examples/joint_positions.py)演示怎样使用 SMPL 系列关节顺序的前 22 个世界坐标。模型文件和姿态估计需另行准备。
4. 运行 `python -m splat_clearance run my-case.json --lang zh -o inspection`。包含私人几何或动作的报告请留在本地。

| 文件 | 可复核内容 |
| --- | --- |
| `index.html` | 三维回放、净距曲线、最近点坐标和结果导出 |
| `measurements.csv` | 每个输入姿态和保留的帧间补查姿态中，各物体对应的最近胶囊 |
| `intervals.csv` | 每段输入帧之间的最小值上下界、补查次数和接触状态 |
| `report.json` | 测量几何、关节、带正负号的净距、误差范围和各路线汇总 |

## 怎样理解结果

PLY 用于显示场景，测量依据是显式实体或双面三角薄壳及人体胶囊半径。网格只检测表面。负值表示局部重叠，不能据此推算整个人应平移多远。关节在相邻帧间按直线插值，部分区间可能仍需复核。

示例中的 50 毫米近距阈值与 ±5 毫米误差余量均为假设。合成核验无法证明真实扫描精度，也不能用于人体工学达标或安全分级。详见[输入与测量指南](docs/guide_zh.md)和[复现核验](docs/validation.md)。

## 许可

代码、文档及原创合成示例采用 [Apache-2.0](LICENSE)。请自行确认输入素材的使用权限。
