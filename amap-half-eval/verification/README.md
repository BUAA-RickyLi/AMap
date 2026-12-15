# nuScenes 表 3 核验记录

评测版本为本仓库提交 2283d10。每份完整导出均按 token 与 6,019 帧真值对齐。三个数依次为 mAP、A-mAP、R-mAP，均采用百分制。判定标准为各列四舍五入到论文显示的两位小数后相等。[CVPR 论文表 3](https://openaccess.thecvf.com/content/CVPR2026/papers/Li_AMap_Distilling_Future_Priors_for_Ahead-Aware_Online_HD_Map_Construction_CVPR_2026_paper.pdf#page=6)

| 配置 | 论文 | 本仓库 | 两位小数一致列数 |
|---|---|---|---:|
| [MapTR GKT R50，时序](maptr-r50-gkt-t4-archive.json) | 51.28 / 52.23 / 55.22 | 51.28 / 52.23 / 55.22 | 3/3 |
| [MapTR BEVFormer R50，时序](maptr-r50-bevformer-t4-archive.json) | 53.29 / 53.69 / 55.18 | 53.29 / 53.69 / 55.18 | 3/3 |
| [StreamMapNet R50，时序](streammapnet-r50-24e.json) | 51.15 / 54.94 / 50.94 | 51.15 / 54.94 / 50.90 | 2/3 |
| [HRMapNet R50，时序](hrmapnet-r50-archive.json) | 64.53 / 62.34 / 69.51 | 64.54 / 62.34 / 69.51 | 2/3 |
| [MapTracker R50，5 帧历史](maptracker-r50-5frame.json) | 72.93 / 70.03 / 78.92 | 72.93 / 70.03 / 78.92 | 3/3 |
| [MapTR R50](maptr-r50-24e.json) | 44.10 / 45.01 / 48.87 | 44.10 / 45.01 / 48.87 | 3/3 |
| [GeMap R50](gemap-r50.json) | 51.26 / 51.61 / 54.74 | 51.26 / 54.74 / 51.61 | 1/3 |
| [MGMap R50](mgmap-r50-archive.json) | 53.15 / 55.13 / 56.78 | 53.15 / 55.13 / 56.78 | 3/3 |
| [MapTRv2 R50](maptrv2-r50.json) | 61.38 / 64.21 / 61.82 | 61.38 / 64.21 / 61.82 | 3/3 |
| [MapQR R50](mapqr-r50.json) | 66.35 / 68.38 / 65.59 | 66.35 / 68.38 / 65.59 | 3/3 |
| [MapTR R18](maptr-r18.json) | 32.35 / 36.34 / 32.76 | 32.36 / 36.36 / 32.76 | 1/3 |
| [MapTRv2 R18](maptrv2-r18.json) | 57.15 / 60.81 / 56.17 | 57.15 / 60.81 / 56.17 | 3/3 |
| [MapQR R18](mapqr-r18-archive.json) | 62.31 / 64.70 / 63.13 | 62.31 / 64.70 / 63.13 | 3/3 |

## 差异与证据

- GeMap 全图三类 AP 均与表 3 一致。本地按 +y 划前方。论文 A-AP（行人横道、分隔线、边界）41.37 / 56.91 / 56.56 逐项对应本地后半区。原 GEMap 的 test_half.py 也将正 y 定义为前方。现有证据能确定两种标记相反，无法仅凭导出确定差异产生于哪一步。
- MapTracker R50（5 帧历史）的三个区域均值均对齐。按原配置 ID 0 = ped_crossing、1 = divider，本地全图 AP 为 75.77 / 72.73 / 70.31，表 3 为 72.73 / 75.77 / 70.31。前半区前两类也互换。类别置换不影响均值。
- HRMapNet 全图为 64.535275，显示为 64.54。三个全图分类 AP 各自保留两位后均与论文相同。用表中已舍入的分类 AP 先求均值会得到 64.53；原表具体的舍入顺序未获确认。
- MapTR R18 的历史导出取得 32.36 / 36.36 / 32.76。对应工程的 24 epoch 验证日志也记录全图 0.3236。仅凭文件名无法还原论文生成时的权重及推理环境。
- StreamMapNet R50（24 epoch）的全图、前半区及两者的分类 AP 均与论文一致。新仓库后半区为 50.903610。另取原工程归档的 6,019 帧后半区预测，调用原工程的 GT 裁剪、PyTorch Chamfer 匹配和 AP 积分函数独立复核，得到 50.903612。两者都显示为 50.90，论文为 50.94。

## 复现与覆盖范围

每个 JSON 记录输入路径、类别 AP、各距离阈值 AP、实例数和样本数。prediction 与 ground_truth 的相对路径以包含 map_test 的工作区为基准。运行时使用 0.5 / 1.0 / 1.5 米阈值。为加速核验，将独立的帧匹配分配给多个 CPU 进程，再按原 GT 顺序汇总所有预测，调用原 summarize 函数全局排序和积分。可直接用串行命令复算，例如：

```bash
cd amap-half-eval
python half_eval.py --profile maptracker --normalized-pred \
  --pred ../map_test/results/MapTracker/5Frame_R50_48e.pkl \
  --gt ../map_test/srcs/MapTracker/tmp_gts_nusc_60x30.pkl
```

StreamMapNet 的已导出 submission_vector.json 使用米制坐标，在串行命令中选择 maptracker 模式并省略 --normalized-pred。相同模型配置有多个历史导出；上表链接到实际对比的输入。额外运行的 JSON 单独保留以便追溯。

表 3 共 18 行，本次核验其中 13 行。其余为时序 MapTracker R18、单帧 MapTracker R50/R18 及 AMap R50/R18。工作区 stable_results/MapTracker 中检查到的九个 PKL 各有 1,505 帧，此处不与全验证集结果混比。本次也未核验 Argoverse 2 和蒸馏消融。
