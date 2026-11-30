#!/usr/bin/env python3
"""Build report figures from checked numerical evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib.transforms import Bbox
from matplotlib.ticker import MultipleLocator
import numpy as np
from PIL import Image


ASSETS = Path(__file__).resolve().parent
BASE = ASSETS.parent
OUT = ASSETS / "figures"
OUT.mkdir(parents=True, exist_ok=True)

DPI = 220
BLUE = "#285B82"
TEAL = "#247D71"
GRAY = "#9BA8B3"
LIGHT = "#EEF2F5"
INK = "#111111"
GRID = "#DDE3E8"
DESIGNS = ("LORO", "LORGO")
COLORS = {"LORO": BLUE, "LORGO": TEAL}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10.0,
    "axes.titlesize": 11.0,
    "axes.titlecolor": INK,
    "axes.labelsize": 10.0,
    "axes.labelcolor": INK,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 9.5,
    "figure.titlesize": 12.5,
    "text.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.7,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "svg.fonttype": "none",
    "svg.hashsalt": "slam-abc-technical-report-20261130",
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
})

INPUT_FILES = [
    BASE / "english_report_record_extract.json",
    BASE / "english_report_data.md",
    BASE / "english_report_methods.md",
    BASE / "english_report_results.md",
    BASE / "evidence_registry.json",
]

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


record_payload = json.loads(INPUT_FILES[0].read_text())
RECORDS = record_payload["records"]
assert len(RECORDS) == 40
TABLE = {(r["design"], r["sequence"], r["policy"]): r for r in RECORDS}
SEQUENCES = [
    "rgbd_dataset_freiburg3_" + name for name in (
        "sitting_static", "sitting_xyz", "walking_static", "walking_xyz",
        "sitting_rpy", "sitting_halfsphere", "walking_rpy",
        "walking_halfsphere", "nostructure_texture_far", "structure_texture_far",
    )
]
DISPLAY = [
    "Sitting, static", "Sitting, xyz", "Walking, static", "Walking, xyz",
    "Sitting, rpy", "Sitting, halfsphere", "Walking, rpy",
    "Walking, halfsphere", "No structure, far", "Structure, far",
]
for design in DESIGNS:
    for sequence in SEQUENCES:
        assert (design, sequence, "M") in TABLE
        assert (design, sequence, "constrained") in TABLE
    assert sum(int(TABLE[design, s, "constrained"]["failures"]) for s in SEQUENCES) == 81
    assert all(int(TABLE[design, s, "M"]["severe_pairs"]) == 0 for s in SEQUENCES)

SOURCE_ARTIFACTS = {
    "selector/records.csv": "c117824a54ce9d311e6f99368480eb3fa951e6f1e3815bbba3413c6411baa690",
    "selector/decisions.csv.gz": "2ee3d629e8d4969c67522c188d810506e204c327baf59b3d6e0cf362adf2664f",
    "selector/horizon_oracles.csv": "3e91af3719d8aa2b126f07f748f4cb918baad75a35ae20a3f5cee2ed31f25435",
    "risk/metrics.csv": "09d452c514966c0482fc3ebd472ef51f3ac288d8090ecb2a5b46f5bef41cfedb",
    "risk/predictions.csv.gz": "740365f6206ddf8340d4b53ab84987f376653fcf1125cc078c77d6e286529cd0",
    "diagnostics/record_equal.csv": "208fd5931df17152e93fc118a24f2597786b8a74ec552f7322874e4fadff8a43",
    "candidates/canonical.csv.gz": "5ba4aba172c2ac9241fe184003e2926be504ce6761d840ba6371ec1ab5fd1d8a",
    "candidates/pairs.csv.gz": "945879cce1c155e82f0e7159a0fac22753b38aaae62bf3dbb6c08d08e1a9c078",
    "value/predictions.csv.gz": "44894838095c6cf79b90d9bf8b17db02f0cc83b915bc856cbd1806f1a7553521",
    "promotion/DEVELOPMENT_GO_NO_GO.json": "61720a85bc9f4248a3f419ee273548c252b180c76e15f401139a66886c015b0b",
}

# Exact oracle values from DEVELOPMENT_GO_NO_GO.json. The source receipt is
# preserved at the current code checkpoint; H10 is the width-64 beam result.
ORACLE = {5: 0.07155689661416995, 10: 0.10627770793646538}

# The source precision and extraction provenance are recorded in the manifest.
RISK = {
    "LORO": {
        "Logistic": {"brier": 0.006411295181235831, "recall": 87 / 142},
        "Boosting": {"brier": 0.0068539523511628618, "recall": 100 / 142},
        "Threshold": {"brier": 0.0078968879056906631, "recall": 95 / 142},
    },
    "LORGO": {
        "Logistic": {"brier": 0.006414945955779656, "recall": 88 / 142},
        "Boosting": {"brier": 0.0069134914401463507, "recall": 102 / 142},
        "Threshold": {"brier": 0.0077689351187175248, "recall": 106 / 142},
    },
}
REGRET = {
    "LORO": {"Admission": 0.00010241775873050981, "Within-set selection": 9.313359447578509e-05},
    "LORGO": {"Admission": 0.00010732265105259043, "Within-set selection": 8.9440068246433608e-05},
}
CASES = {
    "157": {
        "sequence": "rgbd_dataset_freiburg3_walking_halfsphere",
        "action": "P100", "M_pair_loss": 0.13092684981155805,
        "N_pair_loss": 0.13092684981098904,
        "selected_pair_loss": 0.13325268481977517, "severe": True,
        "correspondences": 23, "baseline_inliers": 20,
        "median_depth_m": 2.541, "median_flow_px": 17.663739,
        "predicted_mean_lower_H5_H10_LORO": 0.002000887,
        "realized_first_action_values": {"5": 0.0, "10": 0.0},
        "later_M_failure_pair": 160,
    },
    "227": {
        "sequence": "rgbd_dataset_freiburg3_nostructure_texture_far",
        "action": "H", "correspondences": 47,
        "median_depth_m": 2.744, "median_flow_px": 7.033173,
        "M": {"Pair": 0.018541060052182961, "H5": 0.042562649428924196, "H10": 0.034188432186719783},
        "H": {"Pair": 0.0087673379981194205, "H5": 0.026916021109350017, "H10": 0.049218230119790277},
    },
}

MANIFEST = {
    "schema": "slam-abc-technical-report-figures-1",
    "code_commit": "a0db363bc224c85f5f11264005bf0d9595554b61",
    "evidence_role": "development_only",
    "canonical_label_seed": 11,
    "canonical_sampler_seed": 101,
    "new_experiments_or_model_fits": False,
    "image_preview_opened": False,
    "matplotlib_version": matplotlib.__version__,
    "dpi": DPI,
    "minimum_font_pt": 9.5,
    "source_inputs": [{"path": p.relative_to(BASE).as_posix(), "sha256": sha256(p)} for p in INPUT_FILES],
    "original_artifact_hashes_from_saved_receipts": {
        "root": "results/v11_validity_risk_value",
        "files": SOURCE_ARTIFACTS,
    },
    "numeric_extraction_filters": {
        "risk/metrics.csv": "dimension=overall, group=all, target=severe; designs LORO/LORGO; models logistic/hgb/threshold",
        "diagnostics/record_equal.csv": "design=LORO/LORGO; fields admission_regret, ranking_regret",
        "candidates/canonical.csv.gz": "pair=157 in walking_halfsphere and pair=227 in nostructure_texture_far; actions N/M/P100/H; loss field",
        "value/predictions.csv.gz": "design=LORO, sequence=rgbd_dataset_freiburg3_nostructure_texture_far, pair=227, component=combined, action=M/H, horizon=5/10; endpoint field",
        "selector/records.csv": "design=LORO/LORGO, policy=M/constrained; 40 rows retained in english_report_record_extract.json",
    },
    "figures": [],
}


def diagram(title: str, height=4.6):
    fig, ax = plt.subplots(figsize=(7.0, height))
    fig.subplots_adjust(left=.025, right=.975, bottom=.025, top=.90)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    fig.suptitle(title, y=.97, color=INK)
    return fig, ax


def box(ax, xy, w, h, text, color=BLUE, fill="white", fontsize=10.0, dashed=False):
    patch = FancyBboxPatch(
        xy, w, h, boxstyle="round,pad=0.006,rounding_size=0.012",
        linewidth=1.0, edgecolor=color, facecolor=fill,
        linestyle="--" if dashed else "-", transform=ax.transAxes,
    )
    ax.add_patch(patch)
    label = ax.text(xy[0]+w/2, xy[1]+h/2, text, ha="center", va="center",
                    fontsize=fontsize, linespacing=1.35, transform=ax.transAxes)
    label._report_node_patch = patch
    return patch


def arrow(ax, start, end, color=GRAY, style="-", width=1.1):
    patch = FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=11,
                            linewidth=width, color=color, linestyle=style,
                            shrinkA=3, shrinkB=4, transform=ax.transAxes)
    ax.add_patch(patch)
    return patch


def footer(fig, text, y=.01, width=92):
    wrapped = "\n".join(textwrap.wrap(text, width=width))
    fig.text(.04, y, wrapped, ha="left", va="bottom", fontsize=9.5,
             linespacing=1.3, color=INK)


def clean(ax, axis="y"):
    ax.grid(axis=axis, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=3, color="#9AA5AE")
    ax.spines["left"].set_color("#A6B0B8")
    ax.spines["bottom"].set_color("#A6B0B8")


def save(fig, name, caption, source_ids, values, notes, original_sources=None):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    text_qc = []
    text_bounds = []
    for label in fig.findobj(match=lambda item: isinstance(item, matplotlib.text.Text)):
        if not label.get_visible() or not label.get_text():
            continue
        if label.get_fontsize() < 9.5:
            raise AssertionError((name, "font below minimum", label.get_text()))
        text_bounds.append((label.get_text(), label.get_window_extent(renderer)))
        if hasattr(label, "_report_node_patch"):
            bounds = label.get_window_extent(renderer)
            container = label._report_node_patch.get_window_extent(renderer)
            excess = max(container.x0-bounds.x0, bounds.x1-container.x1,
                         container.y0-bounds.y0, bounds.y1-container.y1)
            if excess > 2.5:
                text_qc.append({"label": label.get_text(), "overflow_pixels": excess})
    if text_qc:
        raise AssertionError((name, "node label overflow", text_qc))
    overlaps = []
    for i, (label_a, bounds_a) in enumerate(text_bounds):
        for label_b, bounds_b in text_bounds[i+1:]:
            overlap = Bbox.intersection(bounds_a, bounds_b)
            if overlap is not None and overlap.width > 1.5 and overlap.height > 1.5:
                overlaps.append([label_a, label_b])
    if overlaps:
        raise AssertionError((name, "text overlaps", overlaps))
    tight = fig.get_tightbbox(renderer)
    width = 6.85
    if tight.width > width:
        raise AssertionError((name, "content wider than target", tight.width))
    # Preserve tight vertical bounds and a consistent 6.85-inch export width.
    # All measured artist extents remain inside the exported rectangle.
    centre = (tight.x0+tight.x1)/2
    crop = Bbox.from_extents(centre-width/2, tight.y0-.065,
                            centre+width/2, tight.y1+.065)
    for extension in ("png", "svg"):
        metadata = {"Creator": "SLAM-ABC report figures", "Date": None} if extension == "svg" else {"Software": "Matplotlib " + matplotlib.__version__}
        fig.savefig(OUT / f"{name}.{extension}", dpi=DPI, bbox_inches=crop,
                    pad_inches=0, metadata=metadata)
    with Image.open(OUT / f"{name}.png") as bitmap:
        pixels = list(bitmap.size)
    item = {
        "id": name, "caption": caption, "source_ids": source_ids,
        "numeric_values": values, "interpretation_constraints": notes,
        "original_sources": original_sources or [],
        "figure_width_inches": width, "png_pixels": pixels,
        "renderer_check": "all node labels fit; export bounds contain tight artist bounds",
        "text_overlap_pairs": overlaps,
        "files": [{"path": (OUT/f"{name}.{ext}").relative_to(BASE).as_posix(), "sha256": sha256(OUT/f"{name}.{ext}")} for ext in ("png", "svg")],
    }
    MANIFEST["figures"].append(item)
    plt.close(fig)
    print(name, pixels, "saved")


def scope():
    fig, ax = diagram("Research scope and the evaluated C-based path", 4.6)
    boxes = [
        (.02, "A: pose recovery\nMoment and error-set\ncorrection rules", BLUE),
        (.35, "B: intervention value\nPaired state replay\nand continuation policy", BLUE),
        (.68, "C: bias correction\nNuisance separation\nand frozen pixel model", TEAL),
    ]
    for x, text, colour in boxes:
        box(ax, (x,.66), .29,.25,text,colour,fontsize=10.3)
    ax.text(.02,.54,"Current evaluated connection",fontsize=10.5,va="center")
    positions = (.02,.27,.52,.77)
    labels = ("Frozen C\npixel model", "Candidate\nposes", "Risk and\nvalue predictors", "Constrained\nselector")
    for x,label in zip(positions,labels):
        box(ax,(x,.28),.21,.18,label,TEAL,fontsize=10.3)
    for x in positions[:-1]:
        arrow(ax,(x+.21,.37),(x+.25,.37),TEAL)
    ax.text(.02,.15,"A and B retain separate evaluations.",fontsize=10.0,va="center")
    box(ax,(.02,.015),.96,.085,"Local BA and native SLAM: not evaluated",GRAY,dashed=True,fontsize=10.0)
    save(fig,"figure_01_scope",
         "Scope of SLAM-ABC. A and B have separate recovery and intervention evaluations. The current evaluated connection is the frozen C correction model, candidate generation, risk/value prediction, and constrained selection. The diagram does not assert an integrated A/B/C or native SLAM system.",
         ["E01","E03","E08","E33","E34","E35","E37"],{},
         ["Conceptual diagram; box size has no quantitative meaning.","No A/B integration or native-system performance is inferred."])


def data_flow():
    fig,ax=diagram("Coverage and failure are different data counts",5.0)
    box(ax,(.17,.80),.66,.13,"10 recordings × 240 selected frames\n2,400 RGB-D frames",BLUE,fontsize=10.5)
    box(ax,(.17,.59),.66,.13,"2,390 scheduled transitions\n239 transitions per recording",BLUE,fontsize=10.5)
    arrow(ax,(.50,.80),(.50,.72),BLUE)
    box(ax,(.02,.34),.57,.14,"2,381 reference-covered transitions\nReference-based objectives available",TEAL,fontsize=10.0)
    box(ax,(.68,.34),.30,.14,"9 reference gaps\nDispatch retained",GRAY,fontsize=10.0)
    arrow(ax,(.36,.59),(.31,.48),TEAL)
    arrow(ax,(.64,.59),(.83,.48),GRAY)
    box(ax,(.02,.08),.27,.14,"2,300 valid\nN estimates",TEAL,fontsize=10.5)
    box(ax,(.36,.08),.27,.14,"81 N failures\nLoss = 1.0",BLUE,fontsize=10.5)
    arrow(ax,(.24,.34),(.155,.22),TEAL)
    arrow(ax,(.39,.34),(.495,.22),BLUE)
    ax.text(.69,.12,"No reference loss\nis assigned to\nthe 9 gaps.",fontsize=10.0,ha="left",va="center",linespacing=1.4)
    save(fig,"figure_02_dataflow",
         "The canonical 11/101 development schedule contains 2,390 transitions. Reference coverage is available for 2,381; the other nine are boundary timestamps outside the reference interpolation range. Among covered transitions, N has 81 estimation failures and 2,300 valid estimates. M also retains 81 failures. Missing references remain in causal dispatch and are not counted as estimator failures.",
         ["E20","E21","E23","E27","E38"],
         {"recordings":10,"selected_frames_each":240,"selected_frames_total":2400,"scheduled_transitions":2390,"reference_covered":2381,"reference_gaps":9,"N_failures":81,"N_valid_covered_estimates":2381-81},
         ["Counts refer to the canonical development repeat.","No missing-reference row receives the estimation-failure penalty."])


def architecture():
    fig,ax=diagram("Offline fitting and causal execution",5.8)
    ax.add_patch(Rectangle((.0,.515),1,.46,transform=ax.transAxes,facecolor="#F8FAFB",edgecolor=GRID,linewidth=.8))
    ax.text(.025,.95,"Offline risk/value fitting: LORO / LORGO",fontsize=10.5,va="center")
    box(ax,(.30,.785),.40,.105,"Reference poses\nOffline targets and scoring",GRAY,fontsize=10.0)
    ax.plot([.1325,.8675],[.745,.745],transform=ax.transAxes,color=GRAY,lw=1.0)
    arrow(ax,(.50,.785),(.50,.745),GRAY)
    role_x=[.03,.275,.52,.765]
    role_labels=["Fit\n5 / 4 recordings","Calibrate\n2 recordings","Tune\n2 recordings","Hold out\n1 / 2 recordings"]
    for x,label in zip(role_x,role_labels):
        box(ax,(x,.55),.205,.14,label,BLUE if x<.765 else GRAY,fontsize=9.8)
        arrow(ax,(x+.1025,.745),(x+.1025,.69),GRAY)
    box(ax,(.30,.385),.40,.09,"Frozen models and decision settings",TEAL,fontsize=9.8)
    for x,end in zip(role_x[:3],[.37,.50,.63]):
        arrow(ax,(x+.1025,.55),(end,.475),TEAL)
    ax.text(.025,.325,"Execution: scheduled inputs, no reference input",fontsize=10.5,va="center")
    box(ax,(.015,.13),.185,.13,"Inputs and\n9 features",BLUE,fontsize=10.0)
    box(ax,(.28,.215),.20,.10,"Risk admission",TEAL,fontsize=9.8)
    box(ax,(.28,.055),.20,.10,"Value prediction",TEAL,fontsize=9.8)
    box(ax,(.59,.13),.185,.13,"Selector and\ncausal state",BLUE,fontsize=10.0)
    box(ax,(.835,.13),.15,.13,"Chosen\npose",BLUE,fontsize=10.0)
    arrow(ax,(.20,.195),(.28,.265),BLUE)
    arrow(ax,(.20,.195),(.28,.105),BLUE)
    arrow(ax,(.48,.265),(.59,.195),TEAL)
    arrow(ax,(.48,.105),(.59,.195),TEAL)
    arrow(ax,(.775,.195),(.835,.195),BLUE)
    arrow(ax,(.38,.385),(.38,.315),TEAL,style="--")
    ax.plot([.505,.505],[.385,.105],transform=ax.transAxes,color=TEAL,lw=1.0,linestyle="--")
    arrow(ax,(.505,.105),(.48,.105),TEAL,style="--")
    save(fig,"figure_03_architecture",
         "Whole-recording roles are separate within each outer fold. LORO uses five fitting, two calibration, two tuning, and one held-out recording; LORGO uses four, two, two, and two. Reference poses create targets and support offline scoring only. Frozen risk/value predictors consume nine pre-decision features during scheduled execution; they do not receive current or future reference poses.",
         ["E17","E27","E37"],
         {"LORO_roles":{"fit":5,"calibration":2,"tuning":2,"test":1},"LORGO_roles":{"fit":4,"calibration":2,"tuning":2,"test":2},"input_features":9},
         ["The held-out role does not feed fitted models or tuned settings.","Arrows describe available information, not an already deployed SLAM implementation."])


def horizons():
    fig,ax=diagram("First-action targets and rolling decisions differ",4.6)
    centres=np.linspace(.34,.92,5)
    for x,label in zip(centres,["t","t+1","t+2","t+3","t+4"]):
        ax.text(x,.94,label,ha="center",va="center",fontsize=10.5)
    rows=[(.70,"Baseline target",["M"]*5),(.45,"First-action target",["a","M","M","M","M"]),(.20,"Rolling policy",["a(t)","a(t+1)","a(t+2)","a(t+3)","a(t+4)"])]
    for y,label,actions in rows:
        ax.text(.015,y,label,ha="left",va="center",fontsize=10.0)
        for i,(x,action) in enumerate(zip(centres,actions)):
            colour=GRAY if action=="M" else TEAL if action=="a" else BLUE
            box(ax,(x-.055,y-.075),.11,.15,action,colour,fontsize=10.0)
            if i<4:
                arrow(ax,(x+.055,y),(centres[i+1]-.055,y),GRAY)
    ax.text(.015,.055,"Illustration: H = 5 transitions; evaluated H = 3, 5, 10.",fontsize=9.8,va="center")
    save(fig,"figure_04_horizons",
         "The first-action value target compares an all-M path with one initial action followed by M for the rest of the horizon. The rolling policy chooses again at every scheduled step and therefore follows a different continuation. Five transitions are illustrated; the experiments use h=3,5,10. Reference endpoint losses are computed offline and are not supplied as future online inputs.",
         ["E17","E26","E37"],{"illustrative_horizon":5,"evaluated_horizons":[3,5,10]},
         ["Schematic sequence; the illustrated a(t) symbols are not observed case actions.","H counts selected transitions rather than a fixed duration in seconds."])


def record_results():
    fig,(left,right)=plt.subplots(1,2,figsize=(7.0,6.2),sharey=True,gridspec_kw={"width_ratios":[2.35,1]})
    fig.subplots_adjust(left=.285,right=.97,bottom=.16,top=.84,wspace=.16)
    fig.suptitle("Recording-level gain and severe degradation",y=.97)
    y=np.arange(len(SEQUENCES))
    numeric={}
    for design,offset,marker in [("LORO",-.15,"o"),("LORGO",.15,"s")]:
        rows=[TABLE[design,s,"constrained"] for s in SEQUENCES]
        gains=np.array([float(r["gain_vs_M"])*100 for r in rows])
        severe=np.array([int(r["severe_pairs"]) for r in rows])
        left.scatter(gains,y+offset,s=32,color=COLORS[design],marker=marker,label=design,zorder=4)
        right.barh(y+offset,severe,height=.25,color=COLORS[design],zorder=3)
        for count,yy in zip(severe,y+offset):
            if count:
                right.text(count+.16,yy,str(count),va="center",fontsize=9.5)
        numeric[design]=[{"sequence":s,"gain_percent":float(g),"severe_count":int(n)} for s,g,n in zip(SEQUENCES,gains,severe)]
    left.set_yticks(y,DISPLAY)
    left.invert_yaxis()
    left.set_xlim(-1.2,22.0)
    left.set_xticks([0,5,10,15,20])
    left.axvline(0,color=INK,lw=.8)
    left.set_xlabel("Gain versus M (%)")
    left.set_title("Relative pair-loss gain",pad=10)
    right.set_xlim(0,8.5)
    right.set_xticks([0,4,8])
    right.set_xlabel("Transitions")
    right.set_title("Severe count",pad=10)
    right.tick_params(axis="y",left=False,labelleft=False)
    left.legend(loc="upper left",bbox_to_anchor=(.02,1.14),ncol=2,frameon=False)
    for ax in (left,right):clean(ax,"x")
    footer(fig,"M has zero severe transitions. Selector totals: LORO 15; LORGO 17. Sitting, halfsphere gains are negative: −0.01075% and −0.01695%.",y=.02,width=89)
    save(fig,"figure_05_records",
         "Canonical 11/101 development predictions by recording. The left panel shows each recording's relative pair-loss reduction versus M; the right panel counts severe transitions, defined against N. Both designs worsen sitting_halfsphere slightly. M has zero severe transitions, while the selectors have 15 under LORO and 17 under LORGO. The ten recording-specific gains are not the percentage reduction of pooled or recording-balanced mean loss.",
         ["E27","E29"],numeric,
         ["No error bars: only the current canonical repeat is executed.","Designs are alternative partitions of the same recordings, not independent external replications.","All display names refer to Freiburg3 recordings; both far scenes are textured."],
         ["selector/records.csv"])


def endpoint_results():
    means={}
    for design in DESIGNS:
        means[design]={}
        for policy in ("M","constrained"):
            means[design][policy]={h:float(np.mean([float(TABLE[design,s,policy][f"h{h}_loss"]) for s in SEQUENCES])) for h in (5,10)}
    baseline=means["LORO"]["M"]
    assert means["LORGO"]["M"]==baseline
    retention={d:{h:100*(baseline[h]-means[d]["constrained"][h])/(baseline[h]-ORACLE[h]) for h in (5,10)} for d in DESIGNS}
    fig,(top,bottom)=plt.subplots(2,1,figsize=(7.0,6.4))
    fig.subplots_adjust(left=.14,right=.965,bottom=.15,top=.88,hspace=.52)
    fig.suptitle("Endpoint improvement remains below the retention gate",y=.97)
    x=np.array([0.,1.])
    series=[("M",baseline,GRAY),("LORO",means["LORO"]["constrained"],BLUE),("LORGO",means["LORGO"]["constrained"],TEAL),("Oracle",ORACLE,"white")]
    for offset,(name,vals,colour) in zip([-.27,-.09,.09,.27],series):
        top.bar(x+offset,[vals[5],vals[10]],width=.16,color=colour,edgecolor=INK if name=="Oracle" else colour,linewidth=.8,label=name,zorder=3)
    top.set_xticks(x,["H5","H10"])
    top.set_ylim(0,.13)
    top.set_yticks([0,.04,.08,.12])
    top.set_ylabel("Endpoint loss\n(composite units)")
    top.set_title("Recording-balanced endpoint loss",pad=8)
    top.legend(ncol=4,loc="upper left",bbox_to_anchor=(0,1.27),frameon=False,columnspacing=1.25)
    clean(top,"y")
    for design,offset in [("LORO",-.16),("LORGO",.16)]:
        vals=[retention[design][h] for h in (5,10)]
        bars=bottom.bar(x+offset,vals,width=.28,color=COLORS[design],zorder=3)
        for bar,val in zip(bars,vals):
            bottom.text(bar.get_x()+bar.get_width()/2,val+3,f"{val:.2f}%",ha="center",fontsize=10.0)
    bottom.axhline(80,color=INK,lw=1.1,linestyle="--")
    bottom.text(.98,83,"Required: 80%",ha="right",va="bottom",fontsize=10.0,transform=bottom.get_yaxis_transform())
    bottom.set_xticks(x,["H5","H10"])
    bottom.set_ylim(0,100)
    bottom.set_yticks([0,20,40,60,80,100])
    bottom.set_ylabel("Oracle-improvement\nretention (%)")
    bottom.set_title("Fraction of M-to-oracle improvement retained",pad=8)
    clean(bottom,"y")
    footer(fig,"Oracle: valid, non-severe N/M/H/F paths. H5 is exact; H10 uses beam width 64. Retention is not percentage loss reduction.",y=.02,width=90)
    save(fig,"figure_06_endpoints",
         "The upper panel compares recording-balanced endpoint loss for M, the two learned selectors, and the constrained four-action oracle. The lower panel divides each selector's improvement over M by the oracle's positive improvement over M. Retention is 30.56/31.12% at H5 and 35.13/37.52% at H10 for LORO/LORGO, below the required 80%. The H10 oracle is a width-64 beam approximation; H5 is exact.",
         ["E24","E27","E29","E37"],
         {"record_equal_endpoint_means":means,"constrained_oracle_loss":ORACLE,"retention_percent":retention,"required_retention_percent":80,"covered_windows":{"5":2341,"10":2291}},
         ["All three methods use identical reference-covered objective populations.","Reference-covered failed paths retain penalty 1.0.","No confidence intervals or seed variation are implied."],
         ["selector/records.csv","selector/horizon_oracles.csv","promotion/DEVELOPMENT_GO_NO_GO.json"])


def diagnostics():
    fig=plt.figure(figsize=(7.0,6.7))
    grid=fig.add_gridspec(2,2,left=.18,right=.965,bottom=.16,top=.83,hspace=.62,wspace=.33)
    brier=fig.add_subplot(grid[0,0])
    recall=fig.add_subplot(grid[0,1],sharey=brier)
    regret=fig.add_subplot(grid[1,:])
    fig.suptitle("Probability error, severe rejection, and pair-loss regret",y=.97)
    models=["Logistic","Boosting","Threshold"]
    y=np.arange(3)
    for design,offset in [("LORO",-.16),("LORGO",.16)]:
        brier.barh(y+offset,[RISK[design][m]["brier"] for m in models],height=.27,color=COLORS[design],label=design,zorder=3)
        recall.barh(y+offset,[100*RISK[design][m]["recall"] for m in models],height=.27,color=COLORS[design],zorder=3)
    brier.set_yticks(y,models)
    brier.invert_yaxis()
    brier.set_xlim(0,.0095)
    brier.set_xticks([0,.004,.008],["0","0.004","0.008"])
    brier.set_xlabel("Brier score")
    brier.set_title("Severe Brier: lower is better",pad=12,fontsize=10.5)
    recall.tick_params(axis="y",left=False,labelleft=False)
    recall.set_xlim(0,100)
    recall.set_xticks([0,50,100])
    recall.set_xlabel("Severe rejection recall (%)")
    recall.set_title("Severe recall: higher is better",pad=12,fontsize=10.5)
    handles,labels=brier.get_legend_handles_labels()
    fig.legend(handles,labels,loc="upper center",bbox_to_anchor=(.56,.92),ncol=2,frameon=False)
    cats=["Admission","Within-set selection"]
    yy=np.arange(2)
    for design,offset in [("LORO",-.16),("LORGO",.16)]:
        vals=np.array([REGRET[design][key] for key in cats])*1e4
        regret.barh(yy+offset,vals,height=.27,color=COLORS[design],zorder=3)
        for val,loc in zip(vals,yy+offset):
            regret.text(val+.025,loc,f"{val:.4f}",va="center",fontsize=9.5)
    regret.set_yticks(yy,["Admission regret","Selection regret"])
    regret.invert_yaxis()
    regret.set_xlim(0,1.35)
    regret.set_xticks([0,.5,1.0])
    regret.set_xlabel("Immediate pair-loss regret (×10⁻⁴)")
    regret.set_title("Descriptive opportunity gaps",pad=12)
    for ax in (brier,recall,regret):clean(ax,"x")
    footer(fig,"Each risk design/model scores 19,048 action opportunities, including 142 severe positives. Pair-loss regret is descriptive, not a causal ablation of value prediction.",y=.02,width=90)
    save(fig,"figure_07_diagnostics",
         "Risk probability error and severe rejection measure different properties. Logistic has the smallest severe Brier score while rejecting fewer severe opportunities than the comparison models. The lower panel decomposes immediate pair-loss opportunity into admission and selection gaps for the final constrained policy. These recording-balanced regrets are descriptive: the policy also optimizes horizon value, cost, and temporal retention, so selection regret is not a causal estimate of value-model error.",
         ["E25","E28","E37"],
         {"risk":RISK,"risk_action_opportunities_each":19048,"severe_positives_each":142,"record_equal_immediate_pair_regret":REGRET,"plot_regret_scale":1e4},
         ["No statistical intervals are plotted.","LORO and LORGO reuse the same ten recordings.","Plotted Brier scores and regrets preserve the original CSV numerical precision; labels are rounded for readability."],
         ["risk/metrics.csv","diagnostics/record_equal.csv"])


def cases():
    fig,(top,bottom)=plt.subplots(2,1,figsize=(7.0,6.6),gridspec_kw={"height_ratios":[.85,1.15]})
    fig.subplots_adjust(left=.14,right=.96,bottom=.15,top=.87,hspace=.65)
    fig.suptitle("Saved numerical cases: validity and horizon dependence",y=.97)
    case=CASES["157"]
    vals=[case["M_pair_loss"],case["selected_pair_loss"]]
    y=np.array([0.,1.])
    top.barh(y,vals,height=.45,color=[GRAY,BLUE],zorder=3)
    top.set_yticks(y,["M","P100"])
    top.invert_yaxis()
    for loc,val in zip(y,vals):
        top.text(val+.002,loc,f"{val:.8f}",va="center",fontsize=9.5)
    top.set_xlim(0,.172)
    top.set_xticks([0,.05,.10,.15])
    top.set_xlabel("Immediate pair loss (composite units)")
    top.set_title("Walking halfsphere, pair 157: valid but severe",fontsize=11,pad=12)
    top.text(.03,.055,"23 matches; 20 inliers; mask retained; hypothesis ID inherited",transform=top.transAxes,ha="left",va="bottom",fontsize=9.5)
    top.set_ylim(1.65,-.55)
    clean(top,"x")
    case=CASES["227"]
    groups=["Pair","H5","H10"]
    x=np.arange(3)
    for action,offset,colour in [("M",-.16,GRAY),("H",.16,TEAL)]:
        vals=[case[action][key] for key in groups]
        bars=bottom.bar(x+offset,vals,width=.28,color=colour,label=action,zorder=3)
        for bar,val in zip(bars,vals):
            bottom.text(bar.get_x()+bar.get_width()/2,val+.0015,f"{val:.6f}",ha="center",fontsize=9.5)
    bottom.set_xticks(x,["Immediate pair","H5: H then M","H10: H then M"])
    bottom.set_ylim(0,.068)
    bottom.set_yticks([0,.02,.04,.06])
    bottom.set_ylabel("Loss (composite units)")
    bottom.set_title("No structure, textured far, pair 227: horizon reversal",fontsize=11,pad=12)
    for xx,text in zip(x,["H improves","H improves","H worsens"]):
        bottom.text(xx,.062,text,ha="center",va="bottom",fontsize=9.5)
    bottom.legend(loc="upper left",bbox_to_anchor=(.01,.86),ncol=2,frameon=False)
    clean(bottom,"y")
    footer(fig,"These panels use saved numerical results, not reconstructed images. H5/H10 in the lower panel apply H once, then M; they are not rolling-policy endpoints.",y=.02,width=90)
    save(fig,"figure_08_cases",
         "Two traceable canonical development cases. In walking_halfsphere pair 157, P100 retains a valid pose and the original inlier mask, with an inherited hypothesis identifier, but has greater immediate loss than M and is labelled severe relative to N. In nostructure_texture_far pair 227, H improves immediate pair loss and the H5 first-action endpoint, but worsens H10. The horizon comparisons use one H action followed by M, not the subsequent rolling selector. No source image is reproduced.",
         ["E23","E25","E26","E27","E28"],CASES,
         ["Losses are composite translation/rotation losses.","The severe threshold is defined against N; no M-based severe threshold line is drawn.","All plotted losses preserve the original CSV numerical precision; ancillary depth, flow, and predicted-value fields retain the report's displayed precision."],
         ["candidates/canonical.csv.gz","candidates/pairs.csv.gz","risk/predictions.csv.gz","value/predictions.csv.gz","selector/decisions.csv.gz"])


if __name__=="__main__":
    for function in (scope,data_flow,architecture,horizons,record_results,endpoint_results,diagnostics,cases):
        function()
    MANIFEST["generator"]={"path":Path(__file__).resolve().relative_to(BASE).as_posix(),"sha256":sha256(Path(__file__))}
    (ASSETS/"figure_manifest.json").write_text(json.dumps(MANIFEST,indent=2,ensure_ascii=False)+"\n")
    print("Eight PNG/SVG pairs and figure_manifest.json saved; no image viewer used.")
