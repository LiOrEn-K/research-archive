# 只靠 ext4 文件位置记录能找回多少？

三张公开发行盘中，完整 inode 表能定位全部 81 个碎片 gzip。即使不查 inode 表，直接扫描外置 extent 叶页也能找回 Fedora 11 上最容易被算成算法突破的两个文件。

|镜像|原始清单内的碎片 gzip|只扫外置叶页|扫描完整 inode 表|
|---|---:|---:|---:|
|Fedora 11 KDE|77|2|77|
|CentOS 6.1|2|0|2|
|Fedora 12|2|0|2|

Fedora 11 上有两份文件的地址表放在 inode 之外。23 段的 mysql.info.gz 对应叶页的字节偏移为 1,695,657,984；4 段的 shutdowndialog.svgz 对应偏移为 1,949,237,248。其余 79 份的区段记录直接存放在 inode 内。片数不能单独判定地址表的位置，详见 [Linux ext4 区段树格式](https://www.kernel.org/doc/html/latest/filesystems/ext4/ifork.html)。

文件均来自未改写的镜像。外置叶页扫描不读目录，也不解析超级块和 inode 表。它按 4 KiB 对齐寻找地址表，要求逻辑块从 0 开始且无空洞，物理区间不重叠，再解压至 gzip 校验成功。完整表扫描则从[块组描述符](https://www.kernel.org/doc/html/latest/filesystems/ext4/group_descr.html)定位位图和 inode 表，遍历全部槽位，解析已分配常规文件的区段树，并核对文件大小。两种方法均不导出文件。

这次验证了绕开目录或 inode 查询，并未实际破坏元数据。若所有相关地址记录均丢失，这组结果不能用来推断恢复率。限于所列镜像的 4 KiB 分区布局、32 字节组描述符和大于 4 KiB 的碎片单成员 gzip。压缩、解压各以 256 MiB 为上限。

## 复验

使用 Python 3.12 标准库。把三份原始 .img 和各自的同名 .inventory.json 放入当前目录，或在命令中写入各镜像的实际路径。以下 PowerShell 命令保留已有记录，另生成三份结果。

```powershell
$vol = @('Fedora-11-x86_64-Live-KDE.img','CentOS-6.1-x86_64-LiveCD.img','Fedora-12-x86_64-Live.img')
python extent_scan.py leaf leaf-new.json @vol
python extent_scan.py inode inode-new.json @vol
python grade_leaf.py leaf-new.json inode-new.json score-new.json @vol
```

前两条命令分别保存结果，第三条才读取真值清单。计分逐项核对物理偏移、长度、压缩与解压 SHA-256。score.json 中的 start 为文件首字节偏移，depth 为区段树根节点深度，0 代表内联。

计分程序还在内存中分别翻转 81 个文件尾部的 CRC 和 ISIZE 字段，再对两张命中的叶页分别测试清空页和改写首个逻辑块号。166 次人为改动均被拒绝，不计入实盘样本数。