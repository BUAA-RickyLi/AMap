# AMap 半图评测

从二维矢量地图预测和同一验证集的真值出发，在 CPU 上离线计算全图 mAP、前半区 A-mAP 和后半区 R-mAP。指标用于分析车辆前后方的建图精度。[AMap 论文](https://openaccess.thecvf.com/content/CVPR2026/html/Li_AMap_Distilling_Future_Priors_for_Ahead-Aware_Online_HD_Map_Construction_CVPR_2026_paper.html)

## 快速验证

使用 Python 3.10 或以上，在仓库根目录运行：

```bash
python -m pip install -r requirements.txt
python half_eval.py --profile maptr --classes divider \
  --pred examples/predictions.json --gt examples/ground_truth.json
python -m unittest -v
```

示例在前后方各有一条真值，预测只命中后方。预期全图 **50.00**、前半区 **0.00**、后半区 **100.00**。终端显示百分制，添加 `--output report.json` 可保存 0–1 范围的指标，以及各区域、类别、阈值的 AP 和实例数。

## 选择与导出文件一致的评测模式

| 模式 | 对应工作区模型 | 默认前向、ROI（x 长度 × y 长度） | 每条线采样点数 | 默认类别 ID 0 / 1 / 2 |
|---|---|---|---|---|
| `maptr` | MapTRv1、MapTRv2、GEMap、HRMapNet、MapQR、MGMap | +y，30 × 60 m | 100 | divider / ped_crossing / boundary |
| `maptracker` | MapTracker、StreamMapNet | +x，60 × 30 m | 200 | ped_crossing / divider / boundary |

预测与真值必须使用相同的 token、车体坐标系和类别 ID。MapTR 的预测读取 `nuscmap_results.json`（顶层 `results`），真值读取配置里 `map_ann_file` 指向的 JSON（顶层 `GTs`）。两者的最小结构见 examples。MapTR 按配置的类别 ID 取子集，例如三类评测时忽略真值文件里的第四类 centerline。模型配置若关闭 `eval_use_same_gt_sample_num_flag`，加 `--raw-pred-points` 保留预测顶点，真值照常采样。

MapTracker / StreamMapNet 的米制提交格式是 `results[token]` 包含等长的 `vectors`、`scores`、`labels`。缓存真值是 `{token: {class_id: [polyline, ...]}}`。每条线均由二维点组成。也支持历史 PKL 的 `token, pts_3d, scores_3d, labels_3d` 字段，其中 `pts_3d` 须为二维折线。如果预测坐标归一化到了 [0, 1]，加 `--normalized-pred`，按原框架的 ROI 和偏移还原为米。GT 始终以米为单位。只读取可信来源的 pickle。

### 在当前工作区评测历史导出

从本仓库根目录运行。将仓库移到其他机器后，替换输入路径即可。

```bash
python half_eval.py --profile maptr \
  --pred ../map_test/srcs/MapTRv1/test/maptr_tiny_r50_24e/Tue_Nov_25_16_41_15_2025/pts_bbox/nuscmap_results.json \
  --gt /data1/data/nuscenes/nuscenes_map_anns_val.json \
  --output maptr_metrics.json

python half_eval.py --profile maptracker --normalized-pred \
  --pred ../map_test/results/MapTracker/5Frame_R50_48e.pkl \
  --gt ../map_test/srcs/MapTracker/tmp_gts_nusc_60x30.pkl \
  --output maptracker_metrics.json
```

对于其他设置，用 `--axis x|y` 指定前进轴，`--roi X Y` 指定完整 ROI 的两边长度（米），`--classes` 按 ID 顺序指定类别名。默认阈值为 0.5、1.0、1.5 米。MapTracker 的 100 × 50 米配置默认使用 1.0、1.5、2.0 米。可以用 `--thresholds` 显式指定。样本按 token 对齐，缺失的预测帧按空预测计入，数量记录在报告中。

## 评测细节与实现来源

- 全图直接评测导出的折线。半区对预测与真值分别和对应的闭矩形求交，保留边界交点。仅接触一个点的线会丢弃；多段先合并，仍不连续时取最长段。完全沿中线的线按原脚本的闭边界语义进入两侧。
- 在每个样本、每个类别内，先沿弧长采样，再计算双向平均 Chamfer 距离。MapTR 还沿用两条线的 2 米平头缓冲区必须相交的候选过滤条件。各阈值独立匹配，按置信度从高到低处理，每个 GT 仅能由一条预测命中。
- 在整个验证集上按类别汇总预测，积分精度包络得到 AP，最后平均各阈值和配置中的各类别。某一类缺少真值时，其 AP 按零计入。
- 本仓库依据工作区 `map_test/srcs/{模型}/tools/test_half.py` 中的半区裁剪，以及 MapTR 的 `projects/mmdet3d_plugin/datasets/map_utils/`、MapTracker 的 `plugin/datasets/evaluation/` 实现离线评测。权重推理、数据集切分和 GT 导出由对应模型工程完成。

完整验证集与论文表 3 的逐行对照、差异和输入文件见[核验记录](verification/README.md)。
