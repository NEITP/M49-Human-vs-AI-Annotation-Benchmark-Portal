"""Deterministic synthetic geometry for software verification, never experimental evidence."""
from copy import deepcopy
from pathlib import Path

from PIL import Image, ImageDraw

from annotabench.data import CLASSES, write_json
from annotabench.pipeline import evaluate_run

root=Path("artifacts")
(root/"images").mkdir(parents=True,exist_ok=True)
reference=dict(info=dict(description="SYNTHETIC SOFTWARE FIXTURE"),images=[dict(id=1,file_name="synthetic-fixture.png",width=640,height=360)],categories=[dict(id=i,name=n) for i,n in enumerate(CLASSES,1)],annotations=[dict(id=1,image_id=1,category_id=1,bbox=[100,150,180,90],iscrowd=0),dict(id=2,image_id=1,category_id=4,bbox=[410,110,35,130],iscrowd=0)])
image=Image.new("RGB",(640,360),(225,234,241));draw=ImageDraw.Draw(image)
draw.text((20,20),"SYNTHETIC SOFTWARE FIXTURE",fill=(20,45,65));draw.rectangle((100,150,280,240),fill=(95,130,155));draw.rectangle((410,110,445,240),fill=(140,165,170));image.save(root/"images/synthetic-fixture.png")
manual=deepcopy(reference)
prelabel=deepcopy(reference)
prelabel["annotations"]=prelabel["annotations"][:1]
prelabel["annotations"][0]["score"]=0.9
assisted=deepcopy(reference)
for name,data in [("reference",reference),("manual",manual),("ai_prelabel",prelabel),("ai_assisted",assisted)]:
    write_json(root/"fixture"/(name+".json"),data)
print(evaluate_run(reference,dict(manual=manual,ai_prelabel=prelabel,ai_assisted=assisted),root/"runs",dict(data_kind="synthetic_fixture",tie_seeds=[17,23,31],bootstrap_samples=200)))
