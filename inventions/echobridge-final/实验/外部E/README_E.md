# 外部 E：同一压缩文件在三份发行盘上的不同布局

第十五阶段增加了 8 个未经改写的公开 Linux 分区。其中 5 个有碎片 gzip，3 个没有。13,445 个候选文件中，116 个分成多段，共 121 处不连续。按压缩内容和展开内容分别计算 SHA-256，这批数据均有 116 种。与此前 13 份分区重复 12 种，实际增加 104 种压缩内容。这里统计的是盘内存放情况，不代表恢复成功率。

## 三段文件的配对结果

在 Fedora 12 x86_64 KDE 盘上找到 3 个满足双跳条件的文件。它们的前两段分别不超过 64 KiB，最后一段不超过 256 KiB。两处断点均向高地址跳转，间隔各不超过 512 KiB。表内间隔从前段结束处算起，单位为字节。

|文件|三段长度|两处间隔|
|---|---:|---:|
|disablefont.svgz|32,768 / 20,480 / 2,302|307,200 / 176,128|
|enablefont.svgz|16,384 / 28,672 / 10,194|299,008 / 233,472|
|preferences-desktop-font-installer.svgz|16,384 / 12,288 / 25,463|184,320 / 266,240|

这 3 个文件和同盘的四段文件 `addfont.svgz`，在 openSUSE 11.4 和 12.2 两份旧盘上都分成两段。旧盘首段均长 49,152 字节，中间隔 4,096 字节。程序按盘内地址读回三份盘上的文件，逐字节比较 8 对数据。每对的压缩字节和展开字节都相同。可以据此观察文件内容相同但位置不同的情形。3 份三段文件既来自同一盘，也都在旧盘出现过，不算 3 起新故障或 3 份全新内容。

## 来源和筛查范围

|发行盘与校验来源|候选数|两段|三段|四段|
|---|---:|---:|---:|---:|
|[Debian 10 云盘，20220812-1105](https://cloud.debian.org/images/cloud/buster/20220812-1105/SHA512SUMS)|924|1|0|0|
|[Ubuntu 10.10 云盘](https://cloud-images.ubuntu.com/releases/10.10/release/SHA256SUMS)|967|0|0|0|
|[BeagleBone Debian 7.5](https://www.beagleboard.org/distros/debian-7-5-beaglebone-beaglebone-black-2gb-sd-2014-05-14)|2,666|0|0|0|
|[BeagleBone Ångström 2013](https://www.beagleboard.org/distros/angstrom-distribution-beaglebone-black-2gb-emmc-2013-09-04)|1|0|0|0|
|[Fedora 11 i686 Live](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/11/Live/i686/Fedora-11-i686-Live-CHECKSUM)|2,659|1|0|0|
|[Fedora 11 i686 KDE](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/11/Live/i686/Fedora-11-i686-Live-KDE-CHECKSUM)|3,366|91|0|0|
|[Fedora 12 i686 KDE](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/12/Live/i686/Fedora-12-i686-Live-KDE-CHECKSUM)|1,431|3|0|0|
|[Fedora 12 x86_64 KDE](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/12/Live/x86_64/Fedora-12-x86_64-Live-KDE-CHECKSUM)|1,431|16|3|1|
|合计|13,445|112|3|1|

本轮按发现多段文件的可能性选取云盘、嵌入式分区和多个 Fedora 版本，没有随机抽样。Fedora 11 i686 KDE 一盘就贡献了 91 个两段文件。这些分区保留了发行盘的原有布局，不能据此估计实际用户的故障频率。未能取得可校验归档的线索不计作零例分区，例如 Scientific Linux 的部分旧镜像目录未能打开。

所有分区均为 4 KiB 块的 ext4。程序扫描 `/boot`、`/usr`、`/lib`、`/opt` 下已分配的普通文件，只计大于 4,096 字节且以 gzip 标志开头的文件，按 inode 去重。Debian 10 的 `/lib` 和 Ångström 的 `/opt` 没能单独作为目录打开，记录在 `missing_roots` 内。候选数包括物理连续文件。碎片清单要求一次解压正好读完一个完整 gzip 成员。每段的地址以解包后的分区文件为起点，不指向运行这套复验程序的电脑。

`inventory.py` 从磁盘的 inode 与区段表读出物理位置，另用 pytsk3 提取地址和文件字节，两者须相符。`check_e.py` 复核分区摘要、位置边界、区段互斥、原文件和展开内容摘要。程序还在内存中依次截去文件最后一个字节、翻转 CRC 的一位，232 个变体都未通过完整性校验。这些变体只测试校验程序，不计为新增案例。

## 复验方法

只核对已有表格时，不需要联网或原盘。在本目录执行 `python offline_e.py`。若保留了整个实验目录，还可执行 `python compare_e.py`，与前 13 份分区的清单按摘要重新配对。这两条命令不重新扫描原盘。

要复跑 3 份三段文件所在的分区，请把本目录复制到可写位置。实测环境为 Windows x64、Python 3.12.10 和 7-Zip。下面的命令下载约 718 MB，解包时建议留出 6 GB 空间。程序使用发行方公布的摘要核对下载件，读取镜像内的文件，不挂载或执行盘内系统。

```text
python -m pip install requests==2.34.2 pytsk3==20261210
python fed_e.py f12k
python inventory.py Fedora-12-x86_64-Live-KDE
python check_e.py Fedora-12-x86_64-Live-KDE
```

按外部 D 的说明取得两张旧盘后，在与本目录并列的“外部D”目录放置两套 `.img` 和 `.inventory.json`，然后执行 `python paired_e.py`。旧盘存放在别处时，把旧盘目录路径作为参数传入。该程序按清单读取文件，重做前述 8 对逐字节比较，不把已知片段位置当作搜索结果。

其余七份的获取命令和清单名称见下表。每次下载解包后，依次把清单名称作为参数交给 `inventory.py` 和 `check_e.py`。保留全部分区后执行不带参数的 `python check_e.py`，程序会与本包的 `verification.json` 逐项核对。8 个归档共 4,142,261,227 字节，分区合计 21,633,410,048 字节。若所有归档、临时解包文件和分区都要保留，建议预留 33 GB。

|命令|清单名称，不含扩展名|
|---|---|
|`python fetch_e.py db10`|debian-10-generic-amd64-20220812-1105|
|`python fetch_e.py u1010`|ubuntu-10.10-server-cloudimg-amd64|
|`python beagle.py deb`|bone-debian-7.5-2014-05-14-2gb|
|`python beagle.py ang`|BBB-eMMC-flasher-2013.09.04|
|`python fed_e.py f11i`|Fedora-11-i686-Live|
|`python fed_e.py f11ik`|Fedora-11-i686-Live-KDE|
|`python fed_e.py f12ik`|Fedora-12-i686-Live-KDE|

每份 `.source.json` 记录下载地址、发行方校验表和分区 SHA-256。Debian 10 还核对了发行方给出的完整外层原盘 SHA-512。未另验 PGP 签名。若站点撤下旧镜像、代理不支持分段下载或摘要有变化，复跑会中止。本包不含镜像或解出的软件。