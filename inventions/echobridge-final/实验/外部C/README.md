# 外部 C：发行镜像中原有的 ext4 碎片

这里核对的是盘内原本怎样存放文件，不是数据恢复的成功率。四份材料都是公开操作系统镜像，不是用户报修、失盘或误删现场。运行时不启动或挂载镜像。扇区和字节地址只指解包后磁盘镜像内的位置。

## 取样与限制

扫描已分配的普通文件，按 inode 去重。范围为 `/boot`、`/usr`、`/lib`、`/opt` 下大于 4,096 字节、以 gzip 或 ZIP 本地头开头的文件，不跟随符号链接。后两张盘的 `/lib` 未能作为目录单独打开，清单在 `missing_roots` 记录此项。两张盘均扫描了 `/usr`。候选数包含连续文件，不能当作碎片数。

|发行镜像|匹配文件头|确认碎片 gzip|确认碎片 ZIP|
|---|---:|---:|---:|
|[CentOS 6.1 LiveCD](https://vault.centos.org/6.1/isos/x86_64/sha256sum.txt)|3,984|2|0|
|[Fedora 12 Live](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/12/Live/x86_64/Fedora-12-x86_64-Live-CHECKSUM)|779|2|1|
|[Fedora 17 Desktop](https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/17/Live/x86_64/Fedora-17-x86_64-Live-CHECKSUM)|607|0|0|
|[Raspberry Pi OS Lite，2021-05-07](https://downloads.raspberrypi.com/raspios_lite_armhf/images/raspios_lite_armhf-2021-05-28/2021-05-07-raspios-buster-armhf-lite.zip.sha256)|1,291|0|0|

四个 gzip 都分成两段。Fedora 12 的 `rt.jar` 分成 211 段，但全部 17,326 个成员都用 ZIP 方法 0 原样存储。210 处接缝中有 179 处在成员载荷内，涉及 170 个成员。这个文件适合检查普通 ZIP 拼接，不能作为 DEFLATE 双窗口有效的证据。同一发行族的不同版本也不代表不同的碎片生成机制，特别是这里的 Fedora 12 与此前的 Fedora 11。

对每个候选，程序分别用 pytsk3 和直接读取 ext4 inode、extent 树的方法核对物理区段。对碎片文件，再按原始地址读盘并与文件系统返回的字节逐一比较。gzip 必须恰好到达单个数据流结尾，且尾部校验通过；ZIP 要通过成员校验。表中零值限于上述目录和筛选条件。

## 在家复验

本包只含程序和参照清单，不含原盘、软件包或提取出的软件。请在解压目录执行。实测环境为 Windows、Python 3.12.10、requests 2.34.2、pytsk3 20261210、7-Zip 26.06。前两份镜像合计下载约 1.41 GB，完整保留下载和解包文件需约 10.31 GB，另需少量余量。下载脚本核对 HTTPS 发布清单和预先记录的 SHA-256，没有独立验证发布签名。

```text
python -m pip install requests==2.34.2 pytsk3==20261210
python d_extract.py
python f12_extract.py
python d_inventory.py
python f12_inventory.py
python verify_c.py
python split_reference.py
```

`*.inventory.json` 是完整参照，`*.gzip-ref.json` 只保留 gzip 条目，`*.zip-check.json` 记录 JAR 内各跨缝成员。每条 `runs` 按文件顺序列出二元组：盘内绝对字节起点、有效长度。最后一段不补齐。参照清单用来判分，不是盲搜输入。`verify_c.py` 还会截去末字节、翻转中间一位，检查摘要是否拒绝篡改。这两种更改只在内存中进行，不是新增故障样本。

若复核两个没有检出碎片的版本，另行执行下列命令。两者合计再下载约 1.14 GB，完整展开另占约 7.97 GB。下载源或本地工具缺失时，以实际报错为准。

```text
python c_extract.py
python c_inventory.py
python pi_fetch.py
python pi_inventory.py
python verify_c.py Fedora-17-x86_64-Live-Desktop.inventory.json 2021-05-07-raspios-buster-armhf-lite.inventory.json
```
