# 研究档案 · Research Archive

[发明与原型专区](inventions/) 收录十个方向的设计、源码、实验记录和反例。每行先列较新的结论，再列早期版本。技术交底和申请正文是研究草稿，不代表已申请、获授权或被驳回。

**第一次来，推荐从 [四帧与八帧的对照实验](inventions/audio-repair/先读.md) 开始。** 下载[仓库 ZIP](https://github.com/LiOrEn-K/research-archive/archive/refs/heads/main.zip) 并解压，打开 `inventions/audio-repair/四帧与八帧实验台.html`。先看钢琴片段中选区前的样值，再看喷泉片段中优化没有带来收益的例子。网页离线运行，GitHub 文件页面只展示源码。

## 软件与数据恢复

| 方向与入口 | 值得复查的问题 | 早期版本与补测 |
|---|---|---|
| [多位深音频修补 R10.2](inventions/audio-repair/实测方法.md) | 在指定的误差反馈量化模型里，四帧已足够。对 33,928 个选区，相比固定四帧，单参照方案有 8,475 处在连续导出时至少一项变差，双参照方案为 0。整段码差平方和只下降 0.00826%，不能据此推断听感改善。 | [初测](inventions/audio-repair-early/) · [八帧 R7](inventions/audio-repair-r7/) · [创造性反证](inventions/audio-repair/创造性反证.md) |
| [音频首峰检测 S4](inventions/audio-onset/研究结论.md) | 重叠滑窗中，怎样少算一些插值点，又保留最大值和首次出现的位置？简化公式也能接近原方案。 | [测量记录](inventions/audio-onset/逐件测量.csv) |
| [回声桥 · 碎片压缩文件恢复](inventions/echobridge-final/实证报告.md) | 在 Fedora 12 KDE 分区镜像中找回 20 个无法连续解压的文件。恢复成功不等于双窗口必不可少；第 26 阶段的 7 例受控测试没有用双窗口。 | [一期](inventions/echobridge-1/) · [二期](inventions/echobridge-2/) · [三期](inventions/echobridge-3/) · [第 26 阶段](inventions/补充核查26/说明.md) |
| [再铸 · 用旧版修复新版压缩件](inventions/recast-review/重审报告.md) | 已知缺口时，幸存的后文可以排除错误拼接。但单个案例少做几次重压缩，未必让全样本稳定提速。 | [早期程序](inventions/recast-early/) · [原核验报告](inventions/recast/核验报告.md) |
| [尾映 Q8 · 安装包增量重建](inventions/tailcast/复核报告.md) | 从旧 wheel 和新版尾部开始重建，按需补读。40 次版本转换来自同一项目，比较时要纳入双时间戳对照。 | [补充对照](inventions/tailcast-review/) |
| [留行 S5b · 长截图复原](inventions/scroll-restore/复审报告.md) | S5b 修复了旧版两种错误导出，但 16 个公开页面都没用到主动补拍。先区分重复记录和普通网页。 | [S4 旧版](inventions/scroll-s4/) |

## 实体设计与打印

| 方向与入口 | 先检查什么 | 历史版本或材料 |
|---|---|---|
| [跨缝桥 V3.1](inventions/seam-gauge/先读我.txt) | 先核对深度计底座和装夹。五万组仿真不是实物读数，各版零件和读数表不要混用。 | [V1](inventions/seam-gauge-v1/) · [V2](inventions/seam-gauge-v2/) · [检查表](inventions/seam-gauge-check/) · [共线版](inventions/seam-gauge-linear/) |
| [四位配钉核验盒 Q3.1](inventions/fastener-kit/Q31复审依据.md) | 先判断是否需要按安装位置核对，再看旧对照板的孔径为何影响比较。几何检查和切片不等于装配试验。 | [Q3 旧对照](inventions/fastener-q3/) |
| [单喷头异高嵌件共停](inventions/print-pause/先读我.txt) | 比较各零件装入螺母时的打印层。验证台回放七个工况，不控制打印机。 | [模型](inventions/print-pause/模型/) |
| [热敏条码等宽避让](inventions/barcode/先读我.txt) | 改变失效列，比较等宽输出、保持原码、拒印三种结果。预检通过不代表实机扫码通过。 | [原型与验证](inventions/barcode/原型与验证/) |

## 如何复验

在解压后的仓库根目录，用 Python 3.12 依次运行：

```sh
cd inventions/audio-repair/复验
python -X utf8 -B verify_files.py
python -X utf8 -B two.py
python -X utf8 -B check_dual.py
python -X utf8 -B check_extra.py
```

第一条脚本核对 149 个原文件。第二条复现相邻两次编辑的例子：第二窗相对连续导出的码差平方和，固定四帧为 21，只保护局部为 22，同时保护两个参照为 17。后两条复算已有表格，不重新渲染全部音轨。更多步骤见[复验说明](inventions/audio-repair/复验/使用说明.md)。

**归档范围。** 各版本说明记录当时的实验环境，“本机”“双击”“已附”指原实验包。公开版保留研究程序、结果和设计文件，不打包第三方整盘镜像、安装包、网页抓图、完整外部音源和预编译的 EXE、DLL。回声桥、再铸、尾映、首峰检测及留行的完整复跑需要另取输入或编译依赖。音频修补保留附来源的演示片段。第三方资料按各自来源和许可使用。

[发布清单](SHA256SUMS) 按仓库相对路径列出专区文件的 SHA-256。少数旧清单中的本机路径已改成相对路径；原包清单可能包含未分发的样本。查公开版完整性请在仓库根目录运行 `python -B verify_archive.py`。
