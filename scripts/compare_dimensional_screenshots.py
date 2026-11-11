"""Compare baseline/current screenshots; require all expected pairs and no drift."""
import os
import json
from pathlib import Path
from PIL import Image,ImageChops
root=Path(os.environ.get('AQ_VISUAL_OUTPUT','reports/gold/aq_lakehouse/refinement'))
report=[]
for name in ('user','admin-history','expert-history','expert-analysis','admin-live'):
    for width in (1440,390):
        before=Image.open(root/f'{name}-{width}-baseline.png').convert('RGB')
        after=Image.open(root/f'{name}-{width}-current.png').convert('RGB')
        assert before.size==after.size
        diff=ImageChops.difference(before,after)
        changed=sum(max(pixel)>8 for pixel in diff.getdata())
        report.append(dict(name=name,width=width,changed_pixels=changed,fraction=changed/(before.width*before.height)))
(root/'visual-comparison.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
assert all(row['changed_pixels']==0 for row in report),'Visual differences require review'
