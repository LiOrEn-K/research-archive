"""Compare against the bundled list. Does not authenticate an altered list."""
from pathlib import Path
from hashlib import sha256
import json
root=Path(__file__).resolve().parent.parent
def verify():
    listing=root/'SHA256.json'
    table=json.loads(listing.read_text(encoding='utf8'))
    if not table:raise ValueError('empty list')
    for name,digest in table.items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('不一致：'+name)
    print('一致：',len(table),'个原始文件。附加文件和清单本身不参与计算。')
if __name__=='__main__':verify()
