# 独立 A：三份公开发行镜像的原始碎片与普通恢复对照

这三份镜像是公开发行的安装介质或云系统，不是损坏设备或用户误删现场。文件偏移取自镜像原有布局，没有重新切片。每个文件按盘内绝对字节地址和长度记录；参照盘内的文件系统，不代表物理硬盘的底层扇区分配。相同发行物里的多个文件不是独立磁盘样本。

| 镜像 | 筛查范围 | 头部候选 | 碎片 gzip 文件 | 不同压缩内容 | 接缝 |
|---|---|---:|---:|---:|---:|
| NetBSD 7.2 amd64，FFS1 | /amd64/binary/sets 中全部 tgz | 17 | 16 | 16 | 18 |
| Ubuntu 9.10 Karmic UEC amd64，ext3 | /usr/share、/boot | 862 | 67 | 60 | 68 |
| Fedora 11 KDE Live x86_64，ext4 | /usr、/lib、/boot、/opt | 3,382 | 77 | 77 | 103 |

两份 Linux 镜像只计大于 4,096 B、开头为 gzip 或 ZIP 本地头标志的在用普通文件，按 inode 去重。Fedora 的 16 个 ZIP 头候选都连续。原档内部虽名为 ext3fs.img，实际分区按 ext4 解析。A_scope.json 记录分母。A_reference.json 不含本机目录或盘内文件名，只列 160 个碎片文件的编号、位置、长度、摘要；它是判分真值，不是盲测输入。原始文件名可从 inventory.json 查找。三盘共有 153 份不同内容，189 处接缝均在 DEFLATE 载荷内部。

## 复验

在同一个新目录放入清单中的文件，进入该目录运行。实测为 Windows、Python 3.12、requests 2.34.2、pytsk3 20261210、7-Zip 26.06。取盘需联网；压缩下载量约 1.31 GB，完整工作目录约 8 GB。先核对各 source.json 指向的上游校验表；下载程序按 HTTPS 获取的上游 SHA-256 或 SHA-512 验证外层归档，未单独验证 PGP 签名。镜像不用挂载或启动。仅下载和复核已有参照数据不需要 pytsk3。

```text
python netbsd_fetch.py
python ubuntu_fetch.py
python fedora_extract.py
python check_references.py
python test_boundaries.py
python blind_controls.py
python single_bounded.py
```

三个获取程序保留已存在的解压结果。请在空的工作副本开始，最终以 check_references.py 内写死的三份原盘 SHA-256 核对，不能只信再次生成的 source.json。需要重建文件系统真值时，使用带 pytsk3 的环境在副本中运行以下命令：

```text
python netbsd_inventory.py NetBSD-7.2-amd64
python ubuntu_inventory.py
python fedora_inventory.py
python check_references.py
python check_scope.py
```

NetBSD 用上游逐包 SHA-512 及 FFS1 原始地址表核对。Ubuntu、Fedora 分别逐项比对 ext3 地址表、ext4 extent 树和 pytsk3 区间；Ubuntu 另有 65 个文件符合镜像内 dpkg 清单的 MD5。Python 对每个文件独立去掉 gzip 头，解码原始 DEFLATE，检查 CRC、ISIZE、输入和输出 SHA-256，以及数据段和所列间接元数据区之间的重叠。三个真实样本各自的内存副本中，头部、首接缝、CRC、ISIZE、截断和尾随字节共 18 个异常均被拒绝；这些异常不计入真实样本。

## 普通方法能解释多少

blind_controls.py 扫描对齐位置上的 gzip 标志。仅用分区起点和块大小等几何信息，先尝试连续读取，再把 12 个直接块后的下一个块当成间接表：一种跳过预期表块，另一种读取表内地址。读完全部镜像才按真值起点、压缩和解压长度、双 SHA-256 评分；目标外通过的 gzip 不作为本组误报。连续法命中 0/160，固定跳过命中 82/160，按表寻址命中 83/160。后两者在 NetBSD 分别命中 15/16 和 16/16，在 Ubuntu 都命中 67/67。Fedora 使用 ext4，传统间接表假设并不适用，三者均为 0/77。以上结论针对完整原盘上仍保留的元数据；文件系统索引、间接表已损坏时不能照搬。

## Fedora 单跳穷举

single_bounded.py 扫到 12,247 个按 4,096 B 对齐的 gzip 头，其中 77 个连续读取失败。程序不读 inode 或真值来选点。它从短到长试遍仍可解码的块边界，保留不超过 64 KiB 的前缀，再按跳距从小到大尝试不超过 256 KiB 的连续尾段，以首个通过 CRC 和 ISIZE 的结果为准。以下是探索性预算对照，扫描后才用文件真值核验。

| 最大正向跳距 | 正确 | 失败 | 摘要错配 | 候选数 | 送入候选解码器的字节数 |
|---|---:|---:|---:|---:|---:|
| 1 MiB | 58 | 19 | 0 | 73,235 | 7,818,534,912 |
| 4 MiB | 65 | 12 | 0 | 220,237 | 16,014,979,072 |

4 MiB 下剩余 12 例包括 5 个多跳文件、7 个跳距超限的两段文件。字节数包含重复投喂和最后一块未消费部分，不含前缀扫描，不是实际硬盘读取量。另一次把单候选上限放宽到 256 MiB 的试验因耗时中断，未计入结果。