# 场景输入与测量指南

[中文首页](../README_zh.md) · [English](guide.md) · [几何推导](geometry.md) · [复现核验](validation.md)

## 先跑最小示例

可以直接改用 [thin-wall.json](../examples/thin-wall.json)，也可以安装后运行 `splat-clearance demo -o studio-run`，对照生成的 `studio-run/case.json` 和 `studio.ply` 看完整输入。

```json
{
  "format": "splat-clearance/1",
  "title": "Side pass",
  "near_m": 0.05,
  "uncertainty_m": 0.005,
  "scene": [{"id": "wall", "type": "box", "center": [0, 1, 0], "size": [0.1, 2, 3]}],
  "body": [{"id": "hand", "a": "wrist", "b": "wrist", "radius": 0.04}],
  "motions": [{"id": "slide", "frames": [
    {"time": 0, "joints": {"wrist": [0.15, 1, -0.5]}},
    {"time": 1, "joints": {"wrist": [0.15, 1,  0.5]}}
  ]}]
}
```

上例沿墙平移，全程净距是 `0.15 − 0.05 − 0.04 = 0.06 米`。将它保存为 `slide.json` 后执行 `splat-clearance run slide.json --lang zh -o slide-report`。每次运行请选一个未占用的输出目录。也可以直接调用 Python 接口。

```python
from splat_clearance.model import load_case
from splat_clearance.analysis import analyze

case = load_case("slide.json")
result = analyze(case, tolerance_m=0.001, budget=128)
print(result["motions"][0]["minimum"])
```

内存中的字典可传给 `parse_case(mapping, directory=".")`。`splat_clearance.report.export(case, existing_directory, lang="zh")` 会向已有目录写入新文件。命令行工具先在临时目录生成完整结果，再移到指定位置。

## 坐标与单位

统一到**米制右手系，Y 轴向上**。原点尽量靠近场景。帧时间以秒计，整段使用同一时间原点。内嵌的坐标、尺寸、半径、阈值、误差余量均以米计。四元数按 `[w, x, y, z]` 排列，程序会归一化。示例沿 +Z 方向行走。

每个外部文件都要提供 `registration`。变换顺序为 `世界坐标 = translation + R(rotation) × (源坐标 × scale_to_m)`。比例必填且为正数，毫米输入填 `0.001`。旋转默认为单位旋转，平移默认为零，平移量采用世界坐标的米制单位。左右手系转换需在导入前完成。先用一段已知长度标定比例，再用独立标志点检验方向和位置。还要核对各时刻的人体位置，画面重合可能掩盖配准误差。

| 字段 | 要求 |
| --- | --- |
| `format` | 固定为 `splat-clearance/1` |
| `title` | 可选，1 到 92 个可打印字符 |
| `scene` | 1 到 2,048 个静态物体，标识各不相同 |
| `body` | 1 到 256 个有唯一标识的胶囊，`a` 和 `b` 为两端关节名，`radius` 为固定的正半径。两端重合时为球体 |
| `motions` | 1 到 32 组动作，标识各不相同。每组 1 到 100,000 帧。每帧的 `time` 在 0 到 10⁷ 秒之间，至少递增 10⁻⁸ 秒。`joints` 要含全部被引用的关节。程序会丢弃未引用关节 |
| `near_m` | 可选，近距阈值默认 0.05 |
| `uncertainty_m` | 可选，合并建模误差后假设的净距绝对误差余量，默认 0 |
| `splats` | 可选，本地未压缩 3DGS PLY 及其配准变换 |

标识由 ASCII 字母开头，之后最多 63 个 ASCII 字母、数字、短横线或下划线。场景文件上限 64 MiB。文件引用使用相对于场景文件所在目录的路径，子目录用正斜杠分隔。重复 JSON 键、参与测量的非有限数值及未知字段会触发报错。只处理可信的本地文件，抽样预览不会核对每一条 PLY 记录。

## 测量几何与显示层

每个障碍物在 `scene` 中选择一种表示。可选的 `color` 使用 RGB 十六进制颜色。只在需要检测地面接触时把地面也列为障碍物。

```json
[
  {"id":"box1","type":"box","center":[0,0.5,0],"size":[1,1,2],"rotation":[1,0,0,0]},
  {"id":"panel","type":"mesh","vertices":[[0,0,0],[0,2,0],[1,0,0]],"faces":[[0,1,2]]},
  {"id":"surface","type":"obj","file":"panel.obj","registration":{"scale_to_m":0.001}}
]
```

- `box` 的 `size` 是沿局部坐标轴的完整尺寸。底层 `Box` 构造函数和输出中的 `half_extents` 使用半尺寸。实体测量取胶囊轴线上到箱体的最小带符号距离，再减半径。
- `mesh` 三角面索引从 0 开始。`obj` 需为三角化网格，顶点行只包含 xyz 坐标，支持正负索引及纹理、法向后缀。程序忽略材质引用。每个网格的顶点数和面数分别不超过一百万。网格按双面薄壳测量，从轴线到表面的无符号距离中减去半径。胶囊完全位于闭合网格内部时仍可能得到正值。
- 需要 3DGS 外观时，将下例的 `splats` 字段加入场景根对象。

