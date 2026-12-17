# 芭芭拉胸前挂片：上缘随动修正

[正面和侧面对照](../evidence/barbara-upper-mount-views.png) · [可旋转 GLB](../evidence/barbara-upper-mount-preview.glb) · [标定帧结果](../evidence/barbara-upper-mount-3s.json) · [独立帧结果](../evidence/barbara-upper-mount-holdout.json)

**交付范围：** 这是固定点求解、已修正的烘焙网格预览，以及给可编辑蒙皮资产制作并驱动专用形变的路径。原版 `Body` 的报告没有任何混合形变，也没有确认能单独驱动胸前挂片的骨骼。仅更新 GIMMD 不会修改原版网格。预览 GLB 不是带原骨骼、材质的角色替换包。

## 挂片如何移动

只支持匹配三角形索引 SHA-256 的 Barbara Body，缩放对照为 `1.0 → 1.6`，前突为 `0`。选区是 451 个候选装饰顶点（索引 8478 至 8928）；选择依据为此前的几何、遮挡和接缝分析，不是游戏材质标签。在 `3.015 s` 的原姿态一次性选定上缘、胸表面三角形及其重心坐标，保存为 `data/barbara-ornament-mount.json`。

每次应用时，从同姿态的未缩放挂片出发，取上缘对应胸表面随倍率前移距离的 90 分位数，作为整片前移量。绕上缘轴在 0–25° 中选择小角度外摆，使内穿、偏离原间距及不必要的旋转同时受到惩罚。只施加一个刚体变换；不会给已经部分跟随的顶点再加一次原位移，不改变挂片边长，也不改写身体或手臂。预览颜色标示选区而非贴图。

| 两份实机输入，离线实施修正 | 新增相交三角形对（胸前 16 cm 范围） | 涉及挂片的正面严格遮挡反转采样点 | 上缘前移 / 外摆 |
|---|---:|---:|---:|
| 标定帧 3.015 s | 614 → 281 | 23,781 → 1,113 | 26.70 mm / 2° |
| 独立帧 1.391 s，沿用同一映射 | 595 → 262 | 25,193 → 754 | 26.70 mm / 2° |

两帧的选区外顶点相对原 `1.6` 位移均为零，修正后挂片边长与本帧 `1.0` 的最大差小于 `1e-6 mm`，未出现超过 1 mm 的新接缝开口。仍有残余交叉；两帧不是全动作验证。上述计数是逐帧求解网格的结果，不是已部署的形变通道在实机动画中的测量结果。

## 查看、复现

GLB 默认显示修正结果；其两项形变权重 `[0,0] / [1,0] / [0,1]` 分别显示原形、未修正放大、已修正放大。仅为单帧几何预览。用已保存的标定复现独立帧：

```powershell
python scripts/barbara_ornament_mount.py sessions/20261129-141627-637f358d/breast-mesh-compare.json --report mount-report.json --glb mount-preview.glb --png mount-views.png
```

## 可编辑模型的播放接入

1. 在自己的 Unity 2020.3+ 模型工程中，将 `tools/unity/Editor/BarbaraOrnamentAuthoring.cs` 放到 `Assets/Editor/`。使用可读、保留原拓扑和骨骼的模型副本；不接受截图、烘焙预览 GLB 或其他 LOD。选中 `Avatar_Girl_Catalyst_Barbara` 下的 `Body` 蒙皮渲染器。
2. 在 `Tools/GIMMD/Barbara Ornament` 运行 `Export neutral + 1.6 pose pair...`。从工程根目录运行 `python scripts/barbara_ornament_mount.py <导出的JSON> --author-residual <新的residual.json>`。残差只包含 **修正后减去已经放大的顶点**，不包含胸部的放大量。
3. 保持同一姿态，运行 `Import residual as new mesh asset...`。工具检查拓扑、两端姿态、蒙皮逆变换，并在预览副本上回烘检查全部顶点，再保存新的 `.asset`。它不覆盖原网格，也不会给选中的角色自动换网格。将验证后的资产分配给自己的模型副本；请使用该模型本身支持的资产发布流程。
4. 在支持 `barbaraAuthoredOrnamentMount` 的播放器中使用该模型。开启动态物理，前突 `0`，倍率大于 `1`，关闭原始网格采集。当且仅当 `Body` 具有 `GIMMD_Barbara_OrnamentMount_160` 时，播放器按倍率驱动其权重，`1.6` 为完整修正，中间倍率为插值；恢复时还原原权重。不驱动同名以外的通道，不移动披肩和脊椎。

`secondaryPhysics.breastOrnamentMount` 可区分 `no-authored-shape`（原版没有通道）、`raw-capture`、`outside-calibration`、`applied`、`restored` 等。当前环境没有带蒙皮的可编辑芭芭拉源模型和 Unity Editor；资产制作菜单的真实烘焙与游戏内连续动画尚未验证。
