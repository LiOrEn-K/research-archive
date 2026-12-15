# OpenBSD i386 安装镜像复验

镜像来自 [7.7](https://cdn.openbsd.org/pub/OpenBSD/7.7/i386/) 与 [7.8](https://cdn.openbsd.org/pub/OpenBSD/7.8/i386/)。下载对应的 install77.img、install78.img，与脚本放在同一目录。校验值见同目录的 SHA256-77.txt、SHA256-78.txt。以下用 Python 3.12，示范 7.7；将命令中的 77 换成 78 即可测下一版。

```text
python grade.py 77
python ffs_extended.py install77.img SHA256-77.txt
python sector.py install77.img
python edge_check.py install77.img
python replay_cost.py install77.img
```

grade 只复算包内数据，不运行恢复。其余命令分别验证原始镜像、注入故障、复查单侧外推、比较是否复用解压状态。结果输出到终端。只有重建参照数据需要另装 pytsk3（本次版本 20261210）：运行 `python bsdcheck_auto.py install77.img SHA256-77.txt` 生成 install77.img.inventory.json，内容对应 reference77.json。

原始碎片来自发行方。每个目标的故障实验只在内存中把首级间接表的一个 512 字节扇区替换为 FF，再逐次还原。标记明确可见，文件数据、其他指针和文件系统头仍在。求解器以 gzip 头为起点，不读 inode。它检验重组后的 gzip 流是否结束并通过 CRC 和长度校验，再计算压缩字节的 SHA-256 供评分。没有写回镜像或导出文件。

每版扫描到 10 个头，分别测 16 个扇区。评分只取版本目录中 8 个 tgz 和 bsd.rd，排除根目录的重复副本及无有效指针的扇区。7.7 测 100 次，7.8 测 97 次。同一文件反复试验，不代表 197 起事故。只有 6 个扇区的左右外推不一致；edge 与 cost 记录这些位置的附加复测。7.7 的 xfont 补救是看过失败后加入的，7.8 未单独验证该补救路径。
