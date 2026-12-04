"""Draw the existing-data length diagnostic; no model inference."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
d=json.loads((HERE/"summary.json").read_text())
plt.rcParams.update({"font.size":11,"font.family":"DejaVu Sans","svg.fonttype":"none",
                     "axes.spines.top":False,"axes.spines.right":False})
fig,(left,right)=plt.subplots(1,2,figsize=(12.6,5.0),gridspec_kw={"width_ratios":[1,1.1]})
colors=["#606b73","#277e76"]
positions=np.arange(2)
for g in (0,1):
    values=[d["replication"]["median_words"][g],d["exact_session_and_word_matching"]["profiles"][g]["median_words"]]
    bars=left.bar(positions+(g-.5)*.31,values,width=.29,color=colors[g],label=["Shorter-median cluster","Longer-median cluster"][g])
    for bar,value in zip(bars,values):left.text(bar.get_x()+bar.get_width()/2,value+.5,f"{value:g}",ha="center")
left.set(xticks=positions,xticklabels=["All retained comments\n(n = 363)","Exact matched sample\n(n = 116)"],
         ylabel="Median original word count",ylim=(0,25),title="A  Balance within session and word count",axisbelow=True)
left.yaxis.grid(True,alpha=.15)
left.legend(frameon=False,loc="upper right",fontsize=9)
counts=d["assistant_matched_content_review"]["counts"]
baseline=np.zeros(2)
for label,color in [("yes","#277e76"),("no","#d7dadc"),("unclear","#c29c6a")]:
    n=np.array([counts[str(g)][label] for g in (0,1)])
    width=n/58*100
    right.barh([1,0],width,left=baseline,color=color,label=label.capitalize(),height=.48)
    for j,value in enumerate(n):
        if value:right.text(baseline[j]+width[j]/2,[1,0][j],str(value),ha="center",va="center",fontsize=11,color="white" if label=="yes" else "#222")
    baseline+=width
right.set(yticks=[1,0],yticklabels=["Shorter-median\ncluster (58)","Longer-median\ncluster (58)"],
          xlim=(0,100),xticks=[0,25,50,75,100],xlabel="Share of matched comments (%)",
          title="B  Explicit reason in matched comments",ylim=(-.55,1.55))
right.legend(frameon=False,ncol=3,loc="upper center",bbox_to_anchor=(.5,-.16))
right.text(0,-.35,"Bar labels are counts; unclear is kept separate.",fontsize=9,color="#555")
fig.suptitle("Human comment clusters: a completed length check",x=.055,ha="left",fontsize=16,fontweight="bold")
fig.text(.055,.885,"58 pairs share the same session and exact word count; they cover 32% of the 363 retained comments.",fontsize=10,color="#555")
fig.text(.055,.025,"Retrospective diagnostic. Panel B: one assistant review with cluster labels and outcomes hidden; not independent human validation.",fontsize=9,color="#555")
fig.subplots_adjust(top=.76,bottom=.21,left=.07,right=.98,wspace=.43)
for ext in ("svg","png"):
    fig.savefig(ROOT/"figures"/f"human_text_length_audit.{ext}",dpi=180,facecolor="white")
print("Saved SVG and PNG length-audit figures.")
