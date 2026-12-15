# 外部 D｜六份 KDE 发行盘的碎片参照

两张正式复验盘上有 200 个碎片 gzip，按压缩内容的 SHA-256 去重后为 157 种。其中 4 个文件分成三段，但没有一个同时符合本次小范围双跳条件。这里的 200 是文件数，不是 200 起独立故障。

## 先看适用范围

材料是公开发行盘，不是故障硬盘。外层 ISO 仅用于分发；程序读取它封装的 Linux 磁盘镜像，不挂载或启动系统。报告的地址是内层镜像中的字节偏移。文件所在位置没有人为调整。

选盘以找到多段文件为目的，并非随机抽样。正式复验使用下表前两张盘。其余四张保留完整筛选清单，不用零例替代故障测试。另下载过 openSUSE 11.3、12.1 的 ISO，未展开，未纳入下表。发行族相同或文件内容重合时，版本数不等于独立的碎片生成过程。

|版本与来源校验表|盘类型|筛选文件头|候选文件|两段 gzip|三段 gzip|
|---|---|---|---:|---:|---:|
|[openSUSE 11.4](https://ftp.gwdg.de/pub/opensuse/discontinued/distribution/11.4/iso/openSUSE-11.4-KDE-LiveCD-x86_64.iso.sha1)|ext4|gzip|2,939|102|2|
|[openSUSE 12.2](https://ftp.gwdg.de/pub/opensuse/discontinued/distribution/12.2/iso/openSUSE-12.2-KDE-LiveCD-x86_64.iso.sha1)|ext3|gzip|1,311|94|2|
|[openSUSE 11.2](https://ftp.gwdg.de/pub/opensuse/discontinued/distribution/11.2/iso/openSUSE-11.2-KDE4-LiveCD-x86_64.iso.sha1)|ext4|gzip|3,542|99|0|
|[Fedora 13](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/13/Live/x86_64/Fedora-13-x86_64-Live-KDE-CHECKSUM)|ext4|gzip 或 ZIP|3,710|0|0|
|[Fedora 14](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/14/Live/x86_64/Fedora-14-x86_64-Live-KDE-CHECKSUM)|ext4|gzip 或 ZIP|3,571|0|0|
|[Fedora 15](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/15/Live/x86_64/Fedora-15-x86_64-Live-CHECKSUM)|ext4|gzip 或 ZIP|3,852|0|0|

扫描 `/boot`、`/usr`、`/lib`、`/opt` 下已分配、超过 4,096 字节的普通文件，按 inode 去重。候选数含连续文件。openSUSE 首轮扫描碰到加密 ZIP，正式清单按任务所需只筛 gzip，未尝试读取加密内容。Fedora 的原始统计含 ZIP，分母与 openSUSE 不同。

三段文件的筛选条件是前两段各不超过 64 KiB，末段不超过 256 KiB，两处缺口都要向前且各不超过 512 KiB。11.4 的一个文件第二跳向低地址回退，其他三个的中段都为 4 MiB。因此可检验超范围表现，不能声称在两盘上测出了符合这个条件的成功率。

## 在家复验前两张盘

解压本包，在该目录中依次运行以下命令。实测环境为 Windows、Python 3.12.10。下载量约 1.44 GB，保留 ISO 和解包镜像约需 6.48 GB，另留少量余量。本包不含镜像或提取的软件。

```text
python -m pip install requests==2.34.2 numpy==2.5.3 pytsk3==20261210
python unpack_suse.py 11.4
python unpack_suse.py 12.2
python inspect_linux.py openSUSE-11.4-KDE-LiveCD-x86_64
python inspect_linux.py openSUSE-12.2-KDE-LiveCD-x86_64
python verify_d.py
```

openSUSE 归档站发布的是 SHA-1 和 MD5。程序比对这两个值，并按本包保存的 SHA-256 再核对 ISO 和解包镜像。这份 SHA-256 来自本次采集，不是归档站发布的签名。没有另行验证 PGP 签名。解包参照 [openSUSE CLIC02 格式实现](https://github.com/openSUSE/clicfs/blob/master/src/clicfs_common.c)，校验各 XZ 块并按封装中的页映射复原 4 KiB 页。

`inspect_linux.py` 分别从原始 inode 地址记录和 pytsk3 取区段，比较位置、长度及按地址读回的全部字节。11.4 的卷是 ext4，12.2 是 ext3；两盘中这 200 个文件的 inode 都用传统地址指针。程序还要求 gzip 恰好结束且尾部校验正确。

`*.inventory.json` 保存参照清单。每个 `runs` 按文件顺序列出“盘内绝对字节地址、有效长度”。只把盘交给盲搜程序，结果确定后再用清单判分。`verify_d.py` 复读镜像、地址及各文件的压缩和解压摘要，核对 `verification.json`。另在内存里对每个文件截去末字节、翻转 CRC 的一位，400 次均被拒绝。这是校验程序的自测，不是新增实盘故障。

## 复核另外四份筛选清单

为限制磁盘占用，请给每份额外镜像单独解压一份脚本包。每个目录内解包程序对顶层文件总量设有约 8.95 GB 上限。Fedora 另需 7-Zip，实测版本 26.06。示例中的 Fedora 13 可换为 14、15，两行版本号同时修改。

```text
python unpack_suse.py 11.2
python inspect_linux.py openSUSE-11.2-KDE4-LiveCD-x86_64
```

```text
python extract_live.py 13
python ext_inventory.py Fedora-13-x86_64-Live-KDE
```