```json
{"splats":{"file":"scene.ply","registration":{"scale_to_m":1,"rotation":[1,0,0,0],"translation":[0,0,0]}}}
```

支持 ASCII、小端及大端二进制 PLY 1.0，只能有一个非空顶点元素。必填浮点属性包括 `x y z`、`f_dc_0..2`、`opacity`、`scale_0..2` 和 `rot_0..3`。透明度输入为 logit，标准差取自然对数，旋转使用 WXYZ 四元数。会忽略其他标量属性，暂不支持压缩格式和普通 RGB 点云。

WebGL 2 以正交投影、深度排序、透明度混合和直流颜色显示各向异性高斯椭圆，省略高阶视角效应。默认等间隔抽样显示至多 20,000 个高斯，`--splat-limit` 上限 100,000。无 WebGL 2 时用二维圆形近似，绘制大网格时会跳过部分面。测量始终使用全部指定测量几何。`--data-only` 跳过网页和高斯解码。如果没有 PLY，请直接省略 `splats`。

格式参考包括 [PLY 属性和参数变换](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/scene/gaussian_model.py)、[四元数顺序](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/utils/general_utils.py)与[直流颜色约定](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/utils/sh_utils.py)。运行时无需安装相应渲染器。

## 用选区拟合箱体草案

```sh
splat-clearance fit-box studio-run/studio.ply --scale-to-m 1 --roi 0.4 -0.1 -0.77 1.21 1 0.77
```

选区的前 3 个数是世界坐标 XYZ 下界，后 3 个数是上界。源文件可指定 `--rotation W X Y Z` 与 `--translation X Y Z`。`--box-rotation` 指定箱体在世界坐标系中的朝向。程序流式读取全部顶点，保留选区内透明度至少为 `--min-alpha` 的中心，阈值默认 0.5。每个局部轴两端各裁去 `floor(n × trim)` 个极值，`--trim` 默认 0，最大 0.25。有效中心数量须在 8 到一百万之间。

示例选中 4,066 个中心，尺寸约为 `[0.76, 0.92, 1.52]` 米。命令只向标准输出打印草案。背景混入、表面缺失、裁剪极值均可能带来偏差。用独立尺寸复核各面后，赋予唯一标识，再手动加入 `scene`。

## 人体与帧间补查

[关节示例](../examples/joint_positions.py)使用[前 22 个关节的排列顺序](https://github.com/vchoutas/smplx/blob/main/smplx/joint_names.py)，输入带明确尺度与帧率的 `T × J × 3` 世界坐标，`J ≥ 22`。轴角、体型系数、局部骨骼变换与模型文件需另行处理。`body_template()` 提供 16 个示例胶囊，工作间演示又加了两个手部胶囊。请依据自身数据拟合半径、补足末端部位并核实许可。

1. 每个姿态都检查所有胶囊与所有物体，按物体保留最近部位、轴线点、人体见证点、场景见证点和单位法向。三角面索引从 0 开始，详见[几何推导](geometry.md)。
2. 假设关节在相邻输入帧间按直线移动。固定一个胶囊和物体，记两个端点中较大的位移为 `D`，子区间首尾净距为 `a`、`b`。该段最小净距下界为 `(a + b − D) / 2`。程序还根据实体支撑平面或薄壳包围盒收紧下界，并扣除浮点余量。
3. 优先二分下界最低的物体对及时间区间。上下界判定一致且差值在 `--tolerance-mm` 内时停止，默认容差 1 毫米。达到数值或次数限制也会停止。`--budget` 限制每个原始区间的额外单对查询次数，范围为 0 到 4,096，默认 128。每段最多保留一个找到更小净距的补查姿态，并在该姿态重算所有物体。
4. **已测到的最小值是连续区间最小值的上界**。报告的时刻属于该次测量，没有给出时间误差上界。曲线连接保留的姿态，无法据此确定精确接触时刻、持续时间、受力或符合动力学的运动。

## 读懂导出文件

JSON 格式为 `splat-clearance/report-1`。数值结果以米计，网页显示毫米。`minimum.index` 指向含补查姿态的导出帧列表。`source` 中的 `input` 与 `refined` 分别代表原始输入和帧间补查。单帧输入没有时间区间。

- `overlap` 表示净距低于 −10⁻⁸ 米。`touch` 覆盖 ±10⁻⁸ 米。其余正值在 `near_m` 以内为 `near`，更大时为 `clear`，比较余量为 10⁻¹⁰ 米。负值描述选中轴线球体的局部重叠，人体见证点可能落在整条胶囊内部。
- `intervals.csv` 给出每个输入区间内**最小净距**的范围。接触状态分为分离、接触、重叠和待复核，最后一种会在图中标出。`within_tolerance` 单独说明数值区间宽度是否达标。某段已发现重叠，其他段仍可能有未解决的问题。
- `assessment` 考虑全程上下界。即使测得的最小姿态显示分离，只要上下界跨越近距阈值，全程判定也可能为待复核。`minimum.uncertainty_range_m` 把假定误差余量分别加到范围两端。它只用于分析误差的影响，不带概率含义。请核对该范围是否跨过零或自设阈值。

报告含有动作与场景数据，建议留在本地，分享前逐项审核。避免打开不可信的报告。合成验证不能替代对真实配准、未观测动作、软组织变形、接触力、平衡和安全性的独立研究。
